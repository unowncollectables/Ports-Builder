"""Pinned release CIAs for Ports Builder.

The pins live in ``data/pins.json`` (project root, or bundled under the
same relative path by PyInstaller). Swapping a pinned release CIA is an
edit to that one JSON file only -- no code changes here.

Standard library only; no GUI code, so this is unit-testable headless.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

__all__ = [
    "project_root",
    "pins_path",
    "load_pins",
    "pin_for",
    "pinned_cia_path",
    "verify_pinned_cia",
]

_CHUNK = 1 << 20  # 1 MiB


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
            f"Could not find the pinned-releases file ({path}). "
            "The app is incomplete -- reinstall Ports Builder and try again."
        )
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or not isinstance(data.get("pins"), dict):
        raise ValueError(
            f"The pinned-releases file ({path}) is damaged. "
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
            f"There is no pinned release for '{game}'. "
            f"Known games: {', '.join(sorted(pins))}."
        )
    pin = pins[key]
    if not isinstance(pin, dict):
        raise ValueError(f"The pin for '{game}' is damaged in {pins_path()}.")
    return pin


def pinned_cia_path(game):
    """Absolute path of the bundled CIA for ``game``, or None.

    None means this game has no pinned CIA yet (e.g. Jak, which is
    still in development and has ``cia_file: null`` in pins.json).
    The path is returned whether or not the file exists on disk;
    use :func:`verify_pinned_cia` before shipping it.
    """
    pin = pin_for(game)
    cia_file = pin.get("cia_file")
    if not cia_file:
        return None
    if os.path.isabs(cia_file):
        return cia_file
    return os.path.join(project_root(), cia_file)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_pinned_cia(game):
    """True only if the bundled CIA for ``game`` matches its pin exactly.

    Checks that the file exists, that its size equals ``cia_size`` and
    that its SHA-256 equals ``cia_sha256``. Returns False (never raises)
    for a game with no pinned CIA, a missing file, or any mismatch --
    the app must refuse to ship a CIA for which this returns False.
    """
    try:
        pin = pin_for(game)
    except Exception:
        return False
    path = pinned_cia_path(game)
    if not path or not pin.get("cia_sha256"):
        return False
    try:
        if not os.path.isfile(path):
            return False
        expected_size = pin.get("cia_size")
        if expected_size is not None and os.path.getsize(path) != int(expected_size):
            return False
        return _sha256(path) == str(pin["cia_sha256"]).lower()
    except (OSError, ValueError):
        return False
