#!/usr/bin/env python3
"""
Ports Builder -- app icon + wordmark generator.

House art rule (Nate's, strict): original code-built work only.
No game assets, no AI-generated character art, no external images,
no downloads, no third-party libraries. Python 3.12 stdlib ONLY
(zlib + struct for the PNG encoder and the ICO wrapper).

Design (chosen for legibility at 32 px and below)
-------------------------------------------------
Icon: a dark rounded-square tile (#14181f, near-black blue-grey)
carrying the chunky block letters "PB" (Ports Builder) in off-white,
with a 3-colour underline split into three equal segments, one accent
per ported game:

    Serious Sam ....... #e2483d  (red-orange)
    Jedi Knight ....... #3d9be9  (blue)
    Jak and Daxter .... #43c465  (green)

"PB" was picked over "S/J/J" cartridge bars because two letters in a
5x7 block font stay legible at 16-32 px, where three letters/bars do
not. The three games are still all represented -- by the underline.

Wordmark: "PORTS BUILDER" in the same block font, off-white on a
transparent background, with the same 3-colour underline.

The block font below is hand-coded data (5 columns x 7 rows per glyph,
'#' = filled block). Every output size is rendered from this same
description with an integer block scale per size -- blocks are drawn
scaled per size, never downscaled from a bitmap -- so edges stay crisp.

Outputs (deterministic: same bytes on every run):
    assets/icon.png      256x256
    assets/icon.ico      PNG-compressed entries at 16/24/32/48/64/128/256
    assets/wordmark.png  "PORTS BUILDER", height 64 (2x of a 32 px design)

Usage:  python3 tools/make_icon.py
"""

import os
import struct
import zlib

# --------------------------------------------------------------------------
# Colours (RGBA)
# --------------------------------------------------------------------------
TILE = (0x14, 0x18, 0x1F, 0xFF)        # #14181f near-black blue-grey
OFF_WHITE = (0xEE, 0xF1, 0xF4, 0xFF)   # #eef1f4
TRANSPARENT = (0x00, 0x00, 0x00, 0x00)
ACCENTS = (
    (0xE2, 0x48, 0x3D, 0xFF),          # Serious Sam    #e2483d
    (0x3D, 0x9B, 0xE9, 0xFF),          # Jedi Knight    #3d9be9
    (0x43, 0xC4, 0x65, 0xFF),          # Jak and Daxter #43c465
)

# --------------------------------------------------------------------------
# Hand-coded 5x7 block font (data). Minimal but complete for this design:
# the icon needs P and B; the wordmark needs P O R T S B U I L D E R;
# S J K 3 D are included so the three games' initials / a "3DS" tag can
# be set in the same font without adding glyphs later.
# --------------------------------------------------------------------------
FONT = {
    "P": ("01110",
          "10001",
          "10001",
          "11110",
          "10000",
          "10000",
          "10000"),
    "B": ("11110",
          "10001",
          "10001",
          "11110",
          "10001",
          "10001",
          "11110"),
    "O": ("01110",
          "10001",
          "10001",
          "10001",
          "10001",
          "10001",
          "01110"),
    "R": ("11110",
          "10001",
          "10001",
          "11110",
          "10100",
          "10010",
          "10001"),
    "T": ("11111",
          "00100",
          "00100",
          "00100",
          "00100",
          "00100",
          "00100"),
    "S": ("01111",
          "10000",
          "10000",
          "01110",
          "00001",
          "00001",
          "11110"),
    "U": ("10001",
          "10001",
          "10001",
          "10001",
          "10001",
          "10001",
          "01110"),
    "I": ("01110",
          "00100",
          "00100",
          "00100",
          "00100",
          "00100",
          "01110"),
    "L": ("10000",
          "10000",
          "10000",
          "10000",
          "10000",
          "10000",
          "11111"),
    "D": ("11100",
          "10010",
          "10001",
          "10001",
          "10001",
          "10010",
          "11100"),
    "E": ("11111",
          "10000",
          "10000",
          "11110",
          "10000",
          "10000",
          "11111"),
    "J": ("00111",
          "00010",
          "00010",
          "00010",
          "00010",
          "10010",
          "01100"),
    "K": ("10001",
          "10010",
          "10100",
          "11000",
          "10100",
          "10010",
          "10001"),
    "3": ("11110",
          "00001",
          "00001",
          "01110",
          "00001",
          "00001",
          "11110"),
    " ": ("00000",
          "00000",
          "00000",
          "00000",
          "00000",
          "00000",
          "00000"),
}
GLYPH_W = 5
GLYPH_H = 7
GLYPH_ADVANCE = 6  # 5 px glyph + 1 px letter spacing, in block units


def text_block_size(text):
    """(width, height) of `text` in block units."""
    if not text:
        return (0, GLYPH_H)
    return (len(text) * GLYPH_ADVANCE - 1, GLYPH_H)


def glyph_bit(text, col, row):
    """True if block (col, row) of the rendered string is filled."""
    if row < 0 or row >= GLYPH_H or col < 0:
        return False
    idx, off = divmod(col, GLYPH_ADVANCE)
    if idx >= len(text) or off >= GLYPH_W:
        return False
    return FONT[text[idx]][row][off] == "1"


# --------------------------------------------------------------------------
# Minimal PNG writer (stdlib only): 8-bit RGBA, filter 0 per scanline.
# --------------------------------------------------------------------------
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def encode_png(width, height, rgba):
    """rgba: bytes/bytearray of width*height*4. Returns PNG bytes."""
    assert len(rgba) == width * height * 4
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter type 0 (None) -- deterministic
        raw += rgba[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _chunk(b"IEND", b""))


# --------------------------------------------------------------------------
# Icon rendering
# --------------------------------------------------------------------------
def _rounded_tile_alpha(x, y, size, radius):
    """Coverage (0..255) of pixel (x, y) by the rounded-square tile.

    2x2 supersampling, used only for the tile outline so the corners are
    smooth; the block letters themselves land on integer block edges and
    stay perfectly crisp.
    """
    inside = 0
    for sy in (0.25, 0.75):
        for sx in (0.25, 0.75):
            px, py = x + sx, y + sy
            # Distance into the nearest corner's square, if any.
            cx = min(max(px, radius), size - radius)
            cy = min(max(py, radius), size - radius)
            dx, dy = px - cx, py - cy
            if dx * dx + dy * dy <= radius * radius:
                inside += 1
    return inside * 255 // 4


def render_icon(size):
    """Render the icon at `size` x `size` from the block description."""
    # Integer block scale per size: letters are drawn at this scale
    # directly, so no resampling ever happens.
    block = max(1, round(size * 0.0625))          # 16->1, 32->2, 256->16
    text = "PB"
    text_w_blocks, _ = text_block_size(text)
    text_w = text_w_blocks * block
    text_h = GLYPH_H * block
    gap = max(1, block)
    bar_h = max(1, block // 2) if block > 1 else 1
    total_h = text_h + gap + bar_h
    x0 = (size - text_w) // 2
    y0 = (size - total_h) // 2
    bar_y = y0 + text_h + gap
    radius = max(2, size // 6)

    px = bytearray(size * size * 4)
    for y in range(size):
        for x in range(size):
            alpha = _rounded_tile_alpha(x, y, size, radius)
            if alpha == 0:
                continue  # TRANSPARENT
            colour = TILE
            # Block letters.
            if x0 <= x < x0 + text_w and y0 <= y < y0 + text_h:
                if glyph_bit(text, (x - x0) // block, (y - y0) // block):
                    colour = OFF_WHITE
            # 3-colour underline.
            if colour is TILE and x0 <= x < x0 + text_w and bar_y <= y < bar_y + bar_h:
                seg = min(2, (x - x0) * 3 // text_w)
                # Small gaps between segments once blocks are big enough
                # for a gap to read as a gap rather than damage.
                if block >= 4:
                    seg_w = text_w / 3.0
                    local = (x - x0) - seg * seg_w
                    inset = block // 4
                    if seg > 0 and local < inset:
                        seg = -1
                    elif seg < 2 and local >= seg_w - inset:
                        seg = -1
                if seg >= 0:
                    colour = ACCENTS[seg]
            i = (y * size + x) * 4
            px[i:i + 4] = bytes((colour[0], colour[1], colour[2],
                                 alpha if colour is TILE else 0xFF))
    return bytes(px)


# --------------------------------------------------------------------------
# Wordmark rendering ("PORTS BUILDER", transparent, height 64 at 2x)
# --------------------------------------------------------------------------
def render_wordmark():
    text = "PORTS BUILDER"
    block = 7                       # 2x of a 3.5-ish base design; height 64
    text_w_blocks, _ = text_block_size(text)
    width = text_w_blocks * block   # 77 blocks * 7 = 539
    height = 64
    text_h = GLYPH_H * block        # 49
    gap = 4
    bar_h = 5
    y0 = (height - (text_h + gap + bar_h)) // 2   # 3
    bar_y = y0 + text_h + gap

    px = bytearray(width * height * 4)  # all transparent
    for y in range(height):
        for x in range(width):
            colour = None
            if y0 <= y < y0 + text_h:
                if glyph_bit(text, x // block, (y - y0) // block):
                    colour = OFF_WHITE
            if colour is None and bar_y <= y < bar_y + bar_h:
                seg = min(2, x * 3 // width)
                colour = ACCENTS[seg]
            if colour is not None:
                i = (y * width + x) * 4
                px[i:i + 4] = bytes(colour)
    return width, height, bytes(px)


# --------------------------------------------------------------------------
# ICO wrapper: header + entries, each entry a complete PNG image.
# --------------------------------------------------------------------------
def build_ico(sizes):
    images = []
    for s in sizes:
        images.append(encode_png(s, s, render_icon(s)))
    header_size = 6 + 16 * len(images)
    out = bytearray()
    out += struct.pack("<HHH", 0, 1, len(images))  # reserved, type=icon, count
    offset = header_size
    entries = bytearray()
    for s, img in zip(sizes, images):
        entries += struct.pack(
            "<BBBBHHII",
            0 if s >= 256 else s,   # width  (0 means 256)
            0 if s >= 256 else s,   # height (0 means 256)
            0,                      # palette colours
            0,                      # reserved
            1,                      # colour planes
            32,                     # bits per pixel
            len(img),
            offset,
        )
        offset += len(img)
    out += entries
    for img in images:
        out += img
    return bytes(out)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    assets = os.path.normpath(os.path.join(here, "..", "assets"))
    os.makedirs(assets, exist_ok=True)

    icon_png = encode_png(256, 256, render_icon(256))
    with open(os.path.join(assets, "icon.png"), "wb") as f:
        f.write(icon_png)
    print("icon.png     256x256  %d bytes" % len(icon_png))

    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    ico = build_ico(ico_sizes)
    with open(os.path.join(assets, "icon.ico"), "wb") as f:
        f.write(ico)
    print("icon.ico     sizes %s  %d bytes" % (ico_sizes, len(ico)))

    w, h, rgba = render_wordmark()
    wordmark = encode_png(w, h, rgba)
    with open(os.path.join(assets, "wordmark.png"), "wb") as f:
        f.write(wordmark)
    print("wordmark.png %dx%d  %d bytes" % (w, h, len(wordmark)))


if __name__ == "__main__":
    main()
