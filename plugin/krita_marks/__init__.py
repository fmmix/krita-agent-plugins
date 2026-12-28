"""A Krita plugin: paint marks on a picture, type a line per colour, press Send.

What comes up with Krita:

  the panel    a docker (Settings > Dockers), built by panel.py
  the inbox    answers the command line's requests: open a picture, status, reload (inbox.py, handlers.py)

Nothing here runs code it is sent, and nothing starts another program.
"""
from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, Extension, Krita

from . import common, handlers, inbox, panel, state


class MarksDocker(DockWidget):
    """A shell: the panel inside it can be built again while Krita runs (the reload request)."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(common.TITLE)
        self.panel = None
        state.dockers.append(self)
        self.build()

    def build(self):
        try:
            old, self.panel = self.panel, panel.Panel(self)
            self.setWidget(self.panel)
            if old is not None:
                old.deleteLater()
        except Exception:
            common.note_error()

    def canvasChanged(self, canvas):
        if self.panel is not None:
            try:
                self.panel.show_document()
            except Exception:
                common.note_error()


class MarksExtension(Extension):
    def setup(self):
        try:
            inbox.start()
        except Exception:
            common.note_error()

    def createActions(self, window):
        pass


app = Krita.instance()
app.addExtension(MarksExtension(app))
app.addDockWidgetFactory(DockWidgetFactory(common.APP, DockWidgetFactoryBase.DockRight, MarksDocker))
