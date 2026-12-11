"""Build / copy engine for Ports Builder.

Assembles an SD-card-shaped output tree from validated game files,
bundled templates and the installer (.cia) the app assembles from
the port payload at build time, then copies that tree to an SD card
root or zips it (the zip extracts at SD root directly -- its entries
are the relative paths themselves, with no top-level folder).

Every function takes a ``progress(frac, msg)`` callback (``frac`` is
0.0-1.0 overall, by bytes where that makes sense) and raises
:class:`OutputError` with a plain-English message on failure.

Standard library only; no GUI code, so this is unit-testable headless.

Note on ``human_size``: ``pb/validate.py`` does not exist yet, so a
small local copy lives here. If validate.py grows one later, this
module may import it from there instead -- modules must not import
each other circularly.
"""

from __future__ import annotations

import hashlib
import os
import zipfile

__all__ = [
    "OutputError",
    "human_size",
    "plan_copies",
    "assemble",
    "verify_tree",
    "copy_to_sd",
    "make_zip",
]

_CHUNK = 1 << 20            # 1 MiB copy / hash chunks
_BIG_FILE = 16 << 20        # files larger than this are ZIP_STORED, not deflated


class OutputError(Exception):
    """A build/copy failure, with a plain-English message for the user."""


def human_size(n):
    """Short human-readable size, e.g. ``512 B``, ``4.0 MiB``, ``1.2 GiB``."""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "0 B"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024.0 or unit == "TiB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def _noop_progress(frac, msg):
    pass


def _resolve_progress(progress):
    return progress if callable(progress) else _noop_progress


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_dest_path(base_dir, dest_rel):
    """Absolute path for ``dest_rel`` inside ``base_dir``.

    Raises OutputError if the relative path would escape ``base_dir``
    (contains ``..`` after normalisation, or is absolute).
    """
    rel = str(dest_rel).replace("\\", "/")
    if not rel or rel.startswith("/") or (len(rel) > 1 and rel[1] == ":"):
        raise OutputError(f"'{dest_rel}' is not a safe place to write inside the output folder.")
    base_abs = os.path.abspath(base_dir)
    dest_abs = os.path.abspath(os.path.join(base_abs, *rel.split("/")))
    if os.path.commonpath([base_abs, dest_abs]) != base_abs:
        raise OutputError(
            f"'{dest_rel}' would write outside the output folder, so it was refused."
        )
    return dest_abs


def _norm_rel(dest_rel):
    """Normalise a destination to a forward-slash relative path."""
    rel = str(dest_rel).replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    return "/".join(parts)


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------

def plan_copies(parts, templates, cia):
    """Work out every (source, destination) pair for a package.

    ``parts`` is a list of ``(manifest_dict, root_dir)``: for each file
    entry in ``manifest["files"]``, the source is ``root_dir`` joined
    with the entry's ``src`` and the destination is
    ``manifest["dest_root"] + "/" + src``.

    ``templates`` is a list of ``(template_abs_path, dest_rel)`` copied
    verbatim. ``cia`` is ``(cia_abs_path, "cias/<out_name>")`` or None
    -- the installer file the app assembled for this build (see
    :mod:`pb.cia`); when present it is appended last.

    Returns a list of ``(src_abs, dest_rel)`` with ``dest_rel`` using
    forward slashes. Raises OutputError on a malformed input.
    """
    copies = []
    for part in parts or []:
        try:
            manifest, root_dir = part
        except (TypeError, ValueError):
            raise OutputError("The build plan has a part that is not a (manifest, folder) pair.")
        if not isinstance(manifest, dict):
            raise OutputError("The build plan has a part whose manifest is not readable.")
        dest_root = _norm_rel(manifest.get("dest_root") or "")
        if not dest_root:
            raise OutputError(
                f"The manifest for '{manifest.get('id', 'a game part')}' does not say "
                "where its files go on the SD card, so the build cannot continue."
            )
        for entry in manifest.get("files") or []:
            src_rel = entry.get("src") if isinstance(entry, dict) else entry
            if not src_rel:
                raise OutputError(
                    f"The manifest for '{manifest.get('id', 'a game part')}' has a file "
                    "with no name, so the build cannot continue."
                )
            src_rel = str(src_rel).replace("\\", "/")
            src_abs = os.path.join(root_dir, *src_rel.split("/"))
            copies.append((src_abs, dest_root + "/" + src_rel))
    for template in templates or []:
        try:
            template_abs, dest_rel = template
        except (TypeError, ValueError):
            raise OutputError("The build plan has a template that is not a (file, destination) pair.")
        copies.append((template_abs, _norm_rel(dest_rel)))
    if cia is not None:
        try:
            cia_abs, cia_dest = cia
        except (TypeError, ValueError):
            raise OutputError("The build plan's installer (CIA) entry is not a (file, destination) pair.")
        copies.append((cia_abs, _norm_rel(cia_dest)))
    return copies


# ---------------------------------------------------------------------------
# Assemble + verify
# ---------------------------------------------------------------------------

def _total_bytes(copies):
    total = 0
    for src_abs, _dest_rel in copies:
        if not os.path.isfile(src_abs):
            raise OutputError(f"A file the build needs was not found: {src_abs}. Nothing was copied.")
        total += os.path.getsize(src_abs)
    return total


def assemble(copies, out_dir, progress=None):
    """Copy every planned file into ``out_dir`` at its relative path.

    Copies in 1 MiB chunks with overall progress reported by bytes.
    Refuses to write anywhere outside ``out_dir``. Returns
    ``{"files": n, "bytes": n, "out_dir": str}``.
    """
    progress = _resolve_progress(progress)
    copies = list(copies or [])
    if not copies:
        raise OutputError("There is nothing to copy -- the build plan is empty.")
    # Validate every destination before writing anything.
    dests = [_safe_dest_path(out_dir, dest_rel) for _src, dest_rel in copies]
    total = _total_bytes(copies)
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as e:
        raise OutputError(f"Could not create the output folder {out_dir} ({e.strerror or e}).")
    done = 0
    progress(0.0, "Starting to copy files...")
    for (src_abs, dest_rel), dest_abs in zip(copies, dests):
        try:
            os.makedirs(os.path.dirname(dest_abs), exist_ok=True)
            with open(src_abs, "rb") as fin, open(dest_abs, "wb") as fout:
                while True:
                    chunk = fin.read(_CHUNK)
                    if not chunk:
                        break
                    fout.write(chunk)
                    done += len(chunk)
                    progress(done / total if total else 1.0,
                             f"Copying {os.path.basename(dest_rel)} ({human_size(done)} of {human_size(total)})")
        except OutputError:
            raise
        except OSError as e:
            raise OutputError(
                f"Copying {os.path.basename(str(dest_rel))} failed ({e.strerror or e}). "
                "Check there is enough free space and the folder is not in use, then try again."
            )
    progress(1.0, f"Copied {len(copies)} files ({human_size(total)}).")
    return {"files": len(copies), "bytes": total, "out_dir": str(out_dir)}


def verify_tree(copies, out_dir, progress=None):
    """Re-check an assembled tree against its sources.

    For every ``(src_abs, dest_rel)`` pair, the output file under
    ``out_dir`` must exist, match the source's size, and match the
    source's SHA-256 (both hashes computed on the fly). Returns a list
    of plain-English problem strings; an empty list means perfect.
    """
    progress = _resolve_progress(progress)
    copies = list(copies or [])
    problems = []
    total = len(copies)
    for i, (src_abs, dest_rel) in enumerate(copies):
        progress(i / total if total else 1.0, f"Checking {os.path.basename(str(dest_rel))}")
        try:
            dest_abs = _safe_dest_path(out_dir, dest_rel)
        except OutputError as e:
            problems.append(str(e))
            continue
        if not os.path.isfile(src_abs):
            problems.append(f"Source file is missing, so it could not be checked: {src_abs}")
            continue
        if not os.path.isfile(dest_abs):
            problems.append(f"Missing from the output: {dest_rel}")
            continue
        try:
            src_size, dest_size = os.path.getsize(src_abs), os.path.getsize(dest_abs)
            if src_size != dest_size:
                problems.append(
                    f"{dest_rel} is the wrong size ({human_size(dest_size)} instead of "
                    f"{human_size(src_size)}). It may not have copied fully."
                )
                continue
            if _sha256(src_abs) != _sha256(dest_abs):
                problems.append(f"{dest_rel} does not match its source -- the copy is damaged.")
        except OSError as e:
            problems.append(f"Could not check {dest_rel} ({e.strerror or e}).")
    progress(1.0, "Check finished." if not problems else f"Check finished: {len(problems)} problem(s) found.")
    return problems


# ---------------------------------------------------------------------------
# SD card copy
# ---------------------------------------------------------------------------

# Roots that must never be treated as an SD card target.
_SD_DENYLIST = {
    "/", "\\", "c:", "c:\\", "c:/",
    "c:\\windows", "c:/windows",
    "c:\\program files", "c:\\program files (x86)",
    "/windows", "/usr", "/etc", "/bin", "/sbin", "/system",
}


def _looks_like_system_root(sd_root):
    p = str(sd_root).strip()
    norm = p.replace("/", "\\").rstrip("\\").lower() if os.name == "nt" else p.rstrip("/").lower()
    if p in ("/", "\\") or norm in _SD_DENYLIST or p.lower() in _SD_DENYLIST:
        return True
    # A bare drive root for the system drive, or the Windows folder itself.
    if len(p) <= 3 and p[1:2] == ":":
        sys_drive = os.environ.get("SystemDrive", "C:").lower()
        return p.lower().rstrip("\\/") == sys_drive
    win_dir = os.environ.get("windir", "").lower()
    if win_dir and p.lower().rstrip("\\/") == win_dir.rstrip("\\/"):
        return True
    return False


def _walk_copies(pkg_dir):
    """(src_abs, dest_rel) for every file under ``pkg_dir``, sorted."""
    copies = []
    for dirpath, dirnames, filenames in os.walk(pkg_dir):
        dirnames.sort()
        for name in sorted(filenames):
            src_abs = os.path.join(dirpath, name)
            dest_rel = os.path.relpath(src_abs, pkg_dir).replace(os.sep, "/")
            copies.append((src_abs, dest_rel))
    return copies


# Never overwrite either encounter's existing runtime settings on an SD
# card. New installs still get both starter files.
_SAM_SD_SETTINGS = {
    f"{game}/data/{item}"
    for game in ("sam3ds", "sam3ds-tse")
    for item in ("controls/controls0.ctl", "scripts/persistentsymbols.ini")
}


def copy_to_sd(pkg_dir, sd_root, progress=None, verify=True):
    """Copy a previously assembled package tree onto an SD card root.

    Relative paths are preserved. Refuses if ``sd_root`` does not
    exist, is not a directory, or looks like a system root. When
    ``verify`` is true the copied tree is re-hashed against the
    package afterwards and any mismatch raises OutputError.
    Existing Serious Sam settings are left in place and excluded from
    package verification. Returns the same summary dict as :func:`assemble`.
    """
    progress = _resolve_progress(progress)
    if not sd_root or not str(sd_root).strip():
        raise OutputError("No SD card folder was picked. Pick the top of your SD card and try again.")
    if _looks_like_system_root(sd_root):
        raise OutputError(
            f"'{sd_root}' looks like a system folder, not an SD card, so nothing was copied. "
            "Pick the top of your SD card and try again."
        )
    if not os.path.exists(sd_root):
        raise OutputError(f"The SD card folder {sd_root} was not found. Is the card plugged in?")
    if not os.path.isdir(sd_root):
        raise OutputError(f"{sd_root} is a file, not a folder. Pick the top of your SD card and try again.")
    if not os.path.isdir(pkg_dir):
        raise OutputError(f"The finished package folder {pkg_dir} was not found. Build the package first.")
    copies = _walk_copies(pkg_dir)
    if not copies:
        raise OutputError(f"The finished package folder {pkg_dir} is empty, so there is nothing to copy.")
    selected = []
    for src, rel in copies:
        dest = _safe_dest_path(sd_root, rel)
        if rel.casefold() in _SAM_SD_SETTINGS and os.path.isfile(dest):
            continue
        selected.append((src, rel))
    copies = selected
    if not copies:
        progress(1.0, "Existing settings were preserved; nothing to copy.")
        return {"files": 0, "bytes": 0, "out_dir": str(sd_root)}
    progress(0.0, "Copying the package to the SD card...")
    result = assemble(copies, sd_root, progress)
    if verify:
        progress(1.0, "Checking the copy on the SD card...")
        problems = verify_tree(copies, sd_root, progress)
        if problems:
            raise OutputError(
                "The copy to the SD card did not check out: " + " ".join(problems)
            )
    return result


# ---------------------------------------------------------------------------
# Zip
# ---------------------------------------------------------------------------

def make_zip(pkg_dir, zip_path, progress=None):
    """Zip a package tree so it extracts at SD root directly.

    Entries are the package's relative paths themselves -- no
    top-level folder. Game data barely compresses, so files larger
    than 16 MiB are stored uncompressed (ZIP_STORED: faster and
    near-identical size) and smaller files are deflated at level 1.
    Returns ``{"files": n, "bytes": n, "zip_path": str}`` where
    ``bytes`` is the total uncompressed size.
    """
    progress = _resolve_progress(progress)
    if not os.path.isdir(pkg_dir):
        raise OutputError(f"The finished package folder {pkg_dir} was not found. Build the package first.")
    copies = _walk_copies(pkg_dir)
    if not copies:
        raise OutputError(f"The finished package folder {pkg_dir} is empty, so there is nothing to zip.")
    total = _total_bytes(copies)
    parent = os.path.dirname(os.path.abspath(zip_path))
    try:
        os.makedirs(parent, exist_ok=True)
    except OSError as e:
        raise OutputError(f"Could not create the folder for the zip file ({e.strerror or e}).")
    done = 0
    try:
        with zipfile.ZipFile(zip_path, "w") as zf:
            for src_abs, dest_rel in copies:
                size = os.path.getsize(src_abs)
                if size > _BIG_FILE:
                    compress_type = zipfile.ZIP_STORED
                else:
                    compress_type = zipfile.ZIP_DEFLATED
                # ZipInfo + streaming write keeps memory flat on big files
                # and lets each entry pick its own compression.
                info = zipfile.ZipInfo(dest_rel)
                info.compress_type = compress_type
                info.external_attr = 0o644 << 16
                with open(src_abs, "rb") as fin, zf.open(info, "w", force_zip64=True) as zout:
                    while True:
                        chunk = fin.read(_CHUNK)
                        if not chunk:
                            break
                        zout.write(chunk)
                        done += len(chunk)
                        progress(done / total if total else 1.0,
                                 f"Adding {os.path.basename(dest_rel)} ({human_size(done)} of {human_size(total)})")
    except OutputError:
        raise
    except OSError as e:
        raise OutputError(
            f"Making the zip file failed ({e.strerror or e}). "
            "Check there is enough free space and try again."
        )
    progress(1.0, f"Zip finished: {len(copies)} files ({human_size(total)}).")
    return {"files": len(copies), "bytes": total, "zip_path": str(zip_path)}


# ---------------------------------------------------------------------------
# Self-check (synthetic temp files only -- no game data)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import tempfile
    import zipfile as _zipfile

    seen = []

    def _progress(frac, msg):
        seen.append((frac, msg))

    with tempfile.TemporaryDirectory() as tmp:
        # Synthetic sources: a fake game part, a template, a fake CIA.
        game_root = os.path.join(tmp, "game")
        os.makedirs(os.path.join(game_root, "Levels"))
        with open(os.path.join(game_root, "data.gro"), "wb") as fh:
            fh.write(b"fake-game-data" * 1000)
        with open(os.path.join(game_root, "Levels", "one.wld"), "wb") as fh:
            fh.write(os.urandom(12345))
        manifest = {
            "id": "fake-game",
            "dest_root": "fake3ds/data",
            "files": [{"src": "data.gro"}, {"src": "Levels/one.wld"}],
        }
        template = os.path.join(tmp, "template.ini")
        with open(template, "w", encoding="utf-8") as fh:
            fh.write("[fake]\n")
        fake_cia = os.path.join(tmp, "fake3ds.cia")
        with open(fake_cia, "wb") as fh:
            fh.write(b"FAKECIA" * 500)

        # plan -> assemble -> verify
        copies = plan_copies(
            [(manifest, game_root)],
            [(template, "fake3ds/template.ini")],
            (fake_cia, "cias/fake3ds.cia"),
        )
        assert [d for _s, d in copies] == [
            "fake3ds/data/data.gro",
            "fake3ds/data/Levels/one.wld",
            "fake3ds/template.ini",
            "cias/fake3ds.cia",
        ], copies
        out_dir = os.path.join(tmp, "package")
        result = assemble(copies, out_dir, _progress)
        assert result["files"] == 4 and result["out_dir"] == out_dir, result
        assert result["bytes"] == sum(os.path.getsize(s) for s, _d in copies)
        assert seen and seen[-1][0] == 1.0
        problems = verify_tree(copies, out_dir, _progress)
        assert problems == [], problems

        # verify must catch damage
        victim = os.path.join(out_dir, "fake3ds", "template.ini")
        with open(victim, "a", encoding="utf-8") as fh:
            fh.write("tampered")
        assert verify_tree(copies, out_dir, _progress), "tampering was not detected"
        assemble(copies, out_dir, _progress)  # restore

        # escape guard
        try:
            assemble([(template, "../escape.txt")], out_dir, _progress)
        except OutputError:
            pass
        else:
            raise AssertionError("assemble() allowed a '..' escape")

        # copy to SD (a temp dir standing in for the card) + guards
        sd_root = os.path.join(tmp, "sdcard")
        os.makedirs(sd_root)
        sd_result = copy_to_sd(out_dir, sd_root, _progress, verify=True)
        assert sd_result["files"] == 4, sd_result
        assert verify_tree(copies, sd_root, _progress) == []
        for bad_root in (os.path.join(tmp, "no-such-card"), "/"):
            try:
                copy_to_sd(out_dir, bad_root, _progress)
            except OutputError:
                pass
            else:
                raise AssertionError(f"copy_to_sd() accepted bad root {bad_root!r}")

        # zip: entries are the relative paths themselves, no top folder
        zip_path = os.path.join(tmp, "package.zip")
        zip_result = make_zip(out_dir, zip_path, _progress)
        assert zip_result["files"] == 4, zip_result
        with _zipfile.ZipFile(zip_path) as zf:
            names = sorted(zf.namelist())
        assert names == sorted(d for _s, d in copies), names

        print("plan:   ", [d for _s, d in copies])
        print("assemble:", result)
        print("verify:  no problems")
        print("sd copy: ", sd_result)
        print("zip:     ", zip_result)
        print("zip entries:", names)
        print("human_size:", human_size(0), "|", human_size(4100544), "|", human_size(201152043))
        print("pb.output self-check: ALL PASS")
