"""Validation engine for Ports Builder.

Checks that a folder a user points at really contains the game files a
port needs, and explains every problem in plain English with the fix
stated. Standard library only; no GUI code, so this is unit-testable
headless.

Public API:
    find_root(manifest, start_dir, max_depth=2) -> str | None
    validate_part(manifest, root, progress=None) -> dict
    sha256_file(path, progress=None) -> str
    human_size(n) -> str
    find_file(root, rel) -> str | None
    check_settings_file(path, kind="ctl") -> (bool, str)
"""

from __future__ import annotations

import hashlib
import os
from collections import deque

__all__ = ["find_root", "validate_part", "sha256_file", "human_size",
           "find_file", "check_settings_file"]

_CHUNK = 1 << 20  # 1 MiB


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def human_size(n):
    """Human-readable size, e.g. 512 -> '512 B', 2048 -> '2.0 KB'."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "0 B"
    if n < 0:
        n = 0
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(n)
    unit = units[0]
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            break
        value /= 1024.0
    if unit == "B":
        return f"{n} B"
    text = f"{value:.1f}"
    if text.endswith(".0"):
        text = text[:-2]
    return f"{text} {unit}"


def sha256_file(path, progress=None):
    """SHA-256 hex digest of a file, streamed in 1 MiB chunks.

    If given, ``progress(frac, msg)`` is called as the file is read,
    with ``frac`` going from 0.0 to 1.0 for this file alone.
    """
    total = 0
    try:
        total = os.path.getsize(path)
    except OSError:
        total = 0
    digest = hashlib.sha256()
    done = 0
    name = os.path.basename(str(path))
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
            done += len(chunk)
            if progress is not None:
                frac = (done / total) if total else 1.0
                progress(frac, f"Checking {name}...")
    if progress is not None:
        progress(1.0, f"Checked {name}.")
    return digest.hexdigest()


def _split_rel(rel):
    """Split a manifest-relative path into components ('/' or '\\')."""
    parts = []
    for part in str(rel).replace("\\", "/").split("/"):
        if part and part not in (".", ".."):
            parts.append(part)
    return parts


def _find_case_insensitive(root, rel):
    """Real path of ``rel`` under ``root``, matching names case-insensitively.

    Returns None if any component is missing. Exact-case matches win;
    otherwise the first case-insensitive directory entry is used.
    """
    if not root or not os.path.isdir(root):
        return None
    parts = _split_rel(rel)
    if not parts:
        return None

    def _search(current, rest):
        if not rest:
            return current if os.path.isfile(current) else None
        part, remaining = rest[0], rest[1:]
        is_last = not remaining
        try:
            entries = os.listdir(current)
        except OSError:
            return None
        # Exact-case name first, then any other case-insensitive match.
        ordered = sorted(
            (e for e in entries if e.lower() == part.lower()),
            key=lambda e: 0 if e == part else 1,
        )
        for entry in ordered:
            candidate = os.path.join(current, entry)
            if is_last:
                if os.path.isfile(candidate):
                    return candidate
            elif os.path.isdir(candidate):
                found_path = _search(candidate, remaining)
                if found_path is not None:
                    return found_path
        return None

    return _search(str(root), parts)


def find_file(root, rel):
    """Real path of ``rel`` under ``root`` (case-insensitive), or None.

    Public wrapper over the manifest machinery's finder, for files
    that live inside a game folder but are not part of a manifest --
    e.g. a user-supplied settings file.
    """
    return _find_case_insensitive(root, rel)


def check_settings_file(path, kind="ctl"):
    """Sanity-check a user-supplied settings file. Returns (ok, message).

    These files are the user's own settings, so there is deliberately
    NO hash or exact-content comparison: a user's own edited bindings
    are legitimate. The check is only that the file exists, is a
    plausible size, reads as text, and -- for a controls file
    (kind="ctl") -- actually looks like one (it names buttons and
    control variables).
    """
    if not path or not os.path.isfile(path):
        return False, "The file was not found."
    try:
        size = os.path.getsize(path)
    except OSError as e:
        return False, f"The file could not be read ({e.strerror or e})."
    if size < 200:
        return False, (
            "That file is only %s, which is far too small to be the "
            "settings file the port needs -- it may be empty or the "
            "wrong file." % human_size(size))
    if size > 1 << 20:
        return False, (
            "That file is %s, which is far too big to be a settings "
            "file -- it is probably the wrong file." % human_size(size))
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        return False, f"The file could not be read ({e.strerror or e})."
    if b"\x00" in raw:
        return False, (
            "That file is not plain text, so it is not the settings "
            "file the port needs.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    if kind == "ctl" and ("Button" not in text or "ctl_" not in text):
        return False, (
            "That file does not look like a controls file -- it does "
            "not name any buttons or controls. The port needs the "
            "Controls0.ctl from your own copy of the game.")
    return True, "Looks like a valid settings file."


def _contains_anchor(folder, anchor_files):
    for anchor in anchor_files or []:
        if _find_case_insensitive(folder, anchor) is not None:
            return True
        # Anchors are normally plain file names at the folder top; also
        # accept a same-named file found by a shallow name check.
        if os.path.isfile(os.path.join(folder, anchor)):
            return True
    return False


# ---------------------------------------------------------------------------
# Finding the real game folder
# ---------------------------------------------------------------------------

def find_root(manifest, start_dir, max_depth=2):
    """Find the folder that actually holds the game's anchor file(s).

    If ``start_dir`` directly contains any anchor file, it is returned.
    Otherwise subdirectories are searched breadth-first, up to
    ``max_depth`` levels down. Filename matching is case-insensitive;
    the returned path is a real path as found on disk, or None.
    """
    if not start_dir or not os.path.isdir(start_dir):
        return None
    anchors = (manifest or {}).get("anchor_files") or []
    if not anchors:
        return str(start_dir)

    start = str(start_dir)
    queue = deque([(start, 0)])
    seen = set()
    while queue:
        folder, depth = queue.popleft()
        key = os.path.normcase(os.path.abspath(folder))
        if key in seen:
            continue
        seen.add(key)
        if _contains_anchor(folder, anchors):
            return folder
        if depth >= max_depth:
            continue
        try:
            entries = sorted(os.listdir(folder))
        except OSError:
            continue
        for entry in entries:
            child = os.path.join(folder, entry)
            if os.path.isdir(child):
                queue.append((child, depth + 1))
    return None


# ---------------------------------------------------------------------------
# Validating one part (one manifest) against a folder
# ---------------------------------------------------------------------------

def _what_text(file_entry):
    what = (file_entry or {}).get("what")
    return f" ({what})" if what else ""


def _part_label(manifest):
    return (
        manifest.get("part_label")
        or manifest.get("game")
        or manifest.get("id")
        or "this game"
    )


def _wrong_game_present(manifest, root):
    """Wrong-game marker entries from the manifest that are present in root."""
    present = []
    for entry in manifest.get("wrong_game") or []:
        marker = entry.get("file") if isinstance(entry, dict) else None
        if marker and _find_case_insensitive(root, marker) is not None:
            present.append(entry)
    return present


def validate_part(manifest, root, progress=None):
    """Check every file in ``manifest`` against the folder ``root``.

    Returns ``{"ok": bool, "root": root, "items": [...], "found": n,
    "needed": n}`` where each item is ``{"src", "status", "message",
    "file"}`` and status is one of "ok", "missing", "wrong_size",
    "bad_hash", "wrong_game". If given, ``progress(frac, msg)`` is
    called with overall progress from 0.0 to 1.0.
    """
    manifest = manifest or {}
    files = manifest.get("files") or []
    needed = len(files)
    part_label = _part_label(manifest)
    anchors = {a.replace("\\", "/").lower() for a in manifest.get("anchor_files") or []}
    wrong_present = _wrong_game_present(manifest, root) if root else []

    # Work out in advance whether any anchor file is missing: that is
    # what decides if a present wrong-game marker explains the gap.
    missing_srcs = set()
    if root:
        for entry in files:
            if _find_case_insensitive(root, entry.get("src", "")) is None:
                missing_srcs.add(str(entry.get("src", "")).replace("\\", "/").lower())
    anchor_missing = bool(anchors & missing_srcs)

    total_bytes = sum(
        int(e.get("size") or 0) for e in files if isinstance(e.get("size"), int)
    )
    bytes_done = 0

    def report_progress(msg):
        if progress is None:
            return
        if total_bytes:
            frac = min(1.0, bytes_done / total_bytes)
        elif needed:
            frac = min(1.0, len(items) / needed)
        else:
            frac = 1.0
        progress(frac, msg)

    items = []
    found = 0

    if progress is not None:
        progress(0.0, f"Checking {part_label}...")

    for entry in files:
        src = str(entry.get("src", ""))
        what = _what_text(entry)
        expected_size = entry.get("size")
        expected_hash = str(entry.get("sha256") or "").strip().lower()
        real_path = _find_case_insensitive(root, src) if root else None

        # 1. Presence (case-insensitive).
        if real_path is None:
            marker = wrong_present[0] if wrong_present else None
            is_anchor = src.replace("\\", "/").lower() in anchors
            # The wrong-game explanation applies to a missing anchor
            # item. If no anchor is among the missing files, let the
            # first missing item carry it instead, so the user still
            # learns they picked the wrong game's folder.
            is_first_missing = not any(
                i["status"] in ("missing", "wrong_game") for i in items
            )
            use_wrong_game = bool(marker) and (
                is_anchor or (not anchor_missing and is_first_missing)
            )
            if use_wrong_game:
                means_label = marker.get("means_label") or marker.get("means_id") or "a different game"
                marker_file = marker.get("file") or "another game's file"
                message = (
                    f"Wrong game: {src}{what} is missing, but {marker_file} is here instead — "
                    f"that file belongs to {means_label}, not {part_label}. "
                    f"You picked the folder for {means_label}. "
                    f"Pick the folder for {part_label} instead and try again."
                )
                items.append({"src": src, "status": "wrong_game",
                              "message": message, "file": entry})
            else:
                message = (
                    f"Missing: {src}{what}. It's part of {part_label} — "
                    f"check you picked the folder for {part_label} and that the game is fully installed."
                )
                items.append({"src": src, "status": "missing",
                              "message": message, "file": entry})
            if isinstance(expected_size, int):
                bytes_done += expected_size
            report_progress(f"Checked {src}.")
            continue

        # 2. Size.
        try:
            actual_size = os.path.getsize(real_path)
        except OSError as exc:
            message = (
                f"{src}{what} is there but could not be read ({exc.strerror or exc}). "
                f"Close anything using the file, check the folder is not read-only, and try again."
            )
            items.append({"src": src, "status": "missing",
                          "message": message, "file": entry})
            report_progress(f"Checked {src}.")
            continue

        if isinstance(expected_size, int) and actual_size != expected_size:
            message = (
                f"{src} is the right name but the wrong size "
                f"(expected {expected_size:,} bytes, found {actual_size:,} bytes). "
                f"This is usually a different edition of the game or a damaged copy — "
                f"reinstall from Steam or your disc and try again."
            )
            items.append({"src": src, "status": "wrong_size",
                          "message": message, "file": entry})
            bytes_done += actual_size
            report_progress(f"Checked {src}.")
            continue

        # 3. Contents (SHA-256), streamed.
        if expected_hash:
            base_bytes = bytes_done

            def _hash_progress(frac, msg, _base=base_bytes, _size=actual_size, _src=src):
                if progress is not None and total_bytes:
                    progress(min(1.0, (_base + frac * _size) / total_bytes),
                             f"Checking {_src}...")
                elif progress is not None:
                    progress(frac, msg)

            try:
                actual_hash = sha256_file(real_path, progress=_hash_progress)
            except OSError as exc:
                message = (
                    f"{src}{what} is there but could not be read ({exc.strerror or exc}). "
                    f"Close anything using the file, check the folder is not read-only, and try again."
                )
                items.append({"src": src, "status": "missing",
                              "message": message, "file": entry})
                bytes_done += actual_size
                report_progress(f"Checked {src}.")
                continue
            bytes_done += actual_size
            if actual_hash.lower() != expected_hash:
                message = (
                    f"{src} has the right size but different contents than the known-good file. "
                    f"It may be corrupt or modded — replace it with a clean copy from your game install."
                )
                items.append({"src": src, "status": "bad_hash",
                              "message": message, "file": entry})
                report_progress(f"Checked {src}.")
                continue
        else:
            bytes_done += actual_size

        found += 1
        message = f"OK: {src}{what} matches the known-good {part_label} file ({human_size(actual_size)})."
        items.append({"src": src, "status": "ok", "message": message, "file": entry})
        report_progress(f"Checked {src}.")

    if progress is not None:
        progress(1.0, f"Finished checking {part_label}: {found} of {needed} files OK.")

    return {
        "ok": needed > 0 and found == needed,
        "root": root,
        "items": items,
        "found": found,
        "needed": needed,
    }


# ---------------------------------------------------------------------------
# Self-check: synthetic files only, no game data.
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import hashlib as _hashlib
    import json as _json  # noqa: F401  (kept for parity with manifest shape)
    import tempfile

    def _entry(name, data, what):
        return {
            "src": name,
            "size": len(data),
            "sha256": _hashlib.sha256(data).hexdigest(),
            "what": what,
        }

    good = b"good-contents-1234"
    sized_good = b"size-matters-12345"
    hashed_good = b"hash-matters-12345"
    anchor_good = b"anchor-contents-12"

    manifest = {
        "id": "test-tfe",
        "game": "test",
        "part_label": "The First Encounter",
        "dest_root": "test3ds/data",
        "anchor_files": ["anchor.gro"],
        "wrong_game": [
            {"file": "SE_anchor.gro", "means_id": "test-tse",
             "means_label": "The Second Encounter"},
        ],
        "files": [
            _entry("good.gro", good, "the good archive"),
            _entry("missing.gro", b"missing-contents", "the music archive"),
            _entry("sized.gro", sized_good, "the level archive"),
            _entry("hashed.gro", hashed_good, "the data archive"),
            _entry("anchor.gro", anchor_good, "main game archive"),
            _entry("Levels/level.wld", b"level-data-here!", "the first level"),
        ],
    }

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "game")
        os.makedirs(os.path.join(root, "Levels"))

        def _write(rel, data):
            with open(os.path.join(root, rel), "wb") as fh:
                fh.write(data)

        _write("good.gro", good)                       # ok
        # missing.gro deliberately not written         # missing
        _write("sized.gro", sized_good[:-4])           # wrong_size
        _write("hashed.gro", b"X" * len(hashed_good))  # bad_hash (same size)
        # anchor.gro deliberately not written          # wrong_game (marker below)
        _write("SE_anchor.gro", b"the other game")     # wrong-game marker
        _write(os.path.join("Levels", "level.wld"), b"level-data-here!")

        calls = []
        report = validate_part(manifest, root,
                               progress=lambda f, m: calls.append((f, m)))

        by_src = {item["src"]: item["status"] for item in report["items"]}
        print("statuses:", by_src)
        for item in report["items"]:
            print(f"  [{item['status']}] {item['message']}")

        assert by_src["good.gro"] == "ok", by_src
        assert by_src["missing.gro"] == "missing", by_src
        assert by_src["sized.gro"] == "wrong_size", by_src
        assert by_src["hashed.gro"] == "bad_hash", by_src
        assert by_src["anchor.gro"] == "wrong_game", by_src
        assert by_src["Levels/level.wld"] == "ok", by_src
        assert report["found"] == 2 and report["needed"] == 6, report
        assert report["ok"] is False
        assert calls and calls[-1][0] == 1.0, calls

        wrong_msg = next(i["message"] for i in report["items"] if i["status"] == "wrong_game")
        assert "The Second Encounter" in wrong_msg, wrong_msg

        # find_root: anchor lives one level down, with different case.
        outer = os.path.join(tmp, "picked")
        inner = os.path.join(outer, "SeriousSam")
        os.makedirs(inner)
        with open(os.path.join(inner, "ANCHOR.GRO"), "wb") as fh:
            fh.write(anchor_good)
        assert find_root(manifest, outer) == inner, find_root(manifest, outer)
        assert find_root(manifest, inner) == inner
        assert find_root(manifest, os.path.join(tmp, "nope")) is None

        # Case-insensitive validate + a fully-good folder passes.
        clean = os.path.join(tmp, "clean")
        os.makedirs(os.path.join(clean, "Levels"))
        for entry in manifest["files"]:
            data = {
                "good.gro": good, "sized.gro": sized_good,
                "hashed.gro": hashed_good, "anchor.gro": anchor_good,
                "missing.gro": b"missing-contents",
                "Levels/level.wld": b"level-data-here!",
            }[entry["src"]]
            path = os.path.join(clean, entry["src"].upper().replace("/", os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
        clean_report = validate_part(manifest, clean)
        assert clean_report["ok"] is True and clean_report["found"] == 6, clean_report

        # Helpers.
        assert sha256_file(os.path.join(clean, "GOOD.GRO")) == _hashlib.sha256(good).hexdigest()
        assert human_size(512) == "512 B"
        assert human_size(2048) == "2 KB"
        assert human_size(201152043).endswith("MB")

    print("validate.py self-check: ALL PASS (ok, missing, wrong_size, bad_hash, wrong_game)")
