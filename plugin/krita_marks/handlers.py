"""The requests the plugin answers, by name. Each takes the request (a dict) and returns a dict.

    status    is Krita up, has it a window, which documents are being marked
    open      open a picture for marking, in a new unsaved document
    reload    read the settings and the panel's code again, without restarting Krita
"""
import importlib
import os
import sys

from krita import Krita

from . import common, panel, state


def text(request, key, default=None):
    value = request.get(key, default)
    if value is not None and not isinstance(value, str):
        raise ValueError(f'"{key}" has to be text')
    return value


def picture_file(path, what):
    if not isinstance(path, str) or not os.path.isfile(path):
        raise ValueError(f"{what}: no such file: {path!r}")
    return os.path.abspath(path)


def status(request):
    app = Krita.instance()
    marking = []
    for doc in app.documents():
        about = panel.read_state(doc)
        if about is not None:
            marking.append({"document": doc.name(), "picture": about["picture"],
                            "painted": [layer["label"] for layer in panel.painted_layers(doc, about, pixels=False)]})
    _, problem = common.settings()
    return {"name": common.APP, "version": common.VERSION, "krita": app.version(),
            "window": app.activeWindow() is not None, "marking": marking,
            "home": common.home(), "settings_problem": problem}


def open_(request):
    picture = picture_file(request.get("picture"), "picture")
    companions = request.get("companions") or {}
    if not isinstance(companions, dict):
        raise ValueError('"companions" has to be {name: picture, ...}')
    companions = {str(name): picture_file(path, f"companion {name}") for name, path in companions.items()}
    panes = request.get("panes") or None
    if panes is not None and not (isinstance(panes, list) and all(isinstance(pane, str) and pane for pane in panes)):
        raise ValueError('"panes" has to be a list of names')
    context = request.get("context") or {}
    if not isinstance(context, dict):
        raise ValueError('"context" has to be {field: words, ...}')
    context = {str(field): str(words) for field, words in context.items()}
    name = panel.open_picture(picture, companions, context, beside=bool(request.get("beside")), panes=panes,
                              name=text(request, "name") or panel.BASE)
    return {"document": name}


def reload(request):
    importlib.reload(common)
    importlib.reload(panel)
    importlib.reload(sys.modules[__name__])
    for docker in state.dockers:
        docker.build()
    _, problem = common.settings()
    return {"panels": len(state.dockers), "settings_problem": problem}


HANDLERS = {"status": status, "open": open_, "reload": reload}
