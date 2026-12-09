# Changelog

All notable changes to Ports Builder are recorded here, in [Keep a Changelog](https://keepachangelog.com/) format.

> **Unreleased:** Ports Builder is local-first for now — there is no public release yet. The entry below describes the initial build as it stands in this repository.

## [0.1.0]

### Added

- App shell with a game picker covering all three ports: Serious Sam, Star Wars Jedi Knight: Jedi Academy, and Jak and Daxter.
- Serious Sam module: builds The First Encounter, The Second Encounter, or both together under one installer, with full hash validation of the `.gro` archives against the known-good retail files.
- Jedi Academy module: full hash validation of `assets0.pk3`–`assets3.pk3` from the install's `base` folder.
- Jak and Daxter placeholder slot: visible in the picker, greyed out on purpose while the port is in development — it builds nothing yet.
- Pinned installer CIAs, verified against `data/pins.json` before use: Serious Sam **Build 49** (v1.49.0) and Jedi Academy **M5B25** (v30.0.0). The builder ships these exact tested builds; it compiles nothing.
- Output to a folder on the PC, a single `.zip` file, or straight onto the SD card, with optional verify-after-copy that reads everything back and checks it matches.
- Plain-English help and tooltips throughout, including per-file explanations of what went wrong and how to fix it when a check fails.
- Windows `.exe` release plumbing: `build_exe.bat` for local builds and a GitHub Actions workflow that builds `PortsBuilder.exe` from a `v*` tag and attaches it to the release.
- A no-game-data guard (`tools/check_no_game_data.py`) that fails the release if any game-data file ever enters the tree — users always supply their own game files.
- Serious Sam's controls settings file (`Controls0.ctl`) is taken from the user's own First Encounter install at build time instead of being bundled: it ships with the retail game, so it follows the same bring-your-own rule as the game data. It is sanity-checked only (present, plausible, looks like a controls file) — never hash-compared — so users keep their own bindings.
