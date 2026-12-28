# Script Bridge: reference

How to paint with it is in `skills/paint/SKILL.md`. This page lists the commands.

## Scripts

    python agent/bridge.py start                        start Krita if it is closed, wait for the bridge
    python agent/bridge.py status                       is Krita up with the bridge, is it paused
    python agent/bridge.py run FILE.py [--timeout 60]   run a script inside Krita, print what it printed
    python agent/bridge.py run -c "print(Krita.instance().version())"

`run` ends with 0 when the script ran through, 1 when it raised (the traceback ends the output), 2 when
nothing answered in time, 3 when the person has paused the bridge.

- A script runs on Krita's own thread: Krita does not react until it has finished. Keep scripts short.
- All scripts share one set of names, so a later script finds what an earlier one defined.
- Work in documents you created. Leave the person's documents and brush as you found them.
- From Python: `from bridge import send`; `send(source, timeout)` returns `{"ok", "output", "seconds"}`, or
  None when nothing answered.

## Painting

`agent/strokes.py` writes a painting as a list of brush strokes; its top shows how. `agent/paint.py` paints
the list in Krita:

    python agent/paint.py brushes [WORD]                         the brush presets the running Krita has
    python agent/paint.py layout DIR                             DIR/layout.svg as a picture, its groups as layers
    python agent/paint.py lint DIR                               faults a stroke list shows before any paint
    python agent/paint.py paint DIR --until 400 --at 150,400     a look at the first 400 marks
    python agent/paint.py paint DIR --final                      DIR/<Title>.png and DIR/<Title>.kra
    python agent/paint.py crop PICTURE x y w h --scale 2         a sharp piece, for looking closely

Every `paint` makes a new document and paints the list from the first mark. `--final` refuses to overwrite a
finished picture.

## How the two sides talk

Through files in `~/.krita_bridge` (or the folder the environment variable `KRITA_BRIDGE_HOME` names): the
command line writes `in/<name>.py`, the plugin runs it once and answers in `out/<name>.json`. Scripts left
from before Krita started are thrown away. `errors.txt` holds what went wrong in the plugin itself.
