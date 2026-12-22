import logging

from fxbot.redact import RedactFilter, redact

TOKEN = "9131605348:AAHH" + "x" * 31


def test_redact_masks_token_in_url():
    s = f"Max retries exceeded with url: /bot{TOKEN}/getUpdates?timeout=50"
    assert TOKEN not in redact(s)
    assert "/bot***/getUpdates" in redact(s)


def test_redact_leaves_normal_text():
    assert redact("equity=52559.21 at 12:33:07") == "equity=52559.21 at 12:33:07"


def _emit(msg, *args, exc=None):
    rec = logging.LogRecord("t", logging.WARNING, __file__, 1, msg, args, exc)
    RedactFilter().filter(rec)
    return logging.Formatter("%(message)s").format(rec)


def test_filter_masks_args():
    out = _emit("poll failed: %s", f"url: /bot{TOKEN}/getUpdates")
    assert TOKEN not in out and "/bot***/" in out


def test_filter_masks_traceback():
    try:
        raise ValueError(f"/bot{TOKEN}/sendMessage")
    except ValueError:
        import sys
        out = _emit("send failed", exc=sys.exc_info())
    assert TOKEN not in out and "ValueError" in out
