"""PORTS BUILDER -- design system (tokens, typography, spacing, ttk theme).

Adapted from The Witness's wtheme.py, which Nate already approved:
near-black warm surfaces, warm ink, programme gold, and the rule
that STATE IS NEVER SHOWN BY COLOUR ALONE -- every state carries a
glyph and its word is printed beside it.

Ports Builder differences, on purpose:
  * One dark palette only (the builder is a focused tool, not a
    wall display; a light theme can be added later the Witness way,
    by adding a second dict with the same keys).
  * Per-game accents (GAME_ACCENTS): Sam, Jedi Knight and Jak each
    get their own colour so the selected game is recognisable at a
    glance. The app accent stays the programme gold.
  * A slightly larger type scale (title 20) because the builder's
    first screen is a game picker, not a status wall.

Contrast: every token used as text on `bg`/`panel` clears WCAG
4.5:1. Verified values (computed with contrast_ratio below):
    fg      #F5EEE4 on bg  16.6:1     muted #A89F96 on bg   7.3:1
    accent  #FFD02E on bg  13.0:1     ok    #3FA46A on bg   6.1:1
    warn    #D9A441 on bg   8.5:1     err   #FF6B5E on bg   6.8:1
    sam     #FF7A45 on bg   7.4:1     jk    #7EC8FF on bg  10.6:1
    jak     #FFB347 on bg  10.7:1     jak2  #2DD4BF on bg  10.3:1

Headless-safe: importing creates no Tk root and needs no display.
Stdlib only. Python 3.12.
"""

try:
    import tkinter as tk
    from tkinter import ttk
except ImportError:  # headless import on a box without Tk
    tk = None
    ttk = None

# ---------------------------------------------------------------- colors

COLORS = {
    "bg": "#100F12",         # window ground (Witness bg)
    "panel": "#1B1A1F",      # card / panel surface (Witness surface)
    "panel_alt": "#26252C",  # raised / hover / input surface
    "fg": "#F5EEE4",         # primary text (warm ink)
    "muted": "#A89F96",      # secondary text
    "border": "#33322E",
    "accent": "#FFD02E",     # programme gold (buttons, progress, focus)
    "accent_ink": "#100F12", # text on a filled gold surface (13.0:1)
    "ok": "#3FA46A",
    "warn": "#D9A441",
    "err": "#FF6B5E",
    "info": "#6FA8D8",
    "feed_bg": "#0A0A0C",    # log wells: darker than the window
    "feed_fg": "#E8E2D8",
    "sel_bg": "#3A3320",     # dark gold tint, for selections
    "sel_fg": "#F5EEE4",
    "disabled_fg": "#6E675F",
}

# Witness-style aliases, so code ported from The Witness keeps working.
COLORS["surface"] = COLORS["panel"]
COLORS["surface2"] = COLORS["panel_alt"]
COLORS["ink"] = COLORS["fg"]
COLORS["dim"] = COLORS["muted"]
COLORS["good"] = COLORS["ok"]
COLORS["bad"] = COLORS["err"]

# Per-game accents. Each clears 4.5:1 on `bg` (see module docstring),
# so an accent is safe as text, not just as decoration.
GAME_ACCENTS = {
    "sam": "#FF7A45",  # Serious Sam: hot red-orange (7.4:1 on bg)
    "jk": "#7EC8FF",   # Jedi Knight: lightsaber blue (10.6:1 on bg)
    "jak": "#FFB347",  # Jak: precursor orange (10.7:1 on bg)
}
# Jak's second colour (eco teal), for stripes/charts next to the orange.
GAME_ACCENTS_SECONDARY = {
    "sam": "#FFD02E",
    "jk": "#B8E2FF",
    "jak": "#2DD4BF",  # 10.3:1 on bg
}
GAME_NAMES = {"sam": "Serious Sam", "jk": "Jedi Knight", "jak": "Jak and Daxter"}

# ---------------------------------------------------------------- states
# (glyph, word, colour-token). Glyphs are plain geometric characters
# that exist in Segoe UI / Tk fallbacks -- no tofu boxes. Widgets
# always render "glyph + word", never colour alone.

STATUS_KINDS = {
    "ok": ("●", "Ready", "ok"),
    "info": ("●", "Info", "info"),
    "working": ("●", "Working", "ok"),
    "loading": ("▲", "Loading", "info"),
    "warn": ("◆", "Needs attention", "warn"),
    "error": ("■", "Error", "err"),
    "idle": ("○", "Not started", "muted"),
    "disabled": ("□", "Unavailable", "muted"),
}

STEP_STATES = {
    "todo": ("○", "To do", "muted"),
    "current": ("●", "In progress", "accent"),
    "done": ("✓", "Done", "ok"),
    "error": ("■", "Error", "err"),
}

# ---------------------------------------------------------------- typography

FONT_FAMILY_PREFERENCE = ("Segoe UI", "TkDefaultFont")
MONO_FAMILY_PREFERENCE = ("Consolas", "TkFixedFont")
FONT_FAMILY = FONT_FAMILY_PREFERENCE[0]
MONO_FAMILY = MONO_FAMILY_PREFERENCE[0]

_BASE_SIZES = {
    "title": 20,
    "h1": 15,
    "h2": 12,
    "body": 10,
    "small": 9,
    "mono": 9,
}

#: Text-size setting, like The Witness's: 1.0 normal, 1.2 large.
#: apply_theme(root, scale=...) sets it; get_fonts() honours it.
SCALE = 1.0
TEXT_SCALES = (1.0, 1.2)


def _scaled(points, scale):
    # Whole points only (Tk fonts are integer-sized); 9pt floor.
    return max(9, int(round(points * float(scale))))


def get_fonts(scale=None):
    """Font tuples keyed by role, at `scale` (default: module SCALE)."""
    s = SCALE if scale is None else float(scale)
    fam, mono = FONT_FAMILY, MONO_FAMILY
    z = {k: _scaled(v, s) for k, v in _BASE_SIZES.items()}
    return {
        "title": (fam, z["title"], "bold"),
        "title_plain": (fam, z["title"]),
        "h1": (fam, z["h1"], "bold"),
        "h2": (fam, z["h2"], "bold"),
        "body": (fam, z["body"]),
        "body_bold": (fam, z["body"], "bold"),
        "small": (fam, z["small"]),
        "small_bold": (fam, z["small"], "bold"),
        "mono": (mono, z["mono"]),
        "mono_bold": (mono, z["mono"], "bold"),
    }


#: The scale at 1.0, for callers that just want a tuple by name.
FONTS = get_fonts(1.0)

# ---------------------------------------------------------------- spacing
# One rhythm: 4 / 8 / 12 / 16 / 24. Every pad in the app is one of these.

SPACING = {"xs": 2, "s": 4, "m": 8, "l": 12, "xl": 16, "xxl": 24}
PAD_XS, PAD_S, PAD_M = SPACING["xs"], SPACING["s"], SPACING["m"]
PAD_L, PAD_XL, PAD_XXL = SPACING["l"], SPACING["xl"], SPACING["xxl"]
PAD_BUTTON = (PAD_M, PAD_S + 1)
PAD_CARD = PAD_L
PAD_WINDOW = PAD_M
ROW_HEIGHT = 23

# ---------------------------------------------------------------- contrast

def _luminance(hex_colour):
    h = str(hex_colour).lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(int(h[i:i + 2], 16) / 255.0) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(hex_a, hex_b):
    """WCAG contrast ratio between two hex colours, 1.0..21.0."""
    la, lb = _luminance(hex_a), _luminance(hex_b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


CONTRAST_MIN_NORMAL = 4.5
CONTRAST_MIN_LARGE = 3.0

# ---------------------------------------------------------------- theme

def _resolve_family(root, preferences):
    """First preference the running Tk actually has (Witness pattern).
    Named fonts (TkDefaultFont…) are returned without a lookup."""
    try:
        from tkinter import font as tkfont
        available = set(tkfont.families(root))
    except Exception:
        return preferences[0]
    for family in preferences:
        if family in available or family.startswith("Tk"):
            return family
    return preferences[-1]


def enable_dpi_awareness(root):
    """Best-effort Windows per-monitor DPI awareness + Tk scaling.
    Swallows everything: non-Windows / headless simply runs as-is."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
    if root is None:
        return None
    try:
        ppi = float(root.winfo_fpixels("1i"))
        if ppi <= 0:
            return None
        scaling = ppi / 72.0
        root.tk.call("tk", "scaling", scaling)
        return scaling
    except Exception:
        return None


def apply_theme(root, scale=None):
    """Configure the clam ttk theme from COLORS. Returns the Style.

    `scale` is the text-size setting (1.0 / 1.2); when given it also
    becomes the module SCALE so widgets built afterwards agree.
    Safe to call repeatedly and on non-Windows (Xvfb screenshots):
    every failure mode degrades to the stock theme, never a crash.
    """
    global SCALE, FONTS
    if scale is not None:
        SCALE = float(scale)
    f = get_fonts(SCALE)
    # Resolve families against the live Tk when we have a root, so
    # Linux/Xvfb falls back cleanly instead of naming a missing font.
    if root is not None:
        fam = _resolve_family(root, FONT_FAMILY_PREFERENCE)
        mono = _resolve_family(root, MONO_FAMILY_PREFERENCE)
        f = {k: (mono if v[0] == MONO_FAMILY else fam,) + v[1:]
             for k, v in f.items()}
    FONTS = f
    if ttk is None or root is None:
        return None
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    c = COLORS
    bg, panel, alt = c["bg"], c["panel"], c["panel_alt"]
    fg, muted, border, accent = c["fg"], c["muted"], c["border"], c["accent"]

    style.configure(".", background=bg, foreground=fg,
                    fieldbackground=alt, bordercolor=border,
                    lightcolor=alt, darkcolor=bg, troughcolor=panel,
                    focuscolor=accent, font=f["body"])
    # Frames & labels
    style.configure("TFrame", background=bg)
    style.configure("Panel.TFrame", background=panel)
    style.configure("Card.TFrame", background=panel, borderwidth=1,
                    relief="solid", bordercolor=border)
    style.configure("CardHover.TFrame", background=panel, borderwidth=1,
                    relief="solid", bordercolor=accent)
    style.configure("TLabel", background=bg, foreground=fg, font=f["body"])
    style.configure("Title.TLabel", background=bg, foreground=fg, font=f["title"])
    style.configure("H1.TLabel", background=bg, foreground=fg, font=f["h1"])
    style.configure("H2.TLabel", background=bg, foreground=fg, font=f["h2"])
    style.configure("Body.TLabel", background=bg, foreground=fg, font=f["body"])
    style.configure("Muted.TLabel", background=bg, foreground=muted, font=f["body"])
    style.configure("Dim.TLabel", background=bg, foreground=muted, font=f["body"])
    style.configure("Small.TLabel", background=bg, foreground=muted, font=f["small"])
    style.configure("SmallFg.TLabel", background=bg, foreground=fg, font=f["small"])
    style.configure("Mono.TLabel", background=bg, foreground=muted, font=f["mono"])
    style.configure("Accent.TLabel", background=bg, foreground=accent, font=f["body_bold"])
    style.configure("Brand.TLabel", background=bg, foreground=accent, font=f["h1"])
    for suffix, bgc in (("", panel),):
        style.configure("Card%s.TLabel" % suffix, background=bgc, foreground=fg, font=f["body"])
    style.configure("CardTitle.TLabel", background=panel, foreground=fg, font=f["h1"])
    style.configure("CardMuted.TLabel", background=panel, foreground=muted, font=f["body"])
    style.configure("CardSmall.TLabel", background=panel, foreground=muted, font=f["small"])
    # Status text (glyph + word is composed by the widget; these are colours)
    style.configure("StatusOk.TLabel", background=bg, foreground=c["ok"], font=f["body_bold"])
    style.configure("StatusWarn.TLabel", background=bg, foreground=c["warn"], font=f["body_bold"])
    style.configure("StatusErr.TLabel", background=bg, foreground=c["err"], font=f["body_bold"])
    style.configure("StatusInfo.TLabel", background=bg, foreground=c["info"], font=f["body_bold"])
    style.configure("CardStatusOk.TLabel", background=panel, foreground=c["ok"], font=f["small_bold"])
    style.configure("CardStatusWarn.TLabel", background=panel, foreground=c["warn"], font=f["small_bold"])
    style.configure("CardStatusErr.TLabel", background=panel, foreground=c["err"], font=f["small_bold"])
    style.configure("CardStatusInfo.TLabel", background=panel, foreground=c["info"], font=f["small_bold"])
    style.configure("CardStatusMuted.TLabel", background=panel, foreground=muted, font=f["small_bold"])
    # Step sidebar states
    style.configure("StepTodo.TLabel", background=bg, foreground=muted, font=f["body"])
    style.configure("StepCurrent.TLabel", background=bg, foreground=fg, font=f["body_bold"])
    style.configure("StepDone.TLabel", background=bg, foreground=c["ok"], font=f["body"])
    style.configure("StepError.TLabel", background=bg, foreground=c["err"], font=f["body_bold"])
    # Buttons
    style.configure("TButton", background=alt, foreground=fg, borderwidth=1,
                    padding=PAD_BUTTON, font=f["body"])
    style.map("TButton", background=[("active", panel), ("pressed", c["sel_bg"]),
                                     ("disabled", panel)],
              foreground=[("disabled", c["disabled_fg"])])
    style.configure("Accent.TButton", background=accent, foreground=c["accent_ink"],
                    borderwidth=1, padding=PAD_BUTTON, font=f["body_bold"])
    style.map("Accent.TButton", background=[("active", accent), ("pressed", accent),
                                            ("disabled", alt)],
              foreground=[("disabled", c["disabled_fg"])])
    style.configure("Danger.TButton", background=alt, foreground=c["err"],
                    borderwidth=1, padding=PAD_BUTTON, font=f["body_bold"])
    style.map("Danger.TButton", background=[("active", panel), ("disabled", panel)],
              foreground=[("disabled", c["disabled_fg"])])
    # Inputs
    style.configure("TEntry", fieldbackground=alt, foreground=fg,
                    insertcolor=accent, borderwidth=1, font=f["body"])
    style.map("TEntry", foreground=[("disabled", c["disabled_fg"])],
              fieldbackground=[("disabled", panel)])
    style.configure("TCombobox", fieldbackground=alt, foreground=fg,
                    borderwidth=1, font=f["body"], arrowcolor=muted)
    style.configure("TCheckbutton", background=bg, foreground=fg, font=f["body"])
    style.map("TCheckbutton", background=[("active", bg)],
              indicatorcolor=[("selected", accent), ("!selected", alt)])
    style.configure("TRadiobutton", background=bg, foreground=fg, font=f["body"])
    style.map("TRadiobutton", background=[("active", bg)],
              indicatorcolor=[("selected", accent), ("!selected", alt)])
    style.configure("TSpinbox", fieldbackground=alt, foreground=fg,
                    insertcolor=accent, borderwidth=1, font=f["body"], arrowcolor=muted)
    # Notebook / tree / misc
    style.configure("TNotebook", background=bg, borderwidth=0)
    style.configure("TNotebook.Tab", background=panel, foreground=muted,
                    padding=(PAD_M + 2, PAD_S), font=f["body"])
    style.map("TNotebook.Tab", background=[("selected", alt)],
              foreground=[("selected", fg)])
    style.configure("Treeview", background=panel, fieldbackground=panel,
                    foreground=fg, rowheight=max(ROW_HEIGHT, int(ROW_HEIGHT * SCALE)),
                    borderwidth=0, font=f["body"])
    style.configure("Treeview.Heading", background=alt, foreground=fg,
                    relief="flat", font=f["body_bold"])
    style.map("Treeview", background=[("selected", c["sel_bg"])],
              foreground=[("selected", c["sel_fg"])])
    style.configure("TScrollbar", background=alt, troughcolor=bg,
                    borderwidth=0, arrowcolor=muted)
    style.map("TScrollbar", background=[("active", panel)])
    style.configure("TLabelframe", background=bg, foreground=fg, borderwidth=1,
                    relief="solid", bordercolor=border)
    style.configure("TLabelframe.Label", background=bg, foreground=muted, font=f["body_bold"])
    style.configure("TSeparator", background=border)
    for orient in ("Horizontal", "Vertical"):
        style.configure("%s.TProgressbar" % orient, troughcolor=panel,
                        background=accent, bordercolor=border,
                        lightcolor=accent, darkcolor=accent,
                        borderwidth=0, thickness=12)
    try:
        root.configure(background=bg)
    except Exception:
        pass
    return style
