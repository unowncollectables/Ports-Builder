#!/usr/bin/env python3
"""
Ports Builder -- payload extractor.

Ports Builder does not ship finished .cia files. For each pinned
build it ships the port payload in non-CIA form under
assets/payload/<game>/, and pb.cia assembles the installable CIA on
the user's machine at build time (the Pokemon patch-builder pattern).

This tool creates that payload from a finished build's .cia (run
locally by the maintainer when a new build is pinned -- the .cia
itself is never committed):

    python3 tools/make_payload.py <game> <path-to.cia> \
        --label "Build 49" --version "1.49.0"

It splits the CIA into its payload parts (NCCH header template,
ExHeader, logo, program code, HOME-menu icon, certificate chain,
ticket, TMD template, meta SMDH), attaches the banner built by
tools/make_banners.py, and writes manifest.json recording every
part's size and SHA-256 plus the title identity and the origin
CIA's SHA-256.

Before writing anything it proves the split is lossless: the parts
are reassembled with pb.cia (without the banner) and must reproduce
the original .cia byte-for-byte.

Stdlib only.
"""

import argparse
import hashlib
import json
import os
import struct
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_HERE, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from pb import cia as cia_mod  # noqa: E402
import make_banners  # noqa: E402


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def extract_parts(cia_bytes):
    """Split a pinned CIA into payload parts (banner excluded)."""
    certs, ticket, tmd, content, meta, _hdr = cia_mod._cia_sections(cia_bytes)
    if content[0x100:0x104] != b"NCCH":
        raise SystemExit("content is not an NCCH")
    exefs_off = struct.unpack_from("<I", content, 0x1A0)[0] * 0x200
    exefs_size = struct.unpack_from("<I", content, 0x1A4)[0] * 0x200
    exefs = content[exefs_off:exefs_off + exefs_size]
    files = {}
    for entry in cia_mod.parse_exefs_header(exefs):
        start = 0x200 + entry["offset"]
        files[entry["name"]] = exefs[start:start + entry["size"]]
    if ".code" not in files or "icon" not in files:
        raise SystemExit("ExeFS is missing .code or icon")
    parts = {
        "ncch_header.bin": content[:0x200],
        "exheader.bin": content[0x200:0x200 + 0x800],
        "logo.bin": content[0x200 + 0x800:0x200 + 0x800 + 0x2000],
        "code.bin": files[".code"],
        "icon.bin": files["icon"],
        "certs.bin": certs,
        "ticket.bin": ticket,
        "tmd.bin": tmd,
        "meta.bin": meta,
    }
    return parts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("game", choices=("sam", "jk"))
    ap.add_argument("cia_path")
    ap.add_argument("--label", required=True, help='e.g. "Build 49"')
    ap.add_argument("--version", required=True, help='e.g. "1.49.0"')
    ap.add_argument("--out-name", default=None,
                    help="output CIA file name (default: source file name)")
    ap.add_argument("--exact", action="store_true",
                    help="default to the exact source CIA; do not add a custom banner")
    args = ap.parse_args(argv)

    with open(args.cia_path, "rb") as fh:
        original = fh.read()
    parsed = cia_mod.parse_cia(original)
    parts = extract_parts(original)
    if not args.exact:
        parts["banner.cbmd"] = make_banners.build_cbmd(args.game)

    manifest = {
        "game": args.game,
        "build_label": args.label,
        "engine_version": args.version,
        "title_id": "0x%016X" % parsed["tmd_title_id"],
        "title_version_raw": parsed["tmd_version_raw"],
        "out_name": args.out_name or os.path.basename(args.cia_path),
        "content_id": parsed["chunk"]["id"],
        "content_type": parsed["chunk"]["type"],
        "product_code": parsed["product_code"],
        "origin": {
            "cia_file": os.path.basename(args.cia_path),
            "cia_size": len(original),
            "cia_sha256": _sha256(original),
        },
        "parts": {
            name: {"size": len(data), "sha256": _sha256(data)}
            for name, data in sorted(parts.items())
        },
    }

    if args.exact:
        manifest["include_banner"] = False

    # Lossless-split proof: reassemble without the banner and demand
    # the original CIA back, byte for byte.
    dest_dir = os.path.join(_ROOT, "assets", "payload", args.game)
    os.makedirs(dest_dir, exist_ok=True)
    if args.exact:
        stale_banner = os.path.join(dest_dir, "banner.cbmd")
        if os.path.isfile(stale_banner):
            os.unlink(stale_banner)
    for name, data in parts.items():
        with open(os.path.join(dest_dir, name), "wb") as fh:
            fh.write(data)
    with open(os.path.join(dest_dir, "manifest.json"), "w",
              encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1, sort_keys=True)
        fh.write("\n")
    rebuilt = cia_mod.assemble_cia(dest_dir, include_banner=False)
    if rebuilt != original:
        raise SystemExit(
            "FAIL: reassembly does not reproduce the original CIA "
            f"(rebuilt {len(rebuilt)} bytes vs original {len(original)})")
    if args.exact:
        if cia_mod.assemble_cia(dest_dir) != original:
            raise SystemExit("FAIL: default assembly does not reproduce the original CIA")
        print(f"{args.game}: exact payload written; default assembly reproduces "
              f"{len(original)} bytes sha256 {manifest['origin']['cia_sha256']}")
        return 0
    with_banner = cia_mod.assemble_cia(dest_dir)
    info = cia_mod.parse_cia(with_banner)
    banner = info["banner"]
    print(f"{args.game}: payload written to {dest_dir}")
    print(f"  origin CIA {len(original)} bytes sha256 "
          f"{manifest['origin']['cia_sha256'][:16]}... reproduced "
          "byte-for-byte without the banner")
    print(f"  with banner: {len(with_banner)} bytes, title "
          f"{info['tmd_title_id']:#018x} v{info['tmd_version']}, "
          f"texture {banner['cgfx']['texture_width']}x"
          f"{banner['cgfx']['texture_height']}, sound "
          f"{banner['sound']['seconds']:.2f}s "
          f"({banner['sound']['channels']}ch @ "
          f"{banner['sound']['sample_rate']} Hz)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
