"""Game specifications for Ports Builder.

Each game is a pure-data SPEC dict in its own module (sam.py,
jk.py, jak.py); the generic wizard consumes them. Modules are
imported lazily by get_spec() so loading one game never pulls in
another. Standard library only; no GUI code.
"""

from __future__ import annotations

import importlib

__all__ = ["GAME_KEYS", "get_spec", "all_specs", "run_self_check"]

GAME_KEYS = ["sam", "jk", "jak"]

# Static references to the per-game modules -- load-bearing, do not
# remove. get_spec() finds the modules through importlib with a
# computed name, which PyInstaller's static analysis cannot see, so a
# frozen .exe built without these plain imports ships with NO game
# modules at all: all_specs() raises, the app shell silently falls
# back to empty specs, and every wizard opens on a first step with no
# folder pickers (the v0.1.0 first-step dead end). These imports make
# the bundler include the modules; get_spec()'s lazy import then just
# returns the already-loaded module. Each import is guarded so one
# broken game module degrades alone instead of taking the package
# down with it.
try:
    from . import sam as _sam_module  # noqa: F401
except Exception:  # pragma: no cover - a broken game module
    _sam_module = None
try:
    from . import jk as _jk_module  # noqa: F401
except Exception:  # pragma: no cover - a broken game module
    _jk_module = None
try:
    from . import jak as _jak_module  # noqa: F401
except Exception:  # pragma: no cover - a broken game module
    _jak_module = None


def get_spec(key):
    """Return the SPEC dict for ``key`` (one of GAME_KEYS).

    The game's module is imported lazily on first use.
    Raises KeyError for an unknown key.
    """
    if key not in GAME_KEYS:
        raise KeyError(
            f"There is no game called '{key}'. Known games: {', '.join(GAME_KEYS)}."
        )
    module = importlib.import_module(f".{key}", __name__)
    return module.SPEC


def all_specs():
    """Return every game's SPEC dict, in card order (GAME_KEYS order)."""
    return [get_spec(key) for key in GAME_KEYS]


def run_self_check():
    import os

    from pb.helptext import GAMES_TEXT
    from pb.manifests import load_manifest
    from pb.pins import load_pins

    # pb/games/__init__.py -> pb/games/ -> pb/ -> project root
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )
    pins = load_pins()["pins"]

    for spec in all_specs():
        key = spec["key"]
        assert spec["name"] == GAMES_TEXT[key]["name"], (key, spec["name"])
        print(f"{key}: {spec['name']} (placeholder={spec['placeholder']})")

        if not spec["placeholder"]:
            assert key in pins, f"pins.json has no pin for '{key}'"

        for part in spec["parts"]:
            manifest = load_manifest(part["manifest"])
            assert manifest.get("id") == part["manifest"], manifest.get("id")
            print(f"  part {part['manifest']}: manifest OK "
                  f"({len(manifest.get('files') or [])} files, "
                  f"required={part['required']})")

        for manifest_id, pairs in spec["templates"].items():
            for src, dest in pairs:
                path = os.path.join(project_root, src)
                assert os.path.isfile(path), f"missing template source: {src}"
                print(f"  template {manifest_id}: {src} -> {dest} OK")

    jak = get_spec("jak")
    assert jak["placeholder"] is True and jak["parts"] == [], jak

    print("games self-check: ALL PASS "
          f"({len(GAME_KEYS)} games, jak is placeholder with zero parts)")


if __name__ == "__main__":
    run_self_check()
