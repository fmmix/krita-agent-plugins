---
name: paint
description: Paint a picture in Krita with its real brushes, stroke by stroke, from a script you write. Use when the person asks you to paint, draw or illustrate something in Krita, or wants a picture that is painted rather than generated.
---

# Painting in Krita, stroke by stroke

You write the painting as a list of brush strokes in a Python script. Krita paints the list with its own
brushes, and you look at the result and paint again. It needs Krita with the plugin "Script Bridge" and the
command lines that come with it.

    BRIDGE = python <folder of the Krita agent plugins>/agent/bridge.py
    PAINT  = python <folder of the Krita agent plugins>/agent/paint.py
    strokes.py, in the same agent folder, is what your picture script imports

If you do not know where that folder is, ask once. Read the top of `paint.py` and `strokes.py` before you
start: they say exactly what each command and call does.

`BRIDGE start` starts Krita if it is closed and says whether the bridge answers. If it ends with 3, the
person has paused the bridge: stop and tell them. If the plugin is missing or off, tell them; do not look for
another way into Krita.

One folder per painting, called DIR below: `plan.md`, `layout.svg`, `picture.py`, the stroke list, the looks
and the finished picture all live there.

## 1. Decide what the picture is

Write `DIR/plan.md`, a few lines:

- the subject, from where it is seen, and what the eye should go to first;
- the light: where it comes from, its colour, what lies in shade;
- the palette, as a handful of named colours;
- the manner, as the actual marks: how wide and how long, in which direction they run on each kind of
  thing, how much of the ground shows between them, where edges are crisp and where they are lost. Describe
  the marks even when the style has a name. A name does not paint.

If the person asked to see the plan first, show them the layout (step 2) with these lines and wait.
Otherwise go on.

## 2. A layout before any paint

Write `DIR/layout.svg`: flat shapes in the intended colours, `width` and `height` on the `<svg>` equal to the
canvas, one `<g id="...">` per layer from back to front, each starting with a `<title>` that says what it
is. Plain SVG only: paths, rectangles, circles, simple gradients.

    PAINT layout DIR        writes DIR/layout.png and lists the groups, bottom to top

Look at the picture. Is the composition balanced the way you meant? What overlaps what? Where do two things
touch by accident? Is there room for the important part? Move things now; it costs nothing yet.

The layout gives you the layers, the placement and the starting colours. It is not traced and not filled in:
a flat shape cannot show how strokes cross, mix and end.

## 3. Write the strokes

`DIR/picture.py` builds the list with `strokes.py`:

    import sys
    sys.path.insert(0, r"<folder of the Krita agent plugins>/agent")
    from strokes import Painting, SOFT, CHALK, GRAIN, DRY, BRISTLE, INK, SIZEPEN, mix

    p = Painting("Evening field", size=(1600, 1000))
    p.layers("ground", "sky", "far hills", "field", "trees")       # bottom to top
    p.ground("#d8c9a3")
    with p.passage("sky, broad", layer="sky"):
        for ...:
            p.line(x, y, X, Y, p.vary("9db7d0"), size=140, opacity=.8, brush=SOFT, p1=.5)
    with p.passage("sky, finer", layer="sky"):                     # the same thing again, later, narrower
        ...
    p.write(sys.argv[1])

    python DIR/picture.py DIR        writes DIR/strokes.jsonl, prints the marks per passage and the running count

The list is painted in the order the passages are written. What makes it a painting:

- **Every mark is a pull of the brush** with a direction, a start and an end. The toned ground is the only
  fill. An outline filled with one colour is a shape, and a picture made of shapes looks like a diagram.
- **Broad first, then finer, over the whole canvas.** Come back to each part in a later passage with
  narrower brushes instead of finishing one patch beside bare ground. Inside a passage the default order
  does the same: widest brushes first, in loose circuits.
- **Let the strokes follow the thing.** Along the slope of a hill, level across still water, up a trunk,
  round a form. Vary their length, width, pressure and colour (`p.vary`, `mix`): no two quite alike. A part
  painted with one size and one colour goes flat.
- **An edge is painted along, not across.** A thing with a slanted or curved edge (a roof, a leaf, a
  hillside, the top of a cloud) gets that edge from pulls that run along it, and its inside from pulls that
  follow its surface: down the fall of the roof, from the stalk to the tip of the leaf. Do not fill a shape row by row from one
  side to the other. Every row ends square, the ends make a staircase, and the staircase sticks out over the
  outline: that is the layout coloured in with a brush, and it is the first thing a person sees.
- **A painted picture is many strokes.** A few hundred give a sketch of blobs. Count on thousands when the
  picture should hold up at full size, most of them small.
- **What lies in front gets a layer of its own, above what lies behind.** Then no order of painting can put
  the thing behind across the thing in front. Layers cost nothing: split by what covers what, not by region.
  Remember that a layer in front also covers what you still need to see behind it.
- **A thing that sits on another must overlap it** by what the brush really paints, not by its size on paper.
- **Half-transparent strokes get darker where they cross.** For one flat see-through tone (a cast shadow, a
  glaze) paint at full opacity on a layer made see-through with `p.layer_opacity`.
- `line` is one straight pull that tapers from pressure `p0` to `p1`. `curve` is one curved pull at full
  pressure: use it for a long line in one go (a branch, a shore, a wire). Do not build a long stroke from
  short lines end to end: every piece overlaps the last and the stroke comes out blotchy.

**A brush does not paint as wide as its size says**, and each ends differently. Measured in Krita 5.3 with
the presets it ships, as a share of the size at full pressure:

| Brush | constant | Painted solid | Any paint reaches | How it ends and tapers |
| --- | --- | --- | --- | --- |
| h) Chalk Details | `CHALK` | 0.72 | 0.76 | square ends, crisp sides; with less pressure paler more than narrower |
| h) Chalk Soft | `SOFT` | 0.6 | 0.98 | a grainy halo nearly twice the solid core; fades out when tapered |
| h) Chalk Grainy | `GRAIN` | 0.9 | 1.03 | ragged all round |
| g) Dry Brushing | `DRY` | 0.5 | 0.56 | separate bristle streaks; below about 6 px it leaves almost nothing |
| d) Ink-7 Brush Rough | `INK` | 1.0 | 1.03 | round ends, hard edge; tapers to a clean point (a leaf, a petal in one pull) |
| b) Basic-5 Size | `SIZEPEN` | 1.0 | 1.0 | smooth and round: dots, a glint |

So choose the size from the width the stroke should paint. Where an outline matters, keep the broad first
pass inside it, halo included: a layer below cannot cover it again and there is no eraser. Stray paint is
covered with the neighbour's colour on a layer above. Paint a small thing with brushes much narrower than
itself, each stroke placed where a part is, or make the thing larger.

`PAINT brushes [WORD]` lists every preset the running Krita has; any of those names works as `brush=`. Try a
brush you have not used in a small study first: a folder of its own, a plain ground, a few strokes at the
sizes you need, painted and looked at closely.

## 4. Paint and look, often

    PAINT lint DIR                                faults before any paint; strokes that may cover finer work; row fills
    PAINT paint DIR --until 400 --at 150,400      paints the first 400 marks, saves pictures at 150 and 400 in DIR/looks
    PAINT crop PICTURE x y w h --scale 2          a sharp piece, for looking closely

Look after each stage: after the broad passes, after each part gets its finer pass. Look at the whole picture,
and at the important parts at full size in pieces. A shrunken picture hides exactly the faults that matter.
Ask of every look:

- Does each part read as what it is, without the plan in hand?
- Does the light agree everywhere, shadows included?
- Do the strokes show as strokes, or have they merged into a flat patch, or left bare ground by accident?
- Did something broad cover something fine, or stick out past an edge?
- Do slanted and curved edges run clean, or in steps? `lint` names the passages that fill a shape row by row.
- Where does the eye go first, and is that the place you meant?

Then change `picture.py`, write the list and paint again. There is no undo: a changed list is painted from
the first mark, which is quick. Hundreds of strokes take seconds, thousands a minute or a few. A run that is
many times slower than that is a fault, not a wait: a Krita that has painted for hours gets slow and stays
slow, so ask the person to restart it.

Chalk and dry brushes come out slightly different on every run. Judge the picture that was painted, not the
one you expected.

## 5. The finished picture

    PAINT paint DIR --final --at 300,1500         DIR/<Title>.png, DIR/<Title>.kra, and two earlier stages

It refuses to overwrite: a changed picture gets a new title and the old one is kept. Look at the finished
picture the way you looked at the stages. Then show the person the picture with one or two earlier stages,
say in plain words what you painted and how, and name what you would still change. They judge whether it is
worth looking at.

If they have the Marks plugin, they can paint on your picture where they mean something: open it for them
as the `mark` skill says.

## Krita belongs to the person

- A run keeps Krita busy, and the painting has to stay the document in front until the run ends. Tell the
  person before a long run. If a run stops with a message about the document in front, say so and run again
  when they are ready.
- Paint only in documents these tools make. Leave the person's documents alone; the tools put their brush
  back as it was.
- Do not delete earlier pictures or looks.
