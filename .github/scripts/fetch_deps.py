#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Function: Download reference assemblies that are not on NuGet
"""Download the reference assemblies MaidLoader needs to compile.

The following assemblies are not published on NuGet; the official DLLs are only
available from GitHub Releases:
- CM3D2.Toolkit.Guest4168Branch.dll        JustAGuest4168/CM3D2.Toolkit (shared)
- COM3D2/COM3D2.CornerMessage.dll          krypto5863/COM3D2.CornerMessage 2.0 (COM3D2 only)
- COM3D2/COM3D2.API.dll                    DeathWeasel1337/COM3D2_Plugins v1.0 (COM3D2 only)
- COM3D25/COM3D2.API.dll                   krypto5863/COM3D2.API 2.4 (COM3D2.5 only)
- COM3D2/COM3D25/COM3D2.ShortStartLoader.dll  InoryS/COM3D2.ShortStartLoader v1.4.1

URLs are pinned and every file is verified against a fixed SHA-256 before use.
The files are written into the target directory and referenced by
`dotnet build -p:DepsDir=<dir>`. CI and local development share this script:
python .github/scripts/fetch_deps.py --output-dir _deps
"""

import argparse
import hashlib
import os
import sys
import time
import urllib.request
import zipfile

# Relative output path -> (download URL, download SHA-256, archive member or None, output DLL SHA-256)
FILES = {
    "COM3D2.Toolkit.Guest4168Branch.dll": (
        "https://github.com/JustAGuest4168/CM3D2.Toolkit/releases/download/"
        "v1.0.3.0-dll/CM3D2.Toolkit.Guest4168Branch.dll",
        "b52da17137fdc014fc708bd7b82bd86649f33ffda940828a679e49d2017653ba",
        None,
        "b52da17137fdc014fc708bd7b82bd86649f33ffda940828a679e49d2017653ba",
    ),
    "COM3D2/COM3D2.CornerMessage.dll": (
        "https://github.com/krypto5863/COM3D2.CornerMessage/releases/download/"
        "2.0/COM3D2.CornerMessage.dll",
        "73919894122b9613f9b129e8212b3007c03695a988d3d7b42cddc4341cf1a159",
        None,
        "73919894122b9613f9b129e8212b3007c03695a988d3d7b42cddc4341cf1a159",
    ),
    # COM3D2 (Unity 5.6 / net35) compiles against DeathWeasel's original COM3D2.API 1.0:
    # its SystemShortcutAPI.AddButton is what MaidLoader calls on 2.0.
    "COM3D2/COM3D2.API.dll": (
        "https://github.com/DeathWeasel1337/COM3D2_Plugins/releases/download/"
        "v3/COM3D2.API.v1.0.zip",
        "a5f00c0d44e78fd24dfb493c2e88c1eafd6f6dd7e845b5159ec27fb17f04fd51",
        "BepInEx/plugins/COM3D2.API.dll",
        "8b2a0f08b5db45503044b341b8fd2908c5a7c812490a4c15e911a78a2117435b",
    ),
    # COM3D2.5 compiles against the maintained COM3D2.API 2.4 (netstandard2.1):
    # it provides COM3D2API.Com3D2Api.PluginGuid and MessageApi.QueueCornerText.
    "COM3D25/COM3D2.API.dll": (
        "https://github.com/krypto5863/COM3D2.API/releases/download/2.4/COM3D2.API.dll",
        "ed97ada6ebb695ef6613cab5655e1b7b7afc878994804415d6e9c67159d9ade2",
        None,
        "ed97ada6ebb695ef6613cab5655e1b7b7afc878994804415d6e9c67159d9ade2",
    ),
    "COM3D2/COM3D2.ShortStartLoader.dll": (
        "https://github.com/InoryS/COM3D2.ShortStartLoader/releases/download/"
        "v1.4.1/COM3D2.ShortStartLoader.Plugin-1.4.1.zip",
        "5189daeee62f37b12c781046976c2553ac5607c4b5832db7bfda8219a963704b",
        "BepInEx/plugins/COM3D2.ShortStartLoader.Plugin/COM3D2.ShortStartLoader.Plugin.dll",
        "46c34eb1e0c32283c1ebff38a0ad9654abfd29108a23b8e4d3610fd97ed476a5",
    ),
    "COM3D25/COM3D2.ShortStartLoader.dll": (
        "https://github.com/InoryS/COM3D2.ShortStartLoader/releases/download/"
        "v1.4.1/COM3D25.ShortStartLoader.Plugin-1.4.1.zip",
        "6d22c195803400699ecd006a2baf424ab1c7edf66f63270a729a3bf83567d3d6",
        "BepInEx/plugins/COM3D25.ShortStartLoader.Plugin/COM3D25.ShortStartLoader.Plugin.dll",
        "27e55b0b55009669e6804ca8a6159d1185117ac2737dbf3fc07fa3f899ebd7f9",
    ),
}


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, dest, attempts=3):
    request = urllib.request.Request(url, headers={"User-Agent": "maidloader-ci"})
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response, open(dest, "wb") as f:
                while True:
                    chunk = response.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            return
        except Exception as error:  # retry any network / HTTP error
            last_error = error
            print(f"download attempt {attempt}/{attempts} failed: {error}", file=sys.stderr)
            if attempt < attempts:
                time.sleep(2 * attempt)
    sys.exit(f"::error::failed to download {url}: {last_error}")


def extract_member(archive_path, member, dest):
    """Extract a member from a zip, tolerating archives that use backslashes as separators."""
    wanted = member.replace("\\", "/")
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.filename.replace("\\", "/") == wanted:
                with archive.open(info) as src, open(dest, "wb") as dst:
                    dst.write(src.read())
                return True
    return False


def fetch(out_dir, relative_path, url, download_sha256, member, file_sha256):
    dest = os.path.join(out_dir, *relative_path.split("/"))
    if os.path.isfile(dest) and sha256_of(dest) == file_sha256:
        print(f"cached {relative_path} (sha256 ok)")
        return

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    temporary = dest + ".download"
    download(url, temporary)

    actual_download = sha256_of(temporary)
    if actual_download != download_sha256:
        os.remove(temporary)
        sys.exit(
            f"::error::sha256 mismatch for {relative_path}: "
            f"expected {download_sha256}, got {actual_download}"
        )

    if member is None:
        os.replace(temporary, dest)
    else:
        # The ShortStartLoader DLLs are renamed to their assembly name
        # (both editions use the CLR assembly name COM3D2.ShortStartLoader).
        try:
            extracted = extract_member(temporary, member, dest)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
        if not extracted:
            sys.exit(f"::error::{member} not found in {url}")

    actual_file = sha256_of(dest)
    if actual_file != file_sha256:
        os.remove(dest)
        sys.exit(
            f"::error::sha256 mismatch for extracted {relative_path}: "
            f"expected {file_sha256}, got {actual_file}"
        )

    print(f"fetched {relative_path} ({os.path.getsize(dest)} bytes, sha256 {actual_file})")


def main():
    parser = argparse.ArgumentParser(description="Fetch non-NuGet reference assemblies")
    parser.add_argument("--output-dir", default="_deps", help="target directory")
    args = parser.parse_args()

    out_dir = os.path.abspath(args.output_dir)
    os.makedirs(out_dir, exist_ok=True)
    for relative_path, entry in FILES.items():
        fetch(out_dir, relative_path, *entry)
    print(f"all reference assemblies are ready in {out_dir}")


if __name__ == "__main__":
    main()
