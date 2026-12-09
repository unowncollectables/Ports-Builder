#!/usr/bin/env python3
"""Regenerate the Jedi Academy validation manifest for Ports Builder.

Streams the verified SD package zip and computes SHA-256 hashes for the
four required game archives in ``jka/base/`` — without extracting anything
to disk. Only file names, sizes and hashes end up in the manifest; the
project itself contains no game data (BYO-data rule).

Only the four allow-listed archives are read. Anything else in the zip
(for example personal savegames under ``jka/base/saves/``) is ignored
completely and never appears in the manifest.

Usage:
    python3 tools/make_manifest_jk.py [--zip PATH] [--out PATH]
                                      [--verify-dir DIR]

Defaults resolve relative to this script's project root
(``~/workspace/ports-builder/``):

    --zip         ../jedi-knight-3ds-port/builds/jka3ds-sd-package.zip
    --out         data/manifests/jk_academy.json
    --verify-dir  (off) if given, after writing the manifest, check every
                  file listed in it against the same-named file under DIR
                  (e.g. ~/workspace/user-data/jka/base) by size + SHA-256
                  and exit non-zero on any mismatch.

Python 3.12, standard library only. Re-runnable: the output is fully
determined by the zip contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ZIP = (
    PROJECT_ROOT.parent
    / "jedi-knight-3ds-port"
    / "builds"
    / "jka3ds-sd-package.zip"
)
DEFAULT_OUT = PROJECT_ROOT / "data" / "manifests" / "jk_academy.json"

# The complete allow-list: zip entry path -> (expected size, plain-English
# description). Anything not listed here is never opened and never
# written to the manifest.
REQUIRED = {
    "jka/base/assets0.pk3": (
        561806019,
        "main game archive (part 1 of 4)",
    ),
    "jka/base/assets1.pk3": (
        652804510,
        "main game archive (part 2 of 4)",
    ),
    "jka/base/assets2.pk3": (
        1116384,
        "game data archive (part 3 of 4)",
    ),
    "jka/base/assets3.pk3": (
        9282026,
        "game data archive (part 4 of 4)",
    ),
}


def sha256_stream(readable) -> str:
    """Hash a binary stream in chunks; never holds the file in memory."""
    h = hashlib.sha256()
    while True:
        chunk = readable.read(CHUNK_SIZE)
        if not chunk:
            break
        h.update(chunk)
    return h.hexdigest()


def build_manifest(zip_path: Path) -> dict:
    files = []
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        for entry, (expected_size, what) in REQUIRED.items():
            if entry not in names:
                raise SystemExit(f"ERROR: {entry} not found in {zip_path}")
            info = zf.getinfo(entry)
            if info.file_size != expected_size:
                raise SystemExit(
                    f"ERROR: {entry} size {info.file_size} != expected "
                    f"{expected_size} in {zip_path}"
                )
            print(f"hashing {entry} ({info.file_size} bytes) ...",
                  file=sys.stderr)
            with zf.open(info) as fh:
                digest = sha256_stream(fh)
            files.append(
                {
                    "src": Path(entry).name,
                    "size": info.file_size,
                    "sha256": digest,
                    "what": what,
                }
            )
    return {
        "id": "jk-academy",
        "game": "jk",
        "part_label": "Jedi Academy",
        "dest_root": "jka/base",
        "anchor_files": ["assets0.pk3", "assets1.pk3"],
        "wrong_game": [],
        "files": files,
    }


def verify_against(manifest: dict, base_dir: Path) -> bool:
    """Check each manifest file against base_dir/<src> by size + SHA-256."""
    ok = True
    for entry in manifest["files"]:
        path = base_dir / entry["src"]
        if not path.is_file():
            print(f"MISSING  {path}")
            ok = False
            continue
        size = path.stat().st_size
        if size != entry["size"]:
            print(f"MISMATCH {path}: size {size} != manifest {entry['size']}")
            ok = False
            continue
        with path.open("rb") as fh:
            digest = sha256_stream(fh)
        if digest != entry["sha256"]:
            print(f"MISMATCH {path}: sha256 {digest} != manifest "
                  f"{entry['sha256']}")
            ok = False
        else:
            print(f"OK       {path} ({size} bytes, sha256 verified)")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP,
                        help=f"source zip (default: {DEFAULT_ZIP})")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help=f"manifest to write (default: {DEFAULT_OUT})")
    parser.add_argument("--verify-dir", type=Path, default=None,
                        help="optional directory to verify the manifest "
                             "against after writing it")
    args = parser.parse_args(argv)

    if not args.zip.is_file():
        raise SystemExit(f"ERROR: zip not found: {args.zip}")

    manifest = build_manifest(args.zip)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=2) + "\n",
                        encoding="utf-8")
    print(f"wrote {args.out} ({len(manifest['files'])} files)")

    if args.verify_dir is not None:
        print(f"verifying against {args.verify_dir} ...")
        if not verify_against(manifest, args.verify_dir):
            return 1
        print("verification: all files match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
