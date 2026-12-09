#!/usr/bin/env python3
"""Guard: fail if anything that looks like user game data is in this tree.

Ports Builder ships only the builder code, the port author's own CIAs and
text templates. Game files belong to the user and are supplied by them at
runtime - they must never be committed or bundled into a release.

Rules (any hit fails the check, exit 1, offenders listed):
  1. No file anywhere may carry a game-data extension:
     .gro .pk3 .iso .nds .sav .wld .tex
  2. No single file may be larger than 8 MiB, unless it lives under
     assets/cia/ - the pinned CIAs are the only big binaries allowed
     (currently ~4.1 MB and ~2.6 MB).
  3. assets/cia/ may contain ONLY *.cia files.

Usage: python tools/check_no_game_data.py [project-root]
Stdlib only. Exits 0 and prints PASS when the tree is clean.
"""

import sys
from pathlib import Path

GAME_DATA_EXTENSIONS = {".gro", ".pk3", ".iso", ".nds", ".sav", ".wld", ".tex"}
MAX_FILE_BYTES = 8 * 1024 * 1024  # 8 MiB
CIA_DIR_PARTS = ("assets", "cia")


def project_root() -> Path:
    if len(sys.argv) > 1:
        return Path(sys.argv[1]).resolve()
    # tools/ lives directly under the project root.
    return Path(__file__).resolve().parent.parent


def is_under_cia_dir(path: Path, root: Path) -> bool:
    try:
        rel_parts = path.relative_to(root).parts
    except ValueError:
        return False
    return rel_parts[: len(CIA_DIR_PARTS)] == CIA_DIR_PARTS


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

        # Rule 3: assets/cia/ holds *.cia files only.
        if is_under_cia_dir(path, root) and path.suffix.lower() != ".cia":
            offenders.append(f"{rel} (assets/cia/ may contain only *.cia files)")
            continue

        # Rule 1: game-data extensions are banned everywhere.
        if path.suffix.lower() in GAME_DATA_EXTENSIONS:
            offenders.append(f"{rel} (game-data extension {path.suffix.lower()})")
            continue

        # Rule 2: no big files outside assets/cia/.
        if not is_under_cia_dir(path, root):
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                offenders.append(
                    f"{rel} ({size / (1024 * 1024):.1f} MiB exceeds the 8 MiB limit; "
                    "only the pinned CIAs under assets/cia/ may be big binaries)"
                )

    if offenders:
        print("FAIL: game data (or an oversized binary) found in the tree:")
        for offender in offenders:
            print(f"  - {offender}")
        print("Remove the file(s) above. Users supply their own game files;")
        print("nothing game-data-shaped is ever committed or bundled.")
        return 1

    print(f"PASS: no game data found ({scanned} files scanned under {root}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
