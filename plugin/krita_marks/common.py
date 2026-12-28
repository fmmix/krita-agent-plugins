"""What the plugin and the command line share: the name, the folder they meet in, the settings.

No Krita and no Qt in here, so a plain Python can load this file too (the command line does, by its path).

The meeting folder is ~/.krita_marks, or what the environment variable KRITA_MARKS_HOME names:

    settings.json     what differs per machine; every key is optional (see settings.example.json)
    requests/         the command line puts a small data file here; the plugin answers it ...
    answers/          ... here, under the same file name
    sent.jsonl        one line per hand-over the panel has sent, oldest first
    errors.txt        what went wrong inside Krita, if anything did
"""
import json
import os
import time
import traceback

APP = "krita_marks"         # the working name: this folder, the .desktop file beside it, and this line
TITLE = "Marks"             # what the panel is called in Krita
VERSION = "0.3"
FORMAT = 1                  # of a hand-over; written into notes_raw.json and notes.json
FAINT = 24                  # paint fainter than this (of 255) is not a mark
SPECK = 40                  # fewer painted pixels than this are a slip of the pen

DEFAULTS = {
    "krita": "",            # the program to start; empty: looked for in the usual places
    "handovers": "",        # empty: beside the picture, in <picture folder>/marks/<picture name>/<time>/
                            # a folder: in <that folder>/<picture name>/<time>/
    "marked_by": "",        # the name written into a hand-over as the person who marked
    "colours": {"red": [230, 45, 45], "blue": [45, 110, 235], "yellow": [245, 205, 30],
                "green": [40, 200, 80], "magenta": [225, 60, 200], "cyan": [40, 200, 220]},
}


def home():
    return os.path.abspath(os.environ.get("KRITA_MARKS_HOME") or os.path.join(os.path.expanduser("~"), "." + APP))


def place(*parts):
    return os.path.join(home(), *parts)


def slug(words):
    """Words as a part of a file name."""
    return "".join(c if c.isalnum() else "_" for c in str(words).lower())[:40].strip("_") or "layer"


def settings():
    """The settings and, when the file could not be used as it is, a sentence saying why (else None).
    A missing file is no problem: every key has a default."""
    found = json.loads(json.dumps(DEFAULTS))
    path = place("settings.json")
    if not os.path.isfile(path):
        return found, None
    try:
        with open(path, encoding="utf-8") as f:
            given = json.load(f)
        if not isinstance(given, dict):
            raise ValueError("it has to be one {...} object")
    except (OSError, ValueError) as error:
        return found, f"{path} was not used: {error}"
    problems = []
    for key in ("handovers", "marked_by"):
        if key in given:
            if isinstance(given[key], str):
                found[key] = given[key]
            else:
                problems.append(f'"{key}" has to be text')
    if "krita" in given:                              # a path, or a command as a list of words
        if isinstance(given["krita"], str) or (isinstance(given["krita"], list) and given["krita"]
                                               and all(isinstance(word, str) for word in given["krita"])):
            found["krita"] = given["krita"]
        else:
            problems.append('"krita" has to be a path or a list of words')
    if "colours" in given:
        colours = given["colours"]
        fine = isinstance(colours, dict) and colours and all(
            isinstance(name, str) and name.strip() and isinstance(rgb, list) and len(rgb) == 3
            and all(isinstance(v, int) and 0 <= v <= 255 for v in rgb) for name, rgb in colours.items())
        if fine and len({slug(name) for name in colours}) == len(colours):
            found["colours"] = {name.strip(): list(rgb) for name, rgb in colours.items()}
        else:
            problems.append('"colours" has to be like {"red": [230, 45, 45], ...}, each name different')
    return found, (f"{path}: " + "; ".join(problems) + ". The defaults are used for these.") if problems else None


def handover_folder(picture, chosen):
    """A new folder for one send. Every send gets its own; earlier ones stay."""
    stem = os.path.splitext(os.path.basename(picture))[0]
    base = os.path.join(os.path.abspath(os.path.expanduser(chosen)), stem) if chosen \
        else os.path.join(os.path.dirname(picture), "marks", stem)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    folder, extra = os.path.join(base, stamp), 1
    while os.path.exists(folder):
        extra += 1
        folder = os.path.join(base, f"{stamp}_{extra}")
    return folder


def write_json(path, data):
    """Whole or not at all: a reader never sees half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def log_sent(record):
    os.makedirs(home(), exist_ok=True)
    with open(place("sent.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def sent():
    """Every hand-over in the log, oldest first."""
    try:
        with open(place("sent.jsonl"), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except ValueError:
            pass
    return records


def note_error():
    """Call inside an except: the traceback goes to errors.txt, and Krita goes on."""
    try:
        os.makedirs(home(), exist_ok=True)
        with open(place("errors.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc() + "\n")
    except OSError:
        pass
