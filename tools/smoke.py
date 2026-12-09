#!/usr/bin/env python3
"""GUI smoke test + screenshots for Ports Builder.

Drives the REAL app under Xvfb and saves real-pixel screenshots:

    docs/screens/home.png             app home (three game cards)
    docs/screens/help.png             app Help view
    docs/screens/wizard-files.png     Sam wizard, step 1 (Your files)
    docs/screens/wizard-check.png     Sam wizard, step 2 (Check) results
    docs/screens/jak-placeholder.png  Jak wizard placeholder view

How it works
------------
* If $DISPLAY is unset, this script starts its own Xvfb
  (1280x900x24) and tears it down at the end. Running under
  ``xvfb-run`` also works -- the existing display is used as-is.
* HOME is pointed at a fresh temp dir BEFORE any pb module is
  imported, so the app's settings file (~/.ports_builder.json) is
  fully isolated and the developer's real settings are never touched.
* The app phase constructs the real ``pb.app.PortsBuilderApp`` in
  this process (the same class ``ports_builder.py`` runs), shows
  home, opens Help via the app's own ``show_help()``, returns home.
* The wizard phase constructs ``pb.wizard.GameWizard`` directly in
  a harness window with the REAL specs from ``pb.games.get_spec``
  and a settings dict whose paths point at the real Sam data in
  ~/workspace/user-data/sam-tfe and ~/workspace/user-data/sam-tse.
  It is driven forward by invoking the wizard's own Next button;
  the Check step then runs for real (hashing ~700 MB) while this
  script pumps the Tk event loop and watches the wizard's state.
* Screenshots are captured with ``ffmpeg -f x11grab`` (the tool
  present on this box -- there is no xwd / scrot / ImageMagick).
  Every PNG is verified with a small pure-Python PNG decoder
  (stdlib zlib): dimensions are read and pixel variance sampled,
  so a solid-colour or corrupt capture FAILS instead of passing.

Every stage prints PASS/FAIL; any timeout fails loudly. Exit code
is 0 only if every screenshot passed. Stdlib only.

    python3 tools/smoke.py
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(PROJECT_ROOT, "docs", "screens")
SAM_TFE = os.path.expanduser("~/workspace/user-data/sam-tfe")
SAM_TSE = os.path.expanduser("~/workspace/user-data/sam-tse")

SCREEN_W, SCREEN_H = 1280, 900
CHECK_TIMEOUT_S = 300.0     # the check hashes ~700 MB; ~3 min allowed
STEP_TIMEOUT_S = 30.0
SHOT_TIMEOUT_S = 30.0

_RESULTS = []  # (name, ok, detail)


def record(name, ok, detail=""):
    _RESULTS.append((name, ok, detail))
    print("[%s] %s%s" % ("PASS" if ok else "FAIL", name,
                         (" -- " + detail) if detail else ""), flush=True)


# ----------------------------------------------------------------------
# Xvfb
# ----------------------------------------------------------------------

def start_xvfb():
    """Start Xvfb on the first free display 99..110. Returns
    (proc, display) or (None, existing $DISPLAY)."""
    if os.environ.get("DISPLAY"):
        return None, os.environ["DISPLAY"]
    for num in range(99, 111):
        display = ":%d" % num
        socket_path = "/tmp/.X11-unix/X%d" % num
        if os.path.exists(socket_path):
            continue
        proc = subprocess.Popen(
            ["Xvfb", display, "-screen", "0",
             "%dx%dx24" % (SCREEN_W, SCREEN_H)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 10
        while time.time() < deadline:
            if os.path.exists(socket_path):
                os.environ["DISPLAY"] = display
                return proc, display
            if proc.poll() is not None:
                break
            time.sleep(0.1)
    raise RuntimeError("could not start Xvfb on any display 99..110")


# ----------------------------------------------------------------------
# Screenshots: ffmpeg x11grab + a pure-Python PNG verifier
# ----------------------------------------------------------------------

def grab(display, path):
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "x11grab",
           "-video_size", "%dx%d" % (SCREEN_W, SCREEN_H),
           "-i", display, "-frames:v", "1", path]
    subprocess.run(cmd, timeout=SHOT_TIMEOUT_S, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def png_pixels(path):
    """Decode a PNG (8-bit, colour types 0/2/3/4/6, no interlace --
    everything ffmpeg writes) with stdlib zlib only.

    Returns (width, height, set_of_sampled_rgb_tuples, mean_luma,
    luma_stdev). Raises on anything malformed."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos = 8
    idat = b""
    palette = None
    width = height = bit_depth = colour_type = None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if ctype == b"IHDR":
            width, height, bit_depth, colour_type, _comp, _filt, interlace = \
                struct.unpack(">IIBBBBB", chunk)
            if bit_depth != 8 or interlace != 0:
                raise ValueError("unsupported PNG: depth=%s interlace=%s"
                                 % (bit_depth, interlace))
        elif ctype == b"PLTE":
            palette = [tuple(chunk[i:i + 3]) for i in range(0, len(chunk), 3)]
        elif ctype == b"IDAT":
            idat += chunk
        elif ctype == b"IEND":
            break
        pos += 12 + length
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colour_type]
    raw = zlib.decompress(idat)
    stride = width * channels
    rows = []
    prev = bytearray(stride)
    off = 0
    for _y in range(height):
        filt = raw[off]
        line = bytearray(raw[off + 1:off + 1 + stride])
        off += 1 + stride
        if filt == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                line[i] = (line[i] + _paeth(a, b, c)) & 0xFF
        rows.append(bytes(line))
        prev = line
    # Sample on a grid: collect colours + luma stats.
    colours = set()
    lumas = []
    step_y = max(1, height // 90)
    step_x = max(1, width // 120)
    for y in range(0, height, step_y):
        row = rows[y]
        for x in range(0, width, step_x):
            i = x * channels
            if colour_type == 3:
                rgb = palette[row[i]]
            elif colour_type == 0:
                rgb = (row[i], row[i], row[i])
            else:
                rgb = (row[i], row[i + 1], row[i + 2])
            colours.add(rgb)
            lumas.append(0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2])
    mean = sum(lumas) / len(lumas)
    var = sum((v - mean) ** 2 for v in lumas) / len(lumas)
    return width, height, colours, mean, var ** 0.5


def take_shot(display, root, name):
    """Settle the UI, grab the screen, verify the PNG has real,
    varied pixels. Returns the output path."""
    pump(root, 0.7)
    path = os.path.join(OUT_DIR, name)
    grab(display, path)
    width, height, colours, _mean, stdev = png_pixels(path)
    size = os.path.getsize(path)
    ok = (width == SCREEN_W and height == SCREEN_H
          and len(colours) > 50 and stdev > 5.0)
    record("screenshot %s" % name, ok,
           "%dx%d, %d bytes, %d sampled colours, luma stdev %.1f"
           % (width, height, size, len(colours), stdev))
    if not ok:
        raise RuntimeError("screenshot %s failed verification" % name)
    return path


# ----------------------------------------------------------------------
# Tk driving helpers
# ----------------------------------------------------------------------

def pump(root, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        root.update()
        time.sleep(0.02)


def wait_until(root, predicate, timeout, what):
    deadline = time.time() + timeout
    while time.time() < deadline:
        root.update()
        if predicate():
            return
        time.sleep(0.02)
    raise TimeoutError("timed out after %.0fs waiting for %s"
                       % (timeout, what))


def widget_texts(widget):
    """All `text` options in a widget subtree (labels, pills, buttons)."""
    texts = []
    stack = [widget]
    while stack:
        w = stack.pop()
        try:
            text = w.cget("text")
        except Exception:
            text = None
        if text:
            texts.append(str(text))
        stack.extend(w.winfo_children())
    return texts


# ----------------------------------------------------------------------
# Phases
# ----------------------------------------------------------------------

def phase_app(display):
    """The real app: home -> help -> home."""
    import tkinter as tk
    from pb.app import PortsBuilderApp

    root = tk.Tk()
    root.geometry("%dx%d+10+10" % (980, 640))
    try:
        app = PortsBuilderApp(root)
        wait_until(root, lambda: root.winfo_ismapped(),
                   STEP_TIMEOUT_S, "app window to map")
        pump(root, 0.5)
        take_shot(display, root, "home.png")
        home_texts = widget_texts(app._home_frame)
        record("home shows game cards",
               all(any(t in txt for txt in home_texts)
                   for t in ("Serious Sam", "Jedi Knight", "Jak")),
               "; ".join(sorted(set(home_texts)))[:300])

        app.show_help()
        pump(root, 0.5)
        take_shot(display, root, "help.png")
        record("help view shown", app._help_frame is not None)

        app.show_home()
        pump(root, 0.3)
        record("returned home from help", app._home_frame is not None)
    finally:
        root.destroy()


def phase_wizard_sam(display):
    """Sam wizard: step 1 prefilled, Next -> real Check -> results."""
    import tkinter as tk
    from pb import settings as settings_mod
    from pb.games import get_spec
    from pb.wizard import GameWizard

    for label, path in (("sam-tfe", SAM_TFE), ("sam-tse", SAM_TSE)):
        if not os.path.isdir(path):
            raise RuntimeError("real Sam data missing: %s (%s)" % (label, path))

    settings = settings_mod.default_settings()
    settings["paths"] = {"sam:sam-tfe": SAM_TFE, "sam:sam-tse": SAM_TSE}

    root = tk.Tk()
    root.title("Ports Builder -- smoke harness (Sam wizard)")
    root.geometry("%dx%d+10+10" % (980, 640))
    try:
        wizard = GameWizard(root, get_spec("sam"), settings,
                            on_finish=lambda: None)
        wizard.pack(fill="both", expand=True)
        wait_until(root, lambda: root.winfo_ismapped(),
                   STEP_TIMEOUT_S, "wizard window to map")
        pump(root, 0.5)

        picked = [st["picker"].get() for st in wizard._parts]
        record("wizard step 1 pickers prefilled",
               picked == [SAM_TFE, SAM_TSE], "pickers=%r" % (picked,))
        take_shot(display, root, "wizard-files.png")

        # Drive forward with the wizard's own Next button.
        wizard._next_btn.invoke()
        wait_until(root, lambda: wizard._step == 1,
                   STEP_TIMEOUT_S, "wizard to reach the Check step")
        started = time.time()
        wait_until(
            root,
            lambda: (not wizard._busy) and (not wizard._check_dirty)
            and all(st["report"] is not None or wizard._part_skipped(st)
                    for st in wizard._parts),
            CHECK_TIMEOUT_S, "the Check step to finish hashing")
        elapsed = time.time() - started
        record("wizard check completed", True, "%.1fs" % elapsed)
        record("wizard check passed (all OK)", bool(wizard._check_passed),
               "_check_passed=%r" % (wizard._check_passed,))
        for st in wizard._parts:
            rep = st["report"] or {}
            record("check report %s" % st["manifest_id"],
                   bool(rep.get("ok")),
                   "found=%s needed=%s ok=%s"
                   % (rep.get("found"), rep.get("needed"), rep.get("ok")))

        pump(root, 0.5)
        take_shot(display, root, "wizard-check.png")
        texts = widget_texts(wizard._check_results)
        summary = " | ".join(texts)
        record("wizard-check summary text", bool(wizard._check_passed),
               summary[:500])
        print("CHECK SUMMARY VISIBLE: %s" % summary, flush=True)
    finally:
        root.destroy()


def phase_wizard_jak(display):
    """Jak wizard: the placeholder view."""
    import tkinter as tk
    from pb import settings as settings_mod
    from pb.games import get_spec
    from pb.wizard import GameWizard

    root = tk.Tk()
    root.title("Ports Builder -- smoke harness (Jak wizard)")
    root.geometry("%dx%d+10+10" % (980, 640))
    try:
        wizard = GameWizard(root, get_spec("jak"),
                            settings_mod.default_settings(),
                            on_finish=lambda: None)
        wizard.pack(fill="both", expand=True)
        wait_until(root, lambda: root.winfo_ismapped(),
                   STEP_TIMEOUT_S, "jak window to map")
        pump(root, 0.5)
        texts = widget_texts(wizard)
        record("jak placeholder shown",
               any("Jak" in t for t in texts),
               "; ".join(texts)[:300])
        take_shot(display, root, "jak-placeholder.png")
    finally:
        root.destroy()


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------

def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    if PROJECT_ROOT not in sys.path:
        sys.path.insert(0, PROJECT_ROOT)

    xvfb_proc, display = start_xvfb()
    print("display: %s (own Xvfb: %s)" % (display, xvfb_proc is not None),
          flush=True)

    # Isolate settings BEFORE importing any pb module: pb.settings
    # resolves ~/.ports_builder.json at import time.
    fake_home = tempfile.mkdtemp(prefix="ports-builder-smoke-home-")
    os.environ["HOME"] = fake_home
    print("isolated HOME: %s" % fake_home, flush=True)

    failed = False
    try:
        for phase in (phase_app, phase_wizard_sam, phase_wizard_jak):
            try:
                phase(display)
            except Exception as exc:
                failed = True
                record("%s raised" % phase.__name__, False,
                       "%s: %s" % (type(exc).__name__, exc))
    finally:
        if xvfb_proc is not None:
            xvfb_proc.terminate()
            try:
                xvfb_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                xvfb_proc.kill()

    print("\n==== SMOKE SUMMARY ====")
    for name, ok, detail in _RESULTS:
        print("%s %s%s" % ("PASS" if ok else "FAIL", name,
                           (" -- " + detail) if detail else ""))
    all_ok = bool(_RESULTS) and all(ok for _n, ok, _d in _RESULTS) \
        and not failed
    print("OVERALL: %s" % ("PASS" if all_ok else "FAIL"))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
