"""Finish a hand-over that the Krita panel wrote: masks, the marked picture, one crop per marked place.

    python finish.py <hand-over folder>

Run by `mark.py last` when a hand-over is read for the first time, so it rarely needs calling by hand.
Needs numpy, Pillow and scipy (requirements.txt).

Reads notes_raw.json, the clean picture and layer_<colour>.png. Writes, into the same folder:

  marked.png                 the picture with all marks on it
  mask_<colour>.png          where that colour was painted (white on black)
  mark_<colour>_<n>.png      one painted place at full size: clean | marked [| each picture that could be flipped to]
  notes.json                 everything as data: the typed lines word for word, each place with its box
  marks.md                   the same for reading (written last: a folder with marks.md is finished)

A hand-over made with Accept has no layers. Its marks.md says that the picture was accepted, and nothing else.

Places: paint of one colour that lies close together counts as one place, so two circled spots become two
crops. Each place is called a loop (an outline with open picture inside), a line or a filled area; that is a
guess from the paint's shape and is said to be one.

This step describes and never interprets: which picture a mark is on, where, what shape the paint has, and the
words that were typed. What a colour means is the marker's to say and differs from person to person and day to day.
"""
import json
import sys
from pathlib import Path

from plugin_common import common

FLOOR = 170                # in marked.png every painted pixel is at least this strong, whatever the brush

# Written into every marks.md. Without it a reader tends to rebuild a part to the shape of the hand-drawn loop
# round it, wobble included, and to stop at what was marked.
HOW_TO_READ = ("How to read the paint, unless the words say otherwise: it is drawn by hand and is rough. A mark "
               "highlights a part. It is not the wanted outline and not a measurement. Where another picture is "
               "here to compare with (a reference, a photograph), that picture shows what the highlighted part "
               "should look like: compare the whole part with it and take the form from it, not from the paint. "
               "The marks show where the marker looked first; they are not a full list of what differs there.")


def pane_of(box, panes):
    """The picture of a row that a place lies on, by its middle; None for a single picture."""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    for pane in panes:
        x0, y0, x1, y1 = pane["box"]
        if x0 <= cx < x1 and y0 <= cy < y1:
            return pane
    return None


def where(box, area):
    """Upper left, centre ... of the area (x0, y0, x1, y1) the place lies in."""
    w, h = area[2] - area[0], area[3] - area[1]
    cx, cy = ((box[0] + box[2]) / 2 - area[0]) / w, ((box[1] + box[3]) / 2 - area[1]) / h
    column = "left" if cx < 0.36 else "right" if cx > 0.64 else "centre"
    row = "upper" if cy < 0.36 else "lower" if cy > 0.64 else "middle"
    return "centre" if (row, column) == ("middle", "centre") else f"{row} {column}"


def kind(painted, box):
    """loop, line or filled area, from the paint inside its own box."""
    from scipy import ndimage
    part = painted[box[1]:box[3], box[0]:box[2]]
    paint = int(part.sum())
    enclosed = int(ndimage.binary_fill_holes(part).sum())
    if enclosed > 1.6 * paint:
        return "loop"
    thickness = 2 * float(ndimage.distance_transform_edt(part).max())    # the widest the paint gets
    return "line" if thickness * thickness < 0.25 * paint else "filled area"


def places(painted, w, h):
    """Painted pixels grouped into places: strokes closer than about 1.5 % of the picture's diagonal belong together."""
    import numpy as np
    from scipy import ndimage
    reach = max(3, int(round(0.015 * (w * w + h * h) ** 0.5)))
    near = ndimage.binary_dilation(painted, iterations=reach)
    near = ndimage.binary_fill_holes(near)
    labels, count = ndimage.label(near)
    found = []
    for index, area in enumerate(ndimage.find_objects(labels), start=1):
        own = painted[area] & (labels[area] == index)
        if own.sum() < common.SPECK:
            continue
        ys, xs = np.nonzero(own)
        box = [int(area[1].start + xs.min()), int(area[0].start + ys.min()),
               int(area[1].start + xs.max()) + 1, int(area[0].start + ys.max()) + 1]
        found.append({"box": box, "pixels": int(own.sum())})
    found.sort(key=lambda p: (p["box"][1] // max(1, h // 6), p["box"][0]))
    return found


def padded(box, w, h):
    side = max(box[2] - box[0], box[3] - box[1])
    pad = max(48, int(0.35 * side))
    return [max(0, box[0] - pad), max(0, box[1] - pad), min(w, box[2] + pad), min(h, box[3] + pad)]


def beside(pictures, gap=6):
    from PIL import Image
    height = max(p.height for p in pictures)
    sheet = Image.new("RGB", (sum(p.width for p in pictures) + gap * (len(pictures) - 1), height), (20, 20, 20))
    x = 0
    for picture in pictures:
        sheet.paste(picture, (x, 0))
        x += picture.width + gap
    return sheet


def who(marked_by):
    """'a person (Name)' or 'an agent (model)', from the hand-over's marked_by."""
    kind_of = marked_by.get("kind") or "person"
    name = (marked_by.get("name") or marked_by.get("model") or "").strip()
    return ("an " if kind_of[:1] in "aeiou" else "a ") + kind_of + (f" ({name})" if name else "")


def is_finished(folder):
    folder = Path(folder)
    return (folder / "marks.md").is_file() and (folder / "notes.json").is_file()


def finish(folder):
    """Complete the hand-over in folder. Returns what notes.json then holds."""
    try:
        import numpy as np
        from PIL import Image
        from scipy import ndimage  # noqa: F401  (used by places and kind; asked for here so the message is one)
    except ImportError as error:
        raise SystemExit(f"Finishing a hand-over needs numpy, Pillow and scipy in this Python ({error}). "
                         f"Install them with: {sys.executable} -m pip install numpy pillow scipy")
    folder = Path(folder)
    if not (folder / "notes_raw.json").is_file():
        raise SystemExit(f"{folder} is not a hand-over: there is no notes_raw.json in it")
    raw = json.loads((folder / "notes_raw.json").read_text(encoding="utf-8"))
    marked_by = raw.get("marked_by") or {"kind": "person", "name": ""}
    clean = Image.open(folder / raw["clean"]).convert("RGB")
    w, h = clean.size
    panes = raw.get("panes", [])
    companions = {}
    for name, entry in raw.get("companions", {}).items():        # the copy in the hand-over is what was seen
        source = folder / entry["file"] if entry.get("file") else Path(entry["path"])
        if entry.get("same_size") and source.is_file():
            companions[name] = Image.open(source).convert("RGB")

    marked = clean.copy()
    layers = []
    for layer in raw["layers"]:
        paint = Image.open(folder / layer["file"]).convert("RGBA")
        if paint.size != (w, h):
            raise SystemExit(f"{layer['file']} is {paint.size}, the picture is {(w, h)}")
        alpha = np.asarray(paint)[:, :, 3]
        painted = alpha > common.FAINT
        if painted.sum() < common.SPECK:
            continue
        see_through = paint.copy()                    # a faint brush still has to show: painted pixels get a floor
        strength = np.where(painted, np.maximum(alpha, FLOOR), 0) * layer.get("opacity", 1.0)
        see_through.putalpha(Image.fromarray(strength.astype(np.uint8)))
        marked.paste(see_through, (0, 0), see_through)
        Image.fromarray((painted * 255).astype(np.uint8)).save(folder / f"mask_{layer['colour']}.png")
        if not layer.get("rgb"):              # a layer the person named: say what colour they painted it
            layer["rgb"] = [int(v) for v in np.asarray(paint)[:, :, :3][painted].mean(axis=0).round()]
        layers.append((layer, painted))
    marked.save(folder / "marked.png")

    marks, lines = [], []
    for layer, painted in layers:
        colour = layer["colour"]
        entry = {"colour": colour, "rgb": layer["rgb"], "note": layer["note"], "mask": f"mask_{colour}.png",
                 "share_of_picture": round(float(painted.mean()), 5), "places": []}
        lines.append(f"\n## {colour}: {layer['note'].strip() or '(no line typed)'}\n")
        for number, place in enumerate(places(painted, w, h), start=1):
            box = place["box"]
            crop = padded(box, w, h)
            name = f"mark_{colour}_{number}.png"
            shown = ["clean", "marked"] + list(companions)
            beside([clean.crop(crop), marked.crop(crop)] + [c.crop(crop) for c in companions.values()]).save(folder / name)
            pane = pane_of(box, panes)
            place.update({"kind_guess": kind(painted, box), "where": where(box, pane["box"] if pane else [0, 0, w, h]),
                          "crop_box": crop, "crop": name, "crop_shows": shown})
            on = "the picture"
            if pane:
                x0, y0, s = pane["box"][0], pane["box"][1], pane["scale"]
                place.update({"on": pane["name"], "file": pane["path"],
                              "box_in_file": [round((box[0] - x0) / s), round((box[1] - y0) / s),
                                              round((box[2] - x0) / s), round((box[3] - y0) / s)]})
                on = f"\"{pane['name']}\""
            entry["places"].append(place)
            lines.append(f"- place {number}, {'on ' + on + ', ' if pane else ''}"
                         f"{place['where']} of {'it' if pane else on}, a {place['kind_guess']} (guessed from the "
                         f"paint's shape), box x {box[0]} to {box[2]}, y {box[1]} to {box[3]}: `{name}` "
                         f"(left to right: {', '.join(shown)})")
        marks.append(entry)

    notes = {"format": raw.get("format", 0), "marked_by": marked_by, "picture": raw["picture"], "sent": raw["sent"],
             "size": [w, h], "context": raw.get("context", {}),
             "general": raw.get("general", ""), "clean": raw["clean"], "marked": "marked.png",
             "companions": raw.get("companions", {}), "panes": panes, "marks": marks,
             "accepted": bool(raw.get("accepted")),
             "read_me": "Notes are the marker's own words, unchanged. Boxes are x0, y0, x1, y1 in pixels of the "
                        "picture, from the top left. kind_guess is a guess from the paint's shape. Nothing here says "
                        "what a mark means; only the notes do. " + HOW_TO_READ}
    (folder / "notes.json").write_text(json.dumps(notes, indent=1, ensure_ascii=False), encoding="utf-8")

    context = " · ".join(str(v) for v in raw.get("context", {}).values() if v)
    if raw.get("accepted"):                   # Accept was pressed: no marks, nothing to read into the paint
        head = [f"# Accepted: {Path(raw['picture']).name}", "",
                f"Sent {raw['sent']} by {who(marked_by)}. Picture: `{raw['picture']}`"
                + (f" ({context})" if context else "") + ".",
                f"The marker pressed Accept: the picture is fine as it is. Nothing is marked and nothing is asked "
                f"to change. `{raw['clean']}` is the picture as it was accepted."]
        if raw.get("general", "").strip():
            head += ["", f"About the whole picture: {raw['general'].strip()}"]
        (folder / "marks.md").write_text("\n".join(head) + "\n", encoding="utf-8")
        return notes
    head = [f"# Marks on {Path(raw['picture']).name}", "",
            f"Sent {raw['sent']}, marked by {who(marked_by)}. Picture: `{raw['picture']}`"
            + (f" ({context})" if context else "") + ".",
            f"Whole picture: `{raw['clean']}` as it was when marked, `marked.png` with the marks. The line after each "
            "colour is what the marker typed, word for word; what a colour means is only what they say, nothing is "
            "implied by the colour. Where a mark's meaning is not clear from the words and the picture, ask.",
            "", HOW_TO_READ]
    if panes:
        head += ["", f"The picture is a row of {len(panes)}, left to right: "
                 + ", ".join(f"\"{pane['name']}\"" for pane in panes) + ". Each place says which one it is on. Marks on "
                 "different pictures may belong together, so look at `marked.png` as a whole before the crops."]
    if raw.get("general", "").strip():
        head += ["", f"About the whole picture: {raw['general'].strip()}"]
    (folder / "marks.md").write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    return notes


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    done = finish(sys.argv[1])
    count = sum(len(mark["places"]) for mark in done["marks"])
    print(f"{count} marked place{'s' if count != 1 else ''} in {len(done['marks'])} "
          f"colour{'s' if len(done['marks']) != 1 else ''}: {Path(sys.argv[1]) / 'marks.md'}")
