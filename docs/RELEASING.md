# Releasing Ports Builder

Ports Builder follows the same flow as the Pokémon patch-builder: bump the
version, tag `v*`, and GitHub Actions builds `PortsBuilder.exe` on a Windows
runner and attaches it to the release. The exe contains only the builder
code, the port author's own CIAs and text templates — no game data is ever
involved; users supply their own game files.

## Cutting a release

1. **Bump the version** in `pb/__init__.py` (`VERSION = "x.y.z"`).
2. **Run the guard and the tests** before tagging:
   - `python tools/check_no_game_data.py` — must print PASS. It fails if any
     game-data file (`.gro`, `.pk3`, `.iso`, `.nds`, `.sav`, `.wld`, `.tex`),
     any non-`.cia` file under `assets/cia/`, or any file over 8 MiB outside
     `assets/cia/` has crept into the tree.
   - Run the test suite under `tests/`.
3. **Tag and push the tag:** `git tag vX.Y.Z` (matching the version from
   step 1), then push the tag. The `release-exe.yml` workflow runs on
   `windows-latest`, installs PyInstaller, bundles `ports_builder.py` with
   the manifests, `data/pins.json`, templates, bundled CIAs and icon, uploads
   the exe as a workflow artifact, and attaches it to the GitHub release.
   The workflow can also be run manually (`workflow_dispatch`) to get a test
   exe without a release.

To build the same exe locally on Windows instead, double-click
`build_exe.bat` — it runs the identical PyInstaller command and copies
`PortsBuilder.exe` next to it.

## Swapping a pinned CIA

A bundled CIA is pinned in `data/pins.json` so the builder can verify it
before installing. To swap one:

1. Replace the file under `assets/cia/` with the new `.cia` (that folder may
   contain `*.cia` files only).
2. Edit its entry in `data/pins.json`: update the **hash**, **size** and
   **label** to match the new file.
3. Re-run `python tools/check_no_game_data.py` and the tests, then cut a
   release as above.
