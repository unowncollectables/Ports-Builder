"""Pinned builds and their payloads for Ports Builder.

The pins live in ``data/pins.json`` (project root, or bundled under
the same relative path by PyInstaller). Each pin points at a payload
directory under ``assets/payload/<game>/``: the pinned build carried
in non-CIA form (program code, icon, banner, packaging parts, each
recorded with its size and SHA-256 in the payload's own
``manifest.json``). No finished ``.cia`` is ever bundled -- the app
assembles the installer from the payload on the user's machine
during the Build step (see :mod:`pb.cia`).

Swapping in a new pinned build means regenerating that game's
payload with ``tools/make_payload.py`` and updating its pins.json
entry -- no code changes here.

Standard library only; no GUI code, so this is unit-testable headless.
"""

from __future__ import annotations

import os
import sys

__all__ = [
    "project_root",
    "pins_path",
    "load_pins",
    "pin_for",
    "payload_path",
    "payload_manifest",
    "verify_payload",
]

try:
    from . import cia as _cia
except ImportError:  # running as loose scripts, not a package
    import cia as _cia  # type: ignore


def project_root():
    """Folder that ``assets/`` and ``data/`` are relative to.

    Frozen (PyInstaller): ``sys._MEIPASS`` when it actually holds the
    bundle, else the folder this file lives two levels up from
    (``pb/pins.py`` -> ``pb/`` -> project root).
    """
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass and os.path.isdir(os.path.join(meipass, "data")):
        return meipass
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pins_path():
    """Full path of ``data/pins.json``."""
    return os.path.join(project_root(), "data", "pins.json")


def load_pins():
    """Load and return the whole pins document as a dict.

    Raises FileNotFoundError / ValueError with a plain-English message
    if the file is missing or is not the expected JSON object.
    """
    path = pins_path()
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f"Could not find the pinned-builds file ({path}). "
            "The app is incomplete -- reinstall Ports Builder and try again."
        )
    import json
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("pins"), dict):
        raise ValueError(
            f"The pinned-builds file ({path}) is damaged. "
            "Reinstall Ports Builder and try again."
        )
    return data


def pin_for(game):
    """Return the pin dict for ``game`` (e.g. ``"sam"``, ``"jk"``, ``"jak"``).

    Raises KeyError with a plain-English message for an unknown game.
    """
    pins = load_pins()["pins"]
    key = str(game).lower() if game is not None else ""
    if key not in pins:
        raise KeyError(
            f"There is no pinned build for '{game}'. "
            f"Known games: {', '.join(sorted(pins))}."
        )
    pin = pins[key]
    if not isinstance(pin, dict):
        raise ValueError(f"The pin for '{game}' is damaged in {pins_path()}.")
    return pin


def payload_path(game):
    """Absolute path of the payload directory for ``game``, or None.

    None means this game has no payload yet (e.g. Jak, which is still
    in development and has ``payload_dir: null`` in pins.json). The
    path is returned whether or not the directory exists on disk;
    use :func:`verify_payload` before building from it.
    """
    pin = pin_for(game)
    payload_dir = pin.get("payload_dir")
    if not payload_dir:
        return None
    if os.path.isabs(payload_dir):
        return payload_dir
    return os.path.join(project_root(), payload_dir)


def payload_manifest(game):
    """The payload's own manifest dict for ``game`` (identity + parts)."""
    path = payload_path(game)
    if path is None:
        raise KeyError(f"There is no payload for '{game}' yet.")
    manifest, _parts = _cia.load_payload(path)
    return manifest


def verify_payload(game):
    """True only if the payload for ``game`` matches its manifest.

    Every payload part must exist with the size and SHA-256 recorded
    in the payload's ``manifest.json``, and the manifest's identity
    (title ID, raw version) must agree with the pin in
    ``data/pins.json``. Returns False (never raises) for a game with
    no payload, a missing file, or any mismatch -- the app must
    refuse to build for a game for which this returns False.
    """
    try:
        pin = pin_for(game)
        path = payload_path(game)
        if not path or not os.path.isdir(path):
            return False
        manifest, parts = _cia.load_payload(path)
        if _cia.verify_payload_parts(manifest, parts):
            return False
        if str(manifest.get("title_id", "")).lower() != \
                str(pin.get("title_id", "")).lower():
            return False
        if pin.get("title_version_raw") is not None and \
                int(manifest.get("title_version_raw", -1)) != \
                int(pin["title_version_raw"]):
            return False
        return True
    except Exception:
        return False
