# Marks: reference

How to work with marks is in `skills/mark/SKILL.md`. This page lists the commands, the files and the settings.

## Commands

    python agent/mark.py open PICTURE                                    starts Krita if it is closed
    python agent/mark.py open PICTURE --ref REF.jpg                      reference left, picture right, to mark across
    python agent/mark.py open PICTURE --with photo=A.jpg --with grey=B.png     pictures to flip to, in place
    python agent/mark.py open SHEET.jpg --panes before,after             a picture that already is a row
    python agent/mark.py open PICTURE --context view=front               free fields, passed on

    python agent/mark.py wait PICTURE [PICTURE ...] [--minutes 9]        sit until Send or Accept on each
    python agent/mark.py open PICTURE --ref REF.jpg --wait               open and sit, in one go
    python agent/mark.py last [PICTURE]                                  the newest hand-over: folder, then marks.md
    python agent/mark.py sent 5                                          the last five, one line each
    python agent/mark.py status                                          is Krita up with the plugin
    python agent/mark.py reload                                          read settings and panel code again

`wait` ends with 0 when a hand-over came, 2 when nothing came within the minutes (run it again), 3 when
nothing can come (Krita or the picture was closed). The picture's file is never written.

## A hand-over

A folder, by default `<picture folder>/marks/<picture name>/<time>/`. Krita writes the first four kinds of
file at Send. The rest is made the first time the hand-over is read.

| file | what |
|---|---|
| `notes_raw.json` | the send as data |
| `clean.png` or `.jpg` | the picture as it was when marked |
| `layer_<colour>.png` | the paint of one colour, on transparent |
| `flip_<name>.png` | each same-size picture that could be flipped to |
| `marks.md` | start here: the line per colour, word for word, each marked place with its crop |
| `marked.png` | the whole picture with the marks |
| `mark_<colour>_<n>.png` | one marked place at full size: clean, marked, any flip picture |
| `mask_<colour>.png` | where that colour was painted, white on black |
| `notes.json` | all of it as data |

In `notes.json`, `marks` is a list of colours, each with the typed `note` and its `places`. A place has a
`box` (x0, y0, x1, y1 in pixels from the top left), `where` in words, `kind_guess` (loop, line or filled
area, guessed from the paint's shape), and its `crop`. In a row of pictures it also says which picture it is
`on`, and `box_in_file` in that picture's own pixels. A hand-over made with Accept has `"accepted": true` and
no marks. `format` is 1.

A hand-over holds the full paths of its pictures and the name from the settings. Look before you pass one on.

Any paint layer named "mark <words>" is sent too, with the words as its note.

## Settings

`settings.json` in `~/.krita_marks` (or the folder the environment variable `KRITA_MARKS_HOME` names).
Every key is optional; `settings.example.json` shows the defaults.

| key | what |
|---|---|
| `krita` | the program to start: a path, or a command as a list of words. Empty: looked for in the usual places |
| `handovers` | one folder for all hand-overs. Empty: beside each picture |
| `marked_by` | the name written into a hand-over |
| `colours` | the panel's colours, name to red, green, blue |

## How the two sides talk

Through files in `~/.krita_marks`: the command line writes `requests/<name>.json`, the plugin answers in
`answers/<name>.json`. There are three requests: `open`, `status`, `reload`. A request is data; the plugin
runs nothing it is sent. `sent.jsonl` lists every send, `errors.txt` holds what went wrong inside Krita.
