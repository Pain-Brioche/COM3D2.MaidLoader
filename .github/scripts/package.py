#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Function: Assemble the release zip for one target (COM3D2 / COM3D25)
"""Assemble the release zip for one target.

After extracting into the game root, the layout matches the BepInEx plugin path:

    BepInEx/plugins/<PluginDir>/<Plugin>.dll (+ bundled dependency DLLs)
    BepInEx/plugins/<PluginDir>/README.md
    README.md
"""

import argparse
import os
import sys
import time
import zipfile

# Target definitions
TARGETS = {
    "COM3D2": {
        "plugin_dir": "COM3D2.MaidLoader",
        "plugin_dll": "COM3D2.MaidLoader.dll",
        "build_dir": os.path.join("COM3D2", "net35"),
        "zip_name": "COM3D2.MaidLoader",
    },
    "COM3D25": {
        "plugin_dir": "COM3D25.MaidLoader",
        "plugin_dll": "COM3D25.MaidLoader.dll",
        "build_dir": os.path.join("COM3D25", "net48"),
        "zip_name": "COM3D25.MaidLoader",
    },
}


def zip_date_time(path=None):
    """Timestamp for a zip entry: a file keeps its own modification time,
    a directory gets the packaging time."""
    stamp = os.path.getmtime(path) if path else time.time()
    local = time.localtime(stamp)
    # the zip timestamp cannot represent years before 1980
    if local.tm_year < 1980:
        return (1980, 1, 1, 0, 0, 0)
    return local[:6]


def add_dir(zf, name):
    info = zipfile.ZipInfo(name.rstrip("/") + "/", date_time=zip_date_time())
    info.external_attr = (0o40755 << 16) | 0x10
    info.compress_type = zipfile.ZIP_STORED
    zf.writestr(info, b"")


def add_file(zf, src, arcname):
    info = zipfile.ZipInfo(arcname, date_time=zip_date_time(src))
    info.external_attr = 0o100644 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    with open(src, "rb") as f:
        zf.writestr(info, f.read(), compresslevel=9)


def add_tree(zf, src_dir, arc_prefix, skip=()):
    """Recursively add a directory, sorted for stable output."""
    added = 0
    for root, dirs, files in os.walk(src_dir):
        dirs.sort()
        rel_root = os.path.relpath(root, src_dir).replace(os.sep, "/")
        rel_root = "" if rel_root == "." else rel_root + "/"
        add_dir(zf, arc_prefix + "/" + rel_root)
        for name in sorted(files):
            if name in skip:
                continue
            add_file(zf, os.path.join(root, name), arc_prefix + "/" + rel_root + name)
            added += 1
    return added


def main():
    parser = argparse.ArgumentParser(description="Assemble a release zip")
    parser.add_argument("--target", required=True, choices=sorted(TARGETS))
    parser.add_argument("--version", required=True, help="e.g. 1.5.1")
    parser.add_argument("--build-root", required=True,
                        help="dotnet build output root (COM3D2.MaidLoader/bin/Release)")
    parser.add_argument("--repo-root", default=".", help="repository root")
    parser.add_argument("--output-dir", default="dist", help="output directory")
    args = parser.parse_args()

    target = TARGETS[args.target]
    repo_root = os.path.abspath(args.repo_root)
    build_dir = os.path.join(os.path.abspath(args.build_root), target["build_dir"])
    plugin_dir = target["plugin_dir"]

    if not os.path.isdir(build_dir):
        sys.exit(f"::error::build output not found: {build_dir}")

    dlls = sorted(n for n in os.listdir(build_dir) if n.lower().endswith(".dll"))
    if not dlls:
        sys.exit(f"::error::no dll found in {build_dir}")
    expected_plugin_dll = target["plugin_dll"]
    if expected_plugin_dll not in dlls:
        sys.exit(f"::error::{expected_plugin_dll} not found in {build_dir}, got {dlls}")

    readme_md = os.path.join(repo_root, "README.md")
    if not os.path.isfile(readme_md):
        sys.exit(f"::error::missing file: {readme_md}")

    license_file = os.path.join(repo_root, "LICENSE")

    os.makedirs(os.path.join(repo_root, args.output_dir), exist_ok=True)
    zip_path = os.path.join(
        repo_root, args.output_dir, f"{target['zip_name']}-{args.version}.zip")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        # directory entries
        add_dir(zf, "BepInEx")
        add_dir(zf, "BepInEx/plugins")
        add_dir(zf, f"BepInEx/plugins/{plugin_dir}")

        # plugin and bundled dependencies (e.g. System.Threading.dll on net35)
        for name in dlls:
            add_file(zf, os.path.join(build_dir, name),
                     f"BepInEx/plugins/{plugin_dir}/{name}")

        # documentation and license
        add_file(zf, readme_md, f"BepInEx/plugins/{plugin_dir}/README.md")
        if os.path.isfile(license_file):
            add_file(zf, license_file, f"BepInEx/plugins/{plugin_dir}/LICENSE")

        # one more copy of README at the archive root for reading before extraction
        add_file(zf, readme_md, "README.md")

    # Sanity check: no pdb debug symbols in the release archive
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    bad = [n for n in names if n.lower().endswith(".pdb")]
    if bad:
        sys.exit(f"::error::unexpected entries in {zip_path}: {bad}")

    size = os.path.getsize(zip_path)
    print(f"built {zip_path} ({len(names)} entries, {size} bytes)")
    print("  plugin dlls: " + ", ".join(dlls))


if __name__ == "__main__":
    main()
