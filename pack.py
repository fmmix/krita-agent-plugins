"""Make the zips that Krita installs: Tools > Scripts > Import Python Plugin from File...

    python pack.py                      one zip per plugin, beside this file: krita_marks.zip, krita_bridge.zip
    python pack.py PLUGIN [OUT.zip]     one of them, to where you say

Each plugin gets a zip of its own, so installing one does not bring the other. A zip holds the plugin's
.desktop file and its folder. Krita's importer looks for the folder by its own entry in the zip, so the
folders are written as entries too.
"""
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGINS = HERE / "plugin"


def plugins():
    return sorted(path.stem for path in PLUGINS.glob("*.desktop") if (PLUGINS / path.stem).is_dir())


def pack(plugin, out):
    """Write one plugin's zip. Returns the names in it."""
    folder = PLUGINS / plugin
    if not folder.is_dir() or not (PLUGINS / (plugin + ".desktop")).is_file():
        raise SystemExit(f"no such plugin: {plugin}; there are {', '.join(plugins())}")
    names = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(plugin + "/", "")
        names.append(plugin)
        for path in sorted(folder.rglob("*")):
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            name = path.relative_to(PLUGINS).as_posix()
            if path.is_dir():
                archive.writestr(name + "/", "")
            else:
                archive.write(path, name)
            names.append(name)
        archive.write(PLUGINS / (plugin + ".desktop"), plugin + ".desktop")
        names.append(plugin + ".desktop")
    return names


if __name__ == "__main__":
    wanted = [sys.argv[1]] if len(sys.argv) > 1 else plugins()
    for plugin in wanted:
        target = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / (plugin + ".zip")
        for entry in pack(plugin, target):
            print(" ", entry)
        print(target)
