"""Looks for requests from the command line and answers them.

A request is a small data file, requests/<name>.json in the meeting folder (see common.py):

    {"request": "open", "picture": "...", ...}

The answer is answers/<name>.json: {"ok": true, ...} or {"ok": false, "error": "..."}.

Only the requests named in handlers.py are answered. A request is data: nothing in it is run as code.
"""
import glob
import json
import os

from krita import Krita

try:
    from PyQt5.QtCore import QTimer
except ImportError:
    from PyQt6.QtCore import QTimer

from . import common, handlers, state

EVERY = 200        # milliseconds between two looks


def answer(name, data):
    common.write_json(common.place("answers", name + ".json"), data)


def tick():
    for path in sorted(glob.glob(common.place("requests", "*.json"))):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            os.remove(path)
        except OSError:
            continue                                  # still being written, or taken back by its sender
        try:
            request = json.loads(text)
            if not isinstance(request, dict):
                raise ValueError("a request has to be one {...} object")
            wanted = request.get("request")
            handler = handlers.HANDLERS.get(wanted) if isinstance(wanted, str) else None
            if handler is None:
                raise ValueError(f"no such request: {wanted!r}; there are {', '.join(sorted(handlers.HANDLERS))}")
            result = dict(handler(request) or {})
            result["ok"] = True
        except (ValueError, OSError, RuntimeError) as error:      # said in plain words by the handler
            result = {"ok": False, "error": str(error)}
        except Exception as error:                                # not foreseen: keep the whole story
            common.note_error()
            result = {"ok": False, "error": f"{type(error).__name__}: {error} (more in {common.place('errors.txt')})"}
        try:
            answer(name, result)
        except OSError:
            common.note_error()


def start():
    """Start looking, in place of any earlier timer. Requests from before this start are never wanted."""
    if state.timer is not None:
        state.timer.stop()
    for folder in ("requests", "answers"):
        os.makedirs(common.place(folder), exist_ok=True)
    for stale in glob.glob(common.place("requests", "*.json")):
        try:
            os.remove(stale)
        except OSError:
            pass
    timer = QTimer(Krita.instance())
    timer.setInterval(EVERY)
    timer.timeout.connect(lambda: tick())
    timer.start()
    state.timer = timer
