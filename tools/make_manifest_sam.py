#!/usr/bin/env python3
"""Regenerate the Serious Sam validation manifests for Ports Builder.

Streams the verified SD package ZIP (747 MB) entry by entry with zipfile
and hashlib -- never extracts the whole thing to disk -- and rewrites:

    data/manifests/sam_tfe.json   (files under sam3ds/data/)
    data/manifests/sam_tse.json   (files under sam3ds-tse/data/)

It also extracts the two port-owned template config files into
templates/sam/ after verifying each is plain text.

BYO-data rule: the manifests contain only file names, sizes and SHA-256
hashes -- no game data is copied into this project (same pattern as the
Pokemon patch-builder's ROM hashes). The only files extracted are the
port's own hand-written text configs.

Python 3.12, standard library only. Re-runnable: output is deterministic
for a given ZIP (entries are emitted in ZIP order).

Usage:
    python3 tools/make_manifest_sam.py [--zip PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ZIP = (
    PROJECT_ROOT.parent
    / "sam-3ds-port"
    / "builds"
    / "sam3ds-SD-PACKAGE-complete.zip"
)

CHUNK = 1024 * 1024  # 1 MiB streaming chunks

# Port-owned templates: present under both games' data dirs in the ZIP,
# excluded from both manifests, and extracted (once) to templates/sam/.
# Only PersistentSymbols.ini qualifies -- it is the port author's own
# file (the retail file of that name is an empty stub).
# Controls/Controls0.ctl is deliberately NOT here: the controls file
# ships with the retail game, so the builder takes it from the user's
# own install at build time (see pb/games/sam.py "user_files"). It is
# still excluded from the manifests below -- it is a per-user settings
# file, never a hash-checked game file.
TEMPLATE_FILES = {
    "Scripts/PersistentSymbols.ini": "PersistentSymbols.ini",
}
MANIFEST_EXCLUDES = {"Controls/Controls0.ctl"}

# User mods shipped in the TSE folder of the package, not retail data.
# Excluded from the TSE manifest and not mentioned anywhere in it.
TSE_EXTRA_EXCLUDES = {"Warped3.gro", "Warped3Levels.gro"}

# Known .gro archives, keyed by file name.
GRO_WHAT = {
    "1_00c.gro": "main game archive",
    "SE1_00.gro": "main game archive",
    "1_00_music.gro": "music archive",
    "SE1_00_Music.gro": "music archive",
    "1_00c_Logo.gro": "logo archive",
    "SE1_00_Logo.gro": "logo archive",
    "1_00c_scripts.gro": "scripts archive",
    "1_04_patch.gro": "patch archive",
    "1_07_tools.gro": "tools archive",
    "SE1_00_Extra.gro": "extra content archive",
    "SE1_00_ExtraTools.gro": "extra tools archive",
    "SE1_00_Levels.gro": "levels archive",
}


def humanize(stem: str) -> str:
    """Turn a level stem like '01_Hatshepsut' / 'AlleyOfSphinxes' into words."""
    stem = re.sub(r"^\d+_", "", stem)  # drop leading level number
    stem = stem.replace("_", " ")
    stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)  # camelCase -> words
    stem = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", stem)
    return stem.strip() or stem


def describe(src: str) -> str:
    """Short plain-English description for a manifest entry, from its name."""
    parts = Path(src).parts
    name = parts[-1]

    if name in GRO_WHAT:
        return GRO_WHAT[name]
    if name.endswith(".gro"):
        return "game archive"

    if "Levels" in parts:
        deathmatch = "Deathmatch" in parts
        prefix = "deathmatch level" if deathmatch else "level"
        if name.endswith("Tbn.tex"):
            return f"{prefix} thumbnail: {humanize(name[: -len('Tbn.tex')])}"
        if name.endswith(".wld"):
            return f"{prefix}: {humanize(name[: -len('.wld')])}"
        if name.endswith(".vis"):
            return f"level visibility data: {humanize(name[: -len('.vis')])}"
        if name.endswith(".tex"):
            return f"level texture: {humanize(name[: -len('.tex')])}"
        return f"level file: {humanize(Path(name).stem)}"

    return f"game file: {name}"


def sha256_stream(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    digest = hashlib.sha256()
    with zf.open(info, "r") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(
    zf: zipfile.ZipFile,
    *,
    manifest_id: str,
    part_label: str,
    dest_root: str,
    anchor_files: list[str],
    wrong_game: list[dict[str, str]],
    extra_excludes: set[str],
) -> dict:
    prefix = dest_root + "/"
    files = []
    for info in zf.infolist():
        if info.is_dir() or not info.filename.startswith(prefix):
            continue
        src = info.filename[len(prefix):]
        if src in TEMPLATE_FILES or src in MANIFEST_EXCLUDES or src in extra_excludes:
            continue
        files.append(
            {
                "src": src,
                "size": info.file_size,
                "sha256": sha256_stream(zf, info),
                "what": describe(src),
            }
        )
    return {
        "id": manifest_id,
        "game": "sam",
        "part_label": part_label,
        "dest_root": dest_root,
        "anchor_files": anchor_files,
        "wrong_game": wrong_game,
        "files": files,
    }


def is_plain_text(data: bytes) -> bool:
    """Plain text = no NUL bytes and decodable as UTF-8 (BOM tolerated)."""
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def extract_templates(zf: zipfile.ZipFile, out_dir: Path) -> list[Path]:
    """Extract the port-owned templates from the TFE copy in the ZIP.

    Verifies each is plain text first; refuses (raises) if not, so a
    binary file can never silently land in the project as a 'template'.
    """
    written = []
    out_dir.mkdir(parents=True, exist_ok=True)
    for src, out_name in TEMPLATE_FILES.items():
        zip_path = f"sam3ds/data/{src}"
        data = zf.read(zip_path)  # templates are a few KB; safe to read whole
        if not is_plain_text(data):
            raise SystemExit(
                f"STOP: template {zip_path} is not plain text; "
                "refusing to write it into the project."
            )
        target = out_dir / out_name
        target.write_bytes(data)
        written.append(target)
    return written


def write_manifest(manifest: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--zip",
        type=Path,
        default=DEFAULT_ZIP,
        help=f"verified SD package ZIP (default: {DEFAULT_ZIP})",
    )
    args = parser.parse_args(argv)

    if not args.zip.is_file():
        print(f"error: package ZIP not found: {args.zip}", file=sys.stderr)
        return 1

    manifests_dir = PROJECT_ROOT / "data" / "manifests"
    templates_dir = PROJECT_ROOT / "templates" / "sam"

    with zipfile.ZipFile(args.zip) as zf:
        tfe = build_manifest(
            zf,
            manifest_id="sam-tfe",
            part_label="The First Encounter",
            dest_root="sam3ds/data",
            anchor_files=["1_00c.gro"],
            wrong_game=[
                {
                    "file": "SE1_00.gro",
                    "means_id": "sam-tse",
                    "means_label": "The Second Encounter",
                }
            ],
            extra_excludes=set(),
        )
        tse = build_manifest(
            zf,
            manifest_id="sam-tse",
            part_label="The Second Encounter",
            dest_root="sam3ds-tse/data",
            anchor_files=["SE1_00.gro"],
            wrong_game=[
                {
                    "file": "1_00c.gro",
                    "means_id": "sam-tfe",
                    "means_label": "The First Encounter",
                }
            ],
            extra_excludes=TSE_EXTRA_EXCLUDES,
        )
        templates = extract_templates(zf, templates_dir)

    write_manifest(tfe, manifests_dir / "sam_tfe.json")
    write_manifest(tse, manifests_dir / "sam_tse.json")

    for manifest in (tfe, tse):
        total = sum(f["size"] for f in manifest["files"])
        print(
            f"{manifest['id']}: {len(manifest['files'])} files, "
            f"{total} bytes -> data/manifests/"
            f"{'sam_tfe' if manifest['id'] == 'sam-tfe' else 'sam_tse'}.json"
        )
    for path in templates:
        print(f"template: {path.relative_to(PROJECT_ROOT)} ({path.stat().st_size} bytes, plain text OK)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
