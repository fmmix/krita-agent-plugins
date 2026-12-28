"""A plugin's common.py (name, meeting folder, settings), loaded from the plugin's folder so there is one copy.

    from plugin_common import common            the marks plugin's
    from plugin_common import load
    common = load("krita_bridge")               another plugin's
"""
import importlib.util
from pathlib import Path


def load(plugin):
    path = Path(__file__).resolve().parent.parent / "plugin" / plugin / "common.py"
    spec = importlib.util.spec_from_file_location(plugin + "_common", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


common = load("krita_marks")
