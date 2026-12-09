# Releasing Ports Builder

Ports Builder follows the same flow as the Pokémon patch-builder: bump the
version, tag `v*`, and GitHub Actions builds `PortsBuilder.exe` on a Windows
runner and attaches it to the release. The exe contains only the builder
code, the port payloads (each pinned build in non-CIA form) and text
templates — no game data and no finished `.cia` is ever involved; users
supply their own game files, and the app assembles each game's installer
on the user's machine at build time.

> **Note (Dec 9, 2026):** the GitHub repo still contains an `assets/cia/`
> folder from the first push, holding the two finished `.cia` files that
> were bundled before the builder-makes-the-CIA design landed. Per Nate's
> ruling ("leave until next push then you can remove them"), the **next
> push removes that folder** from the repo. The local project tree no
> longer has it.

## Cutting a release

1. **Bump the version** in `pb/__init__.py` (`VERSION = "x.y.z"`).
2. **Run the guard and the tests** before tagging:
   - `python tools/check_no_game_data.py` — must print PASS. It fails if any
     game-data file (`.gro`, `.pk3`, `.iso`, `.nds`, `.sav`, `.wld`, `.tex`),
     any finished `.cia` anywhere in the tree, any non-payload file under
     `assets/payload/`, or any file over 8 MiB has crept in.
   - Run the test suite under `tests/`.
3. **Tag and push the tag:** `git tag vX.Y.Z` (matching the version from
   step 1), then push the tag. The `release-exe.yml` workflow runs on
   `windows-latest`, installs PyInstaller, bundles `ports_builder.py` with
   the manifests, `data/pins.json`, templates, port payloads and icon,
   uploads the exe as a workflow artifact, and attaches it to the GitHub
   release. The workflow can also be run manually (`workflow_dispatch`) to
   get a test exe without a release.

To build the same exe locally on Windows instead, double-click
`build_exe.bat` — it runs the identical PyInstaller command and copies
`PortsBuilder.exe` next to it.

## Swapping a pinned build

A pinned build is carried as a payload under `assets/payload/<game>/` —
the build in non-CIA form, with every part hashed in that folder's
`manifest.json`. To pin a new build:

1. Build the new port build's `.cia` locally the usual way (it never
   enters the repo).
2. Split it into a payload and attach the game's banner:
   `python tools/make_payload.py <game> <path-to-new.cia> --banner`.
   This replaces the payload parts and manifest, and proves the split
   is lossless (the assembler reproduces the original CIA byte-for-byte
   before the banner is added).
3. Update the game's entry in `data/pins.json` (build label, version,
   raw version) to match.
4. Re-run `python tools/check_no_game_data.py` and the tests, then cut a
   release as above.
