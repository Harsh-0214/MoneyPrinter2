"""Keep the Telegram bot token out of log files.

When Telegram can't be reached, `requests` puts the full URL in its error message, and that URL
contains the token (https://api.telegram.org/bot<token>/...). Anyone holding the token can
control the phone bot, so it is masked wherever it would be logged or printed.
"""
import logging
import re

# Telegram tokens look like 123456789:AA... (digits, colon, 30+ letters/digits/_/-)
_TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")


def redact(text):
    """The text with any Telegram bot token replaced by ***."""
    return _TOKEN.sub("***", str(text))


class RedactFilter(logging.Filter):
    """Attach to a logging handler: masks tokens in the message and any traceback."""

    def filter(self, record):
        try:
            msg = record.getMessage()
            if record.exc_info:
                tb = logging.Formatter().formatException(record.exc_info)
                if _TOKEN.search(tb):                # fold the traceback into the message, masked
                    msg = f"{msg}\n{tb}"
                    record.exc_info = record.exc_text = None
            if _TOKEN.search(msg) or record.args:
                record.msg, record.args = redact(msg), None
        except Exception:
            pass
        return True
