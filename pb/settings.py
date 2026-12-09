"""Tiny JSON settings store for Ports Builder.

Settings live at ``~/.ports_builder.json`` -- the same pattern as the
patch-builder's ``~/.p3ds_builder.json`` handling: load with defaults
merged under whatever is in the file, never crash on a corrupt file,
and save atomically-ish (write a temp file in the same folder, then
replace) so a crash mid-save cannot leave a half-written file.

Standard library only; no GUI code, so this is unit-testable headless.
"""

from __future__ import annotations

import copy
import json
import os
import tempfile

__all__ = ["SETTINGS_FILE", "DEFAULTS", "default_settings", "load_settings", "save_settings"]

SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".ports_builder.json")

DEFAULTS = {
    "out_dir": "~/Documents/Ports Builder Builds",
    "sd_root": "",
    "verify_after_copy": True,
    "text_scale": 1.0,
    "last_game": None,
    "paths": {},
}


def default_settings():
    """A fresh deep copy of the default settings."""
    return copy.deepcopy(DEFAULTS)


def load_settings():
    """Return the saved settings merged over the defaults.

    Any key missing from the file (or any corrupt / unreadable /
    non-object file at all) falls back to its default. The nested
    ``paths`` dict is merged key-by-key rather than replaced, so a
    file that only records one game's path keeps the rest.
    Never raises.
    """
    out = default_settings()
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return out
    if not isinstance(data, dict):
        return out
    for key, value in data.items():
        if key == "paths" and isinstance(value, dict) and isinstance(out.get("paths"), dict):
            merged = dict(out["paths"])
            merged.update(value)
            out["paths"] = merged
        else:
            out[key] = value
    return out


def save_settings(d):
    """Save settings dict ``d`` to ``~/.ports_builder.json``.

    Atomic-ish: the JSON is written to a temp file in the same folder
    and then ``os.replace``d over the real file. Returns True on
    success, False if the save failed (never raises).
    """
    folder = os.path.dirname(SETTINGS_FILE) or "."
    tmp = None
    try:
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".ports_builder-", suffix=".tmp", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, SETTINGS_FILE)
        tmp = None
        return True
    except Exception:
        return False
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
