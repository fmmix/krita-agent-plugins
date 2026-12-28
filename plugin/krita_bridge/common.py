"""What the plugin and the command line share: the name and the folder they meet in.

No Krita and no Qt in here, so a plain Python can load this file too (the command line does, by its path).

The meeting folder is ~/.krita_bridge, or what the environment variable KRITA_BRIDGE_HOME names:

    in/           the command line puts a script here as <name>.py; the plugin runs it ...
    out/          ... and answers here as <name>.json: {"ok": true or false, "output": what it printed}
    errors.txt    what went wrong in the plugin itself, if anything did
"""
import json
import os
import time
import traceback

APP = "krita_bridge"        # the working name: this folder, the .desktop file beside it, and this line
TITLE = "Script Bridge"     # what the plugin is called in Krita
VERSION = "0.1"


def home():
    return os.path.abspath(os.environ.get("KRITA_BRIDGE_HOME") or os.path.join(os.path.expanduser("~"), "." + APP))


def place(*parts):
    return os.path.join(home(), *parts)


def write_json(path, data):
    """Whole or not at all: a reader never sees half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def note_error():
    """Call inside an except: the traceback goes to errors.txt, and Krita goes on."""
    try:
        os.makedirs(home(), exist_ok=True)
        with open(place("errors.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc() + "\n")
    except OSError:
        pass
