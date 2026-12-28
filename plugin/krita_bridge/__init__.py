"""A Krita plugin: runs Python scripts that a program on this computer hands to Krita.

It is what lets an agent work in Krita by itself: paint with the real brushes, build layers, save pictures.
Whatever can write into the meeting folder (see common.py) can run code inside Krita with this plugin on, as
if it were typed into Krita's own Scripter. So it is a plugin of its own: switch it on only if you want that.

What comes up with Krita:

  the runner    looks for scripts, runs them, answers with what they printed (runner.py)
  a switch      Tools > Scripts > Run scripts sent by agents; unticked, scripts are refused, not run
"""
from krita import Extension, Krita

from . import common, runner


class BridgeExtension(Extension):
    def setup(self):
        try:
            runner.start()
        except Exception:
            common.note_error()

    def createActions(self, window):
        try:
            action = window.createAction(common.APP + "_running", runner.SWITCH, "tools/scripts")
            action.setCheckable(True)
            action.setChecked(not runner.paused())
            action.toggled.connect(lambda on: runner.pause(not on))
            runner.actions.append(action)
        except Exception:
            common.note_error()


app = Krita.instance()
app.addExtension(BridgeExtension(app))
