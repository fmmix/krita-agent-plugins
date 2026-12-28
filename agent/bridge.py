"""Run Python inside the running Krita and print what it printed. For an agent that works in Krita by itself.

    python bridge.py run FILE.py [--timeout SECONDS]    run a script file
    python bridge.py run -c "CODE"                      run one piece of code
    python bridge.py status                             is Krita up with the bridge, and is it paused
    python bridge.py start                              start Krita when it is not running, wait for the bridge

The script runs on Krita's own thread with everything Krita's Python offers (`from krita import Krita`, PyQt).
Krita waits while it runs, so give long work to it in several short scripts. All scripts share one set of
names: what one script defines, the next one finds. Pick names of your own for what you keep there.

  run ends with 0   the script ran through; what it printed is printed here
                1   the script raised; the traceback ends the output
                2   no answer within --timeout (default 60 seconds): Krita is closed, busy, or the plugin is off
                3   the person has paused the bridge in Krita; nothing was run

Other code can use it as well:

    from bridge import send
    answer = send("print(1 + 1)")       # {"ok": True, "output": "2\n", "seconds": 0.0}, or None when nothing answered

Krita needs the plugin "Script Bridge" switched on (Settings > Configure Krita > Python Plugin Manager). It
is a plugin of its own because it runs whatever it is sent.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from plugin_common import load

common = load("krita_bridge")


def send(source, timeout=60.0):
    """Run Python source inside Krita. The plugin's answer as a dict, or None when nothing answered in time."""
    name = f"s{int(time.time() * 1000)}_{os.getpid()}"
    script = Path(common.place("in", name + ".py"))
    answer = Path(common.place("out", name + ".json"))
    try:
        script.parent.mkdir(parents=True, exist_ok=True)
        tmp = script.with_suffix(".tmp")
        tmp.write_text(source, encoding="utf-8")
        os.replace(tmp, script)
    except OSError as error:
        sys.exit(f"Cannot write into the meeting folder {common.home()} ({error}). If this program may not "
                 f"write there, name another folder in the environment variable KRITA_BRIDGE_HOME, for Krita too.")
    start = time.time()
    while not answer.exists():
        if time.time() - start > timeout:
            try:
                script.unlink()                  # not picked up: do not leave it to run later
            except OSError:
                pass
            return None
        time.sleep(0.05)
    for _ in range(100):                         # the file may still be held for a moment by who wrote it
        try:
            found = json.loads(answer.read_text(encoding="utf-8"))
            break
        except PermissionError:
            time.sleep(0.05)
    else:
        found = json.loads(answer.read_text(encoding="utf-8"))
    try:
        answer.unlink()
    except OSError:
        pass
    return found


def switch_on():
    return (f"Switch on \"{common.TITLE}\" under Settings > Configure Krita > Python Plugin Manager and restart Krita. "
            f"If it is on, an error at its start is in {common.place('errors.txt')}.")


ABOUT = ("import json\nfrom krita import Krita\nfrom krita_bridge import common as _c\n"
         "print(json.dumps({'version': _c.VERSION, 'krita': Krita.instance().version(), "
         "'window': Krita.instance().activeWindow() is not None}))")


def about(timeout=3):
    """What the bridge says about itself: a dict, 'paused', or None when nothing answered."""
    answer = send(ABOUT, timeout)
    if answer is None:
        return None
    if answer.get("paused"):
        return "paused"
    try:
        return json.loads(answer["output"].strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"version": "?", "krita": "?", "window": False}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    runner = sub.add_parser("run")
    runner.add_argument("file", nargs="?")
    runner.add_argument("-c", dest="code", help="code to run instead of a file")
    runner.add_argument("--timeout", type=float, default=60, help="seconds to wait for the answer (default 60)")
    sub.add_parser("status")
    sub.add_parser("start")
    args = parser.parse_args()

    if args.what == "run":
        if bool(args.file) == bool(args.code):
            sys.exit("run wants a script file or -c \"CODE\", one of the two")
        if args.file and not Path(args.file).is_file():
            sys.exit(f"no such script: {args.file}")
        answer = send(args.code or Path(args.file).read_text(encoding="utf-8"), args.timeout)
        if answer is None:
            print(f"No answer within {args.timeout:g} seconds. Is Krita running, and not busy? " + switch_on(),
                  file=sys.stderr)
            sys.exit(2)
        print(answer.get("output", ""), end="")
        sys.exit(0 if answer.get("ok") else 3 if answer.get("paused") else 1)

    import mark                                   # where Krita is, and whether it runs: as the marks side knows it
    if args.what == "status":
        print(f"meeting folder: {common.home()}")
        found = about()
        if found is None:
            print("The bridge does not answer: Krita is " + {True: "running without it, or busy. " + switch_on(),
                                                             False: "not running.",
                                                             None: "not running, or running without it."}[mark.krita_running()])
            sys.exit(1)
        if found == "paused":
            print("The bridge is there and paused: the person has unticked it in Krita, under Tools > Scripts.")
            sys.exit(3)
        print(f"The bridge answers: {common.APP} {found['version']} in Krita {found['krita']}"
              + ("" if found["window"] else ", which has no window yet"))
    elif args.what == "start":
        found = about()
        if found is None:
            if mark.krita_running():
                sys.exit("Krita is running but the bridge does not answer. " + switch_on())
            chosen, _ = mark.common.settings()
            command = mark.find_krita(chosen)
            if command is None:
                sys.exit("Cannot find Krita on this machine. Start it by hand, or put its path into "
                         f"{mark.common.place('settings.json')} as \"krita\".")
            print("starting Krita ...", flush=True)
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True,
                             start_new_session=sys.platform != "win32")
            deadline = time.time() + 120
            while time.time() < deadline and not (isinstance(found, dict) and found["window"]):
                time.sleep(1)
                found = about()
            if not (isinstance(found, dict) and found["window"]):
                sys.exit("Krita did not come up with the bridge within two minutes. " + switch_on())
        if found == "paused":
            print("Krita is up. The bridge is paused: the person has unticked it in Krita, under Tools > Scripts.")
            sys.exit(3)
        print(f"Krita {found['krita']} is up with {common.APP} {found['version']}")


if __name__ == "__main__":
    main()
