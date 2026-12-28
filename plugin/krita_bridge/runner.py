"""Looks for scripts from the command line, runs them inside Krita and answers with what they printed.

A script is a file in/<name>.py in the meeting folder (see common.py). It runs on Krita's own thread, so it
may use everything Krita's Python offers, and Krita waits while it runs: long work belongs in several short
scripts. All scripts share one set of names, so a later script finds what an earlier one defined.

The answer is out/<name>.json:

    {"ok": true, "output": "...", "seconds": 0.02}          it ran through
    {"ok": false, "output": "... Traceback ..."}            it raised; the traceback ends the output
    {"ok": false, "paused": true, "output": "..."}          the person has paused the bridge; nothing was run
"""
import glob
import io
import os
import sys
import time
import traceback

from krita import Krita

try:
    from PyQt5.QtCore import QTimer
except ImportError:
    from PyQt6.QtCore import QTimer

from . import common

EVERY = 150         # milliseconds between two looks
SWITCH = "Run scripts sent by agents"
PAUSED = f"The script bridge is paused in Krita, so the script was not run. The person switches it on again " \
         f"under Tools > Scripts > {SWITCH}."

timer = None
actions = []        # the menu entry of every window, kept in step
space = {"__name__": common.APP + "_scripts"}       # the names all scripts share


def paused():
    return Krita.instance().readSetting(common.APP, "paused", "false") == "true"


def pause(yes):
    Krita.instance().writeSetting(common.APP, "paused", "true" if yes else "false")
    for action in actions:
        if action.isChecked() == bool(yes):
            action.blockSignals(True)
            action.setChecked(not yes)
            action.blockSignals(False)


def run(source, name):
    printed = io.StringIO()
    before = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = printed
    fine, begin = True, time.time()
    try:
        exec(compile(source, name + ".py", "exec"), space)
    except BaseException:                             # also a script's own exit: it must not close Krita
        fine = False
        traceback.print_exc()
    finally:
        sys.stdout, sys.stderr = before
    return {"ok": fine, "output": printed.getvalue(), "seconds": round(time.time() - begin, 3)}


def tick():
    for path in sorted(glob.glob(common.place("in", "*.py"))):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path, encoding="utf-8") as f:
                source = f.read()
            os.remove(path)
        except OSError:
            continue                                  # still being written, or taken back by its sender
        result = {"ok": False, "paused": True, "output": PAUSED} if paused() else run(source, name)
        try:
            common.write_json(common.place("out", name + ".json"), result)
        except OSError:
            common.note_error()


def start():
    """Start looking, in place of any earlier timer. Scripts from before this start are never wanted."""
    global timer
    if timer is not None:
        timer.stop()
    for folder in ("in", "out"):
        os.makedirs(common.place(folder), exist_ok=True)
    for stale in glob.glob(common.place("in", "*.py")):
        try:
            os.remove(stale)
        except OSError:
            pass
    timer = QTimer(Krita.instance())
    timer.setInterval(EVERY)
    timer.timeout.connect(lambda: tick())
    timer.start()
