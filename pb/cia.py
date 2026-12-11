"""Pure-Python CIA assembly and parsing for Ports Builder.

Ports Builder does NOT ship finished ``.cia`` files. For each pinned
build it carries the port *payload* in non-CIA form under
``assets/payload/<game>/`` (the program code, the HOME-menu icon, the
banner, and the packaging parts taken from the pinned build), and this
module ASSEMBLES the installable CIA on the user's own machine during
the Build step -- the same pattern as the Pokemon patch-builder.

Everything here is standard-library only and headless-testable.

Format notes (all verified against the pinned makerom-built CIAs,
Sam and Jedi Academy, which this module reproduces
byte-for-byte when no banner is added):

* CIA container: 0x2020-byte header, then certificate chain, ticket,
  TMD, content (one NCCH) and meta sections, each 0x40-aligned, in
  that order; the meta section (an SMDH) comes last, unpadded.
* Ticket, certificates and meta are carried verbatim from the pinned
  build -- the title identity (title ID / version) does not change,
  so they stay exactly as valid as they were in the pinned build.
* The TMD is regenerated from the pinned build's TMD as a template:
  the single content chunk record gets the assembled content's size
  and SHA-256, and content-info record 0 is re-hashed over the chunk
  records, exactly as the original TMDs are built.
* The NCCH header is carried as a template and re-pointed at the new
  ExeFS (offset/size), with its three SHA-256 fields recomputed:
  logo hash, ExHeader hash (over the first 0x400 bytes of the
  ExHeader, matching the ExHeader size field), and the ExeFS
  superblock hash (over the 0x200-byte ExeFS header).
* ExeFS: 0x200-byte header (10 file slots), file data laid out at
  0x200-aligned offsets in the data region, per-file SHA-256 hashes
  stored in the header at ``0xC0 + (9 - i) * 0x20`` for file ``i`` --
  the layout makerom writes and the console reads.
* Signature fields (ticket/TMD/NCCH) are template material carried
  from the pinned build. The pinned builds' signatures do not
  cryptographically verify either (checked during development);
  installation happens under custom firmware, which is the only
  environment these ports have ever run in.

The banner embedded at assembly time is the per-game ``banner.cbmd``
payload part: original code-built wordmark art plus an original
synthesized sound, made by ``tools/make_banners.py``. :func:`parse_cia`
and :func:`parse_banner` read everything back for verification.
"""

from __future__ import annotations

import hashlib
import json
import os
import struct

__all__ = [
    "CiaError",
    "align_up",
    "sha256_bytes",
    "title_version_tuple",
    "lz11_compress",
    "lz11_decompress",
    "build_exefs",
    "parse_exefs_header",
    "build_ncch",
    "build_tmd",
    "build_cia",
    "parse_cia",
    "parse_banner",
    "load_payload",
    "verify_payload_parts",
    "assemble_cia",
    "assemble_cia_to_file",
]

MEDIA_UNIT = 0x200
CIA_HEADER_SIZE = 0x2020
_SECTION_ALIGN = 0x40


class CiaError(Exception):
    """A payload/assembly problem, with a plain-English message."""


def align_up(value, alignment):
    return (value + alignment - 1) & ~(alignment - 1)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def _u64(data, off):
    return struct.unpack_from("<Q", data, off)[0]


def title_version_tuple(raw):
    """Decode a raw 3DS title version (u16) to (major, minor, micro)."""
    return ((raw >> 10) & 0x3F, (raw >> 4) & 0x3F, raw & 0xF)


def title_version_string(raw):
    return "%d.%d.%d" % title_version_tuple(raw)


# ---------------------------------------------------------------------------
# LZ11 (Nintendo variant) -- the CGFX inside a banner CBMD is compressed
# with this. The decoder follows the reference format exactly; the
# encoder only emits token forms the decoder accepts.
# ---------------------------------------------------------------------------

def lz11_decompress(data):
    """Decompress an LZ11 stream (4-byte header form)."""
    if len(data) < 4 or data[0] != 0x11:
        raise CiaError("Not an LZ11 stream (bad header).")
    out_len = data[1] | (data[2] << 8) | (data[3] << 16)
    src = 4
    if out_len == 0:
        # Extended header form: real size follows as u32.
        if len(data) < 8:
            raise CiaError("Truncated LZ11 stream.")
        out_len = _u32(data, 4)
        src = 8
    out = bytearray()
    while len(out) < out_len:
        if src >= len(data):
            raise CiaError("Truncated LZ11 stream.")
        flags = data[src]
        src += 1
        for bit in range(8):
            if len(out) >= out_len:
                break
            if not (flags & (0x80 >> bit)):
                if src >= len(data):
                    raise CiaError("Truncated LZ11 stream.")
                out.append(data[src])
                src += 1
                continue
            a = data[src]
            src += 1
            if (a >> 4) == 0:
                b, c = data[src], data[src + 1]
                src += 2
                length = (((a & 0xF) << 4) | (b >> 4)) + 0x11
                disp = (((b & 0xF) << 8) | c) + 1
            elif (a >> 4) == 1:
                b, c, dd = data[src], data[src + 1], data[src + 2]
                src += 3
                length = (((a & 0xF) << 12) | (b << 4) | (c >> 4)) + 0x111
                disp = (((c & 0xF) << 8) | dd) + 1
            else:
                b = data[src]
                src += 1
                length = (a >> 4) + 1
                disp = (((a & 0xF) << 8) | b) + 1
            if disp > len(out):
                raise CiaError("Corrupt LZ11 stream (match before start).")
            for _ in range(length):
                out.append(out[-disp])
    return bytes(out)


def _lz11_match_tokens(length, disp):
    """Encode one match as LZ11 token bytes (disp is 1..0x1000)."""
    d = disp - 1
    if length <= 0x10:
        return bytes((((length - 1) << 4) | (d >> 8), d & 0xFF))
    if length <= 0x110:
        ln = length - 0x11
        return bytes(((ln >> 4) & 0xF,
                      ((ln & 0xF) << 4) | ((d >> 8) & 0xF),
                      d & 0xFF))
    ln = length - 0x111
    return bytes((0x10 | ((ln >> 12) & 0xF),
                  (ln >> 4) & 0xFF,
                  ((ln & 0xF) << 4) | ((d >> 8) & 0xF),
                  d & 0xFF))


def lz11_compress(data):
    """Compress bytes as an LZ11 stream (greedy, hash-chain matcher)."""
    n = len(data)
    if n >= 0x1000000:
        raise CiaError("LZ11 input too large for the simple header form.")
    out = bytearray(b"\x11" + bytes((n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF)))
    # Hash table: 3-byte sequence -> list of recent positions.
    table = {}
    pos = 0
    while pos < n:
        flag_at = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if pos >= n:
                break
            best_len = 0
            best_disp = 0
            if pos + 3 <= n:
                key = data[pos:pos + 3]
                candidates = table.get(key)
                if candidates:
                    max_len = min(n - pos, 0x10110)
                    for cand in reversed(candidates[-48:]):
                        disp = pos - cand
                        if disp > 0x1000:
                            break
                        length = 3
                        while length < max_len and data[cand + length] == data[pos + length]:
                            length += 1
                        if length > best_len:
                            best_len, best_disp = length, disp
                            if length >= max_len:
                                break
            if best_len >= 3:
                flags |= 0x80 >> bit
                out += _lz11_match_tokens(best_len, best_disp)
                end = pos + best_len
                while pos < end:
                    if pos + 3 <= n:
                        table.setdefault(data[pos:pos + 3], []).append(pos)
                    pos += 1
            else:
                out.append(data[pos])
                if pos + 3 <= n:
                    table.setdefault(data[pos:pos + 3], []).append(pos)
                pos += 1
        out[flag_at] = flags
    return bytes(out)


# ---------------------------------------------------------------------------
# ExeFS
# ---------------------------------------------------------------------------

def build_exefs(files):
    """Build an ExeFS image from ``[(name, bytes), ...]`` (max 10).

    File data starts at 0x200-aligned offsets in the data region
    (the first file at offset 0); the per-file SHA-256 hashes are
    written into the header at ``0xC0 + (9 - i) * 0x20``.
    """
    if len(files) > 10:
        raise CiaError("An ExeFS holds at most 10 files.")
    header = bytearray(MEDIA_UNIT)
    body = bytearray()
    for i, (name, data) in enumerate(files):
        encoded = name.encode("ascii")
        if len(encoded) > 8:
            raise CiaError(f"ExeFS file name too long: {name!r}")
        pad = align_up(len(body), MEDIA_UNIT) - len(body)
        body += b"\0" * pad
        offset = len(body)
        body += data
        header[i * 0x10:i * 0x10 + 8] = encoded.ljust(8, b"\0")
        struct.pack_into("<II", header, i * 0x10 + 8, offset, len(data))
        digest = hashlib.sha256(data).digest()
        slot = 0xC0 + (9 - i) * 0x20
        header[slot:slot + 0x20] = digest
    total = align_up(MEDIA_UNIT + len(body), MEDIA_UNIT)
    return bytes(header) + bytes(body) + b"\0" * (total - MEDIA_UNIT - len(body))


def parse_exefs_header(exefs):
    """Parse the file table of an ExeFS image (header at its start)."""
    files = []
    for i in range(10):
        name = exefs[i * 0x10:i * 0x10 + 8].split(b"\0")[0].decode("ascii", "replace")
        if not name:
            continue
        offset, size = struct.unpack_from("<II", exefs, i * 0x10 + 8)
        slot = 0xC0 + (9 - i) * 0x20
        files.append({
            "name": name,
            "offset": offset,
            "size": size,
            "sha256": exefs[slot:slot + 0x20].hex(),
        })
    return files


# ---------------------------------------------------------------------------
# NCCH
# ---------------------------------------------------------------------------

def build_ncch(header_template, exheader, logo, exefs):
    """Assemble one NCCH (the CIA content) from payload parts.

    ``header_template`` is the pinned build's 0x200-byte NCCH header;
    only the fields that describe the new ExeFS / content size (and
    the three hash fields) are rewritten.
    """
    if len(header_template) != MEDIA_UNIT:
        raise CiaError("NCCH header template has the wrong size.")
    if len(exheader) != 0x800:
        raise CiaError("ExHeader part has the wrong size.")
    if len(logo) != 0x2000:
        raise CiaError("Logo part has the wrong size.")
    exefs_offset = (MEDIA_UNIT + len(exheader) + len(logo)) // MEDIA_UNIT
    content_size = exefs_offset * MEDIA_UNIT + len(exefs)
    if content_size % MEDIA_UNIT:
        raise CiaError("Assembled content is not media-unit aligned.")
    header = bytearray(header_template)
    struct.pack_into("<I", header, 0x104, content_size // MEDIA_UNIT)
    header[0x130:0x150] = hashlib.sha256(logo).digest()
    header[0x160:0x180] = hashlib.sha256(exheader[:0x400]).digest()
    struct.pack_into("<I", header, 0x198, (MEDIA_UNIT + len(exheader)) // MEDIA_UNIT)
    struct.pack_into("<I", header, 0x19C, len(logo) // MEDIA_UNIT)
    struct.pack_into("<I", header, 0x1A0, exefs_offset)
    struct.pack_into("<I", header, 0x1A4, len(exefs) // MEDIA_UNIT)
    struct.pack_into("<I", header, 0x1A8, 1)  # hash region: the header unit
    header[0x1C0:0x1E0] = hashlib.sha256(exefs[:MEDIA_UNIT]).digest()
    return bytes(header) + exheader + logo + exefs


# ---------------------------------------------------------------------------
# TMD
# ---------------------------------------------------------------------------

_TMD_BODY = 0x140           # signature type 0x10004: 4 + 0x100 + 0x3C
_TMD_CONTENT_INFO = 0xC4    # 64 records x 0x24, relative to body
_TMD_CHUNKS = 0x9C4         # 64 records x 0x30, relative to body


def build_tmd(template, content):
    """Regenerate a TMD from the pinned build's template.

    The single content chunk record is re-pointed at ``content``
    (its size and SHA-256), and content-info record 0 is re-hashed
    over the chunk-record area. Everything else -- including the
    signature field -- is the template's, unchanged.
    """
    if len(template) < _TMD_BODY + _TMD_CHUNKS + 0x30:
        raise CiaError("TMD template has the wrong size.")
    tmd = bytearray(template)
    body = _TMD_BODY
    chunk = body + _TMD_CHUNKS
    # Chunk record 0: id (4) index (2) type (2) size (8) hash (32).
    # Id and type are the pinned build's own; keep them.
    struct.pack_into(">H", tmd, chunk + 4, 0)                    # index
    struct.pack_into(">Q", tmd, chunk + 8, len(content))         # size
    tmd[chunk + 16:chunk + 48] = hashlib.sha256(content).digest()
    # Content-info record 0: index (2) count (2) hash (32).
    info = body + _TMD_CONTENT_INFO
    struct.pack_into(">HH", tmd, info, 0, 1)
    records = bytes(tmd[body + _TMD_CHUNKS: body + _TMD_CHUNKS + 64 * 0x30])
    tmd[info + 4:info + 36] = hashlib.sha256(records).digest()
    return bytes(tmd)


# ---------------------------------------------------------------------------
# CIA container
# ---------------------------------------------------------------------------

def build_cia(certs, ticket, tmd, content, meta):
    """Assemble the CIA container in makerom's section order."""
    header = bytearray(CIA_HEADER_SIZE)
    struct.pack_into("<I", header, 0x00, CIA_HEADER_SIZE)
    header[0x20] = 0x80  # content index bitfield: content 0 present
    struct.pack_into("<I", header, 0x08, len(certs))
    struct.pack_into("<I", header, 0x0C, len(ticket))
    struct.pack_into("<I", header, 0x10, len(tmd))
    struct.pack_into("<I", header, 0x14, len(meta))
    struct.pack_into("<Q", header, 0x18, len(content))
    out = bytearray(header)
    out += b"\0" * (align_up(len(out), _SECTION_ALIGN) - len(out))
    for section in (certs, ticket, tmd, content):
        out += section
        out += b"\0" * (align_up(len(out), _SECTION_ALIGN) - len(out))
    out += meta
    return bytes(out)


def _cia_sections(data):
    """(certs, ticket, tmd, content, meta, header) slices of a CIA."""
    if len(data) < CIA_HEADER_SIZE or _u32(data, 0) != CIA_HEADER_SIZE:
        raise CiaError("Not a CIA file (bad header).")
    cert_size = _u32(data, 0x08)
    ticket_size = _u32(data, 0x0C)
    tmd_size = _u32(data, 0x10)
    meta_size = _u32(data, 0x14)
    content_size = _u64(data, 0x18)
    off = align_up(CIA_HEADER_SIZE, _SECTION_ALIGN)
    sections = []
    for size in (cert_size, ticket_size, tmd_size, content_size):
        sections.append(data[off:off + size])
        off += align_up(size, _SECTION_ALIGN)
    meta = data[off:off + meta_size]
    return sections[0], sections[1], sections[2], sections[3], meta, data[:CIA_HEADER_SIZE]


def parse_cia(data):
    """Parse an assembled (or pinned) CIA into a verification dict.

    Returns title ID / version from both the ticket and the TMD,
    the content chunk record, the NCCH identity, the ExeFS file
    table with hash checks, and -- when a banner is present -- the
    :func:`parse_banner` result under ``"banner"``.
    """
    certs, ticket, tmd, content, meta, _header = _cia_sections(data)
    if len(ticket) < 0x140 + 0xA8:
        raise CiaError("Ticket section is truncated.")
    ticket_title = struct.unpack_from(">Q", ticket, 0x140 + 0x9C)[0]
    ticket_version = struct.unpack_from(">H", ticket, 0x140 + 0xA6)[0]
    body = _TMD_BODY
    if len(tmd) < body + _TMD_CHUNKS + 0x30:
        raise CiaError("TMD section is truncated.")
    tmd_title = struct.unpack_from(">Q", tmd, body + 0x4C)[0]
    tmd_version = struct.unpack_from(">H", tmd, body + 0x9C)[0]
    content_count = struct.unpack_from(">H", tmd, body + 0x9E)[0]
    chunk = body + _TMD_CHUNKS
    chunk_id, chunk_index, chunk_type = struct.unpack_from(">IHH", tmd, chunk)
    chunk_size = struct.unpack_from(">Q", tmd, chunk + 8)[0]
    chunk_hash = tmd[chunk + 16:chunk + 48].hex()
    info = body + _TMD_CONTENT_INFO
    records = tmd[body + _TMD_CHUNKS: body + _TMD_CHUNKS + 64 * 0x30]
    info_hash_ok = tmd[info + 4:info + 36] == hashlib.sha256(records).digest()

    if content[0x100:0x104] != b"NCCH":
        raise CiaError("Content is not an NCCH.")
    ncch_size = _u32(content, 0x104) * MEDIA_UNIT
    program_id = _u64(content, 0x118)
    exefs_off = _u32(content, 0x1A0) * MEDIA_UNIT
    exefs_size = _u32(content, 0x1A4) * MEDIA_UNIT
    exefs = content[exefs_off:exefs_off + exefs_size]
    exefs_files = parse_exefs_header(exefs)
    for entry in exefs_files:
        start = MEDIA_UNIT + entry["offset"]
        blob = exefs[start:start + entry["size"]]
        entry["data_sha256"] = sha256_bytes(blob)
        entry["hash_ok"] = entry["data_sha256"] == entry["sha256"]
        entry["_data"] = blob
    result = {
        "ticket_title_id": ticket_title,
        "ticket_version_raw": ticket_version,
        "tmd_title_id": tmd_title,
        "tmd_version_raw": tmd_version,
        "tmd_version": title_version_string(tmd_version),
        "content_count": content_count,
        "chunk": {"id": chunk_id, "index": chunk_index, "type": chunk_type,
                  "size": chunk_size, "sha256": chunk_hash},
        "content_info_hash_ok": info_hash_ok,
        "content_sha256": sha256_bytes(content),
        "content_size": len(content),
        "ncch_size_field": ncch_size,
        "program_id": program_id,
        "product_code": content[0x150:0x160].split(b"\0")[0].decode("ascii", "replace"),
        "exefs_files": [{k: v for k, v in e.items() if not k.startswith("_")}
                        for e in exefs_files],
        "meta_size": len(meta),
        "meta_is_smdh": meta[0x400:0x404] == b"SMDH" if len(meta) >= 0x404 else False,
    }
    result["tmd_hash_ok"] = (chunk_hash == result["content_sha256"]
                             and chunk_size == len(content))
    banner_entry = next((e for e in exefs_files if e["name"] == "banner"), None)
    if banner_entry is not None:
        blob = next(e["_data"] for e in exefs_files if e["name"] == "banner")
        result["banner"] = parse_banner(blob)
    return result


# ---------------------------------------------------------------------------
# Banner (CBMD) parsing -- verification side
# ---------------------------------------------------------------------------

def _bcwav_info(data):
    """Parse a BCWAV: channels, sample rate, frames, seconds."""
    if data[:4] != b"CWAV":
        raise CiaError("Banner sound is not a BCWAV.")
    file_size = _u32(data, 0x0C)
    info_off = _u32(data, 0x18)
    info_size = _u32(data, 0x1C)
    if data[info_off:info_off + 4] != b"INFO":
        raise CiaError("BCWAV INFO block is missing.")
    encoding = data[info_off + 8]
    rate = _u32(data, info_off + 0x0C)
    loop_end = _u32(data, info_off + 0x14)
    table = info_off + 0x1C
    channels = _u32(data, table)
    return {
        "encoding": encoding,  # 1 = PCM16
        "sample_rate": rate,
        "channels": channels,
        "frames": loop_end,
        "seconds": (loop_end / rate) if rate else 0.0,
        "file_size_field": file_size,
        "info_size": info_size,
        "sha256": sha256_bytes(data),
    }


def _cgfx_texture_info(cgfx):
    """Find the first image texture in a decompressed CGFX."""
    if cgfx[:4] != b"CGFX":
        raise CiaError("Banner graphics are not a CGFX.")
    # DATA block follows the 0x14-byte CGFX header.
    data_off = 0x14
    if cgfx[data_off:data_off + 4] != b"DATA":
        raise CiaError("CGFX DATA block is missing.")
    entries = []
    for i in range(16):
        count = _u32(cgfx, data_off + 8 + i * 8)
        offset = _u32(cgfx, data_off + 8 + i * 8 + 4)
        entries.append((count, (data_off + 8 + i * 8 + 4 + offset) if offset else 0))
    model_count = entries[0][0]
    tex_count, tex_dict = entries[1]
    if not tex_count or not tex_dict:
        raise CiaError("CGFX has no texture dictionary.")
    # DICT: header 0xC, root node 0x10, then entries of 0x10; the
    # object offset field is at entry + 0xC (self-relative).
    entry0 = tex_dict + 0x1C
    obj_rel = _u32(cgfx, entry0 + 0xC)
    txob = entry0 + 0xC + obj_rel
    if cgfx[txob + 4:txob + 8] != b"TXOB":
        raise CiaError("CGFX texture object is not a TXOB.")
    height = _u32(cgfx, txob + 0x18)
    width = _u32(cgfx, txob + 0x1C)
    hw_format = _u32(cgfx, txob + 0x34)
    image = txob + 0x38 + 4  # TextureImageOffset field holds 4 (struct follows)
    img_height = _u32(cgfx, image)
    img_width = _u32(cgfx, image + 4)
    img_data_size = _u32(cgfx, image + 8)
    return {
        "model_count": model_count,
        "texture_count": tex_count,
        "texture_width": width,
        "texture_height": height,
        "texture_format": hw_format,  # 0 = RGBA8
        "image_width": img_width,
        "image_height": img_height,
        "image_data_size": img_data_size,
    }


def parse_banner(cbmd):
    """Parse a banner CBMD: graphics (CGFX) + sound (BCWAV) summary."""
    if cbmd[:4] != b"CBMD":
        raise CiaError("Banner is not a CBMD.")
    cgfx_off = _u32(cbmd, 0x08)
    bcwav_off = _u32(cbmd, 0x84)
    if not cgfx_off:
        raise CiaError("CBMD has no common CGFX.")
    # The CGFX is one LZ11 stream running to the BCWAV (or EOF).
    end = bcwav_off if bcwav_off else len(cbmd)
    cgfx = lz11_decompress(cbmd[cgfx_off:end])
    result = {"cgfx_size": len(cgfx), "cgfx": _cgfx_texture_info(cgfx)}
    if bcwav_off:
        result["sound"] = _bcwav_info(cbmd[bcwav_off:])
    return result


# ---------------------------------------------------------------------------
# Payload handling + top-level assembly
# ---------------------------------------------------------------------------

PAYLOAD_PARTS = (
    "ncch_header.bin",
    "exheader.bin",
    "logo.bin",
    "code.bin",
    "icon.bin",
    "banner.cbmd",
    "certs.bin",
    "ticket.bin",
    "tmd.bin",
    "meta.bin",
)


def load_payload(payload_dir):
    """Load a payload directory: returns (manifest, {part: bytes})."""
    manifest_path = os.path.join(payload_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise CiaError(f"The payload for this game is missing ({manifest_path}). "
                       "Reinstall Ports Builder and try again.")
    with open(manifest_path, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)
    parts = {}
    for name in manifest.get("parts", {}):
        path = os.path.join(payload_dir, name)
        if not os.path.isfile(path):
            raise CiaError(f"A payload file is missing: {name}. "
                           "Reinstall Ports Builder and try again.")
        with open(path, "rb") as fh:
            parts[name] = fh.read()
    return manifest, parts


def verify_payload_parts(manifest, parts):
    """Check loaded parts against the manifest's sizes and hashes.

    Returns a list of plain-English problems; empty means perfect.
    """
    problems = []
    expected = manifest.get("parts", {})
    for name, info in expected.items():
        data = parts.get(name)
        if data is None:
            problems.append(f"Payload file {name} is missing.")
            continue
        if len(data) != int(info.get("size", -1)):
            problems.append(f"Payload file {name} is the wrong size.")
        elif sha256_bytes(data) != str(info.get("sha256", "")).lower():
            problems.append(f"Payload file {name} does not match its recorded checksum.")
    for name in parts:
        if name not in expected:
            problems.append(f"Unexpected payload file {name}.")
    return problems


def assemble_cia(payload_dir, include_banner=None, progress=None):
    """Assemble a CIA from a payload directory. Returns the CIA bytes.

    Verifies every payload part against its manifest first, builds,
    then parses the result back and checks the title identity, the
    TMD content hash, every ExeFS file hash, and (when included) the
    banner's graphics and sound. Raises CiaError on any problem.
    """
    def report(frac, msg):
        if callable(progress):
            progress(frac, msg)

    manifest, parts = load_payload(payload_dir)
    if include_banner is None:
        include_banner = manifest.get("include_banner", True)
    problems = verify_payload_parts(manifest, parts)
    if problems:
        raise CiaError("The port files that come with Ports Builder are damaged: "
                       + " ".join(problems) + " Reinstall Ports Builder and try again.")
    report(0.15, "Building your CIA: putting the game code together...")
    exefs_files = [(".code", parts["code.bin"])]
    if include_banner:
        if "banner.cbmd" not in parts:
            raise CiaError("The port payload is missing its HOME Menu banner.")
        exefs_files.append(("banner", parts["banner.cbmd"]))
    exefs_files.append(("icon", parts["icon.bin"]))
    exefs = build_exefs(exefs_files)
    report(0.45, "Building your CIA: packaging the installer...")
    content = build_ncch(parts["ncch_header.bin"], parts["exheader.bin"],
                         parts["logo.bin"], exefs)
    tmd = build_tmd(parts["tmd.bin"], content)
    cia = build_cia(parts["certs.bin"], parts["ticket.bin"], tmd, content,
                    parts["meta.bin"])
    report(0.8, "Building your CIA: checking the finished installer...")
    parsed = parse_cia(cia)
    title_id = int(str(manifest["title_id"]), 16)
    version_raw = int(manifest["title_version_raw"])
    if parsed["tmd_title_id"] != title_id or parsed["ticket_title_id"] != title_id:
        raise CiaError("The assembled installer has the wrong title ID.")
    if parsed["tmd_version_raw"] != version_raw:
        raise CiaError("The assembled installer has the wrong version.")
    if not parsed["tmd_hash_ok"] or not parsed["content_info_hash_ok"]:
        raise CiaError("The assembled installer's checksums do not line up.")
    if not all(e["hash_ok"] for e in parsed["exefs_files"]):
        raise CiaError("The assembled installer's file checksums do not line up.")
    if include_banner and "banner" not in parsed:
        raise CiaError("The assembled installer is missing its banner.")
    report(1.0, "Building your CIA: done.")
    return cia


def assemble_cia_to_file(payload_dir, dest_path, include_banner=None, progress=None):
    """Assemble a CIA and write it to ``dest_path``. Returns a summary."""
    cia = assemble_cia(payload_dir, include_banner=include_banner, progress=progress)
    with open(dest_path, "wb") as fh:
        fh.write(cia)
    return {"path": str(dest_path), "size": len(cia), "sha256": sha256_bytes(cia)}
