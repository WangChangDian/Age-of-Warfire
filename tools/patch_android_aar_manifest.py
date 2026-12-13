#!/usr/bin/env python3
"""Apply the Warfire runtime Android manifest policy to an exported Godot AAR."""

from __future__ import annotations

import os
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

ANDROID = "http://schemas.android.com/apk/res/android"
TOOLS = "http://schemas.android.com/tools"
ElementTree.register_namespace("android", ANDROID)
ElementTree.register_namespace("tools", TOOLS)

ACTIVITY_NAME = "com.godot.game.GodotApp"
POLICY = {
    "excludeFromRecents": "true",
    "supportsPictureInPicture": "false",
    "resizeableActivity": "false",
    "screenOrientation": "sensorLandscape",
    "launchMode": "singleInstancePerTask",
    "exported": "false",
}


def android(name: str) -> str:
    return f"{{{ANDROID}}}{name}"


def tools(name: str) -> str:
    return f"{{{TOOLS}}}{name}"


def patch_manifest(source: bytes) -> bytes:
    root = ElementTree.fromstring(source)
    activity = root.find(f".//activity[@{{{ANDROID}}}name='{ACTIVITY_NAME}']")
    if activity is None:
        raise RuntimeError(f"activity not found: {ACTIVITY_NAME}")
    for key, value in POLICY.items():
        activity.set(android(key), value)
    replace_names = {
        item.strip()
        for item in activity.get(tools("replace"), "").split(",")
        if item.strip()
    }
    replace_names.update(f"android:{key}" for key in POLICY)
    activity.set(tools("replace"), ",".join(sorted(replace_names)))
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def patch_aar(path: Path) -> None:
    if not path.is_file():
        raise FileNotFoundError(path)
    with zipfile.ZipFile(path, "r") as archive:
        manifest = archive.read("AndroidManifest.xml")
        patched = patch_manifest(manifest)
        entries = [(info, archive.read(info.filename)) for info in archive.infolist()]

    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        with zipfile.ZipFile(temp_path, "w") as archive:
            for info, data in entries:
                if info.filename == "AndroidManifest.xml":
                    data = patched
                archive.writestr(info, data)
        temp_path.replace(path)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    print(f"PATCHED ANDROID AAR MANIFEST: {path}")


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} <warfire.aar>", file=sys.stderr)
        return 2
    patch_aar(Path(sys.argv[1]).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
