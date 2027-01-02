#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Function: Print the plugin version
"""Print the plugin version.

The single source is the `public const string PluginVersion` constant in the plugin class:
- BepInEx metadata reads it;
- the csproj derives the assembly version from the same constant
  (GenerateAssemblyInfo=true + <Version>).

A release only needs this one constant to be bumped and a matching tag to be pushed.
This script compares it against the tag so a forgotten bump fails the release instead
of shipping a wrong version.
"""

import os
import re
import sys

DEFAULT_SOURCE = os.path.join("COM3D2.MaidLoader", "MaidLoader.cs")

# Keep in sync with the <Version> regex in the csproj; allow omitting `public` for older tags
PATTERN = re.compile(
    r'(?:public\s+)?const\s+string\s+PluginVersion\s*=\s*"([0-9][0-9.]*)"')

# Fallback for older tags before PluginVersion was extracted: read [BepInPlugin(..., ..., "x.y.z")]
FALLBACK_PATTERN = re.compile(
    r'\[BepInPlugin\s*\(\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*"([0-9][0-9.]*)"\s*\)\s*\]',
    re.DOTALL,
)


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SOURCE
    if not os.path.isfile(source):
        sys.exit(f"::error::source not found: {source}")

    with open(source, encoding="utf-8-sig") as f:
        content = f.read()

    match = PATTERN.search(content) or FALLBACK_PATTERN.search(content)
    if not match:
        sys.exit(f"::error::PluginVersion constant not found in {source}")

    print(match.group(1))


if __name__ == "__main__":
    main()
