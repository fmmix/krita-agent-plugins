"""The panel in Krita: paint marks on a picture and send them.

  open_picture(path, companions, context)   a new Krita document with the picture as a locked layer; companion
                                            pictures (a photograph, another render ...) as hidden layers to flip
                                            to. The picture's file is never opened for writing.
               beside=True                  the other pictures are put in a row to the left of the picture
                                            instead, all at its height, so several can be marked in one view
               panes=[names]                the picture already is such a row of equal columns, with these names
  a colour button                           makes that colour's mark layer the one being painted on and sets
                                            the brush colour; the line beside it is the note for that colour.
                                            Any other paint layer named "mark <words>" is sent too, with the
                                            words as its note, for people who would rather work in the layer list.
  Accept                                    writes a hand-over without marks that says the picture is accepted
  Send                                      writes a new hand-over folder: the picture as it was marked, one
                                            picture per painted mark layer, and the notes as typed
                                            (notes_raw.json). Crops, masks and marks.md are made later, by
                                            whoever reads the hand-over (the command line's finish step), so
                                            Krita needs nothing but itself.

Nothing here decides what a mark means. Which picture a mark is on, where, and the person's own words are
passed on; whether a colour is a fault, a wish, a thing to keep or a traced form is up to them.

What a document is marking is kept in the document itself (an annotation), so it survives a reload.
"""
import json
import os
import time

from krita import Krita, ManagedColor

try:
    from PyQt5.QtCore import QByteArray, Qt
    from PyQt5.QtGui import QColor, QImage, QPainter
    from PyQt5.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                                 QSizePolicy, QVBoxLayout, QWidget)
except ImportError:
    from PyQt6.QtCore import QByteArray, Qt
    from PyQt6.QtGui import QColor, QImage, QPainter
    from PyQt6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                                 QSizePolicy, QVBoxLayout, QWidget)

from . import common, state

KEY = common.APP            # the annotation a marked document carries
BASE = "picture"
MARK = "mark "              # a paint layer whose name starts like this is a mark layer
GAP = 8                     # dark pixels between two pictures of a row
MARK_OPACITY = 178          # the mark layers are 70 % see-through on screen; what is sent stays solid
PICTURES = "Pictures (*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp)"
ARGB = QImage.Format.Format_ARGB32
PAINTED = bytes(1 if value > common.FAINT else 0 for value in range(256))

app = Krita.instance()


# ---------------------------------------------------------------- what a document is marking

def read_state(doc):
    if doc is None:
        return None
    try:
        raw = bytes(doc.annotation(KEY))
        if raw:
            return json.loads(raw.decode("utf-8"))
    except Exception:
        pass
    return state.memory.get(doc.name())


def write_state(doc, about):
    state.memory[doc.name()] = about
    try:
        doc.setAnnotation(KEY, common.TITLE, QByteArray(json.dumps(about).encode("utf-8")))
    except Exception:
        pass


def child(doc, name):
    for node in doc.rootNode().childNodes():
        if node.name() == name:
            return node
    return None


def add_on_top(doc, node):
    kids = doc.rootNode().childNodes()
    doc.rootNode().addChildNode(node, kids[-1] if kids else None)


def image_layer(doc, name, img, visible):
    """A locked paint layer holding img, which must be ARGB32 and the size of the document."""
    node = doc.createNode(name, "paintlayer")
    bits = img.bits()
    bits.setsize(img.sizeInBytes())
    node.setPixelData(QByteArray(bytes(bits)), 0, 0, img.width(), img.height())
    add_on_top(doc, node)
    node.setVisible(visible)
    node.setLocked(True)
    return node


def layer_picture(node, w, h):
    """What a layer holds, as a picture; the bytes are returned too, because the picture only borrows them."""
    data = bytes(node.pixelData(0, 0, w, h))
    return QImage(data, w, h, ARGB), data


def fitted(path, w, h):
    """A picture of another shape, scaled to fit the document and centred, for flipping to only."""
    src = QImage(path)
    if src.isNull():
        raise ValueError("cannot read " + path)
    same = (src.width(), src.height()) == (w, h)
    if same:
        return src.convertToFormat(ARGB), True
    canvas = QImage(w, h, ARGB)
    canvas.fill(0)
    scaled = src.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    painter = QPainter(canvas)
    painter.drawImage((w - scaled.width()) // 2, (h - scaled.height()) // 2, scaled)
    painter.end()
    return canvas, False


def in_a_row(others, path, img, name):
    """The other pictures and then the picture, left to right on one canvas. The picture keeps its pixels; the
    others are scaled to its height. Returns the canvas and one pane per picture."""
    h = img.height()
    row = []
    for other_name, other in others.items():
        other = os.path.abspath(other)
        picture = QImage(other)
        if picture.isNull():
            raise ValueError("cannot read " + other)
        row.append((other_name, other, picture.scaledToHeight(h, Qt.TransformationMode.SmoothTransformation),
                    h / picture.height()))
    row.append((name, path, img, 1.0))
    canvas = QImage(sum(r[2].width() for r in row) + GAP * (len(row) - 1), h, ARGB)
    canvas.fill(QColor(20, 20, 20))
    painter = QPainter(canvas)
    panes, x = [], 0
    for pane_name, source, picture, scale in row:
        painter.drawImage(x, 0, picture)
        panes.append({"name": pane_name, "path": source, "box": [x, 0, x + picture.width(), h], "scale": scale})
        x += picture.width() + GAP
    painter.end()
    return canvas, panes


def open_picture(path, companions=None, context=None, beside=False, panes=None, name=BASE):
    """Open a picture for marking. companions: {"photo": path, ...}, layers to flip to, or with beside=True
    pictures in a row to its left. panes: names, when the picture already is a row of equal columns.
    context: free fields a caller wants to see again in the hand-over. name: what the picture itself is called
    there."""
    path = os.path.abspath(path)
    img = QImage(path)
    if img.isNull():
        raise ValueError("cannot read " + path)
    window = app.activeWindow()
    if window is None:
        raise RuntimeError("Krita has no window yet")
    img = img.convertToFormat(ARGB)
    for layer in (companions or {}):
        if layer == BASE or layer == name or layer.startswith(MARK):
            raise ValueError(f"a companion cannot be called {layer!r}")
    composed = bool(beside and companions)
    if composed:
        img, panes = in_a_row(companions, path, img, name)
        companions = None
    elif panes:
        step = img.width() / len(panes)
        panes = [{"name": pane, "path": path, "box": [round(i * step), 0, round((i + 1) * step), img.height()],
                  "scale": 1.0} for i, pane in enumerate(panes)]
    w, h = img.width(), img.height()
    stem = os.path.splitext(os.path.basename(path))[0]
    doc = app.createDocument(w, h, "marks - " + stem, "RGBA", "U8", "", 72.0)
    before = list(doc.rootNode().childNodes())
    image_layer(doc, BASE, img, True)
    shown = {}
    for layer, other in (companions or {}).items():
        other = os.path.abspath(other)
        picture, same = fitted(other, w, h)
        image_layer(doc, layer, picture, False)
        shown[layer] = {"path": other, "same_size": same}
    for node in before:                      # the empty layer a new document starts with
        node.remove()
    about = {"picture": path, "name": name, "size": [w, h], "companions": shown, "context": context or {},
             "panes": panes or [], "composed": composed, "notes": {}, "general": "", "showing": BASE}
    write_state(doc, about)
    window.addView(doc)
    doc.refreshProjection()
    doc.setModified(False)
    for docker in state.dockers:
        if not docker.isVisible():           # a new docker starts hidden; it is also under Settings > Dockers
            docker.setVisible(True)
        if docker.panel is not None:
            docker.panel.show_document(doc)
    return doc.name()


def add_flip(doc, about, path):
    """Another picture as a layer to flip to, under the marks. Returns the layer's name."""
    name = os.path.splitext(os.path.basename(path))[0]
    if name == BASE or name in about["companions"] or name.startswith(MARK):
        raise ValueError("A layer of that name is already there.")
    picture, same = fitted(path, *about["size"])
    below = child(doc, list(about["companions"])[-1] if about["companions"] else BASE)
    node = image_layer(doc, name, picture, False)
    if below is not None:                     # it was added on top; its place is above the other pictures
        doc.rootNode().removeChildNode(node)
        doc.rootNode().addChildNode(node, below)
    about["companions"][name] = {"path": os.path.abspath(path), "same_size": same}
    write_state(doc, about)
    return name


# ---------------------------------------------------------------- the send

def painted_layers(doc, about, pixels=True):
    """The mark layers that hold paint, bottom to top. With pixels, each comes with its picture and only when
    enough of it is painted to be a mark; without, a layer counts as soon as it holds anything at all."""
    w, h = about["size"]
    colours, _ = common.settings()
    known, taken, found = colours["colours"], set(), []
    for node in doc.rootNode().childNodes():
        label = node.name()[len(MARK):].strip() if node.name().startswith(MARK) else ""
        if not label or node.type() != "paintlayer" or node.bounds().isEmpty():
            continue
        entry = {"label": label, "node": node}
        if pixels:
            picture, data = layer_picture(node, w, h)
            if data[3::4].translate(PAINTED).count(1) < common.SPECK:       # every fourth byte is how solid
                continue
            entry.update({"picture": picture, "data": data})
        if label in known:                    # one of the panel's colours: its note is the line beside it
            entry.update({"note": about["notes"].get(label, ""), "rgb": list(known[label])})
        else:                                 # a layer the person named themselves: the name is the note
            entry.update({"note": label, "rgb": None})
        key = common.slug(label)
        while key in taken:
            key += "_"
        taken.add(key)
        entry["key"] = key
        found.append(entry)
    return found


def save(picture, folder, name):
    if not picture.save(os.path.join(folder, name), None, 95 if name.endswith(".jpg") else -1):
        raise OSError("could not write " + os.path.join(folder, name))


def write_send(doc, about, accepted=False):
    """The raw hand-over: the picture as it was marked, one picture per painted mark layer, the pictures that
    could be flipped to, and the notes as typed. Returns the folder and the layers sent.
    accepted: the hand-over says the picture is fine as it is. It carries no marks, so there must be none."""
    w, h = about["size"]
    source = about["picture"]
    found = painted_layers(doc, about)
    if accepted and found:
        raise ValueError("There are marks on the picture. Send sends them; to accept, remove them first.")
    if not found and not accepted:
        return None, []
    chosen, _ = common.settings()
    folder = common.handover_folder(source, chosen["handovers"])
    os.makedirs(folder)
    # everything is written from the layers, not copied from the files: a file may have been rendered anew since
    photo = os.path.splitext(source)[1].lower() in (".jpg", ".jpeg") and not about.get("composed")
    clean = "clean.jpg" if photo else "clean.png"
    picture, _data = layer_picture(child(doc, BASE), w, h)
    save(picture, folder, clean)
    companions = {}
    for name, entry in about["companions"].items():
        entry = dict(entry)
        node = child(doc, name)
        if entry.get("same_size") and node is not None:
            entry["file"] = f"flip_{common.slug(name)}.png"
            picture, _data = layer_picture(node, w, h)
            save(picture, folder, entry["file"])
        companions[name] = entry
    layers = []
    for layer in found:
        name = f"layer_{layer['key']}.png"
        save(layer["picture"], folder, name)
        layers.append({"colour": layer["key"], "rgb": layer["rgb"], "file": name, "note": layer["note"],
                       "opacity": layer["node"].opacity() / 255.0})
    sent = time.strftime("%Y-%m-%d %H:%M:%S")
    raw = {"format": common.FORMAT, "tool": f"{common.APP} {common.VERSION}",
           "marked_by": {"kind": "person", "name": chosen["marked_by"]},
           "picture": source, "name": about.get("name", BASE), "clean": clean, "sent": sent, "size": [w, h],
           "context": about["context"], "companions": companions, "panes": about.get("panes", []),
           "general": about["general"], "layers": layers}
    record = {"folder": folder, "sent": sent, "picture": source, "layers": [layer["colour"] for layer in layers]}
    if accepted:
        raw["accepted"] = record["accepted"] = True
    common.write_json(os.path.join(folder, "notes_raw.json"), raw)
    common.log_sent(record)
    return folder, layers


# ---------------------------------------------------------------- the panel

class Panel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.loading = False
        self.shown = None
        chosen, problem = common.settings()
        self.colours = chosen["colours"]
        box = QVBoxLayout(self)
        box.setContentsMargins(8, 8, 8, 8)
        box.setSpacing(6)

        self.title = QLabel("No picture open for marking")
        self.title.setWordWrap(True)
        box.addWidget(self.title)

        top = QHBoxLayout()
        opener = QPushButton("Open picture...")
        opener.clicked.connect(self.choose)
        top.addWidget(opener)
        self.adder = QPushButton("Add to flip...")
        self.adder.setToolTip("Add another picture as a layer to flip to")
        self.adder.clicked.connect(self.choose_flip)
        top.addWidget(self.adder)
        top.addStretch(1)
        box.addLayout(top)

        self.flips = QHBoxLayout()
        self.flips.setSpacing(4)
        box.addLayout(self.flips)

        self.swatches, self.lines = {}, {}
        for colour in self.colours:
            row = QHBoxLayout()
            swatch = QPushButton(colour)
            swatch.setFixedWidth(76)
            swatch.setToolTip("Paint with " + colour)
            swatch.clicked.connect(lambda _=False, c=colour: self.pick(c))
            self.swatches[colour] = swatch
            line = QLineEdit()
            line.setPlaceholderText("what this colour marks")
            line.textEdited.connect(lambda text, c=colour: self.note(c, text))
            self.lines[colour] = line
            row.addWidget(swatch)
            row.addWidget(line, 1)
            box.addLayout(row)
        self.paint_swatches(None)

        self.general = QPlainTextEdit()
        self.general.setPlaceholderText("about the whole picture, or how the marks belong together (optional)")
        self.general.setFixedHeight(64)
        self.general.textChanged.connect(lambda: self.note(None, self.general.toPlainText()))
        box.addWidget(self.general)

        ends = QHBoxLayout()
        self.sender = QPushButton("Send")
        self.sender.setToolTip("Send the marks and the lines beside them")
        self.sender.clicked.connect(self.send)
        ends.addWidget(self.sender, 3)
        self.accepter = QPushButton("Accept")
        self.accepter.setToolTip("Nothing to change: say that the picture is accepted. Sends no marks.")
        self.accepter.clicked.connect(self.accept_picture)
        ends.addWidget(self.accepter, 1)
        box.addLayout(ends)

        self.status = QLabel(problem or "")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        box.addWidget(self.status)
        box.addStretch(1)
        self.show_document()

    # -- drawing the panel for the document in front

    def paint_swatches(self, active):
        for colour, (r, g, b) in self.colours.items():
            dark = (r * 299 + g * 587 + b * 114) / 1000 < 140
            edge = "3px solid white" if colour == active else "1px solid #222"
            self.swatches[colour].setStyleSheet(
                f"background: rgb({r},{g},{b}); color: {'white' if dark else 'black'}; border: {edge};"
                " padding: 3px; font-weight: bold;")

    def show_document(self, doc=None):
        doc = doc or app.activeDocument()
        about = read_state(doc)
        name = doc.name() if doc is not None else None
        if name != self.shown:               # another document: the last message is no longer about it
            if self.shown is not None:
                self.status.setText("")
            self.shown = name
        self.loading = True
        while self.flips.count():
            item = self.flips.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        on = about is not None
        for colour in self.colours:
            self.lines[colour].setEnabled(on)
            self.swatches[colour].setEnabled(on)
            self.lines[colour].setText(about["notes"].get(colour, "") if on else "")
        self.general.setEnabled(on)
        self.general.setPlainText(about["general"] if on else "")
        self.sender.setEnabled(on)
        self.accepter.setEnabled(on)
        self.adder.setEnabled(on and not about.get("panes"))
        if on:
            where = " · ".join(str(v) for v in about["context"].values() if v)
            name = os.path.basename(about["picture"])
            if about.get("panes"):
                name += "<br>" + " | ".join(pane["name"] for pane in about["panes"])
            self.title.setText(f"<b>{where}</b><br>{name}" if where else f"<b>{name}</b>")
            self.title.setToolTip(about["picture"])
            for name in ([BASE] + list(about["companions"]) if about["companions"] else []):
                button = QPushButton(about.get("name", BASE) if name == BASE else name)
                button.setCheckable(True)
                button.setChecked(name == about.get("showing", BASE))
                button.clicked.connect(lambda _=False, n=name: self.flip(n))
                self.flips.addWidget(button)
            self.flips.addStretch(1)
            active = doc.activeNode().name() if doc.activeNode() is not None else ""
            self.paint_swatches(active[len(MARK):] if active.startswith(MARK) else None)
        else:
            self.title.setText("No picture open for marking")
            self.title.setToolTip("")
            self.paint_swatches(None)
        self.loading = False

    # -- what the buttons do

    def current(self):
        doc = app.activeDocument()
        about = read_state(doc)
        if about is None:
            self.status.setText("Open a picture for marking first.")
        return doc, about

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Picture to mark", "", PICTURES)
        if path:
            try:
                open_picture(path)
                self.status.setText("")
            except Exception as error:
                self.status.setText(str(error))

    def choose_flip(self):
        doc, about = self.current()
        if about is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Picture to flip to", os.path.dirname(about["picture"]), PICTURES)
        if not path:
            return
        try:
            add_flip(doc, about, path)
        except Exception as error:
            self.status.setText(str(error))
            return
        self.show_document(doc)

    def flip(self, name):
        doc, about = self.current()
        if about is None:
            return
        for layer in [BASE] + list(about["companions"]):
            node = child(doc, layer)
            if node is not None:
                node.setVisible(layer == name)
        about["showing"] = name
        write_state(doc, about)
        doc.refreshProjection()
        self.show_document(doc)

    def pick(self, colour):
        doc, about = self.current()
        if about is None:
            return
        node = child(doc, MARK + colour)
        if node is None:
            node = doc.createNode(MARK + colour, "paintlayer")
            node.setOpacity(MARK_OPACITY)
            add_on_top(doc, node)
        doc.setActiveNode(node)
        r, g, b = self.colours[colour]
        paint = ManagedColor("RGBA", "U8", "")
        paint.setComponents([b / 255.0, g / 255.0, r / 255.0, 1.0])     # Krita keeps 8-bit colours as B, G, R, A
        window = app.activeWindow()
        if window is not None and window.activeView() is not None:
            window.activeView().setForeGroundColor(paint)
        eraser = app.action("erase_action")
        if eraser is not None and eraser.isChecked():
            eraser.trigger()
        self.paint_swatches(colour)
        self.status.setText(f"Painting {colour}.")

    def note(self, colour, text):
        if self.loading:
            return
        doc = app.activeDocument()
        about = read_state(doc)
        if about is None:
            return
        if colour is None:
            about["general"] = text
        else:
            about["notes"][colour] = text
        write_state(doc, about)

    def send(self):
        doc, about = self.current()
        if about is None:
            return
        try:
            folder, layers = write_send(doc, about)
        except Exception as error:
            common.note_error()
            self.status.setText(f"Not sent: {error}\nIf the picture's folder cannot be written to, name another "
                                f"place as \"handovers\" in {common.place('settings.json')}.")
            return
        if not layers:
            self.status.setText("Nothing is painted yet, so nothing was sent.")
            return
        doc.setModified(False)
        names = ", ".join(layer["colour"] for layer in layers)
        self.status.setText(f"Sent at {time.strftime('%H:%M:%S')}: {len(layers)} mark layer{'s' if len(layers) != 1 else ''} "
                            f"({names}).\n{folder}\nThe crops and marks.md are made when the hand-over is read.")

    def accept_picture(self):
        doc, about = self.current()
        if about is None:
            return
        try:
            folder, _layers = write_send(doc, about, accepted=True)
        except ValueError as error:           # there is paint: the person has to say which of the two they mean
            self.status.setText(str(error))
            return
        except Exception as error:
            common.note_error()
            self.status.setText(f"Not sent: {error}")
            return
        doc.setModified(False)
        self.status.setText(f"Accepted at {time.strftime('%H:%M:%S')}: sent without marks.\n{folder}")
