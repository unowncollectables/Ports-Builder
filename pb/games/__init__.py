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
