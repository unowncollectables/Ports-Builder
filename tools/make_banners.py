#!/usr/bin/env python3
"""
Ports Builder -- HOME-menu banner generator (CBMD per game).

House art rule (Nate's, strict): original code-built work only.
No game assets, no AI-generated character art, no ripped audio, no
external images, no downloads, no third-party libraries. Python 3.12
stdlib ONLY.

What a banner is: when a 3DS title is highlighted on the HOME Menu,
the console shows a banner on the top screen and plays a short sound.
A banner is a CBMD file holding (a) a CGFX -- a tiny 3D scene: one
textured plane carrying the banner art -- LZ11-compressed, and (b) a
BCWAV with the sound (stereo, at most 3 seconds).

The pinned Sam Build 49 / JK M5B25 CIAs carried NO banner at all
(their ExeFS held only .code and icon), so this generator creates the
banners from scratch:

* Art: the house block font (tools/make_icon.py, extended here with
  the missing capitals) set as a wordmark on the dark tile colour,
  with the game's accent underline and a small "NEW 3DS PORT" tag --
  the same design language as the app icon and the ports' HOME icons.
* Sound: an original short motif per game, synthesized note by note
  in code below (Sam: a bright major-key ascent; Jedi Academy: a
  slower minor-key climb). Nothing is sampled from any game.
* CGFX: built field-by-field following the CGFX object model
  (CGFX/DATA/DICT/CMDL/SOBJ/MTOB/TXOB) as documented on 3dbrew and
  cross-checked against the open-source EveryFileExplorer CGFX
  writer's field layout and defaults. DICT name lookups use the
  format's Patricia tree, generated with the same algorithm.
* Texture data uses the 8x8 Morton tiling the HOME menu expects --
  the identical index math to the programme's hardware-proven SMDH
  icon builder (programme-support/icons/build_smdh.py); the
  --selfcheck mode proves the tiler against a shipped .icn.

Outputs (deterministic: same bytes on every run):
    assets/payload/sam/banner.cbmd
    assets/payload/jk/banner.cbmd
    docs/screens/banner-sam.png / banner-jk.png   (art previews)

Usage:  python3 tools/make_banners.py [--selfcheck]
"""

import hashlib
import math
import os
import struct
import sys
import zlib

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_TOOLS_DIR)
for _p in (_TOOLS_DIR, _PROJECT_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from make_icon import FONT as _BASE_FONT, encode_png, TILE, OFF_WHITE, ACCENTS  # noqa: E402
from pb.cia import lz11_compress, lz11_decompress, parse_banner  # noqa: E402

# ---------------------------------------------------------------------------
# Block font: make_icon's hand-coded 5x7 glyphs plus the capitals the
# banner wordmarks need, drawn in the same style.
# ---------------------------------------------------------------------------
FONT = dict(_BASE_FONT)
FONT.update({
    "A": ("01110",
          "10001",
          "10001",
          "11111",
          "10001",
          "10001",
          "10001"),
    "C": ("01110",
          "10001",
          "10000",
          "10000",
          "10000",
          "10001",
          "01110"),
    "G": ("01110",
          "10001",
          "10000",
          "10111",
          "10001",
          "10001",
          "01111"),
    "H": ("10001",
          "10001",
          "10001",
          "11111",
          "10001",
          "10001",
          "10001"),
    "M": ("10001",
          "11011",
          "10101",
          "10101",
          "10001",
          "10001",
          "10001"),
    "N": ("10001",
          "11001",
          "10101",
          "10011",
          "10001",
          "10001",
          "10001"),
    "W": ("10001",
          "10001",
          "10001",
          "10101",
          "10101",
          "11011",
          "10001"),
    "Y": ("10001",
          "10001",
          "01010",
          "00100",
          "00100",
          "00100",
          "00100"),
})
GLYPH_W = 5
GLYPH_H = 7
GLYPH_ADVANCE = 6

MUTED = (0x8A, 0x94, 0xA0, 0xFF)
TEX_W = 256
TEX_H = 128


def text_width_px(text, block):
    return (len(text) * GLYPH_ADVANCE - 1) * block if text else 0


def draw_text(px, width, text, block, x0, y0, colour):
    """Draw `text` in the block font into an RGBA bytearray canvas."""
    for row in range(GLYPH_H):
        for col in range(len(text) * GLYPH_ADVANCE - 1 if text else 0):
            idx, off = divmod(col, GLYPH_ADVANCE)
            if off >= GLYPH_W:
                continue
            if FONT[text[idx]][row][off] != "1":
                continue
            for dy in range(block):
                for dx in range(block):
                    x, y = x0 + col * block + dx, y0 + row * block + dy
                    i = (y * width + x) * 4
                    px[i:i + 4] = bytes(colour)


def draw_rect(px, width, x0, y0, w, h, colour):
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            i = (y * width + x) * 4
            px[i:i + 4] = bytes(colour)


def render_banner_art(game):
    """The 256x128 RGBA banner picture for `game` ("sam" / "jk")."""
    px = bytearray(TEX_W * TEX_H * 4)
    for i in range(0, len(px), 4):
        px[i:i + 4] = bytes(TILE)
    accent = ACCENTS[0] if game == "sam" else ACCENTS[1]
    if game == "sam":
        lines = [("SERIOUS", 5, 16), ("SAM", 5, 57)]
        underline_y, tag_y = 100, 112
    else:
        lines = [("STAR WARS", 3, 28), ("JEDI ACADEMY", 3, 57)]
        underline_y, tag_y = 86, 98
    widest = 0
    for text, block, y in lines:
        w = text_width_px(text, block)
        widest = max(widest, w)
        draw_text(px, TEX_W, text, block, (TEX_W - w) // 2, y, OFF_WHITE)
    ux = (TEX_W - widest) // 2
    draw_rect(px, TEX_W, ux, underline_y, widest, 4, accent)
    tag = "NEW 3DS PORT"
    draw_text(px, TEX_W, tag, 1, (TEX_W - text_width_px(tag, 1)) // 2,
              tag_y, MUTED)
    return bytes(px)


# ---------------------------------------------------------------------------
# 8x8 Morton tiling (identical index math to the hardware-proven SMDH
# builder): texture data is stored tile by tile, pixels in Z-order
# inside each tile.
# ---------------------------------------------------------------------------

def _morton_xy(t):
    x = (t & 1) | (((t >> 2) & 1) << 1) | (((t >> 4) & 1) << 2)
    y = ((t >> 1) & 1) | (((t >> 3) & 1) << 1) | (((t >> 5) & 1) << 2)
    return x, y


def tile_rgba8(rgba, width, height):
    """RGBA pixel rows (top first) -> 3DS tiled RGBA8 bytes."""
    out = bytearray()
    for ty in range(height // 8):
        for tx in range(width // 8):
            for t in range(64):
                x, y = _morton_xy(t)
                i = ((ty * 8 + y) * width + (tx * 8 + x)) * 4
                out += rgba[i:i + 4]
    return bytes(out)


def detile_rgba8(data, width, height):
    """Inverse of tile_rgba8 (verification only)."""
    px = bytearray(width * height * 4)
    src = 0
    for ty in range(height // 8):
        for tx in range(width // 8):
            for t in range(64):
                x, y = _morton_xy(t)
                i = ((ty * 8 + y) * width + (tx * 8 + x)) * 4
                px[i:i + 4] = data[src:src + 4]
                src += 4
    return bytes(px)


# ---------------------------------------------------------------------------
# Banner sounds: original synthesized motifs, stereo PCM16.
# Sam  -- bright major-key ascent (C E G C) with a warm saw-ish voice.
# JK   -- slower minor-key climb (A E A) over a low pedal, rounder voice.
# ---------------------------------------------------------------------------

SAMPLE_RATE = 32000


def _note(freq, start, dur, voice, gain=1.0):
    """Yield (frame, value) samples for one note with a decay envelope."""
    n0 = int(start * SAMPLE_RATE)
    n1 = int((start + dur) * SAMPLE_RATE)
    for n in range(n0, n1):
        t = (n - n0) / SAMPLE_RATE
        env = min(1.0, t / 0.008) * math.exp(-2.2 * t / dur)
        v = 0.0
        for harmonic, amp in voice:
            v += amp * math.sin(2.0 * math.pi * freq * harmonic * t)
        yield n, v * env * gain


VOICE_SAM = ((1, 1.0), (2, 0.50), (3, 0.25), (4, 0.12))
VOICE_JK = ((1, 1.0), (2, 0.30), (3, 0.12))


def synthesize(game):
    """Return (frames:int, interleaved int16 stereo bytes)."""
    if game == "sam":
        total = 1.75
        notes = [
            (261.63, 0.00, 0.30, VOICE_SAM, 0.80),   # C4
            (329.63, 0.16, 0.30, VOICE_SAM, 0.80),   # E4
            (392.00, 0.32, 0.30, VOICE_SAM, 0.80),   # G4
            (523.25, 0.48, 1.27, VOICE_SAM, 0.90),   # C5, held
            (261.63, 0.48, 1.27, VOICE_SAM, 0.35),   # chord body
            (329.63, 0.48, 1.27, VOICE_SAM, 0.35),
            (392.00, 0.48, 1.27, VOICE_SAM, 0.35),
        ]
    else:
        total = 2.60
        notes = [
            (110.00, 0.00, 2.60, VOICE_JK, 0.30),    # A2 pedal
            (220.00, 0.00, 1.15, VOICE_JK, 0.85),    # A3
            (329.63, 0.55, 1.15, VOICE_JK, 0.85),    # E4
            (440.00, 1.10, 1.50, VOICE_JK, 0.90),    # A4, held
        ]
    frames = int(total * SAMPLE_RATE)
    mono = [0.0] * frames
    for freq, start, dur, voice, gain in notes:
        for n, v in _note(freq, start, dur, voice, gain):
            if n < frames:
                mono[n] += v
    peak = max(1e-9, max(abs(v) for v in mono))
    scale = 0.85 / peak
    out = bytearray()
    delay = 9  # samples of width between the channels
    fade_in = int(0.004 * SAMPLE_RATE)
    fade_out = int(0.040 * SAMPLE_RATE)
    for n in range(frames):
        env = 1.0
        if n < fade_in:
            env = n / fade_in
        if n >= frames - fade_out:
            env = min(env, (frames - n) / fade_out)
        left = math.tanh(mono[n] * scale * 1.4) * env
        right_src = mono[n - delay] if n >= delay else 0.0
        right = math.tanh(right_src * scale * 1.4 * 0.92) * env
        out += struct.pack("<hh", int(left * 32767), int(right * 32767))
    return frames, bytes(out)


def build_bcwav(game):
    """Wrap the synthesized motif in a BCWAV (PCM16, stereo, <= 3 s)."""
    frames, interleaved = synthesize(game)
    # BCWAV channel data is stored per channel (planar), not interleaved.
    left = bytearray()
    right = bytearray()
    for i in range(frames):
        left += interleaved[i * 4:i * 4 + 2]
        right += interleaved[i * 4 + 2:i * 4 + 4]
    info = bytearray()
    info += b"INFO" + struct.pack("<I", 0x58)          # block size
    info += bytes((1, 0)) + struct.pack("<H", 0)       # PCM16, no loop
    info += struct.pack("<IIII", SAMPLE_RATE, 0, frames, 0)
    table_at = len(info)                               # 0x1C within block
    info += struct.pack("<I", 2)                       # channel count
    info += struct.pack("<HHI", 0x7100, 0, 0x14)       # -> channel info 0
    info += struct.pack("<HHI", 0x7100, 0, 0x28)       # -> channel info 1
    for chan in range(2):
        info += struct.pack("<HHI", 0x1F00, 0, chan * frames * 2)
        info += struct.pack("<HHI", 0x0000, 0, 0xFFFFFFFF)  # no ADPCM info
        info += struct.pack("<I", 0)
    assert len(info) == 0x58, len(info)
    data_block = b"DATA" + struct.pack("<I", 8 + len(left) + len(right)) \
        + bytes(left) + bytes(right)
    header_size = 0x40
    info_off = header_size
    data_off = info_off + len(info)
    data_off += (-data_off) % 0x20                     # 0x20-align blocks
    file_size = data_off + len(data_block)
    header = bytearray()
    header += b"CWAV"
    header += struct.pack("<HHIII", 0xFEFF, 0x40, 0x02010000, file_size, 2)
    header += struct.pack("<HHII", 0x7000, 0, info_off, len(info))
    header += struct.pack("<HHII", 0x7001, 0, data_off, len(data_block))
    header += b"\0" * (header_size - len(header))
    out = bytes(header) + bytes(info)
    out += b"\0" * (data_off - len(out))
    out += data_block
    assert len(out) == file_size
    return out


# ---------------------------------------------------------------------------
# Patricia tree for DICT name lookup (the CGFX dictionary format).
# Ported from the algorithm the format uses (as implemented by
# EveryFileExplorer's PatriciaTreeGenerator + DICT.RegenerateTree).
# ---------------------------------------------------------------------------

class _PatNode:
    __slots__ = ("refbit", "left", "right", "idx", "name")


def _patricia_tree(names):
    """Return (root_fields, [entry_fields]) for a DICT over `names`.

    Fields are (refbit, left_index, right_index); indices are the
    entry index + 1, with 0 meaning the root node.
    """
    strlen = max(len(n) for n in names)

    def getbit(name, bit):
        ch = name[bit // 8] if bit // 8 < len(name) else "\0"
        return (ord(ch) >> (bit & 7)) & 1

    root = _PatNode()
    root.refbit = strlen * 8 - 1
    root.left = root
    root.right = root
    root.idx = 0
    root.name = "\0" * strlen
    nodes = [root]
    for i, name in enumerate(names):
        padded = name.ljust(strlen, "\0")
        node = _PatNode()
        node.name = padded
        node.idx = i
        cur, left_node = root, root.left
        bit = strlen * 8 - 1
        while cur.refbit > left_node.refbit:
            cur = left_node
            left_node = left_node.right if getbit(padded, left_node.refbit) \
                else left_node.left
        while getbit(left_node.name, bit) == getbit(padded, bit):
            bit -= 1
        cur, left_node = root, root.left
        while (cur.refbit > left_node.refbit) and (left_node.refbit > bit):
            cur = left_node
            left_node = left_node.right if getbit(padded, left_node.refbit) \
                else left_node.left
        node.refbit = bit
        node.left = left_node if getbit(padded, bit) else node
        node.right = node if getbit(padded, bit) else left_node
        if getbit(padded, cur.refbit):
            cur.right = node
        else:
            cur.left = node
        nodes.append(node)
    # Sort: alphabetical first, then longest-name-first (stable).
    pool = sorted(nodes[1:], key=lambda n: n.name.rstrip("\0"))
    ordered = [root]
    while pool:
        longest = max(range(len(pool)),
                      key=lambda i: len(pool[i].name.rstrip("\0")))
        ordered.append(pool.pop(longest))
    entries = [None] * len(names)
    root_fields = None
    for j, v in enumerate(ordered):
        if j == 0:
            v.idx = -1
            root_fields = (0xFFFFFFFF, v.left.idx + 1, v.right.idx + 1)
            continue
        entries[v.idx] = (v.refbit, v.left.idx + 1, v.right.idx + 1)
    return root_fields, entries


# ---------------------------------------------------------------------------
# CGFX writer. A small two-pass builder in the style of the format's
# reference writers: string references and binary-data references are
# registered while serializing and resolved at the end (strings into
# the DATA string table, data into the trailing IMAG block, every
# reference a self-relative offset).
# ---------------------------------------------------------------------------

class _Writer:
    def __init__(self):
        self.buf = bytearray()
        self.string_refs = []   # (field_pos, string)
        self.data_refs = []     # (field_pos, bytes)

    def pos(self):
        return len(self.buf)

    def raw(self, data):
        self.buf += data

    def u8(self, v):
        self.buf.append(v & 0xFF)

    def u16(self, v):
        self.buf += struct.pack("<H", v & 0xFFFF)

    def i16(self, v):
        self.buf += struct.pack("<h", v)

    def u32(self, v):
        self.buf += struct.pack("<I", v & 0xFFFFFFFF)

    def i32(self, v):
        self.buf += struct.pack("<i", v)

    def f32(self, v):
        self.buf += struct.pack("<f", v)

    def vec2(self, x, y):
        self.f32(x)
        self.f32(y)

    def vec3(self, x, y, z):
        self.f32(x)
        self.f32(y)
        self.f32(z)

    def vec4(self, x, y, z, w):
        self.f32(x)
        self.f32(y)
        self.f32(z)
        self.f32(w)

    def patch_u32(self, at, v):
        struct.pack_into("<I", self.buf, at, v & 0xFFFFFFFF)

    def patch_i32(self, at, v):
        struct.pack_into("<i", self.buf, at, v)

    def string_ref(self, s):
        self.string_refs.append((self.pos(), s))
        self.u32(0)

    def data_ref(self, data):
        self.data_refs.append((self.pos(), bytes(data)))
        self.u32(0)

    def align(self, n):
        while len(self.buf) % n:
            self.buf.append(0)


def _calc_hash(data):
    """The CGFX parameter hash: MD5 folded into a u32 (0 becomes 1)."""
    digest = hashlib.md5(data).digest()
    num = 0
    for i, b in enumerate(digest):
        num ^= b << ((i % 4) * 8)
    return num if num else 1


def _write_dict(w, names):
    """Write a DICT; return the DataOffset field positions (per name)."""
    start = w.pos()
    w.raw(b"DICT")
    size_at = w.pos()
    w.u32(0)
    w.u32(len(names))
    (root_refbit, rl, rr), entries = _patricia_tree(names)
    w.u32(root_refbit)
    w.u16(rl)
    w.u16(rr)
    w.u32(0)  # root name offset
    w.u32(0)  # root data offset
    fields = []
    for i, name in enumerate(names):
        refbit, left, right = entries[i]
        w.u32(refbit)
        w.u16(left)
        w.u16(right)
        w.string_ref(name)
        fields.append(w.pos())
        w.u32(0)  # DataOffset, patched by the caller
    w.patch_u32(size_at, w.pos() - start)
    return fields


# --- CGFX sub-objects -------------------------------------------------------

def _write_mesh(w, cmdl_start):
    w.u32(0x1000000)          # Type (SOBJ mesh)
    w.raw(b"SOBJ")
    w.u32(0)                  # Revision
    w.string_ref("")          # Name
    w.u32(0)                  # userdata count
    w.u32(0)                  # userdata dict offset
    w.u32(0)                  # ShapeIndex
    w.u32(0)                  # MaterialIndex
    owner_at = w.pos()
    w.i32(0)                  # OwnerModelOffset (patched below)
    w.patch_i32(owner_at, cmdl_start - owner_at)
    w.u8(1)                   # IsVisible
    w.u8(0)                   # RenderPriority
    w.i16(0)                  # MeshNodeVisibilityIndex
    for _ in range(18):
        w.u32(0)
    w.string_ref("CompleteModel")
    for _ in range(4):
        w.u32(0)


def _write_tex_info(w, tex_name):
    start = w.pos()
    w.u32(0x80000000)         # Type: pixel-based texture mapper
    w.u32(0)                  # DynamicAllocator
    txob_at = w.pos()
    w.u32(0)                  # TXOB offset (patched below)
    sampler_at = w.pos()
    w.u32(0)                  # sampler offset (patched below)
    w.u32(0)                  # Unknown4
    w.u16(0x8E)               # Unknown5
    w.u16(1)                  # Unknown6
    w.u32(0xFF000000)         # Unknown7
    w.u16(0x81)               # Unknown8
    w.u16(0x809F)             # Unknown9
    w.u16(TEX_H)              # Height
    w.u16(TEX_W)              # Width
    w.u32(0x1002206)          # Unknown12 (wrap/filter command word)
    for _ in range(8):
        w.u32(0)              # Unknown13..20
    w.u32(0x38)               # CommandSizeToSend
    # ReferenceTexture -> the named TXOB in the DATA textures dict.
    w.patch_u32(txob_at, w.pos() - txob_at)
    w.u32(0x20000004)         # Type: reference texture
    w.raw(b"TXOB")
    w.u32(0x5000000)          # Revision
    w.string_ref("")          # base TXOB name (unused for references)
    w.u32(0)
    w.u32(0)
    w.string_ref(tex_name)    # LinkedTextureName
    w.u32(0)                  # LinkedTextureOffset (resolved by name)
    # StandardTextureSampler.
    w.patch_u32(sampler_at, w.pos() - sampler_at)
    w.u32(0x80000000)         # Type: standard sampler
    owner_at = w.pos()
    w.i32(start - owner_at)   # OwnerOffset: back to this TexInfo
    w.u32(5)                  # MinFilter
    w.vec4(0, 0, 0, 1)        # BorderColor
    w.f32(0)                  # LodBias


def _write_material(w, tex_name):
    w.u32(0x8000000)          # Type
    w.raw(b"MTOB")
    w.u32(0x6000003)          # Revision
    w.string_ref(tex_name)    # Name
    w.u32(0)                  # Unknown2
    w.u32(0)                  # Unknown3
    flags = 0
    w.u32(flags)              # MaterialFlags (lighting/fog all off)
    w.u32(0)                  # TexCoordConfig
    w.u32(0)                  # TranslucencyKind
    # MaterialColor: 11 vec4s, 11 colour words, command cache.
    colours_f = [(0, 0, 0, 0), (1, 1, 1, 1), (1, 1, 1, 1),
                 (0.33, 0.33, 0.33, 0), (0, 0, 0, 0)] + [(0, 0, 0, 0)] * 6
    for c in colours_f:
        w.vec4(*c)
    colours_u = [0, 0xFFFFFFFF, 0xFFFFFFFF, 0x00545454, 0] + [0] * 6
    for c in colours_u:
        w.u32(c)
    w.u32(0)                  # CommandCache
    # Rasterization.
    w.u32(0)                  # Flags
    w.u32(3)                  # CullingMode
    w.f32(0)                  # PolygonOffsetUnit
    w.u32(0)                  # Command1
    w.u32(0x00010040)         # Command2
    # FragmentOperation: depth, blend, stencil.
    w.u32(3)                  # Depth flags: test + mask
    w.u32(0x41)
    w.u32(0x10107)
    w.u32(0x3000000)
    w.u32(0x80126)
    w.u32(0)                  # Blend mode
    w.vec4(0, 0, 0, 1)        # BlendColor
    w.u32(0xE40100)
    w.u32(0x803F0100)
    w.u32(0x76760000)
    w.u32(0)
    w.u32(0xFF000000)
    w.u32(0)
    w.u32(0xFF000000)         # Stencil commands
    w.u32(0xD0105)
    w.u32(0)
    w.u32(0xF0106)
    # Texture coordinators (3; only #0 active, scale 1:1).
    w.u32(1)                  # NrActiveTextureCoordiators
    for i in range(3):
        w.u32(0)              # SourceCoordinate
        w.u32(0)              # MappingMethod: UV
        w.i32(0)              # ReferenceCamera
        w.u32(0)              # MatrixMode
        if i == 0:
            w.vec2(1, 1)      # Scale
        else:
            w.vec2(0, 0)
        w.f32(0)              # Rotate
        w.vec2(0, 0)          # Translate
        w.u32(0)              # Unknown3
        for v in (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0):
            w.f32(v)          # Matrix (identity 4x3)
    # Offset block (patched below), shader indices, hashes.
    offs_at = w.pos()
    for _ in range(6):
        w.u32(0)              # Tex0, Tex1, Tex2, ProcTex, Shader, FragShader
    w.u32(0)                  # ShaderProgramDescriptionIndex
    w.u32(0)                  # NrShaderParameters
    w.u32(0)                  # ShaderParametersOffsetArrayOffset
    w.u32(0)                  # LightSetIndex
    w.u32(0)                  # FogIndex
    w.u32(_calc_hash(struct.pack("<I", flags | 0x20)))       # ShadingParameterHash
    w.u32(_calc_hash(b""))                                   # ShaderParametersHash
    w.u32(0)                                                 # TextureCoordinatorsHash
    sampler_hash_in = struct.pack("<I", 0)                   # TexCoordConfig
    sampler_hash_in += struct.pack("<ffff", 0, 0, 0, 1)      # border colour
    sampler_hash_in += struct.pack("<II", 0, 0)              # wrap S/T (mapped)
    sampler_hash_in += struct.pack("<f", 0)                  # (constant)
    sampler_hash_in += struct.pack("<f", 0)                  # LodBias
    sampler_hash_in += struct.pack("<I", 5)                  # MinFilter
    sampler_hash_in += struct.pack("<I", 1)
    w.u32(_calc_hash(sampler_hash_in))                       # TextureSamplersHash
    w.u32(0)                                                 # TextureMappersHash
    mc = bytearray(0xA4)                                     # MaterialColorHash
    struct.pack_into("<fff", mc, 0x00, 0, 0, 0)              # Emission RGB
    struct.pack_into("<ffff", mc, 0x0C, 1, 1, 1, 1)          # Ambient RGBA
    struct.pack_into("<ffff", mc, 0x1C, 1, 1, 1, 1)          # Diffuse RGBA
    struct.pack_into("<fff", mc, 0x2C, 0.33, 0.33, 0.33)     # Specular0 RGB
    w.u32(_calc_hash(bytes(mc)))                            # MaterialColorHash
    rast = struct.pack("<IIIf", 0, 0, 0x00010040, 0.0)
    w.u32(_calc_hash(rast))                                  # RasterizationHash
    frag_light = struct.pack("<IIIIII", 0, 0, 0, 0, 0, 0)
    w.u32(_calc_hash(frag_light))                            # FragmentLightingHash
    w.u32(0)                                                 # FragmentLightingTableHash
    w.u32(_calc_hash(b""))                                   # FragLightingTableParamsHash
    w.u32(0)                                                 # TextureCombinersHash
    alpha = bytearray(9)                                     # AlphaTestHash
    alpha[0] = 1
    struct.pack_into("<I", alpha, 1, 1)
    w.u32(_calc_hash(bytes(alpha)))
    fragop = bytearray(0x4C)                                 # FragmentOperationHash
    struct.pack_into("<I", fragop, 0, 3)                     # depth flags
    struct.pack_into("<I", fragop, 4, 2)                     # depth func (mapped)
    struct.pack_into("<I", fragop, 12, 1)                    # blend mode 1
    struct.pack_into("<ffff", fragop, 16, 0, 0, 0, 1)        # blend colour
    struct.pack_into("<I", fragop, 32, 1)
    struct.pack_into("<I", fragop, 36, 0x0302)               # GL_SRC_ALPHA
    struct.pack_into("<I", fragop, 40, 0x0303)               # GL_ONE_MINUS_SRC_ALPHA
    struct.pack_into("<I", fragop, 44, 0x8006)               # GL_FUNC_ADD
    struct.pack_into("<I", fragop, 48, 1)                    # GL_ONE
    struct.pack_into("<I", fragop, 52, 0)                    # GL_ZERO
    struct.pack_into("<I", fragop, 56, 0x8006)
    struct.pack_into("<IIII", fragop, 60, 0xFF000000, 0xD0105, 0, 0xF0106)
    w.u32(_calc_hash(bytes(fragop)))
    w.u32(0)                                                 # MaterialId
    # TexInfo (texture mapper 0).
    w.patch_u32(offs_at + 0, w.pos() - (offs_at + 0))
    _write_tex_info(w, tex_name)
    # SHDR: link the library's default shader by name.
    w.patch_u32(offs_at + 16, w.pos() - (offs_at + 16))
    w.u32(0x80000001)
    w.raw(b"SHDR")
    w.u32(0x6000000)
    w.string_ref("")
    w.u32(0)
    w.u32(0)
    w.string_ref("DefaultShader")
    w.u32(0)
    # FragmentShader.
    w.patch_u32(offs_at + 20, w.pos() - (offs_at + 20))
    w.vec4(0, 0, 0, 1)        # BufferColor
    for _ in range(6):
        w.u32(0)              # FragmentLighting (all zero)
    table_at = w.pos()
    w.u32(0)                  # FragmentLightingTable offset (patched)
    combiner_addr = (0xC0, 0xC8, 0xD0, 0xD8, 0xF0, 0xF8)
    for i in range(6):
        w.u32(0)              # Constant
        if i == 0:
            w.u16(0xE30)      # SrcRgb: texture 0
            w.u16(0xE30)      # SrcAlpha: texture 0
        else:
            w.u16(0xEEF)
            w.u16(0xEEF)
        w.u32(0x804F0000 | combiner_addr[i])
        w.u32(0)              # Operands
        w.u16(1 if i == 0 else 0)   # CombineRgb
        w.u16(1 if i == 0 else 0)   # CombineAlpha
        w.u32(0)              # ConstRgba
        w.u16(0)              # ScaleRgb
        w.u16(0)              # ScaleAlpha
    w.u32(0x11)               # AlphaTest commands
    w.u32(0xF0104)
    for v in (0xFF000000, 0xF00FD, 0, 0x200E0, 0x400, 0x201C3):
        w.u32(v)              # BufferCommands 1..6
    w.patch_u32(table_at, w.pos() - table_at)
    for _ in range(6):
        w.u32(0)              # FragmentLightingTable: no samplers


def _write_shape(w, vertex_data, face_data):
    start = w.pos()
    w.u32(0x10000001)         # Type (SOBJ shape)
    w.raw(b"SOBJ")
    w.u32(0)                  # Revision
    w.string_ref("")          # Name
    w.u32(0)                  # userdata count
    w.u32(0)                  # userdata dict offset
    w.u32(0)                  # Flags
    bbox_at = w.pos()
    w.u32(0)                  # bounding box offset (patched)
    w.vec3(0, 0, 0)           # PositionOffset
    w.u32(1)                  # NrPrimitiveSets
    prim_array_at = w.pos()
    w.u32(0)
    w.u32(0)                  # BaseAddress
    w.u32(2)                  # NrVertexAttributes
    attr_array_at = w.pos()
    w.u32(0)
    w.u32(0)                  # BlendShapeOffset (none)
    # Primitive-set offsets array.
    w.patch_u32(prim_array_at, w.pos() - prim_array_at)
    prim_field = w.pos()
    w.u32(0)
    # Vertex-attribute offsets array.
    w.patch_u32(attr_array_at, w.pos() - attr_array_at)
    attr_fields = (w.pos(), w.pos() + 4)
    w.u32(0)
    w.u32(0)
    # OrientedBoundingBox.
    w.patch_u32(bbox_at, w.pos() - bbox_at)
    w.u32(0x80000000)
    w.vec3(0, 0, 0)                       # center
    for v in (1, 0, 0, 0, 1, 0, 0, 0, 1):
        w.f32(v)                          # orientation
    w.vec3(2.56, 1.28, 0.0)               # size
    # PrimitiveSet -> Primitive -> IndexStream.
    w.patch_u32(prim_field, w.pos() - prim_field)
    w.u32(0)                  # NrRelatedBones
    w.u32(0)                  # RelatedBonesArrayOffset
    w.u32(0)                  # SkinningMode
    w.u32(1)                  # NrPrimitives
    w.u32(4)                  # PrimitiveOffsetsArrayOffset (array follows)
    prim_obj_field = w.pos()
    w.u32(0)
    w.patch_u32(prim_obj_field, w.pos() - prim_obj_field)
    w.u32(1)                  # NrIndexStreams
    w.u32(0x14)               # IndexStreamOffsetsArrayOffset
    w.u32(1)                  # NrBufferObjects
    w.u32(12 + 4)             # BufferObjectArrayOffset
    w.u32(0)                  # Flags
    w.u32(0)                  # CommandAllocator
    idx_field = w.pos()
    w.u32(0)                  # index-stream offsets array
    w.u32(0)                  # buffer objects array: [0]
    w.patch_u32(idx_field, w.pos() - idx_field)
    w.u32(0x1401)             # FormatType: GL_UNSIGNED_BYTE indices
    w.u8(0)                   # PrimitiveMode: triangles
    w.u8(1)                   # IsVisible
    w.u16(0)
    w.u32(len(face_data))     # FaceDataLength
    w.data_ref(face_data)     # FaceData -> IMAG
    w.u32(0)                  # BufferObject
    w.u32(0)                  # LocationFlag
    w.u32(0)                  # CommandCache
    w.u32(0)                  # CommandCacheSize
    w.u32(0)                  # LocationAddress
    w.u32(0)                  # MemoryArea
    w.u32(0)                  # BoundingBoxOffset (none)
    # Vertex attribute 0: interleaved stream (position + UV).
    w.patch_u32(attr_fields[0], w.pos() - attr_fields[0])
    w.u32(0x40000002)         # Type: interleaved vertex stream
    w.u32(22)                 # Usage: Interleave
    w.u32(2)                  # Flags: Interleave
    w.u32(0)                  # BufferObject
    w.u32(0)                  # LocationFlag
    w.u32(len(vertex_data))   # VertexStreamLength
    w.data_ref(vertex_data)   # VertexStream -> IMAG
    w.u32(0)                  # LocationAddress
    w.u32(0)                  # MemoryArea
    w.u32(20)                 # VertexDataEntrySize (stride)
    w.u32(2)                  # NrVertexStreams
    w.u32(4)                  # VertexStreamsOffsetArrayOffset (follows)
    stream_fields = (w.pos(), w.pos() + 4)
    w.u32(0)
    w.u32(0)
    for usage, ncomp, offset in ((0, 3, 0), (4, 2, 12)):
        i = 0 if usage == 0 else 1
        w.patch_u32(stream_fields[i], w.pos() - stream_fields[i])
        w.u32(0x40000001)     # Type: vertex stream
        w.u32(usage)          # Usage: Position / TextureCoordinate0
        w.u32(0)              # Flags
        w.u32(0)              # BufferObject
        w.u32(0)              # LocationFlag
        w.u32(0)              # VertexStreamLength (shares parent stream)
        w.u32(0)              # VertexStreamOffset
        w.u32(0)              # LocationAddress
        w.u32(0)              # MemoryArea
        w.u32(0x1406)         # FormatType: GL_FLOAT
        w.u32(ncomp)          # NrComponents
        w.f32(1)              # Scale
        w.u32(offset)         # Offset within the stride
    # Vertex attribute 1: constant colour (1,1,1,1).
    w.patch_u32(attr_fields[1], w.pos() - attr_fields[1])
    w.u32(0x80000000)         # Type: vertex param attribute
    w.u32(3)                  # Usage: Color
    w.u32(1)                  # Flags: VertexParam
    w.u32(0x1406)             # FormatType: GL_FLOAT
    w.u32(0)                  # NrComponents (as the reference writer emits)
    w.f32(1)                  # Scale
    w.u32(4)                  # NrAttributes
    w.u32(4)                  # AttributeArrayOffset (array follows)
    for _ in range(4):
        w.f32(1)
    return start


def _write_txob(w, name, tiled_data):
    w.u32(0x20000011)         # Type: image texture
    w.raw(b"TXOB")
    w.u32(0x5000000)          # Revision
    w.string_ref(name)        # Name
    w.u32(0)                  # Unknown2
    w.u32(0)                  # Unknown3
    w.u32(TEX_H)              # Height
    w.u32(TEX_W)              # Width
    w.u32(0x6752)             # GLFormat (RGBA)
    w.u32(0x1401)             # GLType (unsigned byte)
    w.u32(1)                  # NrLevels
    w.u32(0)                  # TextureObject
    w.u32(0)                  # LocationFlag
    w.u32(0)                  # HWFormat: RGBA8
    w.u32(4)                  # TextureImageOffset (struct follows)
    w.u32(TEX_H)              # image Height
    w.u32(TEX_W)              # image Width
    w.u32(len(tiled_data))    # DataSize
    w.data_ref(tiled_data)    # Data -> IMAG
    w.u32(0)                  # DynamicAllocator
    w.u32(32)                 # BitsPerPixel
    w.u32(0)                  # LocationAddress
    w.u32(0)                  # MemoryAddress


def _write_cmdl(w, name, tex_name, vertex_data, face_data):
    start = w.pos()
    w.u32(0x40000012)         # Type
    w.raw(b"CMDL")
    w.u32(0x9000000)          # Revision
    w.string_ref(name)        # Name
    w.u32(0)                  # userdata count
    w.u32(0)                  # userdata dict offset
    w.u32(1)                  # Flags
    w.u32(1)                  # IsBranchVisible
    w.u32(0)                  # NrChildren
    w.u32(0)                  # children offset
    w.u32(0)                  # NrAnimationGroupDescriptions
    w.u32(0)                  # anim group dict offset (none)
    w.vec3(1, 1, 1)           # Scale
    w.vec3(0, 0, 0)           # Rotation
    w.vec3(0, 0, 0)           # Translation
    for v in (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0):
        w.f32(v)              # LocalMatrix
    for v in (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0):
        w.f32(v)              # WorldMatrix
    w.u32(1)                  # NrMeshes
    mesh_array_at = w.pos()
    w.u32(0)
    w.u32(1)                  # NrMaterials
    mat_dict_at = w.pos()
    w.u32(0)
    w.u32(1)                  # NrShapes
    shape_array_at = w.pos()
    w.u32(0)
    w.u32(1)                  # NrMeshNodes
    node_dict_at = w.pos()
    w.u32(0)
    w.u32(1)                  # Unknown23
    w.u32(0)                  # Unknown24
    w.u32(0)                  # Unknown25
    w.align(8)
    # Mesh offsets array, then shape offsets array.
    w.patch_u32(mesh_array_at, w.pos() - mesh_array_at)
    mesh_field = w.pos()
    w.u32(0)
    w.patch_u32(shape_array_at, w.pos() - shape_array_at)
    shape_field = w.pos()
    w.u32(0)
    # Materials DICT, then mesh-node-visibilities DICT.
    w.patch_u32(mat_dict_at, w.pos() - mat_dict_at)
    mat_fields = _write_dict(w, [tex_name])
    w.patch_u32(node_dict_at, w.pos() - node_dict_at)
    node_fields = _write_dict(w, ["CompleteModel"])
    # Mesh (8-aligned), material, shape, mesh node -- dict order.
    w.align(8)
    w.patch_u32(mesh_field, w.pos() - mesh_field)
    _write_mesh(w, start)
    w.patch_u32(mat_fields[0], w.pos() - mat_fields[0])
    _write_material(w, tex_name)
    w.patch_u32(shape_field, w.pos() - shape_field)
    _write_shape(w, vertex_data, face_data)
    w.patch_u32(node_fields[0], w.pos() - node_fields[0])
    w.string_ref("CompleteModel")
    w.u32(1)                  # Visible


def build_cgfx(game):
    """Build the banner CGFX (uncompressed) for `game`."""
    art = render_banner_art(game)
    tiled = tile_rgba8(art, TEX_W, TEX_H)
    # One quad: position (3 floats) + UV (2 floats), stride 20.
    verts = [
        (-1.28, -0.64, 0.0, 0.0, 0.0),
        (1.28, -0.64, 0.0, 1.0, 0.0),
        (1.28, 0.64, 0.0, 1.0, 1.0),
        (-1.28, 0.64, 0.0, 0.0, 1.0),
    ]
    vertex_data = b"".join(struct.pack("<fffff", *v) for v in verts)
    face_data = bytes((0, 1, 2, 0, 2, 3))
    w = _Writer()
    # CGFX header (file size / block count patched at the end).
    w.raw(b"CGFX")
    w.u16(0xFEFF)
    w.u16(0x14)
    w.u32(0x05000000)
    filesize_at = w.pos()
    w.u32(0)
    nrblocks_at = w.pos()
    w.u32(1)
    # DATA block.
    data_start = w.pos()
    w.raw(b"DATA")
    data_size_at = w.pos()
    w.u32(0)
    entry_fields = []
    for i in range(16):
        count = 1 if i in (0, 1) else 0
        w.u32(count)
        entry_fields.append(w.pos())
        w.u32(0)
    # Dictionaries: 0 = models, 1 = textures.
    w.patch_u32(entry_fields[0], w.pos() - entry_fields[0])
    model_fields = _write_dict(w, ["banner"])
    w.patch_u32(entry_fields[1], w.pos() - entry_fields[1])
    tex_fields = _write_dict(w, ["banner"])
    # Objects, in dictionary order.
    w.patch_u32(model_fields[0], w.pos() - model_fields[0])
    _write_cmdl(w, "banner", "banner", vertex_data, face_data)
    w.patch_u32(tex_fields[0], w.pos() - tex_fields[0])
    _write_txob(w, "banner", tiled)
    # String table (deduplicated, registration order).
    seen = {}
    for field_pos, s in w.string_refs:
        if s in seen:
            w.patch_u32(field_pos, seen[s] - field_pos)
            continue
        at = w.pos()
        seen[s] = at
        w.patch_u32(field_pos, at - field_pos)
        w.raw(s.encode("ascii") + b"\0")
    # IMAG block: data entries at 128-aligned absolute offsets.
    imag_start = None
    if w.data_refs:
        w.patch_u32(nrblocks_at, 2)
        imag_start = w.pos()
        w.raw(b"IMAG")
        imag_size_at = w.pos()
        w.u32(0)
        for field_pos, blob in w.data_refs:
            w.align(128)
            w.patch_u32(field_pos, w.pos() - field_pos)
            w.raw(blob)
        w.align(8)
        w.patch_u32(imag_size_at, w.pos() - imag_start)
    data_end = imag_start if imag_start is not None else w.pos()
    w.patch_u32(data_size_at, data_end - data_start)
    w.patch_u32(filesize_at, w.pos())
    return bytes(w.buf)


def build_cbmd(game):
    """Assemble the full banner CBMD for `game`."""
    cgfx = build_cgfx(game)
    compressed = lz11_compress(cgfx)
    bcwav = build_bcwav(game)
    header = bytearray(0x88)
    header[0:4] = b"CBMD"
    cgfx_off = 0x88
    struct.pack_into("<I", header, 0x08, cgfx_off)
    bcwav_off = cgfx_off + len(compressed)
    bcwav_off += (-bcwav_off) % 0x20
    struct.pack_into("<I", header, 0x84, bcwav_off)
    out = bytes(header) + compressed
    out += b"\0" * (bcwav_off - len(out))
    out += bcwav
    return out


# ---------------------------------------------------------------------------
# Self-check: prove the Morton tiler against the programme's shipped,
# hardware-proven SMDH icon (programme-support/icons/smdh/sam.icn was
# built from src/sam-icon-48.png by the hardware-proven tile565).
# ---------------------------------------------------------------------------

def _decode_png_rgb(path):
    """Minimal PNG reader (8-bit RGB/RGBA, no interlace) -> (w, h, rows)."""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = bytearray()
    width = height = colour_type = None
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + size]
        if tag == b"IHDR":
            width, height, depth, colour_type, _c, _f, interlace = \
                struct.unpack(">IIBBBBB", chunk)
            assert depth == 8 and interlace == 0
        elif tag == b"IDAT":
            idat += chunk
        pos += 12 + size
    channels = {2: 3, 6: 4}[colour_type]
    raw = zlib.decompress(bytes(idat))
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    src = 0
    for _y in range(height):
        filt = raw[src]
        src += 1
        line = bytearray(raw[src:src + stride])
        src += stride
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if filt == 1:
                line[i] = (line[i] + a) & 0xFF
            elif filt == 2:
                line[i] = (line[i] + b) & 0xFF
            elif filt == 3:
                line[i] = (line[i] + (a + b) // 2) & 0xFF
            elif filt == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        rows.append(bytes(line))
        prev = line
    return width, height, rows


def _detile565(data, width, height):
    """Detile an RGB565 image with this module's Morton math."""
    out = [[0] * width for _ in range(height)]
    src = 0
    for ty in range(height // 8):
        for tx in range(width // 8):
            for t in range(64):
                x, y = _morton_xy(t)
                out[ty * 8 + y][tx * 8 + x] = \
                    struct.unpack_from("<H", data, src)[0]
                src += 2
    return out


def selfcheck():
    icons_dir = os.path.expanduser("~/workspace/programme-support/icons")
    icn_path = os.path.join(icons_dir, "smdh", "sam.icn")
    png_path = os.path.join(icons_dir, "src", "sam-icon-48.png")
    icn = open(icn_path, "rb").read()
    tiled = icn[0x24C0:0x24C0 + 0x1200]  # 48x48 RGB565, per build_smdh.py
    detiled = _detile565(tiled, 48, 48)
    w, h, rows = _decode_png_rgb(png_path)
    assert (w, h) == (48, 48)
    bad = 0
    for y in range(48):
        for x in range(48):
            r, g, b = rows[y][x * 3:x * 3 + 3]
            expect = ((r * 31 // 255) << 11) | ((g * 63 // 255) << 5) \
                | (b * 31 // 255)
            if detiled[y][x] != expect:
                bad += 1
    assert bad == 0, f"tiler mismatch on {bad} pixels"
    print("selfcheck: Morton tiler matches the hardware-proven SMDH icon "
          "(2304/2304 pixels)")
    art = render_banner_art("sam")
    assert detile_rgba8(tile_rgba8(art, TEX_W, TEX_H), TEX_W, TEX_H) == art
    print("selfcheck: RGBA8 tile/detile round-trip OK")
    sounds = {}
    for game in ("sam", "jk"):
        cbmd = build_cbmd(game)
        info = parse_banner(cbmd)
        tex = info["cgfx"]
        snd = info["sound"]
        assert tex["texture_width"] == TEX_W and tex["texture_height"] == TEX_H
        assert tex["texture_format"] == 0
        assert tex["image_data_size"] == TEX_W * TEX_H * 4
        assert snd["channels"] == 2 and snd["encoding"] == 1
        assert snd["sample_rate"] == SAMPLE_RATE and snd["seconds"] <= 3.0
        sounds[game] = snd
        print(f"selfcheck: {game} CBMD {len(cbmd)} bytes -- texture "
              f"{tex['texture_width']}x{tex['texture_height']} RGBA8, sound "
              f"{snd['seconds']:.2f}s stereo @ {snd['sample_rate']} Hz")
    assert sounds["sam"]["sha256"] != sounds["jk"]["sha256"]
    assert sounds["sam"]["seconds"] != sounds["jk"]["seconds"]
    print("selfcheck: per-game sounds are distinct (hash and duration)")
    print("selfcheck: ALL PASS")


def main(argv):
    if "--selfcheck" in argv:
        selfcheck()
        return 0
    payload_root = os.path.join(_PROJECT_ROOT, "assets", "payload")
    screens = os.path.join(_PROJECT_ROOT, "docs", "screens")
    os.makedirs(screens, exist_ok=True)
    for game in ("sam", "jk"):
        cbmd = build_cbmd(game)
        dest_dir = os.path.join(payload_root, game)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, "banner.cbmd")
        with open(dest, "wb") as fh:
            fh.write(cbmd)
        info = parse_banner(cbmd)
        preview = os.path.join(screens, f"banner-{game}.png")
        with open(preview, "wb") as fh:
            fh.write(encode_png(TEX_W, TEX_H, render_banner_art(game)))
        print(f"{game}: banner.cbmd {len(cbmd)} bytes "
              f"(cgfx {info['cgfx_size']} decompressed, sound "
              f"{info['sound']['seconds']:.2f}s) -> {dest}")
        print(f"{game}: art preview -> {preview}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
