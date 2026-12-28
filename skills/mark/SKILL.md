---
name: mark
description: Show the person a picture in Krita, let them paint marks on it, and work from what they marked. Use when the person wants to mark, circle or point at something in a picture or render, asks you to open a picture for marking, or says they have sent marks.
---

# Marks: the person points with paint, you read places and words

The person paints on a picture in Krita, types a line per colour and presses Send. You get a hand-over: each
painted place as a crop and a box, with their words. It needs the Krita plugin "Marks" and its command line.

    MARK = python <folder of the Krita agent plugins>/agent/mark.py

If you do not know where that folder is, ask once. Run `MARK status` when in doubt whether Krita and the
plugin are up; its message says what to do.

## Open a picture for marking

PICTURE is the one being judged. Opening starts Krita if it is closed, and never writes the picture's file.

    MARK open PICTURE                                         the picture alone
    MARK open PICTURE --ref REFERENCE                         reference left, yours right, to mark across both
    MARK open PICTURE --with photo=A.jpg --with grey=B.png    other pictures to flip to, in the same place
    MARK open SHEET --panes before,after                      a picture that already is a row of equal columns
    MARK open PICTURE --context view=front                    words of your own, shown in the panel and passed back

Which layout suits is the person's habit, not yours to fix. When they have said how they like it, use that.
A part that is small in the picture marks badly: open a larger picture of that part instead.

## Wait, or ask

Nothing tells you when the person presses Send. Either sit until they do:

    MARK open PICTURE --ref REFERENCE --wait --minutes 9
    MARK wait PICTURE --minutes 9
    MARK wait VIEW_A VIEW_B VIEW_C          several views of one thing: ends when each has its answer

- ends with 0: a hand-over came. Its folder is printed, then its `marks.md`.
- ends with 2: nothing came yet. The person may still be painting: run `MARK wait PICTURE` again. If your
  tool cuts long commands off, use fewer minutes and repeat; a send in between is not missed.
- ends with 3: nothing can come, the picture was closed. Stop and say so.

Or, when the person tells you they have sent: `MARK last PICTURE`.

## Read a hand-over

1. Read `marks.md` whole. The line after each colour is what the person typed, word for word.
2. Look at `marked.png` whole, before any crop. Marks on different pictures of a row may belong together.
3. Then the crops, `mark_<colour>_<n>.png`: left to right the clean picture, the marked one, any flip picture.

`# Accepted` at the top means the person pressed Accept: nothing is to change, and the round is over.

How to take the paint:

- **The words say what a mark means.** People mark differently, and the same person differently from day to
  day: a loop round a fault, a form traced on the reference, a wanted outline, a filled area, a colour for
  what is right and must stay. Where words and picture together do not make it clear, ask. Do not guess.
- **Unless the words say otherwise, a mark is a highlight.** It is drawn by hand and is rough. It shows which
  part is meant. It is not the outline to build and not a measurement, so do not turn it into numbers.
- **The reference is the target for a highlighted part.** Compare the whole part with the reference and take
  the form from there, not from the paint.
- **The marks are where the person looked first, not the limit.** If the same part differs from the reference
  in other ways, fix those too and say what you changed. Leave unmarked parts alone unless they have to move
  with it.
- Pass the person's words on unchanged when you hand work to another agent, with the hand-over's folder.

## Answer the marks

Report against the marks, place by place: for each marked part, show it beside the reference (or beside how it
was) at one size, the whole part first and then any detail, and say in a line what you changed. Say what you
left and why.

Then, when the person wants to go on without typing prompts, open the new picture and wait again:

    MARK open NEW --ref REFERENCE --wait --minutes 9

Marks: work on them, report, open and wait again. `# Accepted`: you are done.

Ask for marks at handovers, not after every small change: when a stage is finished and the person can steer
the next one.

## Do not

- Do not delete hand-over folders; they are the person's feedback.
- Do not paint marks of your own into a hand-over, and do not edit `marks.md` or `notes.json`.
