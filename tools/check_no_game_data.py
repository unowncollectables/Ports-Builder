#!/usr/bin/env python3
"""Guard: fail if anything that looks like user game data is in this tree.

Ports Builder ships only the builder code, the port payloads (the
ports' own code, icons, banners and packaging parts, in non-CIA form)
and text templates. Game files belong to the user and are supplied by
them at runtime - they must never be committed or bundled into a
release. Finished .cia installers are never shipped either: the app
assembles them on the user's machine at build time.

Rules (any hit fails the check, exit 1, offenders listed):
  1. No file anywhere may carry a game-data extension:
     .gro .pk3 .iso .nds .sav .wld .tex
  2. No single file may be larger than 8 MiB. (The largest payload
     part, Sam's program code, is ~6.9 MiB.)
  3. No *.cia file may exist anywhere in the tree - a finished
     installer is a build output, never shipped content.
  4. assets/payload/ may contain ONLY payload parts:
     *.bin, *.cbmd and manifest.json files.

Usage: python tools/check_no_game_data.py [project-root]
Stdlib only. Exits 0 and prints PASS when the tree is clean.
"""

import sys
from pathlib import Path

GAME_DATA_EXTENSIONS = {".gro", ".pk3", ".iso", ".nds", ".sav", ".wld", ".tex"}
MAX_FILE_BYTES = 8 * 1024 * 1024  # 8 MiB
PAYLOAD_DIR_PARTS = ("assets", "payload")
PAYLOAD_SUFFIXES = {".bin", ".cbmd", ".json"}


def project_root() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1]).resolve()
    # tools/ lives directly under the project root.
    return Path(__file__).resolve().parent.parent


def is_under_payload_dir(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.relative_to(root).parts
    except ValueError:
        return False
    return rel_parts[: len(PAYLOAD_DIR_PARTS)] == PAYLOAD_DIR_PARTS


def main() -> int:
    root = project_root()
    if not root.is_dir():
        print(f"FAIL: project root not found: {root}")
        return 1

    offenders = []
    scanned = 0

    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        # Never scan a VCS checkout's internals.
        if ".git" in path.relative_to(root).parts:
            continue
        scanned += 1
        rel = path.relative_to(root)
        suffix = path.suffix.lower()

        # Rule 3: no finished installer (.cia) anywhere.
        if suffix == ".cia":
            offenders.append(
                f"{rel} (finished .cia files are never shipped; the "
                "builder assembles the installer from the payload on "
                "the user's machine)")
            continue

        # Rule 4: assets/payload/ holds payload parts only.
        if is_under_payload_dir(path, root) and suffix not in PAYLOAD_SUFFIXES:
            offenders.append(
                f"{rel} (assets/payload/ may contain only *.bin, *.cbmd "
                "and manifest.json payload parts)")
            continue

        # Rule 1: game-data extensions are banned everywhere.
        if suffix in GAME_DATA_EXTENSIONS:
            offenders.append(f"{rel} (game-data extension {suffix})")
            continue

        # Rule 2: no big files anywhere.
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            offenders.append(
                f"{rel} ({size / (1024 * 1024):.1f} MiB exceeds the 8 MiB limit)"
            )

    if offenders:
        print("FAIL: game data (or an oversized/shipped binary) found in the tree:")
        for offender in offenders:
            print(f"  - {offender}")
        print("Remove the file(s) above. Users supply their own game files;")
        print("nothing game-data-shaped is ever committed or bundled, and")
        print("finished .cia installers are assembled at build time, never shipped.")
        return 1

    print(f"PASS: no game data found ({scanned} files scanned under {root}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
