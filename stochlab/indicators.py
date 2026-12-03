"""Indicators and the context object every strategy reads from. No lookahead: anything from a
higher timeframe (daily, H4, H1) is only visible once that candle has CLOSED by the base bar's close."""
from functools import lru_cache

import numpy as np
import pandas as pd


def sma(x, n):
    return pd.Series(x).rolling(n).mean().to_numpy()


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def atr(h, lo, c, n):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - lo, np.abs(h - pc), np.abs(lo - pc)])
    return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def stoch(h, lo, c, n, smooth=3, d=3):
    hh = pd.Series(h).rolling(n).max().to_numpy()
    ll = pd.Series(lo).rolling(n).min().to_numpy()
    rng = hh - ll
    raw = np.where(rng > 0, 100 * (c - ll) / np.where(rng > 0, rng, 1.0), 50.0)
    raw[np.isnan(hh)] = np.nan
    k = sma(raw, smooth) if smooth > 1 else raw
    return k, sma(k, d)


def adx(h, lo, c, n=14):
    up, dn = np.diff(h, prepend=h[0]), -np.diff(lo, prepend=lo[0])
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(h, lo, c, n)
    w = lambda x: pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    pdi, mdi = 100 * w(pdm) / a, 100 * w(mdm) / a
    dx = 100 * np.abs(pdi - mdi) / np.where(pdi + mdi > 0, pdi + mdi, 1)
    return w(dx)


def cross_up(x, level):
    xp = np.r_[np.nan, x[:-1]]
    return (xp < level) & (x >= level)


def cross_down(x, level):
    xp = np.r_[np.nan, x[:-1]]
    return (xp > level) & (x <= level)


def prev(x):
    return np.r_[np.nan, x[:-1]]


def resample(df, rule, offset=None):
    r = df.resample(rule, offset=offset) if offset else df.resample(rule)
    out = pd.DataFrame({"open": r.open.first(), "high": r.high.max(), "low": r.low.min(), "close": r.close.last()})
    return out.dropna()


class Ctx:
    """Base bars + cached indicators. bar_td: base bar length; htf_rule: the 'higher timeframe'
    for S2 (H4 on H1 bars, H1 on 15-min bars)."""

    def __init__(self, bars, bar_td, htf_rule, pip):
        self.bars, self.pip, self.bar_td, self.htf_rule = bars, pip, pd.Timedelta(bar_td), htf_rule
        self.index = bars.index
        self.o, self.h, self.l, self.c = (bars[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        self.close_time = self.index + self.bar_td
        self.entry_hour = (self.index + self.bar_td).hour.to_numpy()     # fills happen at the next bar's open
        # FX day = 17:00 New York ~ 22:00 UTC: Sunday-evening bars belong to Monday
        self.daily = resample(bars, "24h", offset="22h")   # fixed 24h bins: "1D" ignores offset on tz-aware data
        self.daily_avail = self.daily.index + pd.Timedelta("1D")

    def _map(self, avail, values):
        """values of the last higher-timeframe candle CLOSED by each base bar's close."""
        j = np.searchsorted(avail.values, self.close_time.values, side="right") - 1
        out = np.asarray(values, float)[np.clip(j, 0, None)]
        out[j < 0] = np.nan
        return out

    def daily_map(self, values):
        return self._map(self.daily_avail, values)

    @lru_cache(maxsize=None)
    def stoch(self, n, smooth=3, d=3):
        return stoch(self.h, self.l, self.c, n, smooth, d)

    @lru_cache(maxsize=None)
    def atr(self, n):
        return atr(self.h, self.l, self.c, n)

    @lru_cache(maxsize=None)
    def ema(self, n):
        return ema(self.c, n)

    @lru_cache(maxsize=None)
    def macd_hist(self, fast=12, slow=26, sig=9):
        m = ema(self.c, fast) - ema(self.c, slow)
        return m - ema(m, sig)

    @lru_cache(maxsize=None)
    def midpoint(self, days):
        d = self.daily
        mid = (d.high.rolling(days).max() + d.low.rolling(days).min()) / 2
        return self.daily_map(mid.to_numpy())

    @lru_cache(maxsize=None)
    def htf(self, mode, ema_n=20):
        """+1 / -1 / 0 per base bar from the last CLOSED higher-timeframe candle:
        'candle' = bullish / bearish candle; 'ema' = close above / below its EMA(ema_n)."""
        x = resample(self.bars, self.htf_rule)
        avail = x.index + pd.Timedelta(self.htf_rule)
        if mode == "candle":
            v = np.sign(x.close.to_numpy() - x.open.to_numpy())
        else:
            v = np.sign(x.close.to_numpy() - ema(x.close.to_numpy(), ema_n))
        return self._map(avail, v)

    @lru_cache(maxsize=None)
    def regimes(self):
        """Per base bar, from the last closed daily candle: ADX(14) regime and volatility tercile
        (daily ATR(14)/close ranked against the previous 252 days)."""
        d = self.daily
        h, lo, c = d.high.to_numpy(), d.low.to_numpy(), d.close.to_numpy()
        a = adx(h, lo, c, 14)
        vol = pd.Series(atr(h, lo, c, 14) / c)
        rank = vol.rolling(252).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True).to_numpy()
        return self.daily_map(a), self.daily_map(rank)
