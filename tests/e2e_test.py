#!/usr/bin/env python3
"""End-to-end test for Ports Builder against REAL, verified game data.

This is the proof the builder works on Nate's actual files, not
synthetics. It validates the real Sam TFE / Sam TSE / Jedi Academy
folders, builds full Sam and JK SD packages from them with the app's
own modules, compares the Sam output against the known-good
ground-truth SD package zip, and exercises the negative cases
(wrong folder, flipped byte, truncated file, wrong game, empty dir).

READ-ONLY sources (never modified):
    ~/workspace/user-data/sam-tfe/
    ~/workspace/user-data/sam-tse/
    ~/workspace/user-data/jka/base/
    ~/workspace/sam-3ds-port/builds/sam3ds-SD-PACKAGE-complete.zip
    ~/workspace/jedi-knight-3ds-port/builds/jka3ds-sd-package.zip

All build outputs go to a temp dir and are cleaned up. The large
builds prefer /tmp, but /tmp on this machine is a 512 MB tmpfs --
smaller than either package -- so when /tmp lacks room the script
falls back to a scratch dir on the home filesystem (outside both
the project and user-data) and prints a NOTE saying so.

Python 3.12 standard library only.

Run:  python3 tests/e2e_test.py
Exit code 0 = every check passed, 1 = at least one failure.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
import time
import zipfile

# ---------------------------------------------------------------------------
# Setup: make the project's pb package importable, wherever we are run from.
# ---------------------------------------------------------------------------

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(TESTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from pb.games import get_spec                      # noqa: E402
from pb.manifests import load_manifest             # noqa: E402
from pb.output import assemble, make_zip, plan_copies, verify_tree  # noqa: E402
from pb.pins import pin_for, pinned_cia_path, verify_pinned_cia     # noqa: E402
from pb.validate import (check_settings_file, find_file, find_root,  # noqa: E402
                         sha256_file, validate_part)

HOME = os.path.expanduser("~")
USER_DATA = os.path.join(HOME, "workspace", "user-data")
SAM_TFE_ROOT = os.path.join(USER_DATA, "sam-tfe")
SAM_TSE_ROOT = os.path.join(USER_DATA, "sam-tse")
JK_ROOT = os.path.join(USER_DATA, "jka", "base")
SAM_GT_ZIP = os.path.join(
    HOME, "workspace", "sam-3ds-port", "builds", "sam3ds-SD-PACKAGE-complete.zip")
JK_GT_ZIP = os.path.join(
    HOME, "workspace", "jedi-knight-3ds-port", "builds", "jka3ds-sd-package.zip")

FAILURES = []


def check(label, condition, detail=""):
    """Print one PASS/FAIL line and remember failures for the exit code."""
    status = "PASS" if condition else "FAIL"
    line = f"{status}: {label}"
    if detail:
        line += f" -- {detail}"
    print(line, flush=True)
    if not condition:
        FAILURES.append(label)
    return condition


def tree_files(root):
    """Sorted forward-slash relative paths of every file under root."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            out.append(rel.replace(os.sep, "/"))
    return sorted(out)


def hash_zip_entry(zip_path, entry_name):
    """SHA-256 of one entry inside a zip, streamed."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open(entry_name) as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
    return digest.hexdigest()


def make_scratch():
    """A temp dir big enough for GB-scale builds.

    Prefers /tmp; falls back to the home filesystem when /tmp is the
    512 MB tmpfs on this machine. Returns (path, note_or_None).
    """
    need = 4 * 1024 ** 3  # Sam tree+zip ~1.5 GB, JK tree+zip ~2.5 GB
    if shutil.disk_usage("/tmp").free >= need:
        return tempfile.mkdtemp(prefix="pb-e2e-"), None
    fallback_parent = os.path.join(HOME, "workspace")
    path = tempfile.mkdtemp(prefix=".pb-e2e-scratch-", dir=fallback_parent)
    note = (f"/tmp has only {shutil.disk_usage('/tmp').free / 1024 ** 2:.0f} MB free "
            f"(tmpfs) -- too small for the ~0.7 GB Sam and ~1.2 GB JK packages, "
            f"so large build outputs use {path} instead (outside the project "
            f"and user-data; removed at the end)")
    return path, note


def templates_for(spec, manifest_ids):
    """(abs_template_path, dest_rel) pairs for the given manifest ids."""
    pairs = []
    for manifest_id in manifest_ids:
        for src_rel, dest_rel in spec["templates"].get(manifest_id, []):
            pairs.append((os.path.join(PROJECT_ROOT, src_rel), dest_rel))
    return pairs


def user_file_copies(spec, roots_by_manifest):
    """(abs_path, dest_rel) pairs for the spec's user-supplied files.

    Mirrors the wizard: each file is located inside its from_part
    folder and sanity-checked (presence + shape, never hashed), and a
    destination is included when its part tag is None or that part is
    in roots_by_manifest. Returns (pairs, problems).
    """
    pairs, problems = [], []
    for entry in spec.get("user_files") or []:
        root = roots_by_manifest.get(entry["from_part"])
        if root is None:
            problems.append(
                f"user file {entry['src']}: no folder for {entry['from_part']}")
            continue
        found = find_file(root, entry["src"])
        if found is None:
            problems.append(
                f"user file {entry['src']} not found under {root}")
            continue
        ok, message = check_settings_file(found, entry.get("kind") or "ctl")
        if not ok:
            problems.append(f"user file {entry['src']}: {message}")
            continue
        for dest_rel, only_part in entry["dests"]:
            if only_part is None or only_part in roots_by_manifest:
                pairs.append((found, dest_rel))
    return pairs, problems


def main():
    started = time.time()
    print("Ports Builder E2E test -- real game data, read-only sources")
    print(f"project: {PROJECT_ROOT}")
    print(f"user-data: {USER_DATA}")

    scratch, note = make_scratch()
    small_tmp = tempfile.mkdtemp(prefix="pb-e2e-small-")
    if note:
        print(f"NOTE: {note}")
    print(f"scratch (large builds): {scratch}")
    print(f"scratch (small cases):  {small_tmp}")

    try:
        _run(scratch, small_tmp)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        shutil.rmtree(small_tmp, ignore_errors=True)
        print(f"(cleaned up scratch dirs; wall time so far "
              f"{time.time() - started:.1f}s)")

    print("=" * 70)
    if FAILURES:
        print(f"RESULT: FAIL -- {len(FAILURES)} check(s) failed:")
        for label in FAILURES:
            print(f"  FAIL: {label}")
        print(f"total wall time: {time.time() - started:.1f}s")
        return 1
    print(f"RESULT: PASS -- all checks passed")
    print(f"total wall time: {time.time() - started:.1f}s")
    return 0


def _run(scratch, small_tmp):
    # ------------------------------------------------------------------
    # Load manifests and specs through the app's own modules.
    # ------------------------------------------------------------------
    tfe = load_manifest("sam-tfe")
    tse = load_manifest("sam-tse")
    jk = load_manifest("jk-academy")
    sam_spec = get_spec("sam")
    jk_spec = get_spec("jk")
    check("manifests load (sam-tfe/sam-tse/jk-academy)",
          tfe.get("id") == "sam-tfe" and tse.get("id") == "sam-tse"
          and jk.get("id") == "jk-academy",
          f"ids={tfe.get('id')},{tse.get('id')},{jk.get('id')}")
    check("specs load (sam/jk)", sam_spec["key"] == "sam" and jk_spec["key"] == "jk")

    # ------------------------------------------------------------------
    # 1. VALIDATE GREEN on the real folders + find_root from the parent.
    # ------------------------------------------------------------------
    print("\n-- 1. Validate real folders --")
    for manifest, root, want_found, want_needed, label in (
        (tfe, SAM_TFE_ROOT, 43, 43, "sam-tfe"),
        (tse, SAM_TSE_ROOT, 8, 8, "sam-tse"),
        (jk, JK_ROOT, 4, 4, "jk-academy"),
    ):
        report = validate_part(manifest, root)
        check(f"validate {label} ok", report["ok"] is True,
              f"report ok={report['ok']} found={report['found']} "
              f"needed={report['needed']}")
        check(f"validate {label} counts {want_found}/{want_needed}",
              report["found"] == want_found and report["needed"] == want_needed,
              f"found={report['found']} needed={report['needed']}")
        if not report["ok"]:
            for item in report["items"]:
                if item["status"] != "ok":
                    print(f"    [{item['status']}] {item['message']}")

    print("\n-- 1b. find_root from parent ~/workspace/user-data --")
    for manifest, want, label in (
        (tfe, SAM_TFE_ROOT, "sam-tfe"),
        (tse, SAM_TSE_ROOT, "sam-tse"),
        (jk, JK_ROOT, "jk-academy"),
    ):
        found_root = find_root(manifest, USER_DATA)
        check(f"find_root locates {label}",
              found_root is not None
              and os.path.normpath(found_root) == os.path.normpath(want),
              f"found={found_root!r} want={want!r}")

    # Manifest lookup tables for later hash checks: (dest_root, src) -> entry
    sam_entries = {}
    for manifest in (tfe, tse):
        for entry in manifest["files"]:
            sam_entries[(manifest["dest_root"], entry["src"])] = entry
    jk_entries = {e["src"]: e for e in jk["files"]}

    # ------------------------------------------------------------------
    # 2. SAM FULL BUILD
    # ------------------------------------------------------------------
    print("\n-- 2. Sam full build --")
    check("sam pinned CIA verifies", verify_pinned_cia("sam") is True,
          f"path={pinned_cia_path('sam')}")
    sam_pin = pin_for("sam")
    sam_cia = (pinned_cia_path("sam"), f"cias/{sam_pin['out_name']}")
    sam_templates = templates_for(sam_spec, ["sam-tfe", "sam-tse"])
    sam_user_pairs, sam_user_problems = user_file_copies(
        sam_spec, {"sam-tfe": SAM_TFE_ROOT, "sam-tse": SAM_TSE_ROOT})
    check("sam user-supplied Controls0.ctl found + sane",
          sam_user_problems == [], f"problems={sam_user_problems}")
    sam_copies = plan_copies(
        [(tfe, SAM_TFE_ROOT), (tse, SAM_TSE_ROOT)],
        sam_templates + sam_user_pairs, sam_cia)
    check("sam plan size", len(sam_copies) == 43 + 8 + 2 + 2 + 1,
          f"planned {len(sam_copies)} copies (43 TFE + 8 TSE + 2 templates "
          "+ 2 user-supplied + 1 CIA)")

    sam_out = os.path.join(scratch, "sam-package")
    result = assemble(sam_copies, sam_out)
    check("sam assemble", result["files"] == len(sam_copies),
          f"assembled {result['files']} files, {result['bytes']} bytes")
    problems = verify_tree(sam_copies, sam_out)
    check("sam verify_tree clean", problems == [], f"problems={problems}")

    out_files = tree_files(sam_out)
    out_set = set(out_files)

    # Compare against the ground-truth zip: every output file except the
    # CIA (the ground-truth zip ships no cias/ entry -- the CIA is
    # verified against its pin below) must be in the zip, same size.
    with zipfile.ZipFile(SAM_GT_ZIP) as zf:
        gt_sizes = {i.filename: i.file_size for i in zf.infolist()}
    # User-supplied destinations: their bytes are the user's own file
    # by design, so they are exempt from the ground-truth comparison
    # (and checked against the user's file itself in 2c instead).
    USER_SUPPLIED = {"sam3ds/data/Controls/Controls0.ctl",
                     "sam3ds-tse/data/Controls/Controls0.ctl"}
    mismatches = []
    for rel in out_files:
        if rel.startswith("cias/"):
            continue
        if rel in USER_SUPPLIED:
            continue
        if rel not in gt_sizes:
            mismatches.append(f"{rel}: not in ground-truth zip")
        elif gt_sizes[rel] != os.path.getsize(os.path.join(sam_out, rel)):
            mismatches.append(
                f"{rel}: size {os.path.getsize(os.path.join(sam_out, rel))} "
                f"!= zip {gt_sizes[rel]}")
    check("sam output tree matches ground-truth zip (paths + sizes)",
          mismatches == [], f"mismatches={mismatches[:5]}")
    gt_extras = sorted(set(gt_sizes) - out_set)
    print(f"INFO: ground-truth zip entries not produced by the builder "
          f"(expected -- mods/README the builder must not ship): {gt_extras}")

    # Spot-verify hashes: 3 output files (incl. 1_00c.gro) vs the manifest.
    print("\n-- 2b. Sam hash spot-verification --")
    for dest_root, src in (
        ("sam3ds/data", "1_00c.gro"),
        ("sam3ds-tse/data", "SE1_00.gro"),
        ("sam3ds/data", "Levels/01_Hatshepsut.wld"),
    ):
        entry = sam_entries[(dest_root, src)]
        out_path = os.path.join(sam_out, dest_root, *src.split("/"))
        digest = sha256_file(out_path)
        check(f"hash {dest_root}/{src} == manifest sha256",
              digest == entry["sha256"],
              f"got {digest[:16]}... want {entry['sha256'][:16]}...")
    zip_digest = hash_zip_entry(SAM_GT_ZIP, "sam3ds/data/1_00c.gro")
    check("ground-truth zip 1_00c.gro hash == manifest sha256",
          zip_digest == sam_entries[("sam3ds/data", "1_00c.gro")]["sha256"],
          f"zip hash {zip_digest[:16]}...")

    # Templates byte-identical to templates/sam/*.
    print("\n-- 2c. Sam templates + CIA + exclusions --")
    for template_abs, dest_rel in sam_templates:
        out_path = os.path.join(sam_out, *dest_rel.split("/"))
        same = (os.path.isfile(out_path)
                and open(template_abs, "rb").read() == open(out_path, "rb").read())
        check(f"template {dest_rel} byte-identical", same,
              f"source={template_abs}")
    check("sam template present at sam3ds/data/Scripts/PersistentSymbols.ini",
          "sam3ds/data/Scripts/PersistentSymbols.ini" in out_set)

    # User-supplied Controls0.ctl: byte-identical to the user's OWN
    # retail file (not to any bundled copy -- there is none).
    retail_ctl = os.path.join(SAM_TFE_ROOT, "Controls", "Controls0.ctl")
    for dest_rel in sorted(USER_SUPPLIED):
        out_path = os.path.join(sam_out, *dest_rel.split("/"))
        same = (os.path.isfile(out_path)
                and open(retail_ctl, "rb").read() == open(out_path, "rb").read())
        check(f"user-supplied {dest_rel} == user's own Controls0.ctl", same,
              f"source={retail_ctl}")

    cia_out = os.path.join(sam_out, "cias", sam_pin["out_name"])
    cia_hash = sha256_file(cia_out) if os.path.isfile(cia_out) else None
    check("sam cias/sam3ds.cia hash == pin sha256",
          cia_hash == sam_pin["cia_sha256"],
          f"got {str(cia_hash)[:16]}... want {sam_pin['cia_sha256'][:16]}...")

    for banned in ("Warped3.gro", "Warped3Levels.gro",
                   "README-SD-PACKAGE.txt", "1_00_ExtraTools.gro"):
        hits = [rel for rel in out_files if os.path.basename(rel) == banned]
        check(f"sam output excludes {banned}", hits == [], f"hits={hits}")

    # Zip the package; entry set must equal the output tree exactly.
    sam_zip = os.path.join(scratch, "sam-package.zip")
    zip_result = make_zip(sam_out, sam_zip)
    with zipfile.ZipFile(sam_zip) as zf:
        zip_names = sorted(zf.namelist())
    check("sam make_zip entry set == output tree",
          zip_names == out_files,
          f"zip files={zip_result['files']} tree files={len(out_files)}")

    # ------------------------------------------------------------------
    # 3. JK FULL BUILD
    # ------------------------------------------------------------------
    print("\n-- 3. JK full build --")
    check("jk pinned CIA verifies", verify_pinned_cia("jk") is True,
          f"path={pinned_cia_path('jk')}")
    jk_pin = pin_for("jk")
    jk_cia = (pinned_cia_path("jk"), f"cias/{jk_pin['out_name']}")
    jk_templates = templates_for(jk_spec, ["jk-academy"])
    jk_copies = plan_copies([(jk, JK_ROOT)], jk_templates, jk_cia)
    jk_out = os.path.join(scratch, "jk-package")
    jk_result = assemble(jk_copies, jk_out)
    check("jk assemble", jk_result["files"] == len(jk_copies),
          f"assembled {jk_result['files']} files, {jk_result['bytes']} bytes")
    jk_problems = verify_tree(jk_copies, jk_out)
    check("jk verify_tree clean", jk_problems == [], f"problems={jk_problems}")

    jk_files = tree_files(jk_out)
    expected_jk = sorted(
        [f"jka/base/assets{i}.pk3" for i in range(4)]
        + [f"cias/{jk_pin['out_name']}"])
    check("jk output is exactly assets0-3.pk3 + cia (5 files)",
          jk_files == expected_jk, f"got={jk_files}")
    check("jk output has no saves/ entries",
          not any("saves" in rel.split("/") for rel in jk_files),
          f"files={jk_files}")

    for src, entry in sorted(jk_entries.items()):
        out_path = os.path.join(jk_out, "jka", "base", src)
        digest = sha256_file(out_path)
        check(f"jk hash {src} == manifest sha256",
              digest == entry["sha256"],
              f"got {digest[:16]}... want {entry['sha256'][:16]}...")

    jk_cia_out = os.path.join(jk_out, "cias", jk_pin["out_name"])
    jk_cia_hash = sha256_file(jk_cia_out) if os.path.isfile(jk_cia_out) else None
    check("jk cias/jka3ds.cia hash == pin sha256",
          jk_cia_hash == jk_pin["cia_sha256"],
          f"got {str(jk_cia_hash)[:16]}... want {jk_pin['cia_sha256'][:16]}...")

    with zipfile.ZipFile(JK_GT_ZIP) as zf:
        jk_gt_sizes = {i.filename: i.file_size for i in zf.infolist()}
    jk_size_bad = [
        rel for rel in jk_files
        if not rel.startswith("cias/")
        and jk_gt_sizes.get(rel) != os.path.getsize(os.path.join(jk_out, rel))
    ]
    check("jk assets sizes match ground-truth zip", jk_size_bad == [],
          f"mismatches={jk_size_bad}")

    jk_zip = os.path.join(scratch, "jk-package.zip")
    make_zip(jk_out, jk_zip)
    with zipfile.ZipFile(jk_zip) as zf:
        jk_zip_names = sorted(zf.namelist())
    check("jk make_zip entry set == output tree", jk_zip_names == jk_files,
          f"zip={jk_zip_names} tree={jk_files}")

    # ------------------------------------------------------------------
    # 4. NEGATIVE CASES (copies in temp dirs only)
    # ------------------------------------------------------------------
    print("\n-- 4. Negative cases --")

    # (a) JK manifest against the Sam TFE folder -> not ok.
    rep_a = validate_part(jk, SAM_TFE_ROOT)
    check("neg(a) jk-academy vs Sam TFE folder is not ok",
          rep_a["ok"] is False and rep_a["found"] == 0,
          f"ok={rep_a['ok']} found={rep_a['found']} needed={rep_a['needed']}")

    # (b) Flip one byte in a copy of assets2.pk3 -> bad_hash.
    src_pk3 = os.path.join(JK_ROOT, "assets2.pk3")
    flip_dir = os.path.join(small_tmp, "flipped")
    os.makedirs(flip_dir)
    flip_path = os.path.join(flip_dir, "assets2.pk3")
    shutil.copyfile(src_pk3, flip_path)
    with open(flip_path, "r+b") as fh:
        fh.seek(12345)
        original = fh.read(1)
        fh.seek(12345)
        fh.write(bytes([original[0] ^ 0xFF]))
    rep_b = validate_part(jk, flip_dir)
    by_src_b = {i["src"]: i["status"] for i in rep_b["items"]}
    check("neg(b) flipped byte in assets2.pk3 -> bad_hash",
          by_src_b.get("assets2.pk3") == "bad_hash" and rep_b["ok"] is False,
          f"statuses={by_src_b}")

    # (c) Truncate the copy -> wrong_size.
    trunc_dir = os.path.join(small_tmp, "truncated")
    os.makedirs(trunc_dir)
    trunc_path = os.path.join(trunc_dir, "assets2.pk3")
    shutil.copyfile(src_pk3, trunc_path)
    with open(trunc_path, "r+b") as fh:
        fh.truncate(os.path.getsize(trunc_path) // 2)
    rep_c = validate_part(jk, trunc_dir)
    by_src_c = {i["src"]: i["status"] for i in rep_c["items"]}
    check("neg(c) truncated assets2.pk3 -> wrong_size",
          by_src_c.get("assets2.pk3") == "wrong_size" and rep_c["ok"] is False,
          f"statuses={by_src_c}")

    # (d) Sam TFE manifest against the TSE folder -> anchor is wrong_game.
    rep_d = validate_part(tfe, SAM_TSE_ROOT)
    by_src_d = {i["src"]: i["status"] for i in rep_d["items"]}
    anchor_status = by_src_d.get("1_00c.gro")
    check("neg(d) sam-tfe vs TSE folder: anchor reports wrong_game",
          rep_d["ok"] is False and anchor_status == "wrong_game",
          f"ok={rep_d['ok']} anchor(1_00c.gro)={anchor_status} "
          f"statuses={ {k: v for k, v in by_src_d.items() if v != 'missing'} }")
    if anchor_status != "wrong_game":
        for item in rep_d["items"]:
            print(f"    [{item['status']}] {item['src']}: {item['message']}")

    # (e) Empty temp dir -> everything missing, not ok.
    empty_dir = os.path.join(small_tmp, "empty")
    os.makedirs(empty_dir)
    rep_e = validate_part(jk, empty_dir)
    check("neg(e) empty dir: all missing, not ok",
          rep_e["ok"] is False and rep_e["found"] == 0
          and all(i["status"] == "missing" for i in rep_e["items"]),
          f"ok={rep_e['ok']} found={rep_e['found']} "
          f"statuses={[i['status'] for i in rep_e['items']]}")


if __name__ == "__main__":
    sys.exit(main())
