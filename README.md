# Ports Builder

Ports Builder is one Windows app that prepares three New Nintendo 3DS ports — **Serious Sam**, **Star Wars Jedi Knight: Jedi Academy**, and **Jak and Daxter** — for your console. You supply the game files from your own PC copies of the games; the builder checks every file against the known-good retail version, then puts together a package for your 3DS SD card: the game data in the right folders, plus an installer file (a `.cia`) so the game appears on your HOME Menu. You need a New 3DS, New 3DS XL or New 2DS XL with custom firmware (the setup that can run FBI).

## No game data included or downloaded

**Ports Builder contains no game data at all, and it never downloads any.** No levels, no music, no artwork — nothing from any game is in this app. Everything game-related in the finished package is copied from *your own copy* of the game, on your PC, at build time. If you don't own a game here, the builder cannot make it for you — both Serious Sam and Jedi Academy are sold cheaply on Steam and GOG. The builder also never changes your game files: for Serious Sam and Jedi Academy it only checks them and copies them, exactly as they are.

## Download & run

- **Easy way (when releases exist):** download `PortsBuilder.exe` from this project's GitHub **Releases** page and double-click it. No install, nothing else needed.
- **From source:** you need Python 3.12. There are no other dependencies — the app uses only what Python ships with. Run:

  ```
  python3 ports_builder.py
  ```

## How to use

Four short steps, the same for every game:

1. **Pick the game** on the home screen.
2. **Show the builder where the game lives** on this PC (Browse, or accept the install it finds for you — it looks in Steam's usual places).
3. **Let it check your files.** "Check my files" reads every needed file and compares it with the known-good copy. Nothing is copied or changed during the check, and if a file is missing or different, the builder tells you which one and what to do.
4. **Choose where the finished package goes** — a folder on this PC, a single `.zip` file, or straight onto your SD card — then press **Build**. All three choices start with the same package; direct SD copies preserve Serious Sam settings already on the card. Leave "Verify after copying" on for SD cards: it reads everything back and catches a bad card.

What you need, per game:

- **Serious Sam** — your own PC copy of *The First Encounter* (required) and/or *The Second Encounter* (optional). Point the builder at the install folder: The First Encounter's folder contains `1_00c.gro`; The Second Encounter's contains `SE1_00.gro`. These `.gro` files are the game's archives. You can build The First Encounter on its own or both together — one installer covers both, and you pick which to play inside the game. Space: about 320 MB for TFE alone, about 380 MB for TSE alone, about 700 MB for both.
- **Jedi Academy** — your own PC copy of *Star Wars Jedi Knight: Jedi Academy*. Point the builder at the **base** folder inside the install — the folder containing `assets0.pk3`, `assets1.pk3`, `assets2.pk3` and `assets3.pk3`. (If you pick the folder above `base`, the builder will tell you.) Space: about 1.3 GB.
- **Jak and Daxter** — **in development, and greyed out on purpose.** The port isn't finished, and how its files will be put together is still settling, so the builder can't check or copy any Jak files yet. There's nothing to do and nothing to install to unlock it; when the port is ready, an updated builder will switch it on.

## What lands on the SD card

Always the same layout, at the top (the root) of the card:

```
sam3ds/          Serious Sam: The First Encounter data
sam3ds-tse/      Serious Sam: The Second Encounter data (if you built it)
jka/base/        Jedi Academy data, inside the jka folder
cias/sam3ds.cia  Serious Sam installer (one file covers both encounters)
cias/jka3ds.cia  Jedi Academy installer
```

**Installing with FBI (3 lines):** Put the card back in the 3DS and open FBI → go to **SD**, then **cias**, pick the `.cia` and choose **Install and delete CIA**. Wait for it to finish, press HOME, and launch the game from its new icon. Keep the data folders (`sam3ds`, `sam3ds-tse`, `jka`) on the card — the game reads them every time it runs; the `.cia` itself can be deleted after installing.

**Already have Serious Sam installed?** Back up your saves and settings, then copy and install just the new `cias/sam3ds.cia` over the existing app. The builder's direct SD option also keeps existing `Controls0.ctl` and `PersistentSymbols.ini` for either encounter. If copying a folder or extracting a zip by hand, don't replace those files.

## Which builds are pinned

The builder carries **exact, tested builds** of each port — and, like the Pokémon patch-builder, it **makes the installer itself, on your machine, during the Build step**. A finished `.cia` is never shipped, in the repo or in any release:

| Game | Pinned build | Version |
|---|---|---|
| Serious Sam | Build 52 | 1.52.0 |
| Jedi Academy | M5B25 | 30.0.0 |
| Jak and Daxter | — (in development) | — |

"Pinned" means the builder carries each build as a **payload**: the port's own program code, icon, banner and packaging parts in non-CIA form, under `assets/payload/<game>/`, with every part's size and SHA-256 recorded in that payload's `manifest.json` (the index lives in `data/pins.json`). Before building, the app verifies every part against its manifest; when you press Build, it assembles the installer from those parts — same title ID, same version, same executable as the pinned build — and checks the finished installer before it goes anywhere near your SD card.

Serious Sam 1.52.0 assembles byte-for-byte as tested, including its original HOME Menu icon and no additional builder-only banner or sound. Jedi Academy retains its custom HOME Menu banner.

## Troubleshooting

The in-app **Help** tab covers the file problems in detail ("It says a file is wrong — now what?"). The top three causes:

1. **Wrong folder** — you picked a folder near the game instead of the one containing the archives (for Jedi Academy, pick `base` itself, not the folder above it).
2. **Different edition** — a regional release, re-release or bundle version can ship slightly different files. These ports were built and tested against the standard PC releases on Steam and GOG; a different edition won't match, and no setting fixes that.
3. **Modded files** — mods or fan patches that replace the main archives (`.gro` / `.pk3`) mean the files are no longer the originals. Point the builder at a clean, unmodded install (in Steam: right-click the game → Properties → Installed Files → *Verify integrity of game files*).

In every case your original files are safe: the builder only reads them, and stops before copying anything if a check fails.

## For developers

**Project layout:**

- `pb/` — the app itself: window and wizard code, validation (`validate.py`), output/package building (`output.py`), pinned-build handling (`pins.py`), the pure-Python CIA assembler (`cia.py`), and `helptext.py`, which holds *every* word the app shows the user (labels, tooltips, help pages, error messages) so the writing can be reviewed in one place.
- `data/` — `pins.json` (the pinned builds: which payload each game uses, build label, version, title ID) and `data/manifests/` (the known-good file lists each game is checked against).
- `templates/` — the port author's own small config files shipped with a package (Sam's PersistentSymbols.ini). No game data. Anything that ships with a retail game is never bundled: Sam's controls file (Controls0.ctl), for example, is copied from the user's own install at build time, like the game data itself.
- `tools/` — `check_no_game_data.py` (the guard, below), manifest and icon generators, `make_payload.py` (splits a finished build's CIA into a payload — maintainer-side, run locally), and `make_banners.py` (the original banner art and sounds).
- `assets/payload/<game>/` — each pinned build in non-CIA form: program code, icon, banner, packaging parts and a `manifest.json` hashing every part. Never a finished `.cia`.
- `tests/` — the self-test suite.
- `docs/RELEASING.md` — the full release procedure.

**Running the tests:**

```
python tests/selftest.py
python tools/check_no_game_data.py   # must print PASS
```

**Building the exe:** on Windows, double-click `build_exe.bat` (PyInstaller, one file). Releases are built by GitHub Actions instead: bump `VERSION` in `pb/__init__.py`, run the guard and tests, tag `v*`, and the `release-exe.yml` workflow builds `PortsBuilder.exe` on a Windows runner and attaches it to the release. See `docs/RELEASING.md`.

**The no-game-data rule for contributors:** nothing from any game may ever enter this repo — no `.gro`, `.pk3`, `.iso` or other game-data files, no finished `.cia` anywhere (installers are assembled at build time, never shipped), `assets/payload/` holds only `.bin`/`.cbmd`/`manifest.json` payload parts, and no file over 8 MiB anywhere. `tools/check_no_game_data.py` enforces this and must pass before any release. All game data reaches a user's SD card only from that user's own copy, at build time, on their machine.

## License and credits

Ports Builder's own code is by **Ghost for Unown Collectables**. The ports are built on the games' openly released engine source code — **Serious Engine** (Serious Sam) and **OpenJK** (Jedi Academy) — which are published under the GNU General Public License (GPL), and the ports follow that licence. The games themselves are **not** covered by the GPL, are **not** included in this project, and remain the property of their owners: Serious Sam is a product of Croteam and its publishers; Jedi Academy is a product of Raven Software, LucasArts and their successors.
