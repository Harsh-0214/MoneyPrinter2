"""Build the readable PDFs in docs/pdf/  ->  python docs/build_docs.py

    MoneyPrinter2_Guide.pdf         docs/GUIDE.md (plain English, with strategy diagrams)
    MoneyPrinter2_Manual.pdf        README.md (running it + technical reference)
    MoneyPrinter2_Research_Log.pdf  docs/RESEARCH_LOG.md + docs/RESEARCH_HISTORY.md

A small Markdown renderer (headings, paragraphs, bullet / numbered lists, tables, code blocks,
quotes, **bold**, *italic*, `code`, links) on reportlab, with Windows' Segoe UI / Consolas fonts
so arrows, minus signs and the like render. `<!-- diagram:NAME -->` inserts a drawing.
Headings become PDF bookmarks (the sidebar in any PDF reader).
"""
import math
import os
import re
from datetime import date

from reportlab.graphics.shapes import Drawing, Line, Polygon, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.flowables import HRFlowable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(ROOT, "docs", "pdf")

# ----------------------------------------------------------------------------- fonts
FONTS = "C:/Windows/Fonts"
try:
    pdfmetrics.registerFont(TTFont("Sans", f"{FONTS}/segoeui.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-B", f"{FONTS}/segoeuib.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-I", f"{FONTS}/segoeuii.ttf"))
    pdfmetrics.registerFont(TTFont("Sans-BI", f"{FONTS}/segoeuiz.ttf"))
    pdfmetrics.registerFont(TTFont("Mono", f"{FONTS}/consola.ttf"))
    pdfmetrics.registerFont(TTFont("Mono-B", f"{FONTS}/consolab.ttf"))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-B", italic="Sans-I", boldItalic="Sans-BI")
    pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-B", italic="Mono", boldItalic="Mono-B")
    SANS, BOLD, MONO = "Sans", "Sans-B", "Mono"
except Exception:                                   # not on Windows: built-in fonts
    SANS, BOLD, MONO = "Helvetica", "Helvetica-Bold", "Courier"

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#5b6b7b")
ACCENT = colors.HexColor("#1f6feb")
GREEN = colors.HexColor("#2e8b57")
RED = colors.HexColor("#d64545")
GOLD = colors.HexColor("#c99a06")
LIGHT = colors.HexColor("#eef2f7")
ZEBRA = colors.HexColor("#f8fafc")
RULE = colors.HexColor("#cbd2d9")
RANGE = colors.HexColor("#dbe9fb")

W = 6.5 * inch                                       # text width on letter with 1" margins

TITLE = ParagraphStyle("T", fontName=BOLD, fontSize=26, leading=31, textColor=INK, spaceAfter=6)
SUB = ParagraphStyle("ST", fontName=SANS, fontSize=12, leading=16, textColor=MUTED, spaceAfter=14)
H1 = ParagraphStyle("H1", fontName=BOLD, fontSize=17, leading=22, textColor=INK, spaceBefore=14, spaceAfter=8)
H2 = ParagraphStyle("H2", fontName=BOLD, fontSize=13, leading=17, textColor=ACCENT, spaceBefore=12, spaceAfter=5)
H3 = ParagraphStyle("H3", fontName=BOLD, fontSize=11, leading=15, textColor=INK, spaceBefore=9, spaceAfter=4)
BODY = ParagraphStyle("B", fontName=SANS, fontSize=10, leading=14.5, textColor=INK, spaceAfter=6)
BUL = ParagraphStyle("BL", parent=BODY, leftIndent=16, bulletIndent=5, spaceAfter=3)
BUL2 = ParagraphStyle("BL2", parent=BUL, leftIndent=30, bulletIndent=19)
CODE = ParagraphStyle("C", fontName=MONO, fontSize=8.3, leading=11, textColor=INK)
SMALL = ParagraphStyle("S", parent=BODY, fontSize=8.5, leading=12, textColor=MUTED)


def cell_style(ncols):
    fs = 8.8 if ncols <= 4 else 8.0 if ncols <= 6 else 7.0
    return (ParagraphStyle(f"c{ncols}", fontName=SANS, fontSize=fs, leading=fs * 1.3, textColor=INK),
            ParagraphStyle(f"cb{ncols}", fontName=BOLD, fontSize=fs, leading=fs * 1.3, textColor=INK))


# ----------------------------------------------------------------------------- inline markdown
def inline(t):
    t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    codes = []

    def keep(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"
    t = re.sub(r"`([^`]+)`", keep, t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<link href="\2" color="#1f6feb">\1</link>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"(?<![\w])_(?!\s)(.+?)(?<!\s)_(?![\w])", r"<i>\1</i>", t)
    t = re.sub(r"\x00(\d+)\x00",
               lambda m: f'<font face="{MONO}" size="8.8" color="#9a3412">{codes[int(m.group(1))]}</font>', t)
    return t


# ----------------------------------------------------------------------------- diagrams
def _s(d, x, y, text, color=INK, size=7.8, bold=False, anchor="start"):
    d.add(String(x, y, text, fontName=BOLD if bold else SANS, fontSize=size, fillColor=color, textAnchor=anchor))


def _candles(d, x0, y_of, closes, w=7, gap=3):
    x, prev = x0, closes[0]
    for c in closes[1:]:
        hi, lo = max(prev, c) + 1.2, min(prev, c) - 1.2
        col = GREEN if c >= prev else RED
        d.add(Line(x + w / 2, y_of(lo), x + w / 2, y_of(hi), strokeColor=col, strokeWidth=0.8))
        d.add(Rect(x, y_of(min(prev, c)), w, max(abs(y_of(c) - y_of(prev)), 0.8), fillColor=col, strokeColor=col))
        prev, x = c, x + w + gap
    return x


def _frame(d, h, caption):
    d.add(Rect(0, 0, W, h, fillColor=colors.HexColor("#fbfcfe"), strokeColor=RULE, strokeWidth=0.6))
    _s(d, 8, h - 13, caption, MUTED, 7.5)


def sweep_diagram():
    h = 160
    d = Drawing(W, h)
    _frame(d, h, "London Sweep: a fake break of the overnight range, then a reversal")
    y = lambda v: -40 + v * 1.75
    d.add(Rect(10, y(40), 170, y(80) - y(40), fillColor=RANGE, strokeColor=ACCENT, strokeWidth=0.6))
    _s(d, 14, y(82), "overnight range 00:00-08:00 London", ACCENT)
    d.add(Line(10, y(80), W - 10, y(80), strokeColor=ACCENT, strokeDashArray=[3, 2], strokeWidth=0.7))
    d.add(Line(10, y(40), W - 10, y(40), strokeColor=ACCENT, strokeDashArray=[3, 2], strokeWidth=0.7))
    x = _candles(d, 14, y, [60, 62, 58, 66, 61, 70, 64, 72, 66, 60, 55, 63, 68, 74, 70, 66, 62])
    _candles(d, x + 6, y, [66, 74, 79, 86, 90, 84, 78, 72, 64, 58, 52, 47, 44])
    _s(d, 236, y(96), "1. spike past the high triggers stops", RED)
    d.add(Line(205, y(70), W - 10, y(70), strokeColor=GOLD, strokeWidth=1, strokeDashArray=[4, 2]))
    _s(d, 335, y(72.5), "2. close back below the swing -> SELL", GOLD, bold=True)
    d.add(Line(205, y(92), W - 10, y(92), strokeColor=RED, strokeWidth=0.8))
    _s(d, W - 14, y(93.5), "stop", RED, anchor="end")
    _s(d, W - 14, y(35), "3. target = far side of the range", GREEN, anchor="end")
    return d


def breakout_diagram():
    h = 165
    d = Drawing(W, h)
    _frame(d, h, "London Breakout: a quiet night, then London breaks the range and keeps going")
    y = lambda v: -40 + v * 1.55
    d.add(Rect(10, y(40), 170, y(70) - y(40), fillColor=RANGE, strokeColor=ACCENT, strokeWidth=0.6))
    _s(d, 14, y(72), "overnight range (22-80 pips)", ACCENT)
    x = _candles(d, 14, y, [55, 58, 52, 60, 54, 63, 57, 50, 56, 62, 59, 53, 58, 61, 55, 60, 57])
    _candles(d, x + 6, y, [60, 68, 74, 71, 76, 79, 77, 82, 85, 83, 88, 92, 95])
    d.add(Line(10, y(70), W - 10, y(70), strokeColor=GREEN, strokeDashArray=[3, 2]))
    _s(d, 196, y(63), "8:05 closes above the range ...", MUTED)
    _s(d, 262, y(99), "... still above at 10:30 -> BUY (with the 50-day trend)", GREEN, bold=True)
    d.add(Line(10, y(40), W - 10, y(40), strokeColor=RED, strokeWidth=0.8))
    _s(d, W - 14, y(42), "stop = range low", RED, anchor="end")
    _s(d, W - 14, y(30), "target 2R, breakeven at +1R, closes 20:00 London", MUTED, anchor="end")
    return d


def pullback_diagram():
    h = 175
    d = Drawing(W, h)
    _frame(d, h, "GBPUSD dip-buy: a sharp drop inside an uptrend, sold on the bounce")
    y = lambda v: 22 + v * 1.25
    xs = range(0, 110)
    trend = [20 + i * 0.6 for i in xs]
    px = [t + 12 + 4 * math.sin(i / 4.0) for i, t in zip(xs, trend)]
    for i in range(66, 84):                         # 1-3 day drop, then the bounce
        px[i] -= 30 * (i - 65) / 7 if i <= 72 else 30 * max(0.0, (83 - i) / 11)
    X = lambda i: 14 + i * 4.1
    d.add(PolyLine([v for i in xs for v in (X(i), y(trend[i]))], strokeColor=MUTED, strokeWidth=1,
                   strokeDashArray=[4, 3]))
    _s(d, 14, y(trend[0]) - 12, "200-day average: price above it = uptrend, so buys only", MUTED)
    d.add(PolyLine([v for i in xs for v in (X(i), y(px[i]))], strokeColor=INK, strokeWidth=1.2))
    bx, by = X(72), y(px[72])
    d.add(Polygon([bx, by - 3, bx - 5, by - 12, bx + 5, by - 12], fillColor=GREEN, strokeColor=GREEN))
    _s(d, bx, by - 23, "sharp 1-3 day drop (2-day RSI under 10) -> BUY", GREEN, bold=True, anchor="middle")
    sx, sy = X(82), y(px[82])
    d.add(Polygon([sx, sy + 3, sx - 5, sy + 12, sx + 5, sy + 12], fillColor=ACCENT, strokeColor=ACCENT))
    _s(d, sx - 8, sy + 22, "bounce back above the 5-day average -> SELL", ACCENT, bold=True, anchor="end")
    _s(d, W - 10, 8, "safety stop 1.5x the normal daily move; max 10 days", MUTED, anchor="end")
    return d


def gold_diagram():
    h = 185
    d = Drawing(W, h)
    _frame(d, h, "Gold trend: buy a new 55-day high, trail the stop, add once +0.5R up")
    y = lambda v: 2 + v * 1.25
    vals = [40 + 10 * math.sin(i / 6.0) + (0 if i < 60 else (i - 60) * 1.15) for i in range(112)]
    pts = [(12 + i * 4, y(v)) for i, v in enumerate(vals)]
    level = 51
    ib = next(i for i in range(45, 112) if vals[i - 1] <= level < vals[i])   # the breakout day
    bx = pts[ib][0]
    d.add(Line(12, y(level), bx + 20, y(level), strokeColor=GREEN, strokeDashArray=[4, 2]))
    _s(d, 14, y(level) + 3, "highest high of the last 55 days", GREEN)
    trail, best = [], 0
    for px_, py in pts[ib:]:
        best = max(best, py)
        trail.append((px_, best - 30))
    d.add(PolyLine([c for p in trail for c in p], strokeColor=RED, strokeWidth=1, strokeDashArray=[2, 2]))
    d.add(PolyLine([c for p in pts for c in p], strokeColor=INK, strokeWidth=1.2))
    d.add(Polygon([bx, y(level) - 3, bx - 5, y(level) - 12, bx + 5, y(level) - 12], fillColor=GREEN, strokeColor=GREEN))
    _s(d, bx + 8, y(level) - 14, "close above it -> BUY", GREEN, bold=True)
    ia = ib + 9
    ax, ay = pts[ia]
    d.add(Polygon([ax, ay + 3, ax - 5, ay + 12, ax + 5, ay + 12], fillColor=GOLD, strokeColor=GOLD))
    _s(d, ax - 8, ay + 14, "+0.5R in profit: add a 2nd position", GOLD, bold=True, anchor="end")
    _s(d, 14, h - 30, "red dots = trailing stop, 2x the daily range below the best price (it only moves up)", RED)
    _s(d, 14, h - 42, "hold for weeks while the trend lasts", MUTED)
    return d


def usdjpy_diagram():
    h = 165
    d = Drawing(W, h)
    _frame(d, h, "USDJPY breakout: a big move away from today's open keeps going until evening")
    y = lambda v: -30 + v * 1.55
    top, bot, op = 80, 40, 60
    x0, x1 = 60, 290                                  # 05:00 .. 12:00 window
    d.add(Rect(x0, y(30), x1 - x0, y(103) - y(30), fillColor=colors.HexColor("#eaf5ec"), strokeColor=None))
    _s(d, (x0 + x1) / 2, y(98), "entries 05:00-12:00 London", GREEN, bold=True, anchor="middle")
    d.add(Line(12, y(op), W - 10, y(op), strokeColor=MUTED, strokeDashArray=[2, 2]))
    _s(d, 14, y(op) + 3, "today's open", MUTED)
    d.add(Line(12, y(top), W - 10, y(top), strokeColor=GREEN, strokeDashArray=[4, 2]))
    _s(d, 14, y(top) + 3, "buy level = open + 0.9x yesterday's range", GREEN)
    d.add(Line(12, y(bot), W - 10, y(bot), strokeColor=RED, strokeDashArray=[4, 2]))
    _s(d, 14, y(bot) - 10, "sell level = open - 0.9x yesterday's range", RED)
    path = [60, 59, 61, 60, 63, 62, 65, 67, 66, 69, 71, 70, 73, 76, 78, 81, 84, 83, 86, 88, 87, 90, 92,
            91, 94, 95, 94, 96, 97, 96, 98]
    pts = [(12 + i * 14.6, y(v)) for i, v in enumerate(path)]
    bx = (pts[14][0] + pts[15][0]) / 2                # where the price crosses the buy level
    d.add(Line(bx, y(70), W - 10, y(70), strokeColor=RED, strokeWidth=0.8))
    _s(d, W - 14, y(70) - 10, "stop 0.5x yesterday's range; breakeven at +1R", RED, anchor="end")
    d.add(PolyLine([c for p in pts for c in p], strokeColor=INK, strokeWidth=1.2))
    d.add(Polygon([bx, y(80), bx - 5, y(80) - 9, bx + 5, y(80) - 9], fillColor=GREEN, strokeColor=GREEN))
    _s(d, bx + 8, y(80) - 12, "crosses -> BUY", GREEN, bold=True)
    _s(d, W - 14, pts[-1][1] + 6, "closes 21:00", INK, bold=True, anchor="end")
    return d


def flow_diagram():
    h = 200
    d = Drawing(W, h)
    _frame(d, h, "Every new candle, for each market")

    def box(x, y_, w, h_, text, color, sub=None):
        d.add(Rect(x, y_, w, h_, fillColor=colors.white, strokeColor=color, strokeWidth=1.1, rx=5, ry=5))
        _s(d, x + w / 2, y_ + h_ / 2 + (3 if sub else -3), text, color, 8.3, True, "middle")
        if sub:
            _s(d, x + w / 2, y_ + h_ / 2 - 9, sub, MUTED, 7.2, anchor="middle")

    def arrow(x1, y1, x2, y2):
        d.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=0.9))
        a = math.atan2(y2 - y1, x2 - x1)
        d.add(Polygon([x2, y2, x2 - 6 * math.cos(a - 0.4), y2 - 6 * math.sin(a - 0.4),
                       x2 - 6 * math.cos(a + 0.4), y2 - 6 * math.sin(a + 0.4)], fillColor=MUTED, strokeColor=MUTED))
    bw, bh = 128, 34
    box(12, 128, bw, bh, "London Sweep", ACCENT, "score 100-130")
    box(12, 78, bw, bh, "London Breakout", ACCENT, "score 60-77")
    box(12, 22, bw, bh, "Dip-buy / gold / USDJPY", GOLD, "own slots, run in parallel")
    box(178, 103, 110, bh, "Highest score wins", ACCENT, "1 London trade a day")
    box(326, 62, 130, 48, "Safety checks", RED, "news, spread, risk caps, margin")
    arrow(12 + bw, 145, 178, 125)
    arrow(12 + bw, 95, 178, 115)
    arrow(288, 120, 326, 96)
    arrow(12 + bw, 39, 326, 74)
    box(326, 14, 60, 30, "Trade", GREEN)
    box(396, 14, 60, 30, "Skip + log", MUTED)
    arrow(370, 62, 356, 44)
    arrow(412, 62, 426, 44)
    return d


DIAGRAMS = {"sweep": sweep_diagram, "breakout": breakout_diagram, "pullback": pullback_diagram,
            "gold": gold_diagram, "usdjpy": usdjpy_diagram, "flow": flow_diagram}


# ----------------------------------------------------------------------------- blocks
def make_table(rows):
    n = max(len(r) for r in rows)
    rows = [r + [""] * (n - len(r)) for r in rows]
    cs, cb = cell_style(n)
    plain = [[re.sub(r"[*`]", "", c) for c in r] for r in rows]
    lens = [max(min(len(r[i]), 60) for r in plain) + 4 for i in range(n)]
    tot = sum(lens)
    widths = [max(W * L / tot, 0.55 * inch if n <= 6 else 0.4 * inch) for L in lens]
    k = W / sum(widths)
    widths = [w_ * k for w_ in widths]
    data = [[Paragraph(inline(c), cb if r == 0 else cs) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    st = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("BACKGROUND", (0, 0), (-1, 0), LIGHT),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
          ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    st += [("BACKGROUND", (0, r), (-1, r), ZEBRA) for r in range(2, len(rows), 2)]
    t.setStyle(TableStyle(st))
    return t


def callout(paras, color=ACCENT):
    t = Table([[paras]], colWidths=[W])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, color), ("LINEBEFORE", (0, 0), (0, -1), 4, color),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f5f8fd")),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def code_block(text):
    t = Table([[Preformatted(text, CODE)]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.4, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return t


def markdown(md, first_title=True):
    """Markdown text -> list of flowables. The first '# ' heading becomes the cover title."""
    out, lines, i = [], md.splitlines(), 0
    para, title_done = [], not first_title

    def flush():
        if para:
            out.append(Paragraph(inline(" ".join(s.strip() for s in para)), BODY))
            para.clear()
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        m = re.match(r"<!--\s*diagram:(\w+)\s*-->", s)
        if m:
            flush()
            out += [Spacer(1, 4), DIAGRAMS[m.group(1)](), Spacer(1, 8)]
            i += 1
            continue
        if s.startswith("```"):
            flush()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("```"):
                j += 1
            out += [code_block("\n".join(lines[i + 1:j])), Spacer(1, 6)]
            i = j + 1
            continue
        h = re.match(r"^(#{1,4})\s+(.*)", s)
        if h:
            flush()
            lvl, text = len(h.group(1)), h.group(2)
            if lvl == 1 and not title_done:
                out.append(Paragraph(inline(text), TITLE))
                title_done = True
            else:
                style = {1: H1, 2: H1 if not first_title else H2, 3: H3 if first_title else H2, 4: H3}[lvl]
                if not first_title and lvl == 3:
                    style = H3
                p = Paragraph(inline(text), style)
                p._outline = (re.sub(r"[*`]", "", text), 0 if style is H1 else 1 if style is H2 else 2)
                out.append(p)
            i += 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = lines[i].strip().strip("|")
                if not re.match(r"^\s*:?-{2,}", r):
                    rows.append([c.strip() for c in re.split(r"(?<!\\)\|", r)])
                i += 1
            out += [make_table(rows), Spacer(1, 8)]
            continue
        if s.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip()[1:].strip())
                i += 1
            out += [callout([Paragraph(inline(" ".join(q)), BODY)]), Spacer(1, 8)]
            continue
        b = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", ln)
        if b and not re.match(r"^\s*[-*]{3,}\s*$", ln):
            flush()
            ind, mark, text = len(b.group(1)), b.group(2), [b.group(3)]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]) \
                    and lines[i].startswith(" ") and not lines[i].strip().startswith(("|", "```")):
                text.append(lines[i].strip())
                i += 1
            bullet = mark if mark[0].isdigit() else ("\u2022" if ind < 2 else "\u2013")
            out.append(Paragraph(inline(" ".join(text)), BUL if ind < 2 else BUL2, bulletText=bullet))
            continue
        if re.match(r"^[-*_]{3,}$", s):
            flush()
            if out and not isinstance(out[-1], HRFlowable):
                out += [Spacer(1, 2), HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=6)]
            i += 1
            continue
        if not s:
            flush()
            i += 1
            continue
        para.append(s)
        i += 1
    flush()
    return out


# ----------------------------------------------------------------------------- document
class Doc(BaseDocTemplate):
    def __init__(self, path, title, footer, **kw):
        super().__init__(path, pagesize=letter, leftMargin=inch, rightMargin=inch, topMargin=0.8 * inch,
                         bottomMargin=0.8 * inch, title=title, author="MoneyPrinter2", **kw)
        self.footer = footer
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("p", [frame], onPage=self._page)])
        self._n, self._lvl = 0, -1

    def _page(self, c, doc):
        c.saveState()
        if doc.page == 1:
            c.setFillColor(ACCENT)
            c.rect(0, 10.55 * inch, 8.5 * inch, 0.45 * inch, fill=1, stroke=0)
        c.setFont(SANS, 7.5)
        c.setFillColor(MUTED)
        c.drawString(inch, 0.5 * inch, self.footer)
        c.drawRightString(7.5 * inch, 0.5 * inch, f"Page {doc.page}")
        c.restoreState()

    def afterFlowable(self, f):
        o = getattr(f, "_outline", None)
        if o:
            self._n += 1
            key = f"h{self._n}"
            self.canv.bookmarkPage(key)
            lvl = min(o[1], self._lvl + 1)               # outline levels may only step down by one
            self._lvl = lvl
            self.canv.addOutlineEntry(o[0], key, level=lvl, closed=lvl > 0)


def build(name, title, story):
    os.makedirs(OUTDIR, exist_ok=True)
    path = os.path.join(OUTDIR, name)
    doc = Doc(path, title, f"{title}  |  {date.today():%b %d %Y}")
    doc.build(story)
    print("wrote", os.path.relpath(path, ROOT))


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def main():
    # Guide: each numbered section on its own page after the first two
    guide = markdown(read("docs/GUIDE.md"))
    story = []
    for f in guide:
        o = getattr(f, "_outline", None)
        if o and o[1] == 1 and o[0][:2] in ("3.", "5.", "8."):
            story.append(PageBreak())
        story.append(f)
    # keep each strategy heading with its intro text and diagram
    grouped, k = [], 0
    while k < len(story):
        f = story[k]
        o = getattr(f, "_outline", None)
        if o and o[1] == 2 and k + 4 < len(story) and isinstance(story[k + 2], Spacer):
            grouped.append(KeepTogether(story[k:k + 5]))
            k += 5
            continue
        grouped.append(f)
        k += 1
    build("MoneyPrinter2_Guide.pdf", "MoneyPrinter2 Guide", grouped)

    readme = read("README.md")
    manual = [Paragraph("MoneyPrinter2 Manual", TITLE),
              Paragraph("Running the bot day to day, its settings, and the technical reference", SUB)]
    body = markdown(re.sub(r"^# MoneyPrinter2: an automatic trading bot\s*", "", readme), first_title=False)
    for f in body:
        o = getattr(f, "_outline", None)
        if o and o[0] == "Technical reference":
            manual.append(PageBreak())
        manual.append(f)
    build("MoneyPrinter2_Manual.pdf", "MoneyPrinter2 Manual", manual)

    log = [Paragraph("MoneyPrinter2 Research Log", TITLE),
           Paragraph("Every test that was run, how, and what was kept. Newest entries at the end of "
                     "part 1; part 2 is the earlier history.", SUB),
           Paragraph("Part 1: Research log", H1)]
    log[-1]._outline = ("Part 1: Research log", 0)
    log += markdown(re.sub(r"^# Research log\s*", "", read("docs/RESEARCH_LOG.md")))
    log.append(PageBreak())
    p2 = Paragraph("Part 2: Earlier research history", H1)
    p2._outline = ("Part 2: Earlier research history", 0)
    log.append(p2)
    log += markdown(re.sub(r"^# [^\n]*\n", "", read("docs/RESEARCH_HISTORY.md")))
    for f in log:                                   # inside the log, "## " entries are level 1
        o = getattr(f, "_outline", None)
        if o and f not in (log[2], p2):
            f._outline = (o[0], max(o[1], 1))
    build("MoneyPrinter2_Research_Log.pdf", "MoneyPrinter2 Research Log", log)


if __name__ == "__main__":
    main()
