#!/usr/bin/env python3
"""PORTS BUILDER -- entry point.

Thin on purpose: adjust sys.path when frozen, build the Tk root via
pb.app.main() (which owns the plain-English crash policy), and exit
with its status. Run from the project root:

    python3 ports_builder.py

Everything else lives in the pb package.
"""

import os
import sys


def _fix_path():
    """Make `import pb` work from a source run and from a frozen exe.

    Source: the folder containing this file (the project root) goes on
    sys.path if it isn't already. Frozen (PyInstaller): resources and
    the package unpack under sys._MEIPASS, which takes the same slot.
    """
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.abspath(__file__))
    if base and base not in sys.path:
        sys.path.insert(0, base)


def main():
    _fix_path()
    from pb.app import main as app_main
    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
