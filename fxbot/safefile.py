"""Small state files that survive the computer switching off mid-write.

Replacing a file is atomic, but after a power cut or blue screen Windows can keep the new name and
lose the contents (an empty or zero-filled file) unless the data was forced to disk first. A lost
peak_equity.json restarted the peak from today's equity: no risk brake, no emergency stop. So:
force to disk, then replace, then keep a second copy the same way. The two are never written at the
same time, so one of them is always whole.
"""
import json
import os
import time
from pathlib import Path


def write_text(path, text, encoding="utf-8"):
    from .news import _replace_retry
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding=encoding) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    _replace_retry(tmp, path)


def backup(path):
    return Path(path).with_name(Path(path).name + ".bak")


def write_json(path, obj):
    text = json.dumps(obj)
    write_text(path, text)
    try:
        write_text(backup(path), text)
    except OSError:
        pass                                    # the main file is safely written


def _read(path):
    for i in range(20):                         # briefly locked by Windows: retry, then raise
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if i == 19:
                raise
            time.sleep(0.05)
        except (FileNotFoundError, UnicodeDecodeError) as e:
            return None if isinstance(e, FileNotFoundError) else ""


def read_json(path, check=lambda obj: obj):
    """check(object) from the file, or from its second copy if the file is damaged. None if the file
    does not exist (deleting it on purpose resets it) or both are damaged."""
    path = Path(path)
    text = _read(path)
    if text is None:
        return None
    for i, t in enumerate((text, None)):
        try:
            obj = check(json.loads(t if i == 0 else _read(backup(path))))
            if i:
                import logging
                logging.getLogger("fxbot").warning("%s was damaged (computer switched off?): using its "
                                                   "second copy", path.name)
            return obj
        except PermissionError:
            raise
        except Exception:
            continue
    return None
