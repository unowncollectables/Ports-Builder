#!/usr/bin/env python3
"""GUI smoke test + screenshots for Ports Builder.

Drives the REAL app under Xvfb and saves real-pixel screenshots:

    docs/screens/home.png             app home (three game cards)
    docs/screens/help.png             app Help view
    docs/screens/wizard-files.png     Sam wizard, step 1 (Your files)
    docs/screens/wizard-check.png     Sam wizard, step 2 (Check) results
    docs/screens/wizard-files-nodetect.png
                                      Sam wizard step 1, pick-first:
                                      pickers empty, NO detection run
                                      on entry, no found / not-found
                                      note -- the first-run screen a
                                      user with a non-standard install
                                      gets (regression phase for the
                                      v0.1.0 dead end, reworked for
                                      the pick-first design)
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
JK_DIR = os.path.expanduser("~/workspace/user-data/jka")
JK_BASE = os.path.join(JK_DIR, "base")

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

        # The app shell must hand the wizard REAL specs. In the
        # shipped v0.1.0 exe the game modules were missing from the
        # frozen bundle, every spec silently degraded to an empty
        # fallback, and the wizard opened with no folder pickers at
        # all. Pin the contract here so it can never degrade quietly
        # again: non-placeholder games carry at least one file step.
        spec_parts = {s["key"]: len(s.get("parts") or [])
                      for s in app._specs}
        record("app specs carry their file steps",
               spec_parts.get("sam", 0) >= 1
               and spec_parts.get("jk", 0) >= 1,
               repr(spec_parts))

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


def phase_wizard_nodetect(display):
    """Pick-first regression phase (the v0.1.0 dead end, reworked).

    Drives the wizards THROUGH THE REAL APP (app.open_wizard) with a
    fresh isolated HOME -- no remembered folders -- and autodetect
    candidates that point at Windows paths, i.e. there is nothing
    for detection to find. That is the exact first screen a user
    whose games live somewhere non-standard gets.

    The pick-first contract asserted here (Sam, then Jedi Academy):
    step 1 opens with the pickers as its primary content and NO
    detection runs on entry -- pb.wizard.find_root is wrapped with
    a counter to prove it, the pickers render EMPTY and enabled,
    and neither the found note nor the nothing-found note is shown.
    Detection is the "Find it for me" button's job: pressing it
    with nothing to find runs the search (counter moves) and shows
    the friendly could-not-find note. Also asserted, as before:
    Back is enabled on step 1 and returns home, Next with a
    required folder still empty explains itself in a dialog and
    stays put, and Browse (dialog stubbed to the real Sam data)
    fills the picker.
    """
    import tkinter as tk
    import pb.wizard as wizard_mod
    import pb.widgets as widgets_mod
    from pb.app import PortsBuilderApp
    from pb.helptext import AUTODETECT_TEXT

    # Count every folder search the wizard makes. Entry must make
    # NONE; the Find it for me button must make some.
    find_calls = []
    real_find_root = wizard_mod.find_root

    def counting_find_root(manifest, picked):
        find_calls.append(picked)
        return real_find_root(manifest, picked)

    wizard_mod.find_root = counting_find_root
    root = tk.Tk()
    root.geometry("%dx%d+10+10" % (980, 640))
    try:
        app = PortsBuilderApp(root)
        wait_until(root, lambda: root.winfo_ismapped(),
                   STEP_TIMEOUT_S, "app window to map")
        pump(root, 0.3)

        # ---- Sam: pick-first entry, then Find it for me fails -----
        app.open_wizard("sam")
        pump(root, 0.5)
        wiz = app._wizard
        record("nodetect sam: wizard opened through the app",
               wiz is not None)
        record("nodetect sam: spec carries 2 parts",
               len(wiz._parts) == 2,
               "parts=%d" % len(wiz._parts))
        pickers = [st["picker"] for st in wiz._parts]
        record("nodetect sam: every part has a picker",
               all(p is not None for p in pickers))
        record("nodetect sam: NO detection ran on entry",
               find_calls == [],
               "find_root calls=%r" % (find_calls,))
        record("nodetect sam: pickers render empty",
               all(p.get() == "" for p in pickers),
               "values=%r" % ([p.get() for p in pickers],))
        record("nodetect sam: entries and Browse buttons enabled",
               all("disabled" not in p.entry.state()
                   and "disabled" not in p.browse_btn.state()
                   for p in pickers))
        record("nodetect sam: no found / nothing-found note on entry",
               wiz._autodetect_lbl.cget("text") == "",
               repr(wiz._autodetect_lbl.cget("text"))[:80])
        record("nodetect sam: Find it for me button present and enabled",
               wiz._find_btn.cget("text") == AUTODETECT_TEXT["find_button"]
               and "disabled" not in wiz._find_btn.state(),
               "text=%r state=%r" % (wiz._find_btn.cget("text"),
                                     wiz._find_btn.state()))
        record("nodetect sam: Back enabled on step 1",
               "disabled" not in wiz._back_btn.state(),
               repr(wiz._back_btn.state()))
        take_shot(display, root, "wizard-files-nodetect.png")

        # Pressing Find it for me runs the search; with only
        # Windows-path candidates there is nothing to find, so the
        # friendly could-not-find note appears and the pickers stay
        # empty for the user to fill with Browse.
        wiz._find_btn.invoke()
        pump(root, 0.3)
        record("nodetect sam: Find it for me ran the search",
               len(find_calls) > 0,
               "find_root calls=%d" % len(find_calls))
        record("nodetect sam: could-not-find note is shown",
               wiz._autodetect_lbl.cget("text")
               == AUTODETECT_TEXT["nothing_found"],
               repr(wiz._autodetect_lbl.cget("text"))[:80])
        record("nodetect sam: pickers still empty after failed find",
               all(p.get() == "" for p in pickers),
               "values=%r" % ([p.get() for p in pickers],))

        # Next with the required folder still empty: a dialog must
        # explain what is missing, and the wizard must stay on step 1.
        dialogs = []
        orig_showerror = wizard_mod.messagebox.showerror
        wizard_mod.messagebox.showerror = (
            lambda *a, **k: dialogs.append(a) or "ok")
        try:
            wiz._next_btn.invoke()
        finally:
            wizard_mod.messagebox.showerror = orig_showerror
        pump(root, 0.3)
        record("nodetect sam: Next with no folder explains itself",
               wiz._step == 0 and len(dialogs) == 1,
               "step=%r dialogs=%r" % (wiz._step, dialogs))

        # Browse (stubbed to the real TFE folder) fills the picker.
        orig_ask = widgets_mod.filedialog.askdirectory
        widgets_mod.filedialog.askdirectory = lambda **_k: SAM_TFE
        try:
            pickers[0].browse_btn.invoke()
        finally:
            widgets_mod.filedialog.askdirectory = orig_ask
        pump(root, 0.2)
        record("nodetect sam: Browse fills the picker",
               pickers[0].get() == SAM_TFE,
               "value=%r" % (pickers[0].get(),))

        # Back on step 1 returns to the game picker.
        wiz._back_btn.invoke()
        pump(root, 0.3)
        record("nodetect sam: Back returns to the game picker",
               app._home_frame is not None)

        # ---- Jedi Academy: same pick-first entry ------------------
        calls_before = len(find_calls)
        app.open_wizard("jk")
        pump(root, 0.5)
        jwiz = app._wizard
        record("nodetect jk: spec carries 1 part",
               jwiz is not None and len(jwiz._parts) == 1,
               "parts=%r" % (None if jwiz is None else len(jwiz._parts),))
        jpicker = jwiz._parts[0]["picker"]
        record("nodetect jk: NO detection ran on entry",
               len(find_calls) == calls_before,
               "find_root calls=%d (was %d)" % (len(find_calls),
                                                calls_before))
        record("nodetect jk: picker renders empty and enabled",
               jpicker is not None and jpicker.get() == ""
               and "disabled" not in jpicker.entry.state()
               and "disabled" not in jpicker.browse_btn.state())
        record("nodetect jk: no note on entry, Find button present",
               jwiz._autodetect_lbl.cget("text") == ""
               and jwiz._find_btn.cget("text")
               == AUTODETECT_TEXT["find_button"]
               and "disabled" not in jwiz._find_btn.state())
        jwiz._find_btn.invoke()
        pump(root, 0.3)
        record("nodetect jk: Find it for me shows could-not-find note",
               len(find_calls) > calls_before
               and jwiz._autodetect_lbl.cget("text")
               == AUTODETECT_TEXT["nothing_found"],
               repr(jwiz._autodetect_lbl.cget("text"))[:80])
        record("nodetect jk: Back enabled on step 1",
               "disabled" not in jwiz._back_btn.state())
        jwiz._back_btn.invoke()
        pump(root, 0.3)
        record("nodetect jk: Back returns to the game picker",
               app._home_frame is not None)
    finally:
        wizard_mod.find_root = real_find_root
        root.destroy()


def phase_wizard_detectable(display):
    """Find it for me, with a detectable install actually present.

    Builds the Sam and JK wizards directly with specs whose
    autodetect candidates point at the real game data on this box.
    Entry must still run NO detection (pickers empty, no note);
    pressing Find it for me then fills the pickers with the found
    roots and shows the found-it note.
    """
    import tkinter as tk
    import pb.wizard as wizard_mod
    from pb import settings as settings_mod
    from pb.games import get_spec
    from pb.helptext import AUTODETECT_TEXT
    from pb.wizard import GameWizard

    for label, path in (("sam-tfe", SAM_TFE), ("sam-tse", SAM_TSE),
                        ("jka base", JK_BASE)):
        if not os.path.isdir(path):
            raise RuntimeError("real game data missing: %s (%s)"
                               % (label, path))

    find_calls = []
    real_find_root = wizard_mod.find_root

    def counting_find_root(manifest, picked):
        find_calls.append(picked)
        return real_find_root(manifest, picked)

    wizard_mod.find_root = counting_find_root
    root = tk.Tk()
    root.title("Ports Builder -- smoke harness (detectable installs)")
    root.geometry("%dx%d+10+10" % (980, 640))
    try:
        # ---- Sam: both encounters detectable ----------------------
        sam_spec = dict(get_spec("sam"))
        sam_spec["autodetect"] = [SAM_TFE, SAM_TSE]
        wizard = GameWizard(root, sam_spec,
                            settings_mod.default_settings(),
                            on_finish=lambda: None)
        wizard.pack(fill="both", expand=True)
        wait_until(root, lambda: root.winfo_ismapped(),
                   STEP_TIMEOUT_S, "detectable sam window to map")
        pump(root, 0.5)
        pickers = [st["picker"] for st in wizard._parts]
        record("detectable sam: NO detection ran on entry",
               find_calls == [] and all(p.get() == "" for p in pickers)
               and wizard._autodetect_lbl.cget("text") == "",
               "calls=%r values=%r" % (find_calls,
                                       [p.get() for p in pickers]))
        wizard._find_btn.invoke()
        pump(root, 0.3)
        record("detectable sam: Find it for me fills the pickers",
               [p.get() for p in pickers] == [SAM_TFE, SAM_TSE],
               "values=%r" % ([p.get() for p in pickers],))
        record("detectable sam: found-it note is shown",
               wizard._autodetect_lbl.cget("text")
               == AUTODETECT_TEXT["found_checking"],
               repr(wizard._autodetect_lbl.cget("text"))[:80])
        wizard.destroy()

        # ---- Jedi Academy: the install's parent is a candidate ----
        del find_calls[:]
        jk_spec = dict(get_spec("jk"))
        jk_spec["autodetect"] = [JK_DIR]
        jwizard = GameWizard(root, jk_spec,
                             settings_mod.default_settings(),
                             on_finish=lambda: None)
        jwizard.pack(fill="both", expand=True)
        pump(root, 0.5)
        jpicker = jwizard._parts[0]["picker"]
        record("detectable jk: NO detection ran on entry",
               find_calls == [] and jpicker.get() == ""
               and jwizard._autodetect_lbl.cget("text") == "",
               "calls=%r value=%r" % (find_calls, jpicker.get()))
        jwizard._find_btn.invoke()
        pump(root, 0.3)
        record("detectable jk: Find it for me fills the picker",
               jpicker.get() == JK_BASE,
               "value=%r" % (jpicker.get(),))
        record("detectable jk: found-it note is shown",
               jwizard._autodetect_lbl.cget("text")
               == AUTODETECT_TEXT["found_checking"],
               repr(jwizard._autodetect_lbl.cget("text"))[:80])
        jwizard.destroy()
    finally:
        wizard_mod.find_root = real_find_root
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
        for phase in (phase_app, phase_wizard_nodetect,
                      phase_wizard_detectable, phase_wizard_sam,
                      phase_wizard_jak):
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
