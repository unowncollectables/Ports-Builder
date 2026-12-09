"""Loading game manifests for Ports Builder.

Manifests are small JSON files in ``data/manifests/`` next to the app
(source layout) or bundled under that same relative path by PyInstaller.
Standard library only; no GUI code, so this is unit-testable headless.
"""

from __future__ import annotations

import json
import os
import sys

__all__ = ["manifest_path", "manifests_dir", "load_manifest", "list_manifests"]


def _source_manifests_dir():
    # pb/manifests.py -> pb/ -> project root -> data/manifests/
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, "data", "manifests")


def manifests_dir():
    """Folder holding the manifest JSON files, in source or bundled form."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        for candidate in (
            os.path.join(meipass, "data", "manifests"),
            os.path.join(meipass, "manifests"),
        ):
            if os.path.isdir(candidate):
                return candidate
        # Frozen but the folder was not found above: still prefer the
        # bundle path so error messages point at the expected place.
        return os.path.join(meipass, "data", "manifests")
    return _source_manifests_dir()


def manifest_path(name=None):
    """Path to the manifests folder, or to one manifest file inside it.

    ``manifest_path()`` -> the manifests directory.
    ``manifest_path("sam-tfe")`` / ``manifest_path("sam-tfe.json")`` ->
    the full path of that manifest file.
    """
    folder = manifests_dir()
    if not name:
        return folder
    name = str(name)
    if os.path.isabs(name) or os.sep in name or (os.altsep and os.altsep in name):
        return name
    if not name.lower().endswith(".json"):
        name += ".json"
    return os.path.join(folder, name)


def load_manifest(name_or_path):
    """Load and return a manifest dict.

    Accepts a manifest id (``"sam-tfe"``), a bare file name
    (``"sam-tfe.json"``), or a path to a JSON file.
    Raises FileNotFoundError with a plain-English message if not found.
    """
    if not name_or_path:
        raise FileNotFoundError("No manifest was named, so there is nothing to load.")
    raw = str(name_or_path)

    candidates = []
    if os.path.isfile(raw):
        candidates.append(raw)
    candidates.append(manifest_path(raw))

    for candidate in candidates:
        if os.path.isfile(candidate):
            with open(candidate, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError(f"Manifest {candidate} is not a JSON object.")
            return data

    # Last resort: match by the "id" inside each manifest in the data dir.
    folder = manifests_dir()
    if os.path.isdir(folder):
        wanted = os.path.splitext(os.path.basename(raw))[0]
        for entry in sorted(os.listdir(folder)):
            if not entry.lower().endswith(".json"):
                continue
            path = os.path.join(folder, entry)
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("id") == wanted:
                return data

    raise FileNotFoundError(
        f"Could not find a manifest called '{raw}'. "
        f"Looked in {folder}. Check the name and try again."
    )


def list_manifests():
    """Ids of every manifest found in the data dir (sorted, no duplicates)."""
    folder = manifests_dir()
    ids = []
    if not os.path.isdir(folder):
        return ids
    for entry in sorted(os.listdir(folder)):
        if not entry.lower().endswith(".json"):
            continue
        path = os.path.join(folder, entry)
        manifest_id = os.path.splitext(entry)[0]
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and data.get("id"):
                manifest_id = str(data["id"])
        except (OSError, ValueError):
            pass
        if manifest_id not in ids:
            ids.append(manifest_id)
    return ids
