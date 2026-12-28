"""Runs inside Krita: paints a stroke list (strokes.jsonl, as strokes.py writes it) into one new document.

paint.py loads this file through the script bridge and then calls step() again and again, so the list is
painted in short batches and Krita can breathe in between. Nothing here is run from outside Krita.
"""
from pathlib import Path
import json
import time

from krita import Krita, ManagedColor

try:
    from PyQt5.QtCore import QPoint, QRectF
    from PyQt5.QtGui import QColor, QPainterPath
except ImportError:
    from PyQt6.QtCore import QPoint, QRectF
    from PyQt6.QtGui import QColor, QPainterPath


class Easel:
    def __init__(self, path, title):
        self.app = Krita.instance()
        if self.app.activeWindow() is None:
            raise RuntimeError("Krita has no window yet")
        self.presets = self.app.resources("preset")
        self.read(path)
        spec = self.rows[0]
        assert spec["op"] == "document"
        self.w, self.h = spec["width"], spec["height"]
        self.doc = self.app.createDocument(self.w, self.h, title, "RGBA", spec.get("depth", "U8"),
                                           spec.get("profile", ""), 120.0)
        self.doc.setBatchmode(True)             # no dialogs from this document while it is painted
        self.doc.setAutosave(False)
        self.view = self.app.activeWindow().addView(self.doc)
        self.view.setVisible()
        self.doc.waitForDone()
        self.node = self.doc.rootNode().childNodes()[0]
        self.layers = {}
        self.at = 1                             # the next row of the list
        self.n = 0                              # the last mark painted
        self.brush = None
        self.ink = None
        self.saved = None

    def read(self, path):
        self.rows = [json.loads(s) for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]

    def check(self):
        if self.app.activeDocument() != self.doc or self.app.activeWindow().activeView() != self.view:
            raise RuntimeError("The painting must stay the document in front in Krita while it is painted: the "
                               "brush belongs to the view in front. Another document was brought forward. "
                               "Nothing else was touched.")

    def ready(self):
        """Remember the person's brush, and say what is missing before any paint."""
        self.check()
        v = self.view
        self.saved = (v.currentBrushPreset(), v.brushSize(), v.paintingOpacity(), v.paintingFlow(),
                      v.foregroundColor(), v.eraserMode(), v.globalAlphaLock(), v.disablePressure(),
                      v.currentBlendingMode(), v.brushRotation())
        missing = sorted({r["brush"] for r in self.rows if "brush" in r} - set(self.presets))
        if missing:
            raise RuntimeError("Brushes not in this Krita: %s" % missing)
        print(self.doc.name(), self.doc.colorDepth(), self.doc.colorProfile())

    def restore(self):
        if self.saved:
            v = self.view
            for fn, x in zip((v.setCurrentBrushPreset, v.setBrushSize, v.setPaintingOpacity, v.setPaintingFlow,
                              v.setForeGroundColor, v.setEraserMode, v.setGlobalAlphaLock, v.setDisablePressure,
                              v.setCurrentBlendingMode, v.setBrushRotation), self.saved):
                fn(x)
            self.brush = self.ink = None

    def apply(self, r):
        op = r["op"]
        if op == "layer":
            if self.at == 1:
                self.node.setName(r["layer"])
            else:
                self.node = self.doc.createNode(r["layer"], "paintlayer")
                root = self.doc.rootNode()
                below = next((node for node in root.childNodes() if node.name() == r.get("above")), None)
                assert below or "above" not in r
                root.addChildNode(self.node, below)
            self.doc.setActiveNode(self.node)
            self.doc.waitForDone()
            self.layers[r["layer"]] = self.node
            self.brush = None
            return
        if self.node.name() != r["layer"]:
            self.node = self.layers[r["layer"]]
            self.doc.setActiveNode(self.node)
            self.doc.waitForDone()
        if op == "settings":
            self.node.setBlendingMode(r["mode"])
            self.node.setOpacity(r["opacity"])
            self.node.setInheritAlpha(r["inherit"])
            return
        v = self.view
        name = r["brush"]
        if self.brush != name:
            v.setCurrentBrushPreset(self.presets[name])
            v.setEraserMode(False)
            v.setGlobalAlphaLock(False)
            v.setDisablePressure(False)
            v.setCurrentBlendingMode("normal")
            v.setBrushRotation(0)
            self.brush = name
            self.ink = None
        if self.ink != r["color"]:
            v.setForeGroundColor(ManagedColor.fromQColor(QColor(r["color"]), v.canvas()))
            self.ink = r["color"]
        v.setBrushSize(r["size"])
        v.setPaintingOpacity(r["opacity"])
        v.setPaintingFlow(r["flow"])
        pts = r["points"]
        if op == "line":
            a, b = pts
            self.node.paintLine(QPoint(*a[:2]), QPoint(*b[:2]), a[2], b[2])
        elif op == "ground":
            self.node.paintRectangle(QRectF(0, 0, self.w, self.h), "None", "ForegroundColor")
        else:
            assert op == "curve", op
            path = QPainterPath()
            path.moveTo(*pts[0][:2])
            for seg in pts[1:]:
                if len(seg) == 7:
                    path.cubicTo(*seg[:6])
                else:
                    path.lineTo(*seg[:2])
            self.node.paintPath(path, "ForegroundColor", "None")
        self.n += 1
        assert self.n == r["n"], (self.n, r["n"])

    def snap(self, filename):
        self.doc.waitForDone()
        self.doc.refreshProjection()
        self.doc.waitForDone()
        image = self.doc.projection(0, 0, self.w, self.h)
        if not image.save(str(filename), "PNG"):
            raise IOError(str(filename))

    def step(self, limit, shots, budget=2.0):
        """Paint on until mark `limit` or until `budget` seconds have passed. shots: {mark number: file}.
        Prints the mark reached, the next row and the seconds taken."""
        self.check()
        begin = time.monotonic()
        while self.at < len(self.rows) and self.n < limit:
            r = self.rows[self.at]
            self.apply(r)
            self.at += 1
            if "n" in r and self.n in shots:
                self.snap(shots[self.n])
            if time.monotonic() - begin >= budget:
                break
        print(self.n, self.at, round(time.monotonic() - begin, 3))

    def save(self, path):
        """Save the painting as a Krita file and leave it open, with the person's brush put back."""
        self.doc.waitForDone()
        assert not Path(path).exists(), path
        if not self.doc.saveAs(str(path)):
            raise IOError(str(path))
        self.doc.waitForDone()
        self.restore()
        self.doc.setBatchmode(False)
        print(self.doc.fileName(), self.n)

    def close(self):
        try:
            self.restore()
        except Exception:
            pass
        self.doc.waitForDone()
        self.doc.setModified(False)
        self.doc.close()
