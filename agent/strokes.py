"""Write a painting as a list of brush strokes for Krita.

A picture script uses it like this, and `paint.py` then paints the list with Krita's own brushes:

    from strokes import Painting, SOFT, CHALK, DRY, INK
    p = Painting("Evening field", size=(1600, 1000))
    p.layers("ground", "sky", "hills", "field", "trees")      # bottom to top: what lies in front is further up
    p.layer_opacity("shade", .35)                             # optional: one flat see-through layer
    p.ground("#d8c9a3")                                       # the toned ground, the only fill
    with p.passage("sky, broad", layer="sky"):
        p.line(120, 200, 760, 40, "d9a441", size=240, opacity=.85, brush=SOFT, p1=.5)
    with p.passage("sky, finer", layer="sky"):                # come back to the same thing later, narrower
        p.curve([(100, 300), (300, 250, 500, 260, 700, 310)], "f0d9a0", size=30, brush=CHALK)
    p.write("paintings/evening_field")                        # strokes.jsonl, and a count per passage

The list is painted in the order the passages are written. Inside a passage the order is `order="passes"`
(widest brushes first, each pass a loose circuit over the whole passage in small clusters, so that a part
is not coloured in from one end to the other) or `order="written"`. The order changes how half-transparent
strokes mix, so judge the picture as it is painted, not as it is planned.

Also here, for paint.py: read_list(), box() of a mark and lint().
"""
from contextlib import contextmanager
from math import ceil, dist
from pathlib import Path
import json
import random

# Brush presets that come with Krita 5. `paint.py brushes` lists what the running Krita has; any name from
# that list can be given as brush=.
AIR = "b) Airbrush Soft"
BASIC = "b) Basic-1"
SIZEPEN = "b) Basic-5 Size"
INK = "d) Ink-7 Brush Rough"
BRISTLE = "g) Dry Bristles"
DRY = "g) Dry Brushing"
CHALK = "h) Chalk Details"
GRAIN = "h) Chalk Grainy"
SOFT = "h) Chalk Soft"


def rgb(c):
    """A colour as (r, g, b): from "#rrggbb", "rrggbb" or a triple."""
    if isinstance(c, str):
        return tuple(bytes.fromhex(c.lstrip("#")))
    return tuple(c)


def hexcol(c):
    return "#" + bytes(max(0, min(255, round(v))) for v in rgb(c)).hex()


def mix(c, d, t):
    """The colour a share t of the way from c to d."""
    t = max(0.0, min(1.0, t))
    return tuple(a + (b - a) * t for a, b in zip(rgb(c), rgb(d)))


class Painting:
    def __init__(self, title, size=(1920, 1080), seed=1, depth="U16", profile="sRGB-elle-V2-g10.icc"):
        """depth and profile are Krita's: 16 bit with a linear profile mixes half-transparent paint without
        dark fringes. depth="U8", profile="" gives Krita's plain 8-bit document."""
        self.title = title
        self.w, self.h = size
        self.depth, self.profile = depth, profile
        self.rng = random.Random(seed)
        self.stack = []
        self.see_through = {}           # layer: opacity 0..1, for the layers that are not fully opaque
        self.marks = []
        self.counts = []                # (passage, marks) in the order painted
        self._passage = None

    # ------------------------------------------------------------------ what the script calls
    def layers(self, *names):
        """All layers, bottom to top. The stack never depends on the order of painting."""
        assert not self.stack and len(set(names)) == len(names) and names
        self.stack = list(names)

    def layer_opacity(self, name, opacity):
        """Make a whole layer see-through. Strokes of one colour at full opacity on such a layer give one flat
        tone however they overlap: a cast shadow, a glaze. (Half-transparent strokes on an opaque layer get
        darker wherever two of them cross.)"""
        assert name in self.stack and 0 < opacity <= 1
        self.see_through[name] = opacity

    def ground(self, color):
        """The toned ground on the bottom layer. It comes first and is the only fill."""
        assert not self.marks and self.stack, "layers() first, then the ground, then strokes"
        self.marks.append(dict(op="ground", layer=self.stack[0], brush=BASIC, size=2, opacity=1, flow=1,
                               color=hexcol(color), points=[], passage="ground"))
        self.counts.append(("ground", 1))

    @contextmanager
    def passage(self, name, layer, order="passes"):
        """One visit of the brush to one thing. Open a passage for the same thing again later to refine it."""
        assert self._passage is None and layer in self.stack, layer
        assert order in ("passes", "written"), order
        self._passage = dict(name=name, layer=layer, marks=[])
        yield self
        done, self._passage = self._passage, None
        marks = self._passes(done["marks"]) if order == "passes" else done["marks"]
        self.marks += marks
        self.counts.append((name, len(marks)))

    def vary(self, c, v=10):
        """The colour with a little chance in it, mostly lighter or darker: no two strokes quite alike."""
        light = self.rng.gauss(0, v)
        return tuple(a + light + self.rng.gauss(0, v * .42) for a in rgb(c))

    def line(self, x, y, X, Y, color, size, opacity=1.0, brush=CHALK, p0=1.0, p1=.45):
        """One straight pull. p0 and p1 are the pressure where the brush is set down and where it lifts."""
        x, y, X, Y = map(round, (x, y, X, Y))
        if (x, y) == (X, Y):
            X += 1
        self._mark("line", [[x, y, round(p0, 3)], [X, Y, round(p1, 3)]], color, size, opacity, brush)

    def curve(self, points, color, size, opacity=1.0, brush=CHALK):
        """One curved pull at full pressure: points[0] is (x, y), each further point (x, y) or a cubic
        (c1x, c1y, c2x, c2y, x, y)."""
        pts = [tuple(p) for p in points]
        assert len(pts) >= 2 and len(pts[0]) == 2 and all(len(p) in (2, 6) for p in pts[1:]), points
        self._mark("curve", [[round(v, 2) for v in a] + [1] for a in pts], color, size, opacity, brush)

    def write(self, folder):
        """Write strokes.jsonl into the folder and print the count per passage."""
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        assert self.marks and self.marks[0]["op"] == "ground", "call ground() before any stroke"
        rows = [dict(op="document", width=self.w, height=self.h, depth=self.depth, profile=self.profile,
                     title=self.title)]
        for i, name in enumerate(self.stack):
            row = dict(op="layer", layer=name)
            if i:
                row["above"] = self.stack[i - 1]
            rows += [row, dict(op="settings", layer=name, mode="normal",
                               opacity=round(255 * self.see_through.get(name, 1)), inherit=False)]
        for n, m in enumerate(self.marks, 1):
            rows.append(dict(m, n=n))
        (folder / "strokes.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows),
                                              encoding="utf-8")
        print(self.report())
        return folder / "strokes.jsonl"

    def report(self):
        lines = [f"{len(self.marks)} marks on {len(self.stack)} layers", f"{'passage':40s} {'marks':>6s} {'up to':>7s}"]
        total = 0
        for name, count in self.counts:
            total += count
            lines.append(f"{name[:40]:40s} {count:6d} {total:7d}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ inside
    def _mark(self, op, pts, color, size, opacity, brush):
        assert self._passage is not None, "strokes belong inside a passage"
        self._passage["marks"].append(
            dict(op=op, layer=self._passage["layer"], brush=brush, size=round(float(size), 2),
                 opacity=round(max(0.0, min(1.0, opacity)), 3), flow=1, color=hexcol(color), points=pts,
                 passage=self._passage["name"]))

    def _passes(self, marks):
        """Widest brushes first, in passes of similar width; each pass a loose circuit over the whole passage."""
        out, origin = [], None
        rest = sorted(marks, key=lambda m: -m["size"])
        while rest:
            top = rest[0]["size"]
            k = next((i for i, m in enumerate(rest) if m["size"] < top / 1.6), len(rest))
            batch, rest = rest[:k], rest[k:]
            trip = self._circuit(batch, origin or _centre(batch[0]))
            out += trip
            origin = _centre(trip[-1])
        return out

    def _circuit(self, marks, origin):
        """A loose circuit, pausing to work small clusters on the way."""
        loose = [(_centre(m), m) for m in marks]
        out = []
        while loose:
            loose.sort(key=lambda pair: dist(origin, pair[0]))
            anchor = loose[self.rng.randrange(min(len(loose), 9))][0]
            loose.sort(key=lambda pair: dist(anchor, pair[0]))
            k = min(len(loose), self.rng.randint(4, 10))
            handful, loose = loose[:k], loose[k:]
            self.rng.shuffle(handful)
            out += [m for _, m in handful]
            origin = self.rng.choice(handful)[0]
        return out


def _centre(m):
    pts = m["points"]
    return tuple(sum(p[j] for p in pts) / len(pts) for j in (-3, -2))


# ---------------------------------------------------------------------- for paint.py
def read_list(path):
    """The rows of a stroke list and, among them, the marks (ground and strokes, numbered from 1)."""
    rows = [json.loads(s) for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    assert rows and rows[0]["op"] == "document", "the first row must describe the document"
    marks = [r for r in rows if "n" in r]
    assert [m["n"] for m in marks] == list(range(1, len(marks) + 1)), "marks are not numbered 1..N in order"
    return rows, marks


def box(m, w, h):
    """(x0, y0, x1, y1) of what a mark can touch: its points and control points, widened by the brush."""
    pts = m["points"]
    if not pts:
        return 0, 0, w, h
    xs = [p[i] for p in pts for i in range(0, len(p) - 1, 2)]
    ys = [p[i] for p in pts for i in range(1, len(p) - 1, 2)]
    r = ceil(.83 * m["size"] + 5)
    return (max(0, min(w - 1, int(min(xs)) - r)), max(0, min(h - 1, int(min(ys)) - r)),
            min(w, max(1, ceil(max(xs)) + r)), min(h, max(1, ceil(max(ys)) + r)))


def row_fills(marks, least=8):
    """Shapes filled row by row: straight strokes of one passage, one brush and one direction, laid at even
    steps like the rungs of a ladder. Every rung ends square, so the ends make a staircase along any slanted
    or curved edge. Returns (rungs, first mark, passage, direction in degrees, step in pixels), largest first."""
    from math import atan2, cos, degrees, radians, sin
    groups = {}
    for m in marks[1:]:
        if m["op"] != "line":
            continue
        (x0, y0, _), (x1, y1, _) = m["points"]
        if dist((x0, y0), (x1, y1)) < 8:
            continue
        turn = round(degrees(atan2(y1 - y0, x1 - x0)) % 180 / 10) % 18
        groups.setdefault((m.get("passage", m["layer"]), m["layer"], m["brush"], turn), []).append(m)
    found = []
    for (passage, _layer, _brush, turn), items in groups.items():
        if len(items) < least:
            continue
        a = radians(turn * 10)
        across = sorted(((m["points"][0][0] + m["points"][1][0]) / 2 * -sin(a)
                         + (m["points"][0][1] + m["points"][1][1]) / 2 * cos(a), m["n"]) for m in items)
        best, run = [], [across[0]]
        for before, here in zip(across, across[1:]):
            step = here[0] - before[0]
            usual = (run[-1][0] - run[0][0]) / (len(run) - 1) if len(run) > 1 else step
            if step >= 3 and abs(step - usual) <= .2 * usual:
                run.append(here)
            else:
                run = [before, here] if step >= 3 else [here]
            if len(run) > len(best):
                best = list(run)
        if len(best) >= least:
            found.append((len(best), min(n for _, n in best), passage, turn * 10,
                          round((best[-1][0] - best[0][0]) / (len(best) - 1))))
    return sorted(found, reverse=True)


def lint(rows, marks):
    """Faults a stroke list can show before any paint: returns (errors, things to look at).
    A thing to look at is (finer marks it may cover, mark number, passage, size, opacity)."""
    w, h = rows[0]["width"], rows[0]["height"]
    errors, looks = [], []
    if not marks or marks[0]["op"] != "ground":
        errors.append("mark 1 must be the ground")
    bad = [m["n"] for m in marks[1:] if m["op"] not in ("line", "curve")]
    if bad:
        errors.append(f"only line and curve after the ground; other ops at marks {bad[:10]}")
    layers = [r["layer"] for r in rows if r["op"] == "layer"]
    lost = sorted({m["layer"] for m in marks} - set(layers))
    if lost:
        errors.append(f"marks on layers that are never created: {lost}")
    outside = [m["n"] for m in marks[1:] if not any(-m["size"] <= p[-3] <= w + m["size"] and -m["size"] <= p[-2] <= h + m["size"]
                                                    for p in m["points"])]
    if outside:
        errors.append(f"{len(outside)} marks lie wholly outside the {w} x {h} canvas, the first at mark {outside[0]}")
    # A wide, opaque stroke that lands on work much finer than itself covers it. Only paint on the same layer
    # or below can be covered; the soft airbrush is a wash whatever its opacity.
    stack = []
    for r in rows:
        if r["op"] == "layer":
            stack.insert(stack.index(r["above"]) + 1 if r.get("above") in stack else len(stack), r["layer"])
    level = {name: i for i, name in enumerate(stack)}
    cell, grid = 48, {}
    for m in marks[1:]:
        if not m["points"]:
            continue
        x0, y0, x1, y1 = box(m, w, h)
        top = level.get(m["layer"], 0)
        if m["opacity"] >= .9 and m["size"] >= 40 and m["brush"] != AIR:
            seen = set()
            for u in range(x0 // cell, (x1 - 1) // cell + 1):
                for v in range(y0 // cell, (y1 - 1) // cell + 1):
                    for n, cx, cy, size, lv in grid.get((u, v), ()):
                        if lv <= top and size <= m["size"] / 2 and x0 <= cx < x1 and y0 <= cy < y1:
                            seen.add(n)
            if len(seen) >= 6:
                looks.append((len(seen), m["n"], m.get("passage", m["layer"]), m["size"], m["opacity"]))
        cx, cy = _centre(m)
        grid.setdefault((int(cx) // cell, int(cy) // cell), []).append((m["n"], cx, cy, m["size"], top))
    return errors, sorted(looks, reverse=True)
