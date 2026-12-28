"""Paint a stroke list in Krita with its own brushes, and look at the result. For an agent that paints.

    python paint.py brushes [WORD]                    the brush presets the running Krita has (with WORD in the name)
    python paint.py layout DIR                        the plan: DIR/layout.svg as DIR/layout.png, its groups bottom to top
    python paint.py lint   DIR                        faults a stroke list shows before any paint
    python paint.py paint  DIR --until 400 --at 100,250,400     a look: paint the first marks, save pictures at some
    python paint.py paint  DIR --final                the whole picture: DIR/<Title>.png and DIR/<Title>.kra
    python paint.py crop   PICTURE x y w h [--scale 2]          a sharp piece of a picture, for looking closely

DIR is the painting's folder. It holds strokes.jsonl, written by a picture script with strokes.py (see there).
Every `paint` makes a new document in Krita and paints the list from the first mark; there is no undo, a
changed list is painted again. A look closes its document afterwards; --final leaves the painting open in Krita.

Needs Krita running with the plugin "Script Bridge" (bridge.py start, bridge.py status). crop needs Pillow.
"""
import argparse
import json
import re
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from bridge import send, switch_on  # noqa: E402
from strokes import lint, read_list, row_fills  # noqa: E402


def krita(source, timeout=120):
    """Run source inside Krita; what it printed. Ends the program when Krita does not play along."""
    answer = send(source, timeout)
    if answer is None:
        raise SystemExit(f"No answer from Krita within {timeout:g} seconds. Is it running, and not busy? " + switch_on())
    if answer.get("paused"):
        print(answer.get("output", ""), file=sys.stderr)
        raise SystemExit(3)
    if not answer.get("ok"):
        raise SystemExit("Krita reported:\n" + answer.get("output", ""))
    return answer.get("output", "").strip()


def stem_of(title):
    return "".join(c if c.isalnum() else "_" for c in title).strip("_") or "painting"


# ---------------------------------------------------------------------------------------- brushes
def cmd_brushes(a):
    names = json.loads(krita("import json\nfrom krita import Krita\n"
                             "print(json.dumps(sorted(Krita.instance().resources('preset'))))").splitlines()[-1])
    found = [name for name in names if not a.word or a.word.lower() in name.lower()]
    print("\n".join(found))
    print(f"{len(found)} of {len(names)} brush presets", file=sys.stderr)


# ---------------------------------------------------------------------------------------- layout
DRAW = '''
import json
try:
    from PyQt5.QtGui import QImage, QPainter
    from PyQt5.QtSvg import QSvgRenderer
except ImportError:
    from PyQt6.QtGui import QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer
_r = QSvgRenderer(__SVG__)
if not _r.isValid():
    raise ValueError("Krita cannot read this SVG: " + __SVG__)
_s = _r.defaultSize()
_i = QImage(_s.width(), _s.height(), QImage.Format.Format_ARGB32)
_i.fill(0xffffffff)
_p = QPainter(_i)
_r.render(_p)
_p.end()
if not _i.save(__OUT__, "PNG"):
    raise IOError(__OUT__)
print(json.dumps([_s.width(), _s.height()]))
'''


def cmd_layout(a):
    """The plan before any paint: DIR/layout.svg (flat shapes, one <g id="layer"> per layer, bottom to top,
    each with a <title> saying what it is) as layout.png, and its parts as a list."""
    folder = Path(a.dir).resolve()
    svg = folder / "layout.svg"
    if not svg.is_file():
        raise SystemExit(f"no layout.svg in {folder}")
    text = svg.read_text(encoding="utf-8")
    out = folder / "layout.png"
    size = json.loads(krita(DRAW.replace("__SVG__", repr(str(svg))).replace("__OUT__", repr(str(out)))).splitlines()[-1])
    parts = re.findall(r'<g\b[^>]*\bid="([^"]+)"[^>]*>\s*(?:<title>(.*?)</title>)?', text, re.S)
    print(out)
    print(f"{size[0]} x {size[1]}: the canvas. Give the painting the same size.")
    print(f"{len(parts)} parts, bottom to top (these become the layers of the painting):")
    for i, (name, title) in enumerate(parts, 1):
        print(f"{i:3d}  {name:22s} {' '.join(title.split()) if title else 'NO TITLE: say what it is'}")


# ---------------------------------------------------------------------------------------- lint
def cmd_lint(a):
    rows, marks = read_list(Path(a.dir).resolve() / "strokes.jsonl")
    errors, looks = lint(rows, marks)
    for error in errors:
        print("ERROR  " + error)
    if looks:
        print(f"{len(looks)} wide, opaque strokes land on much finer work and may cover it. Look at these "
              f"(paint --until the mark, and the mark before it):")
        print(f"{'mark':>6s} {'covers':>6s} {'size':>6s} {'opacity':>7s}  passage")
        for covered, n, passage, size, opacity in looks[:a.show]:
            print(f"{n:6d} {covered:6d} {size:6.0f} {opacity:7.2f}  {passage}")
    rows_filled = row_fills(marks)
    if rows_filled:
        print(f"{len(rows_filled)} runs of strokes fill a shape row by row: same direction, even steps. Each row ends "
              f"square, so a slanted or curved edge comes out as a staircase. Look at these at full size; an "
              f"edge is better made by pulls along it:")
        print(f"{'mark':>6s} {'rows':>6s} {'step':>6s} {'turn':>6s}  passage")
        for count, n, passage, turn, step in rows_filled[:a.show]:
            print(f"{n:6d} {count:6d} {step:6d} {turn:5d}°  {passage}")
    print(f"{len(marks)} marks, {len(errors)} errors, {len(looks) + len(rows_filled)} to look at")
    sys.exit(1 if errors else 0)


# ---------------------------------------------------------------------------------------- paint
def cmd_paint(a):
    folder = Path(a.dir).resolve()
    log = folder / "strokes.jsonl"
    if not log.is_file():
        raise SystemExit(f"no strokes.jsonl in {folder}: run the picture script first")
    rows, marks = read_list(log)
    errors, _ = lint(rows, marks)
    if errors:
        raise SystemExit("\n".join(errors))
    title = rows[0].get("title") or folder.name
    last = len(marks) if a.final or not a.until else min(a.until, len(marks))
    looks = folder / "looks"
    looks.mkdir(exist_ok=True)
    wanted = [last if x == "final" else int(x) for x in (a.at or "final").replace(",", " ").split()]
    shots = {n: str(looks / f"mark_{n:05}.png") for n in wanted if 1 <= n <= last}
    if a.final:
        png, kra = folder / f"{stem_of(title)}.png", folder / f"{stem_of(title)}.kra"
        for path in (png, kra):
            if path.exists():
                raise SystemExit(f"{path.name} exists. A new picture gets a new title; the old one is kept.")
        shots[last] = str(png)

    key = "_easel_" + uuid.uuid4().hex
    easel = f"{key}['e']"
    start = time.monotonic()
    krita(f"{key} = {{}}\nexec(compile(open({str(HERE / 'easel.py')!r}, encoding='utf-8').read(), 'easel.py', 'exec'), {key})\n"
          f"{easel} = {key}['Easel']({str(log)!r}, {(title if a.final else title + ' (look)')!r})\n{key}['shots'] = {shots!r}")
    finished = False
    try:
        print(krita(f"{easel}.ready()"), flush=True)
        n, row = 0, 1
        while n < last:
            n, at = map(int, krita(f"{easel}.step({last}, {key}['shots'], {a.seconds})", timeout=120 + a.seconds).split()[:2])
            if at <= row:
                raise SystemExit(f"no progress at mark {n}, row {at}")
            row = at
            print(f"{n}/{last} marks, {time.monotonic() - start:.0f} s", flush=True)
        if a.final:
            print(krita(f"{easel}.save({str(kra)!r})", timeout=300), flush=True)
            finished = True
            print(f"picture {png}\nKrita file {kra} (left open in Krita)")
        else:
            print("\n".join(shots[n] for n in sorted(shots)))
    finally:
        if not finished:
            send(f"{easel}.close()", 60)          # a look, or a run that stopped: its document is closed again
        send(f"del {key}", 20)


# ---------------------------------------------------------------------------------------- crop
def cmd_crop(a):
    try:
        from PIL import Image
    except ImportError as error:
        raise SystemExit(f"crop needs Pillow in this Python ({error}): {sys.executable} -m pip install pillow")
    if not Path(a.picture).is_file():
        raise SystemExit(f"no such picture: {a.picture}")
    picture = Image.open(a.picture)
    part = picture.crop((a.x, a.y, min(picture.width, a.x + a.w), min(picture.height, a.y + a.h)))
    if a.scale != 1:
        part = part.resize((round(part.width * a.scale), round(part.height * a.scale)), Image.LANCZOS)
    out = Path(a.out) if a.out else Path(a.picture).with_name(f"{Path(a.picture).stem}_{a.x}_{a.y}_{a.w}x{a.h}.png")
    part.save(out)
    print(out)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    s = sub.add_parser("brushes"); s.add_argument("word", nargs="?"); s.set_defaults(fn=cmd_brushes)
    s = sub.add_parser("layout"); s.add_argument("dir"); s.set_defaults(fn=cmd_layout)
    s = sub.add_parser("lint"); s.add_argument("dir"); s.add_argument("--show", type=int, default=30); s.set_defaults(fn=cmd_lint)
    s = sub.add_parser("paint"); s.add_argument("dir")
    s.add_argument("--until", type=int, help="stop after this mark (a look)")
    s.add_argument("--at", help="marks to save a picture at, for example 100,400,final")
    s.add_argument("--final", action="store_true", help="the whole picture: <Title>.png and <Title>.kra in DIR")
    s.add_argument("--seconds", type=float, default=2.0, help="seconds of painting before Krita gets a breath")
    s.set_defaults(fn=cmd_paint)
    s = sub.add_parser("crop"); s.add_argument("picture")
    for name in ("x", "y", "w", "h"):
        s.add_argument(name, type=int)
    s.add_argument("--scale", type=float, default=1); s.add_argument("--out"); s.set_defaults(fn=cmd_crop)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
