"""Headless self-test suite for Ports Builder.

Run from the project root:

    python3 -m tests.selftest

Python 3.12 standard library only (unittest). No display is required
and no real game data is used: every file a test creates is synthetic
and lives in a temporary directory, so the suite is safe to run
anywhere. Exits non-zero if any test fails (standard unittest.main
behaviour).
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import string
import subprocess
import sys
import tempfile
import unittest
import zipfile

# Project root: tests/selftest.py -> tests/ -> project root.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from pb.games import all_specs, get_spec  # noqa: E402
from pb.helptext import ERROR_TEXT, GAMES_TEXT, HELP_SECTIONS, WIZARD_TEXT  # noqa: E402
from pb.manifests import list_manifests, load_manifest  # noqa: E402
from pb.output import OutputError, assemble, copy_to_sd, make_zip, plan_copies, verify_tree  # noqa: E402
from pb.cia import (assemble_cia, load_payload, parse_cia,  # noqa: E402
                    verify_payload_parts)
from pb.pins import load_pins, payload_path, pin_for, verify_payload  # noqa: E402
from pb.validate import check_settings_file, find_root, validate_part  # noqa: E402

SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _entry(name, data, what):
    """A manifest file entry describing the synthetic bytes ``data``."""
    return {
        "src": name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "what": what,
    }


# ---------------------------------------------------------------------------
# 1. Manifests
# ---------------------------------------------------------------------------

class ManifestTests(unittest.TestCase):
    EXPECTED_COUNTS = {"sam-tfe": 43, "sam-tse": 8, "jk-academy": 4}
    EXPECTED_DEST_ROOTS = {
        "sam-tfe": "sam3ds/data",
        "sam-tse": "sam3ds-tse/data",
        "jk-academy": "jka/base",
    }
    SCHEMA_KEYS = {"id", "game", "part_label", "dest_root",
                   "anchor_files", "wrong_game", "files"}

    @classmethod
    def setUpClass(cls):
        cls.manifests = {mid: load_manifest(mid) for mid in cls.EXPECTED_COUNTS}

    def test_all_three_load_by_id(self):
        for manifest_id in self.EXPECTED_COUNTS:
            with self.subTest(manifest=manifest_id):
                self.assertEqual(self.manifests[manifest_id].get("id"), manifest_id)
        self.assertEqual(set(list_manifests()), set(self.EXPECTED_COUNTS))

    def test_schema_keys_present(self):
        for manifest_id, manifest in self.manifests.items():
            with self.subTest(manifest=manifest_id):
                self.assertTrue(
                    self.SCHEMA_KEYS.issubset(set(manifest)),
                    f"{manifest_id} is missing schema keys: "
                    f"{sorted(self.SCHEMA_KEYS - set(manifest))}",
                )

    def test_file_counts_exact(self):
        for manifest_id, expected in self.EXPECTED_COUNTS.items():
            with self.subTest(manifest=manifest_id):
                self.assertEqual(len(self.manifests[manifest_id]["files"]), expected)

    def test_every_entry_shape(self):
        for manifest_id, manifest in self.manifests.items():
            for entry in manifest["files"]:
                with self.subTest(manifest=manifest_id, src=entry.get("src")):
                    self.assertTrue(entry.get("src"))
                    self.assertIsInstance(entry.get("size"), int)
                    self.assertGreater(entry["size"], 0)
                    self.assertRegex(str(entry.get("sha256", "")), SHA256_HEX_RE)
                    self.assertTrue(entry.get("what"))

    def test_dest_roots(self):
        for manifest_id, expected in self.EXPECTED_DEST_ROOTS.items():
            with self.subTest(manifest=manifest_id):
                self.assertEqual(self.manifests[manifest_id].get("dest_root"), expected)

    def test_no_entry_mentions_saves_or_warped(self):
        for manifest_id, manifest in self.manifests.items():
            whole = json.dumps(manifest).lower()
            with self.subTest(manifest=manifest_id):
                self.assertNotIn("saves", whole)
                self.assertNotIn("warped", whole)
            for entry in manifest["files"]:
                blob = json.dumps(entry).lower()
                self.assertNotIn("saves", blob)
                self.assertNotIn("warped", blob)

    def test_sam_wrong_game_entries_point_at_each_other(self):
        tfe_means = {e.get("means_id") for e in self.manifests["sam-tfe"]["wrong_game"]}
        tse_means = {e.get("means_id") for e in self.manifests["sam-tse"]["wrong_game"]}
        self.assertIn("sam-tse", tfe_means)
        self.assertIn("sam-tfe", tse_means)


# ---------------------------------------------------------------------------
# 2. Pins and payloads
# ---------------------------------------------------------------------------

class PinTests(unittest.TestCase):
    EXPECTED_TITLE_IDS = {
        "sam": "0x00040000053A1300",
        "jk": "0x0004000004A4C200",
        "jak": "0x0004000004A4D000",
    }

    def test_load_pins_parses(self):
        data = load_pins()
        self.assertIsInstance(data, dict)
        self.assertIsInstance(data.get("pins"), dict)
        self.assertEqual(set(data["pins"]), {"sam", "jk", "jak"})

    def test_sam_and_jk_payloads_verify(self):
        self.assertTrue(verify_payload("sam"))
        self.assertTrue(verify_payload("jk"))
        for game in ("sam", "jk"):
            path = payload_path(game)
            self.assertIsNotNone(path)
            self.assertTrue(os.path.isdir(path), path)
            self.assertTrue(os.path.isfile(os.path.join(path, "manifest.json")))

    def test_jak_has_no_payload(self):
        self.assertIsNone(payload_path("jak"))
        self.assertFalse(verify_payload("jak"))

    def test_title_ids(self):
        for game, expected in self.EXPECTED_TITLE_IDS.items():
            with self.subTest(game=game):
                self.assertEqual(pin_for(game).get("title_id"), expected)

    def test_no_finished_cia_in_project(self):
        # A finished .cia is a build output, never shipped content.
        offenders = []
        for base, _dirs, files in os.walk(PROJECT_ROOT):
            if ".git" in base.split(os.sep):
                continue
            for name in files:
                if name.lower().endswith(".cia"):
                    offenders.append(os.path.join(base, name))
        self.assertEqual(offenders, [])


class CiaTests(unittest.TestCase):
    """The pure-Python CIA assembler, checked against the payloads."""

    def _payload(self, game):
        path = payload_path(game)
        self.assertIsNotNone(path)
        manifest, _parts = load_payload(path)
        return path, manifest

    def test_assembler_reproduces_pinned_builds_without_banner(self):
        # With the banner excluded, assembly must reproduce the pinned
        # build's CIA byte-for-byte (the payload split is lossless).
        for game in ("sam", "jk"):
            with self.subTest(game=game):
                path, manifest = self._payload(game)
                cia = assemble_cia(path, include_banner=False)
                self.assertEqual(hashlib.sha256(cia).hexdigest(),
                                 manifest["origin"]["cia_sha256"])
                self.assertEqual(len(cia), manifest["origin"]["cia_size"])

    def test_sam_default_cia_byte_identical_to_tested_install(self):
        path, manifest = self._payload("sam")
        self.assertEqual(pin_for("sam")["engine_version"], "1.52.0")
        self.assertEqual(manifest["title_version_raw"], 1856)
        cia = assemble_cia(path)
        self.assertEqual(hashlib.sha256(cia).hexdigest(),
                         "262d86a7f5750ea92b0f0e86b39a9a7881bdd8050852410150861ed9c25f1380")
        self.assertEqual(parse_cia(cia)["tmd_title_id"], 0x00040000053A1300)

    def test_assembled_cia_parses_back(self):
        for game in ("sam", "jk"):
            with self.subTest(game=game):
                path, manifest = self._payload(game)
                parsed = parse_cia(assemble_cia(path))
                title_id = int(manifest["title_id"], 16)
                self.assertEqual(parsed["tmd_title_id"], title_id)
                self.assertEqual(parsed["ticket_title_id"], title_id)
                self.assertEqual(parsed["tmd_version_raw"],
                                 manifest["title_version_raw"])
                self.assertTrue(parsed["tmd_hash_ok"])
                self.assertTrue(parsed["content_info_hash_ok"])
                self.assertTrue(
                    all(e["hash_ok"] for e in parsed["exefs_files"]))
                names = [e["name"] for e in parsed["exefs_files"]]
                expected = [".code", "banner", "icon"] if game == "jk" else [".code", "icon"]
                self.assertEqual(names, expected)

    def test_jedi_academy_banner_retained(self):
        path, _manifest = self._payload("jk")
        banner = parse_cia(assemble_cia(path))["banner"]
        cgfx = banner["cgfx"]
        self.assertEqual((cgfx["texture_width"], cgfx["texture_height"]), (256, 128))
        self.assertEqual(cgfx["texture_format"], 0)  # RGBA8
        sound = banner["sound"]
        self.assertEqual(sound["channels"], 2)
        self.assertEqual(sound["sample_rate"], 32000)
        self.assertGreater(sound["seconds"], 0)
        self.assertLessEqual(sound["seconds"], 3.0)

    def test_tampered_payload_is_caught(self):
        path, _manifest = self._payload("jk")
        with tempfile.TemporaryDirectory() as tmp:
            import shutil
            copy_dir = os.path.join(tmp, "jk")
            shutil.copytree(path, copy_dir)
            code_path = os.path.join(copy_dir, "code.bin")
            with open(code_path, "r+b") as fh:
                fh.seek(100)
                original = fh.read(1)
                fh.seek(100)
                fh.write(bytes([original[0] ^ 0xFF]))
            manifest, parts = load_payload(copy_dir)
            problems = verify_payload_parts(manifest, parts)
            self.assertTrue(any("code.bin" in p for p in problems),
                            problems)


# ---------------------------------------------------------------------------
# 3. Settings (HOME redirected to a temp dir before reload)
# ---------------------------------------------------------------------------

class SettingsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_home = os.environ.get("HOME")
        os.environ["HOME"] = self._tmp.name
        import pb.settings as settings_module
        # SETTINGS_FILE is computed from ~ at import time, so reload
        # with the patched HOME for it to point inside the temp dir.
        self.settings = importlib.reload(settings_module)
        self.assertTrue(
            os.path.abspath(self.settings.SETTINGS_FILE).startswith(
                os.path.abspath(self._tmp.name) + os.sep
            ),
            f"SETTINGS_FILE did not follow patched HOME: {self.settings.SETTINGS_FILE}",
        )

    def tearDown(self):
        if self._old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._old_home
        importlib.reload(self.settings)
        self._tmp.cleanup()

    def test_defaults_load_when_no_file(self):
        self.assertFalse(os.path.exists(self.settings.SETTINGS_FILE))
        loaded = self.settings.load_settings()
        self.assertEqual(loaded, self.settings.default_settings())
        self.assertEqual(loaded, self.settings.DEFAULTS)

    def test_save_load_round_trip_preserves_values(self):
        values = self.settings.default_settings()
        values["out_dir"] = "/tmp/somewhere/builds"
        values["sd_root"] = "/tmp/fake-card"
        values["verify_after_copy"] = False
        values["text_scale"] = 1.25
        values["last_game"] = "jk"
        values["paths"] = {"sam": "/games/sam", "jk": "/games/jk"}
        self.assertTrue(self.settings.save_settings(values))
        self.assertTrue(os.path.isfile(self.settings.SETTINGS_FILE))
        self.assertEqual(self.settings.load_settings(), values)

    def test_corrupt_json_falls_back_to_defaults(self):
        with open(self.settings.SETTINGS_FILE, "w", encoding="utf-8") as fh:
            fh.write("{ this is not json ]]]")
        try:
            loaded = self.settings.load_settings()
        except Exception as exc:  # noqa: BLE001 - the test IS that it must not raise
            self.fail(f"load_settings() raised on a corrupt file: {exc!r}")
        self.assertEqual(loaded, self.settings.default_settings())

    def test_non_object_json_falls_back_to_defaults(self):
        with open(self.settings.SETTINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump(["not", "an", "object"], fh)
        self.assertEqual(self.settings.load_settings(),
                         self.settings.default_settings())


# ---------------------------------------------------------------------------
# 4. Validate (synthetic manifest + files)
# ---------------------------------------------------------------------------

class ValidateTests(unittest.TestCase):
    GOOD = b"good-contents-1234"
    SIZED = b"size-matters-12345"
    HASHED = b"hash-matters-12345"
    ANCHOR = b"anchor-contents-12"
    LEVEL = b"level-data-here!"

    def _manifest(self):
        return {
            "id": "test-tfe",
            "game": "test",
            "part_label": "The First Encounter",
            "dest_root": "test3ds/data",
            "anchor_files": ["anchor.gro"],
            "wrong_game": [
                {"file": "SE_anchor.gro", "means_id": "test-tse",
                 "means_label": "The Second Encounter"},
            ],
            "files": [
                _entry("good.gro", self.GOOD, "the good archive"),
                _entry("missing.gro", b"missing-contents", "the music archive"),
                _entry("sized.gro", self.SIZED, "the level archive"),
                _entry("hashed.gro", self.HASHED, "the data archive"),
                _entry("anchor.gro", self.ANCHOR, "main game archive"),
                _entry("Levels/level.wld", self.LEVEL, "the first level"),
            ],
        }

    def _write(self, root, rel, data):
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)

    def test_each_status_is_triggered(self):
        manifest = self._manifest()
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "game")
            os.makedirs(root)
            self._write(root, "good.gro", self.GOOD)                    # ok
            # missing.gro deliberately not written                      # missing
            self._write(root, "sized.gro", self.SIZED[:-4])             # wrong_size
            self._write(root, "hashed.gro", b"X" * len(self.HASHED))    # bad_hash
            # anchor.gro absent, but the other game's marker is here:   # wrong_game
            self._write(root, "SE_anchor.gro", b"the other game")
            self._write(root, "Levels/level.wld", self.LEVEL)           # ok

            report = validate_part(manifest, root)
            by_src = {item["src"]: item["status"] for item in report["items"]}

            self.assertEqual(by_src["good.gro"], "ok")
            self.assertEqual(by_src["Levels/level.wld"], "ok")
            self.assertEqual(by_src["missing.gro"], "missing")
            self.assertEqual(by_src["sized.gro"], "wrong_size")
            self.assertEqual(by_src["hashed.gro"], "bad_hash")
            self.assertEqual(by_src["anchor.gro"], "wrong_game")
            self.assertFalse(report["ok"])
            self.assertEqual(report["found"], 2)
            self.assertEqual(report["needed"], 6)
            wrong_msg = next(i["message"] for i in report["items"]
                             if i["status"] == "wrong_game")
            self.assertIn("The Second Encounter", wrong_msg)

    def test_fully_valid_folder_reports_ok(self):
        manifest = self._manifest()
        contents = {
            "good.gro": self.GOOD,
            "missing.gro": b"missing-contents",
            "sized.gro": self.SIZED,
            "hashed.gro": self.HASHED,
            "anchor.gro": self.ANCHOR,
            "Levels/level.wld": self.LEVEL,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "clean")
            os.makedirs(root)
            for rel, data in contents.items():
                self._write(root, rel, data)
            report = validate_part(manifest, root)
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["found"], report["needed"])
            self.assertEqual(report["needed"], len(manifest["files"]))
            self.assertTrue(all(i["status"] == "ok" for i in report["items"]))

    def test_find_root_finds_anchor_one_subfolder_down(self):
        manifest = self._manifest()
        with tempfile.TemporaryDirectory() as tmp:
            outer = os.path.join(tmp, "picked")
            inner = os.path.join(outer, "SomeGameFolder")
            os.makedirs(inner)
            self._write(inner, "anchor.gro", self.ANCHOR)
            self.assertEqual(find_root(manifest, outer), inner)
            self.assertEqual(find_root(manifest, inner), inner)

    def test_find_root_returns_none_for_empty_dir(self):
        manifest = self._manifest()
        with tempfile.TemporaryDirectory() as tmp:
            empty = os.path.join(tmp, "empty")
            os.makedirs(empty)
            self.assertIsNone(find_root(manifest, empty))
            self.assertIsNone(find_root(manifest, os.path.join(tmp, "no-such-dir")))


# ---------------------------------------------------------------------------
# 5. Output (synthetic package)
# ---------------------------------------------------------------------------

class OutputTests(unittest.TestCase):
    OUT_NAME = "fake3ds.cia"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = self._tmp.name
        self.game_root = os.path.join(tmp, "game")
        os.makedirs(os.path.join(self.game_root, "Levels"))
        with open(os.path.join(self.game_root, "data.gro"), "wb") as fh:
            fh.write(b"fake-game-data" * 1000)
        with open(os.path.join(self.game_root, "Levels", "one.wld"), "wb") as fh:
            fh.write(b"level-bytes" * 999)
        self.manifest = {
            "id": "fake-game",
            "dest_root": "fake3ds/data",
            "files": [{"src": "data.gro"}, {"src": "Levels/one.wld"}],
        }
        self.template = os.path.join(tmp, "template.ini")
        with open(self.template, "w", encoding="utf-8") as fh:
            fh.write("[fake]\nsetting=1\n")
        self.cia = os.path.join(tmp, self.OUT_NAME)
        with open(self.cia, "wb") as fh:
            fh.write(b"FAKECIA" * 500)
        self.copies = plan_copies(
            [(self.manifest, self.game_root)],
            [(self.template, "fake3ds/template.ini")],
            (self.cia, f"cias/{self.OUT_NAME}"),
        )
        self.out_dir = os.path.join(tmp, "package")

    def tearDown(self):
        self._tmp.cleanup()

    def test_plan_copies_ordering(self):
        dests = [dest for _src, dest in self.copies]
        self.assertEqual(dests, [
            "fake3ds/data/data.gro",          # data files first ...
            "fake3ds/data/Levels/one.wld",
            "fake3ds/template.ini",           # ... then templates ...
            f"cias/{self.OUT_NAME}",          # ... then the CIA, last
        ])
        self.assertEqual(self.copies[-1][0], self.cia)
        self.assertEqual(self.copies[-1][1], f"cias/{self.OUT_NAME}")

    def test_assemble_and_verify_clean(self):
        result = assemble(self.copies, self.out_dir)
        self.assertEqual(result["files"], len(self.copies))
        self.assertEqual(result["bytes"],
                         sum(os.path.getsize(s) for s, _d in self.copies))
        for _src, dest in self.copies:
            self.assertTrue(os.path.isfile(os.path.join(self.out_dir, *dest.split("/"))))
        self.assertEqual(verify_tree(self.copies, self.out_dir), [])

    def test_verify_tree_reports_one_tampered_byte(self):
        assemble(self.copies, self.out_dir)
        victim_rel = "fake3ds/data/data.gro"
        victim = os.path.join(self.out_dir, *victim_rel.split("/"))
        with open(victim, "rb") as fh:
            data = bytearray(fh.read())
        data[0] ^= 0xFF  # flip one byte; size stays the same
        with open(victim, "wb") as fh:
            fh.write(bytes(data))
        problems = verify_tree(self.copies, self.out_dir)
        self.assertTrue(problems, "verify_tree did not report the tampered file")
        self.assertTrue(any(victim_rel in p for p in problems), problems)

    def test_make_zip_entries_are_relative_paths(self):
        assemble(self.copies, self.out_dir)
        zip_path = os.path.join(self._tmp.name, "package.zip")
        result = make_zip(self.out_dir, zip_path)
        self.assertEqual(result["files"], len(self.copies))
        with zipfile.ZipFile(zip_path) as zf:
            names = sorted(zf.namelist())
        expected = sorted(dest for _src, dest in self.copies)
        self.assertEqual(names, expected)
        # No top-level folder: every entry is itself a planned dest path.
        for name in names:
            self.assertIn(name, expected)
            self.assertFalse(name.startswith("/"))

    def test_copy_to_sd_works_and_verifies(self):
        assemble(self.copies, self.out_dir)
        card = os.path.join(self._tmp.name, "sdcard")
        os.makedirs(card)
        result = copy_to_sd(self.out_dir, card, verify=True)
        self.assertEqual(result["files"], len(self.copies))
        self.assertEqual(verify_tree(self.copies, card), [])

    def test_copy_to_sd_preserves_sam_settings_and_saves(self):
        card = Path(self._tmp.name) / "sdcard"
        card.mkdir()
        controls = "sam3ds/data/Controls/Controls0.ctl"
        settings = "sam3ds/data/Scripts/PersistentSymbols.ini"
        tse_controls = "sam3ds-tse/data/Controls/Controls0.ctl"
        tse_settings = "sam3ds-tse/data/Scripts/PersistentSymbols.ini"
        save = "sam3ds/data/SaveGame/Player0/Quick/test.sav"
        installer = "cias/sam3ds.cia"
        protected = (controls, settings, tse_controls, save)
        for rel in (*protected, installer):
            path = card / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"existing")
        source = Path(self._tmp.name) / "new"
        source.write_bytes(b"package")
        package = [(str(source), rel) for rel in (controls, settings, tse_controls,
                                                 tse_settings, installer)]
        assemble(package, self.out_dir)
        result = copy_to_sd(self.out_dir, card, verify=True)
        self.assertEqual(result["files"], 2)
        self.assertTrue(all((card / rel).read_bytes() == b"existing" for rel in protected))
        self.assertEqual((card / installer).read_bytes(), b"package")
        self.assertEqual((card / tse_settings).read_bytes(), b"package")

    def test_copy_to_sd_refuses_system_root_and_missing_root(self):
        assemble(self.copies, self.out_dir)
        with self.assertRaises(OutputError):
            copy_to_sd(self.out_dir, "/")
        with self.assertRaises(OutputError):
            copy_to_sd(self.out_dir, os.path.join(self._tmp.name, "no-such-card"))


# ---------------------------------------------------------------------------
# 6. Game specs
# ---------------------------------------------------------------------------

class GameSpecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.specs = all_specs()

    def test_all_specs_order(self):
        self.assertEqual([spec["key"] for spec in self.specs], ["sam", "jk", "jak"])

    def test_jak_is_empty_placeholder(self):
        jak = get_spec("jak")
        self.assertTrue(jak["placeholder"])
        self.assertEqual(jak["parts"], [])
        template_pairs = [pair for pairs in jak["templates"].values() for pair in pairs]
        self.assertEqual(template_pairs, [])

    def test_sam_parts_required_and_optional(self):
        sam = get_spec("sam")
        by_manifest = {part["manifest"]: part for part in sam["parts"]}
        self.assertEqual(set(by_manifest), {"sam-tfe", "sam-tse"})
        self.assertTrue(by_manifest["sam-tfe"]["required"])
        self.assertFalse(by_manifest["sam-tse"]["required"])

    def test_game_modules_are_statically_imported(self):
        # Regression pin for the v0.1.0 first-step dead end: the
        # frozen .exe found the game modules only through a computed
        # importlib name, which PyInstaller's static analysis cannot
        # see, so the bundle shipped without them and every wizard
        # opened with no folder pickers. pb.games now imports the
        # modules with plain statements; they must be loaded as part
        # of importing the package, which is what the bundler traces.
        import pb.games  # noqa: F401
        for key in ("sam", "jk", "jak"):
            self.assertIn("pb.games.%s" % key, sys.modules)

    def test_app_specs_carry_their_file_steps(self):
        # The app shell's spec loader must hand the wizard real specs
        # for the playable games. Its helptext fallback has NO parts;
        # a wizard built on it renders an empty first step, so if
        # this ever degrades again it must fail loudly here instead
        # of silently in the shipped app.
        from pb.app import _load_specs
        by_key = {spec["key"]: spec for spec in _load_specs()}
        self.assertEqual(len(by_key["sam"]["parts"]), 2)
        self.assertEqual(len(by_key["jk"]["parts"]), 1)
        self.assertTrue(by_key["jak"]["placeholder"])
        self.assertEqual(by_key["jak"]["parts"], [])

    def test_sam_controls_file_is_user_supplied_not_bundled(self):
        # Controls0.ctl ships with the retail game, so it must never be
        # a bundled template: it is a user-supplied wizard input.
        sam = get_spec("sam")
        template_srcs = [src for pairs in sam["templates"].values()
                         for src, _dest in pairs]
        self.assertFalse(any(s.endswith(".ctl") for s in template_srcs),
                         template_srcs)
        user_files = sam.get("user_files") or []
        self.assertEqual(len(user_files), 1)
        entry = user_files[0]
        self.assertEqual(entry["from_part"], "sam-tfe")
        self.assertTrue(entry["src"].endswith("Controls0.ctl"))
        dests = {dest for dest, _tag in entry["dests"]}
        self.assertEqual(dests, {"sam3ds/data/Controls/Controls0.ctl",
                                 "sam3ds-tse/data/Controls/Controls0.ctl"})

    def test_check_settings_file_sanity_only(self):
        # A plausible controls file passes; edited bindings are fine
        # (no hash comparison); junk fails with a plain message.
        body = ("Button\n Name: TTRS Move Forward\n Key1: W\n"
                " Pressed: ctl_bMoveForward = 1;\n" * 8)
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "Controls0.ctl")
            with open(good, "w", encoding="utf-8") as fh:
                fh.write(body)
            ok, _msg = check_settings_file(good, "ctl")
            self.assertTrue(ok)
            bad = os.path.join(tmp, "bad.ctl")
            with open(bad, "wb") as fh:
                fh.write(b"\x00\x01" * 500)
            ok, message = check_settings_file(bad, "ctl")
            self.assertFalse(ok)
            self.assertTrue(message)
            ok, _msg = check_settings_file(
                os.path.join(tmp, "missing.ctl"), "ctl")
            self.assertFalse(ok)

    def test_every_template_path_exists(self):
        for spec in self.specs:
            for manifest_id, pairs in spec["templates"].items():
                for src, _dest in pairs:
                    with self.subTest(game=spec["key"], template=src):
                        self.assertTrue(
                            os.path.isfile(os.path.join(PROJECT_ROOT, src)),
                            f"template for {manifest_id} missing from project: {src}",
                        )

    def test_every_spec_manifest_loads(self):
        for spec in self.specs:
            for part in spec["parts"]:
                with self.subTest(game=spec["key"], manifest=part["manifest"]):
                    manifest = load_manifest(part["manifest"])
                    self.assertEqual(manifest.get("id"), part["manifest"])


# ---------------------------------------------------------------------------
# 7. Help text
# ---------------------------------------------------------------------------

class HelpTextTests(unittest.TestCase):
    def test_games_text_complete(self):
        self.assertEqual(set(GAMES_TEXT), {"sam", "jk", "jak"})
        for key, entry in GAMES_TEXT.items():
            with self.subTest(game=key):
                for field in ("tagline", "about", "needs", "next_steps"):
                    value = entry.get(field)
                    self.assertTrue(value, f"GAMES_TEXT[{key!r}][{field!r}] is empty")
                    if isinstance(value, (list, tuple)):
                        self.assertTrue(all(str(item).strip() for item in value))

    def test_help_sections_count(self):
        self.assertGreaterEqual(len(HELP_SECTIONS), 8)
        for title, body in HELP_SECTIONS:
            self.assertTrue(str(title).strip())
            self.assertTrue(str(body).strip())

    def test_every_error_template_formats_with_dummy_values(self):
        formatter = string.Formatter()
        for key, template in ERROR_TEXT.items():
            with self.subTest(error=key):
                fields = set()
                for _literal, field_name, _spec, _conv in formatter.parse(template):
                    if field_name:
                        # Strip any attribute/index access to the base name.
                        fields.add(field_name.split(".")[0].split("[")[0])
                dummies = {name: f"<{name}>" for name in fields}
                try:
                    rendered = template.format(**dummies)
                except (KeyError, IndexError, ValueError) as exc:
                    self.fail(f"ERROR_TEXT[{key!r}] did not format with "
                              f"dummy values {sorted(dummies)}: {exc}")
                self.assertIsInstance(rendered, str)
                self.assertTrue(rendered.strip())

    def test_wizard_text_count(self):
        self.assertGreaterEqual(len(WIZARD_TEXT), 20)


# ---------------------------------------------------------------------------
# 8. Guard: no game data in the project tree
# ---------------------------------------------------------------------------

class GuardTests(unittest.TestCase):
    def test_check_no_game_data_passes_on_project_root(self):
        script = os.path.join(PROJECT_ROOT, "tools", "check_no_game_data.py")
        self.assertTrue(os.path.isfile(script), script)
        proc = subprocess.run(
            [sys.executable, script, PROJECT_ROOT],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(
            proc.returncode, 0,
            f"check_no_game_data.py failed:\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}",
        )
        self.assertIn("PASS", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
