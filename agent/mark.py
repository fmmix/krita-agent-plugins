"""Open a picture in Krita for marking, and read what came back. For a person or an agent, from any folder.

    python mark.py open PICTURE [--with NAME=PICTURE ...] [--beside] [--name NAME] [--panes A,B,...]
                                [--context FIELD=WORDS ...]
    python mark.py wait PICTURE [PICTURE ...] [--minutes N]
                                      sit until the person has pressed Send or Accept on each of the pictures,
                                      then print what `last` prints, per picture. For an agent that goes on by
                                      itself after a send.
    python mark.py last [PICTURE]     the newest hand-over (of that picture): its folder, then its marks.md
    python mark.py sent [N]           the last N hand-overs, newest first (default 10)
    python mark.py finish FOLDER      complete one hand-over by hand (last and sent do it themselves)
    python mark.py status             is Krita up with the plugin, and what is being marked
    python mark.py reload             have the plugin read its settings and panel code again

`open` starts Krita when it is not running, then opens the picture as a new, unsaved document with the marks
panel filled in. PICTURE is the one being judged. Its file is never written. Other pictures come with
--with NAME=PICTURE, in one of two layouts:

  flip (default)   layers in the same place, switched in the panel: --with photo=ref.jpg --with grey=grey.jpg
  --beside         a row, the others left of the picture in the order given, so marks can go on each:
                   --with reference=ref.jpg --beside --name ours
  --panes A,B      PICTURE already is a row of equal columns with these names: --panes reference,ours

--ref X is short for --with reference=X --beside --name ours, and --pair for --panes left,right.
--context puts free fields into the panel's title and the hand-over, for example --context view=front.

The person paints, types a line per colour and presses Send, or presses Accept when nothing is to change.
Nothing announces a send. Ask with `last`, or sit and wait for it with `wait` (or `open ... --wait`):

  wait ends with 0   a hand-over came: its folder, a blank line, its marks.md. An accepted one starts "# Accepted".
                 2   nothing came within --minutes (default 9). The person may still be marking: run it again.
                 3   nothing can come: Krita was closed, or the picture's document was closed without a send.

`wait PICTURE` takes any hand-over of that picture that nobody has read yet, so a send that came before the
command started is not missed. `open ... --wait` takes only what is sent after the opening. With several
pictures (several views of one thing, each opened with `open`), wait ends with 0 only when each has its
hand-over; until then nothing counts as read, and the person may answer them in any order.
A hand-over is a folder, by default <picture folder>/marks/<picture name>/<time>/; start with marks.md there.
The tool passes on where the marks are and the person's words. It does not decide what a mark means.

Krita needs the plugin switched on (Settings > Configure Krita > Python Plugin Manager). Reading a hand-over
needs numpy, Pillow and scipy in the Python that runs this file.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from plugin_common import common


# ---------------------------------------------------------------- talking to the plugin

def ask(request, timeout=60.0):
    """Hand the plugin a request; its answer as a dict, or None when nothing answered in time."""
    name = f"r{int(time.time() * 1000)}_{os.getpid()}"
    wanted = Path(common.place("requests", name + ".json"))
    answer = Path(common.place("answers", name + ".json"))
    try:
        common.write_json(str(wanted), request)
    except OSError as error:
        sys.exit(f"Cannot write into the meeting folder {common.home()} ({error}). If this program may not "
                 f"write there, name another folder in the environment variable KRITA_MARKS_HOME, for Krita too.")
    start = time.time()
    while not answer.exists():
        if time.time() - start > timeout:
            try:
                wanted.unlink()                  # not picked up: do not leave it to be answered later
            except OSError:
                pass
            return None
        time.sleep(0.05)
    found = json.loads(answer.read_text(encoding="utf-8"))
    try:
        answer.unlink()
    except OSError:
        pass
    return found


def find_krita(chosen):
    """The command that starts Krita, as a list of words, or None."""
    named = chosen["krita"]
    if named:
        words = [named] if isinstance(named, str) else list(named)
        program = os.path.expanduser(words[0])
        if os.path.isfile(program) or shutil.which(program):
            return [program] + words[1:]
        sys.exit(f"The settings name {words[0]!r} as Krita, and there is no such program. "
                 f"Correct \"krita\" in {common.place('settings.json')}.")
    on_path = shutil.which("krita")
    if on_path:
        return [on_path]
    usual = []
    if sys.platform == "win32":
        for base in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(base):
                usual += [os.path.join(os.environ[base], folder, "bin", "krita.exe")
                          for folder in ("Krita (x64)", "Krita (x86)")]
    elif sys.platform == "darwin":
        usual += ["/Applications/krita.app/Contents/MacOS/krita",
                  os.path.expanduser("~/Applications/krita.app/Contents/MacOS/krita")]
    for program in usual:
        if os.path.isfile(program):
            return [program]
    if sys.platform.startswith("linux") and shutil.which("flatpak"):
        if subprocess.run(["flatpak", "info", "org.kde.krita"], capture_output=True).returncode == 0:
            return ["flatpak", "run", "org.kde.krita"]
    return None


def krita_running():
    """True, False, or None when this system gives no way to tell."""
    try:
        if sys.platform == "win32":
            listing = subprocess.run(["tasklist", "/FI", "IMAGENAME eq krita.exe"], capture_output=True, text=True)
            return "krita.exe" in listing.stdout.lower()
        return subprocess.run(["pgrep", "-i", "krita"], capture_output=True).returncode == 0
    except OSError:
        return None


def switch_on():
    return (f"Switch on \"{common.TITLE}\" under Settings > Configure Krita > Python Plugin Manager and restart Krita. "
            f"If it is on, an error at its start is in {common.place('errors.txt')}.")


def ensure_krita(chosen):
    answer = ask({"request": "status"}, timeout=3)
    if answer and answer.get("ok") and answer.get("window"):
        return answer
    if answer is None:
        if krita_running():
            sys.exit("Krita is running but the plugin does not answer. " + switch_on())
        command = find_krita(chosen)
        if command is None:
            sys.exit("Cannot find Krita on this machine. Start it by hand, or put its path into "
                     f"{common.place('settings.json')} as \"krita\".")
        print("starting Krita ...", flush=True)
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True,
                         start_new_session=sys.platform != "win32")
    deadline = time.time() + 120
    while time.time() < deadline:
        answer = ask({"request": "status"}, timeout=3)
        if answer and answer.get("ok") and answer.get("window"):
            return answer
        time.sleep(1)
    sys.exit("Krita did not come up with the plugin within two minutes. " + switch_on())


def remark(answer):
    """What the plugin's answer says besides the answer itself."""
    if answer.get("version") and answer["version"] != common.VERSION:
        print(f"note: the plugin in Krita is version {answer['version']}, this command line is {common.VERSION}",
              file=sys.stderr)
    if answer.get("settings_problem"):
        print("note: " + answer["settings_problem"], file=sys.stderr)


# ---------------------------------------------------------------- reading hand-overs

def same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def handovers_of(picture, chosen):
    """Every hand-over folder of one picture, oldest first, from where its hand-overs are kept."""
    base = Path(common.handover_folder(str(picture), chosen["handovers"])).parent
    if not base.is_dir():
        return []
    return sorted(folder for folder in base.iterdir() if (folder / "notes_raw.json").is_file())


def read(folder):
    """The hand-over's notes, finishing it first when nobody has read it yet."""
    import finish
    folder = Path(folder)
    if finish.is_finished(folder):
        return json.loads((folder / "notes.json").read_text(encoding="utf-8"))
    return finish.finish(folder)


def one_line(folder, notes):
    if notes.get("accepted"):
        return f"{notes['sent']}  accepted, no marks  {folder}"
    colours = ", ".join(mark["colour"] for mark in notes["marks"]) or "nothing painted strongly enough"
    count = sum(len(mark["places"]) for mark in notes["marks"])
    return f"{notes['sent']}  {count} place{'s' if count != 1 else ''} in {colours}  {folder}"


def wait_for(pictures, chosen, minutes, known=None):
    """Sit until every one of the pictures has a hand-over to read. Returns {picture: its folders, oldest
    first}. known: the folders that were there before (after an open); without it, every hand-over nobody has
    read counts. Ends the program with 2 when the time is up and with 3 when a send can come no more. Until all
    are there nothing is read, so what came so far is found again by the next wait."""
    import finish

    def fresh():
        found = {}
        for picture in pictures:
            folders = handovers_of(picture, chosen)
            found[picture] = [folder for folder in folders if folder not in known] if known is not None \
                else [folder for folder in folders if not finish.is_finished(folder)]
        return found, [picture for picture in pictures if not found[picture]]

    def so_far(found):
        came = [picture.name for picture in pictures if found[picture]]
        return f" Sent so far and kept for the next wait: {', '.join(came)}." if came and len(pictures) > 1 else ""

    names = ", ".join(picture.name for picture in pictures)
    print(f"waiting for Send or Accept on {names}, up to {minutes:g} minutes ...", file=sys.stderr, flush=True)
    deadline, asked = time.time() + minutes * 60, 0.0
    while True:
        found, missing = fresh()
        if not missing:
            return found
        gone = None
        if time.time() - asked > 15:              # is there still somebody who could send?
            asked = time.time()
            answer = ask({"request": "status"}, timeout=3)
            if answer is None:                    # no answer may only mean Krita is busy; a closed Krita is certain
                if krita_running() is False:
                    gone = "Krita is closed"
            elif answer.get("ok"):
                marking = [doc["picture"] for doc in answer.get("marking", [])]
                closed = [picture.name for picture in missing if not any(same_file(m, picture) for m in marking)]
                if closed:
                    gone = f"{', '.join(closed)} {'is' if len(closed) == 1 else 'are'} not open for marking in Krita (any more)"
        if gone:
            found, missing = fresh()              # sent in the last moment before closing?
            if not missing:
                return found
            print(f"Nothing was sent there, and nothing can come: {gone}. Open the picture again with `open` if "
                  f"the person should still mark it.{so_far(found)}")
            sys.exit(3)
        if time.time() >= deadline:
            print(f"No Send or Accept on {', '.join(picture.name for picture in missing)} within {minutes:g} minutes. "
                  f"The person may still be marking: run the same command again to keep waiting.{so_far(found)}")
            sys.exit(2)
        time.sleep(0.5)


def show(found):
    """Print each picture's newest hand-over as `last` does; earlier unread ones get a line each and count as
    read. found: {picture: folders, oldest first}."""
    for picture, folders in found.items():
        notes = [read(folder) for folder in folders]
        if len(found) > 1:
            print(f"======== {picture.name}")
        print(folders[-1])
        print()
        print((folders[-1] / "marks.md").read_text(encoding="utf-8"))
        if len(folders) > 1:
            print("Sent before that and not read until now (the newest, above, is the one that counts):")
            for folder, note in zip(folders[:-1], notes[:-1]):
                print("  " + one_line(folder, note))
            print()


# ---------------------------------------------------------------- the command line

def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    opener = sub.add_parser("open")
    opener.add_argument("picture")
    opener.add_argument("--with", dest="more", action="append", default=[], metavar="NAME=PICTURE")
    opener.add_argument("--beside", action="store_true", help="put the --with pictures in a row left of the picture")
    opener.add_argument("--name", help="what the picture itself is called (default: picture)")
    opener.add_argument("--panes", help="the picture is a row of equal columns with these names, comma separated")
    opener.add_argument("--ref", help="short for --with reference=REF --beside --name ours")
    opener.add_argument("--pair", action="store_true", help="short for --panes left,right")
    opener.add_argument("--context", action="append", default=[], metavar="FIELD=WORDS",
                        help="a free field for the panel's title and the hand-over; may be given several times")
    opener.add_argument("--wait", action="store_true", help="then sit until Send or Accept is pressed, as `wait` does")
    opener.add_argument("--minutes", type=float, default=9, help="with --wait: how long to sit (default 9)")
    waiter = sub.add_parser("wait")
    waiter.add_argument("picture", nargs="+")
    waiter.add_argument("--minutes", type=float, default=9, help="how long to sit (default 9)")
    reader = sub.add_parser("last")
    reader.add_argument("picture", nargs="?")
    lister = sub.add_parser("sent")
    lister.add_argument("count", nargs="?", type=int, default=10)
    finisher = sub.add_parser("finish")
    finisher.add_argument("folder")
    sub.add_parser("status")
    sub.add_parser("reload")
    args = parser.parse_args()
    chosen, problem = common.settings()
    if problem:
        print("note: " + problem, file=sys.stderr)

    if args.what == "last":
        if args.picture:
            folders = handovers_of(Path(args.picture).resolve(), chosen)
            nothing = f"no hand-over for {args.picture} yet"
        else:
            folders = [Path(record["folder"]) for record in common.sent()]
            folders = [folder for folder in folders if (folder / "notes_raw.json").is_file()]
            nothing = "nothing has been sent yet"
        if not folders:
            sys.exit(nothing)
        read(folders[-1])
        print(folders[-1])
        print()
        print((folders[-1] / "marks.md").read_text(encoding="utf-8"))
    elif args.what == "wait":
        show(wait_for([Path(picture).resolve() for picture in args.picture], chosen, args.minutes))
    elif args.what == "sent":
        records = [record for record in common.sent() if (Path(record["folder"]) / "notes_raw.json").is_file()]
        if not records:
            sys.exit("nothing has been sent yet")
        for record in reversed(records[-args.count:]):
            print(one_line(record["folder"], read(record["folder"])))
    elif args.what == "finish":
        import finish
        print(one_line(args.folder, finish.finish(args.folder)))
    elif args.what == "status":
        print(f"meeting folder: {common.home()}")
        command = find_krita(chosen)
        print("Krita: " + (" ".join(command) if command else "not found; name it as \"krita\" in the settings"))
        answer = ask({"request": "status"}, timeout=3)
        if answer is None:
            print("The plugin does not answer: Krita is " + {True: "running without it. " + switch_on(),
                                                             False: "not running.",
                                                             None: "not running, or running without it."}[krita_running()])
            sys.exit(1)
        remark(answer)
        print(f"The plugin answers: {answer.get('name')} {answer.get('version')} in Krita {answer.get('krita')}"
              + ("" if answer.get("window") else ", which has no window yet"))
        for doc in answer.get("marking", []):
            painted = ", ".join(doc["painted"]) or "nothing painted yet"
            print(f"  marking {doc['picture']} ({painted})")
    elif args.what == "reload":
        answer = ask({"request": "reload"}, timeout=20)
        if answer is None:
            sys.exit("no answer from Krita")
        if not answer.get("ok"):
            sys.exit("Krita: " + answer.get("error", "the reload failed"))
        remark(answer)
        print(f"read again; {answer.get('panels')} panel(s) rebuilt")
    elif args.what == "open":
        picture = Path(args.picture).resolve()
        if not picture.is_file():
            sys.exit(f"no such picture: {picture}")
        companions = {}
        for item in args.more:
            name, _, path = item.partition("=")
            if not name or not path or not Path(path).is_file():
                sys.exit(f"--with wants NAME=PICTURE with an existing picture, got: {item}")
            companions[name] = str(Path(path).resolve())
        context = {}
        for item in args.context:
            field, _, words = item.partition("=")
            if not field or not words:
                sys.exit(f"--context wants FIELD=WORDS, got: {item}")
            context[field] = words
        beside, name = args.beside, args.name
        if args.ref:
            if not Path(args.ref).is_file():
                sys.exit(f"no such reference: {args.ref}")
            companions = {"reference": str(Path(args.ref).resolve()), **companions}
            beside, name = True, name or "ours"
        panes = [p.strip() for p in args.panes.split(",") if p.strip()] if args.panes else (["left", "right"] if args.pair else None)
        if panes and companions:
            sys.exit("--panes or --pair describe a picture that is already a row; leave out --with and --ref")
        remark(ensure_krita(chosen))
        known = set(handovers_of(picture, chosen))
        answer = ask({"request": "open", "picture": str(picture), "companions": companions, "context": context,
                      "beside": beside, "panes": panes, "name": name or "picture"}, timeout=60)
        if answer is None:
            sys.exit("no answer from Krita")
        if not answer.get("ok"):
            sys.exit("Krita: " + answer.get("error", "the picture was not opened"))
        print("opened", answer.get("document"), flush=True)
        if args.wait:
            show(wait_for([picture], chosen, args.minutes, known))


if __name__ == "__main__":
    main()
