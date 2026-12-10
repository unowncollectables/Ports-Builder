"""PORTS BUILDER -- application shell and entry point.

This is the frame everything else hangs in:

  * a persistent header (wordmark, Help and Settings buttons),
  * the home screen -- intro, "pick a game", the three game cards,
  * the Help view (a scrollable rendering of pb.helptext.HELP_SECTIONS),
  * the Settings dialog (text size, default output folder,
    verify-after-copy default),
  * hosting for the per-game wizard (pb.wizard.GameWizard): the home
    frame is swapped out for the wizard, and the wizard's on_finish
    brings the home screen back.

Everything visual comes from the landed lanes -- pb.theme for the
palette/fonts, pb.widgets.GameCard for the cards, pb.tooltips for
hover help, pb.helptext for every word, pb.settings for persistence.
This module owns none of that; it only arranges it.

Error policy (The Witness's wdialogs spirit, and the Pokemon
builder's habit): an unexpected exception never reaches the user as
a raw traceback window. The traceback is written to
``~/ports_builder_last_log.txt`` (mirroring the Pokemon builder's
``p3ds_builder_last_log.txt``) and the user gets one plain-English
dialog saying what happened and that the app will close.

Stdlib only. Python 3.12.
"""

from __future__ import annotations

import os
import sys
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:  # package import (normal)
    from . import VERSION, APP_NAME
    from . import helptext, settings as _settings_mod, theme as _theme
    from .helptext import (APP_INTRO, APP_SUBTITLE, APP_TITLE,
                           GAMES_TEXT, HELP_SECTIONS, HOME_FOOTNOTE,
                           HOME_PICK_GAME, WIZARD_TEXT)
    from .settings import load_settings, save_settings
    from .theme import COLORS, GAME_ACCENTS, apply_theme, get_fonts
    from .tooltips import add_tooltip
    from .widgets import GameCard
except ImportError:  # loose-module import (script-style runs)
    from pb import VERSION, APP_NAME  # type: ignore
    from pb import helptext, theme as _theme  # type: ignore
    import pb.settings as _settings_mod  # type: ignore
    from pb.helptext import (APP_INTRO, APP_SUBTITLE, APP_TITLE,  # type: ignore
                             GAMES_TEXT, HELP_SECTIONS, HOME_FOOTNOTE,
                             HOME_PICK_GAME, WIZARD_TEXT)
    from pb.settings import load_settings, save_settings  # type: ignore
    from pb.theme import COLORS, GAME_ACCENTS, apply_theme, get_fonts  # type: ignore
    from pb.tooltips import add_tooltip  # type: ignore
    from pb.widgets import GameCard  # type: ignore

__all__ = ["PortsBuilderApp", "LAST_LOG", "resource_path",
           "write_crash_log", "handle_unexpected_exception"]

#: Where unexpected tracebacks go -- easy to find in the home folder,
#: mirroring the Pokemon builder's p3ds_builder_last_log.txt.
LAST_LOG = os.path.join(os.path.expanduser("~"), "ports_builder_last_log.txt")

GAME_ORDER = ("sam", "jk", "jak")

_CRASH_MESSAGE = (
    "Something unexpected went wrong inside Ports Builder, so the app "
    "will close.\n\n"
    "Nothing was copied anywhere it shouldn't be: your game files were "
    "only ever read, and any half-finished package is not used. You "
    "can start Ports Builder again and carry on.\n\n"
    "The technical details were saved to:\n{log}\n\n"
    "If it keeps happening, send that file along when you ask for help."
)


# ------------------------------------------------------------------
# Resource paths
# ------------------------------------------------------------------

def _project_root():
    """The folder that contains the pb package and assets/."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts):
    """Resolve a bundled resource (e.g. resource_path("assets", "icon.png")).

    Frozen (PyInstaller) builds unpack resources under sys._MEIPASS;
    a source run resolves them against the project root. The first
    candidate that exists wins; if none exists the project-root path
    is returned so callers' guarded loads fail in the usual place.
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, *parts))
    candidates.append(os.path.join(_project_root(), *parts))
    candidates.append(os.path.join(os.getcwd(), *parts))
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    # Nothing exists: hand back the most likely home for the resource
    # (the frozen bundle if frozen, else the project root) so guarded
    # loads fail in the expected place.
    if getattr(sys, "frozen", False) or meipass:
        return candidates[0]
    return os.path.join(_project_root(), *parts)


# ------------------------------------------------------------------
# Crash handling
# ------------------------------------------------------------------

def write_crash_log(exc_info=None):
    """Write the current/last traceback to LAST_LOG. Never raises."""
    try:
        if exc_info is None:
            exc_info = sys.exc_info()
        with open(LAST_LOG, "w", encoding="utf-8") as fh:
            fh.write("%s %s -- unexpected error\n\n" % (APP_NAME, VERSION))
            traceback.print_exception(exc_info[0], exc_info[1], exc_info[2],
                                      file=fh)
        return LAST_LOG
    except Exception:
        return None


def handle_unexpected_exception(exc, value, tb, root=None):
    """Tk report_callback_exception target + entry-point fallback.

    Logs the traceback, then shows ONE plain-English dialog. Never
    raises -- a crash handler that crashes helps nobody.
    """
    log_path = None
    try:
        log_path = write_crash_log((exc, value, tb))
    except Exception:
        pass
    try:
        messagebox.showerror(
            APP_TITLE,
            _CRASH_MESSAGE.format(log=log_path or LAST_LOG),
            parent=root if root is not None else None,
        )
    except Exception:
        # No display / dialog failed: the log file (and stderr) is it.
        try:
            traceback.print_exception(exc, value, tb)
        except Exception:
            pass


# ------------------------------------------------------------------
# Game specs (pb.games is a parallel lane -- code against its contract)
# ------------------------------------------------------------------

def _fallback_spec(key):
    """A contract-shaped spec built from helptext, used only if the
    pb.games lane is missing or doesn't know this key."""
    text = GAMES_TEXT.get(key, {})
    return {
        "key": key,
        "name": text.get("name", key),
        "parts": [],
        "templates": [],
        "autodetect": [],
        "placeholder": key == "jak",
    }


def _load_specs():
    """All game specs, in display order. Defensive: a missing lane,
    a missing key, or a spec short an optional key degrades to the
    helptext fallback instead of crashing the home screen."""
    specs = []
    by_key = {}
    try:
        from .games import all_specs  # type: ignore
    except Exception:
        try:
            from pb.games import all_specs  # type: ignore
        except Exception:
            all_specs = None
    if all_specs is not None:
        try:
            for spec in all_specs() or []:
                if isinstance(spec, dict) and spec.get("key"):
                    by_key[spec["key"]] = spec
        except Exception:
            by_key = {}
    # Second chance, per key: if the bulk load failed (or skipped a
    # game), fetch that game's spec on its own. One broken game
    # module must not silently empty EVERY game's file steps -- the
    # empty fallback below has no parts, and a wizard built on it is
    # a dead end with no folder pickers (the v0.1.0 exe shipped
    # exactly that, because the game modules never made it into the
    # frozen bundle).
    get_spec = None
    try:
        from .games import get_spec as _gs  # type: ignore
        get_spec = _gs
    except Exception:
        try:
            from pb.games import get_spec as _gs  # type: ignore
            get_spec = _gs
        except Exception:
            get_spec = None
    if get_spec is not None:
        for key in GAME_ORDER:
            if key in by_key:
                continue
            try:
                spec = get_spec(key)
            except Exception:
                spec = None
            if isinstance(spec, dict) and spec.get("key"):
                by_key[spec["key"]] = spec
    for key in GAME_ORDER:
        spec = by_key.get(key) or _fallback_spec(key)
        # Fill any optional contract key the lane left out.
        merged = _fallback_spec(key)
        merged.update(spec)
        merged["key"] = key
        specs.append(merged)
    return specs


def _spec_is_placeholder(spec):
    return bool(spec.get("placeholder")) or spec.get("key") == "jak"


# ------------------------------------------------------------------
# The app
# ------------------------------------------------------------------

class PortsBuilderApp:
    """The Ports Builder shell. Owns the root window, the header,
    and swapping between home / help / wizard views."""

    def __init__(self, root):
        self.root = root
        self.settings = load_settings()
        scale = self.settings.get("text_scale", 1.0)
        try:
            scale = float(scale)
        except (TypeError, ValueError):
            scale = 1.0
        if scale not in _theme.TEXT_SCALES:
            scale = 1.0
        self.settings["text_scale"] = scale

        apply_theme(root, scale=scale)
        try:
            _theme.enable_dpi_awareness(root)
        except Exception:
            pass

        root.title("%s %s" % (APP_TITLE, VERSION))
        root.geometry("980x640")
        root.minsize(880, 600)
        root.configure(background=COLORS["bg"])

        # Window icon -- guarded: a missing/unreadable icon is cosmetic.
        self._icon_img = None
        try:
            self._icon_img = tk.PhotoImage(file=resource_path("assets", "icon.png"))
            root.iconphoto(True, self._icon_img)
        except Exception:
            self._icon_img = None

        # Unexpected exceptions anywhere in Tk callbacks land here:
        # plain-English dialog + traceback to the log file, never a
        # raw traceback window.
        root.report_callback_exception = self._on_callback_exception

        self.fonts = get_fonts()
        self._specs = _load_specs()
        self._wizard = None
        self._current_game = None

        self._build_header()
        self._content = ttk.Frame(root)
        self._content.pack(fill="both", expand=True)
        self._home_frame = None
        self._help_frame = None
        self._wizard_host = None
        self.show_home()

    # --------------------------------------------------------------
    # Crash hook
    # --------------------------------------------------------------

    def _on_callback_exception(self, exc, value, tb):
        handle_unexpected_exception(exc, value, tb, root=self.root)

    # --------------------------------------------------------------
    # Header
    # --------------------------------------------------------------

    def _build_header(self):
        header = ttk.Frame(self.root, padding=(_theme.PAD_XL, _theme.PAD_L,
                                              _theme.PAD_XL, _theme.PAD_M))
        header.pack(fill="x")

        # Wordmark image if it loads, styled text if it doesn't.
        self._wordmark_img = None
        wordmark_ok = False
        try:
            self._wordmark_img = tk.PhotoImage(
                file=resource_path("assets", "wordmark.png"))
            lbl = tk.Label(header, image=self._wordmark_img,
                           background=COLORS["bg"], borderwidth=0)
            lbl.pack(side="left", anchor="w")
            wordmark_ok = True
        except Exception:
            self._wordmark_img = None
        if not wordmark_ok:
            left = ttk.Frame(header)
            left.pack(side="left", anchor="w")
            ttk.Label(left, text=APP_TITLE, style="Title.TLabel").pack(anchor="w")
            ttk.Label(left, text=APP_SUBTITLE, style="Muted.TLabel").pack(anchor="w")

        buttons = ttk.Frame(header)
        buttons.pack(side="right", anchor="n")
        help_btn = ttk.Button(buttons, text="Help", command=self.show_help)
        help_btn.pack(side="left", padx=(0, _theme.PAD_S))
        add_tooltip(help_btn,
                    "Open the Help view -- every step explained in plain "
                    "English, including where your games live and how to "
                    "install the finished package with FBI.")
        settings_btn = ttk.Button(buttons, text="Settings",
                                  command=self.open_settings)
        settings_btn.pack(side="left")
        add_tooltip(settings_btn,
                    "App settings: text size, the default folder finished "
                    "packages are saved to, and whether files are checked "
                    "again after copying.")

        ttk.Separator(self.root, orient="horizontal").pack(fill="x")

    # --------------------------------------------------------------
    # View swapping
    # --------------------------------------------------------------

    def _clear_content(self):
        for child in self._content.winfo_children():
            child.destroy()
        self._home_frame = None
        self._help_frame = None
        self._wizard_host = None
        self._wizard = None

    # --------------------------------------------------------------
    # Home view
    # --------------------------------------------------------------

    def show_home(self):
        self._clear_content()
        self._current_game = None
        frame = ttk.Frame(self._content,
                          padding=(_theme.PAD_XL, _theme.PAD_L,
                                   _theme.PAD_XL, _theme.PAD_L))
        frame.pack(fill="both", expand=True)
        self._home_frame = frame

        ttk.Label(frame, text=APP_INTRO, style="Body.TLabel",
                  wraplength=900, justify="left").pack(anchor="w")
        ttk.Label(frame, text=HOME_PICK_GAME, style="H1.TLabel").pack(
            anchor="w", pady=(_theme.PAD_XL, _theme.PAD_M))

        # Cards: a row when the window is wide enough at construction,
        # stacked otherwise. (The min size is 880 wide, so the row is
        # the normal case; the stack keeps a narrow window usable.)
        try:
            wide = self.root.winfo_width() >= 900 or \
                self.root.winfo_screenwidth() >= 1100
        except tk.TclError:
            wide = True
        cards = ttk.Frame(frame)
        cards.pack(fill="x")
        if wide:
            for col in range(len(self._specs)):
                cards.columnconfigure(col, weight=1, uniform="gamecards")

        for idx, spec in enumerate(self._specs):
            key = spec["key"]
            text = GAMES_TEXT.get(key, {})
            name = spec.get("name") or text.get("name", key)
            tagline = text.get("tagline", "")
            placeholder = _spec_is_placeholder(spec)
            tip = (WIZARD_TEXT.get("game_folder_%s" % key, {}) or {}).get("tooltip")
            if placeholder:
                card = GameCard(
                    cards, title=name, tagline=tagline, game=key,
                    status="In development", status_kind="disabled",
                    disabled=True, badge="In development",
                    tip=tip or "This port is still in development -- "
                               "there is nothing to build yet.")
            else:
                card = GameCard(
                    cards, title=name, tagline=tagline, game=key,
                    status="Ready", status_kind="ok",
                    on_click=lambda k=key: self.open_wizard(k),
                    tip=tip or ("Build %s for your New 3DS from your own "
                                "copy of the game." % name))
            if wide:
                card.grid(row=0, column=idx, sticky="nsew",
                          padx=(_theme.PAD_S if idx else 0, _theme.PAD_S))
            else:
                card.pack(fill="x", pady=(_theme.PAD_XS, _theme.PAD_S))

        footer = ttk.Frame(frame)
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, text=HOME_FOOTNOTE, style="Small.TLabel",
                  wraplength=900, justify="left").pack(anchor="w")
        ttk.Label(footer, text="%s %s" % (APP_NAME, VERSION),
                  style="Small.TLabel").pack(anchor="w",
                                             pady=(_theme.PAD_XS, 0))

    # --------------------------------------------------------------
    # Wizard hosting
    # --------------------------------------------------------------

    def open_wizard(self, key):
        spec = next((s for s in self._specs if s["key"] == key), None)
        if spec is None:
            try:
                from .games import get_spec  # type: ignore
                spec = get_spec(key)
            except Exception:
                spec = None
        if not spec:
            spec = _fallback_spec(key)
        if _spec_is_placeholder(spec):
            return  # the Jak card is disabled; a click here is a no-op

        # The shell records which game was opened; the wizard itself
        # saves the per-game paths into settings["paths"].
        self.settings["last_game"] = key
        save_settings(self.settings)
        self._current_game = key

        self._clear_content()
        host = ttk.Frame(self._content)
        host.pack(fill="both", expand=True)
        self._wizard_host = host

        GameWizard = None
        try:
            from .wizard import GameWizard as _GW  # type: ignore
            GameWizard = _GW
        except Exception:
            try:
                from pb.wizard import GameWizard as _GW  # type: ignore
                GameWizard = _GW
            except Exception:
                GameWizard = None

        if GameWizard is None:
            self._show_wizard_unavailable(host, spec)
            return
        self._wizard = GameWizard(host, spec, self.settings,
                                  on_finish=self._wizard_finished)
        try:
            self._wizard.pack(fill="both", expand=True)
        except Exception:
            pass

    def _show_wizard_unavailable(self, host, spec):
        """Fallback panel if the wizard lane hasn't landed -- the home
        screen and Help must still work, and the user gets plain
        English plus a way back, not a crash."""
        frame = ttk.Frame(host, padding=_theme.PAD_XL)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=spec.get("name", ""), style="H1.TLabel").pack(anchor="w")
        ttk.Label(
            frame, style="Body.TLabel", wraplength=760, justify="left",
            text="The build screens for this game are not in this copy "
                 "of Ports Builder yet. Nothing was copied or changed. "
                 "Please use a newer copy of the app.").pack(
                     anchor="w", pady=(_theme.PAD_M, _theme.PAD_L))
        back = ttk.Button(frame, text="Back", command=self.show_home)
        back.pack(anchor="w")
        add_tooltip(back, (WIZARD_TEXT.get("back", {}) or {}).get(
            "tooltip", "Back to the game picker."))

    def _wizard_finished(self, *args):
        """Wizard is done (finished or backed out): persist last_game
        and return home. The wizard saves paths itself."""
        if self._current_game:
            self.settings["last_game"] = self._current_game
        # Re-read what the wizard saved (paths etc.) so the shell's
        # copy doesn't clobber it, then stamp last_game on top.
        fresh = load_settings()
        if self._current_game:
            fresh["last_game"] = self._current_game
        self.settings = fresh
        save_settings(self.settings)
        self.show_home()

    # --------------------------------------------------------------
    # Help view
    # --------------------------------------------------------------

    def show_help(self):
        self._clear_content()
        frame = ttk.Frame(self._content,
                          padding=(_theme.PAD_XL, _theme.PAD_L,
                                   _theme.PAD_XL, _theme.PAD_L))
        frame.pack(fill="both", expand=True)
        self._help_frame = frame

        top = ttk.Frame(frame)
        top.pack(fill="x", pady=(0, _theme.PAD_M))
        back = ttk.Button(top, text="Back", command=self.show_home)
        back.pack(side="left")
        add_tooltip(back, "Back to the game picker.")
        ttk.Label(top, text="Help", style="H1.TLabel").pack(
            side="left", padx=(_theme.PAD_L, 0))

        body_wrap = ttk.Frame(frame)
        body_wrap.pack(fill="both", expand=True)
        text = tk.Text(body_wrap, wrap="word", relief="flat", borderwidth=0,
                       background=COLORS["bg"], foreground=COLORS["fg"],
                       font=self.fonts["body"], padx=_theme.PAD_L,
                       pady=_theme.PAD_M, highlightthickness=0,
                       insertbackground=COLORS["accent"])
        text.tag_configure("h1", font=self.fonts["h1"],
                           foreground=COLORS["accent"],
                           spacing1=_theme.PAD_XL, spacing3=_theme.PAD_S)
        text.tag_configure("body", font=self.fonts["body"],
                           foreground=COLORS["fg"], spacing3=_theme.PAD_M)
        scroll = ttk.Scrollbar(body_wrap, orient="vertical",
                               command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        for title, body in HELP_SECTIONS:
            rendered = body.replace("{version}", VERSION)
            text.insert("end", title + "\n", "h1")
            text.insert("end", rendered.strip() + "\n", "body")
        text.configure(state="disabled")

    # --------------------------------------------------------------
    # Settings dialog
    # --------------------------------------------------------------

    def open_settings(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("%s -- Settings" % APP_TITLE)
        dlg.configure(background=COLORS["bg"])
        dlg.transient(self.root)
        dlg.resizable(False, False)
        fonts = self.fonts

        outer = ttk.Frame(dlg, padding=_theme.PAD_XL)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="Settings", style="H1.TLabel").pack(
            anchor="w", pady=(0, _theme.PAD_M))

        # Text size ------------------------------------------------
        ttk.Label(outer, text="Text size", style="H2.TLabel").pack(anchor="w")
        scale_var = tk.DoubleVar(
            value=1.2 if float(self.settings.get("text_scale", 1.0)) >= 1.2
            else 1.0)
        for value, label in ((1.0, "Normal"), (1.2, "Large")):
            rb = ttk.Radiobutton(outer, text=label, value=value,
                                 variable=scale_var)
            rb.pack(anchor="w", padx=(_theme.PAD_L, 0))
            add_tooltip(rb, "Text size for the whole app. Changes apply "
                            "the next time you start Ports Builder.")
        ttk.Label(outer, text="Text size applies the next time you "
                              "start Ports Builder.",
                  style="Small.TLabel").pack(anchor="w",
                                             pady=(0, _theme.PAD_L))

        # Default output folder -------------------------------------
        ttk.Label(outer, text="Default output folder",
                  style="H2.TLabel").pack(anchor="w")
        out_var = tk.StringVar(
            value=os.path.expanduser(str(self.settings.get("out_dir", ""))))
        row = ttk.Frame(outer)
        row.pack(fill="x", pady=(_theme.PAD_XS, 0))
        entry = ttk.Entry(row, textvariable=out_var, width=52)
        entry.pack(side="left", fill="x", expand=True)
        add_tooltip(entry, "The folder finished packages are saved to "
                           "when you build to a folder on this PC.")

        def _browse():
            chosen = filedialog.askdirectory(
                parent=dlg, title="Choose the default output folder",
                initialdir=out_var.get() or None)
            if chosen:
                out_var.set(chosen)

        browse = ttk.Button(row, text="Browse...", command=_browse)
        browse.pack(side="left", padx=(_theme.PAD_S, 0))
        add_tooltip(browse, (WIZARD_TEXT.get("browse", {}) or {}).get(
            "tooltip", "Look through this PC's folders and pick one."))

        # Verify after copying ---------------------------------------
        verify_var = tk.BooleanVar(
            value=bool(self.settings.get("verify_after_copy", True)))
        verify = ttk.Checkbutton(
            outer, text="Verify after copying (recommended)",
            variable=verify_var)
        verify.pack(anchor="w", pady=(_theme.PAD_L, 0))
        add_tooltip(verify, (WIZARD_TEXT.get("verify_after_copying", {})
                             or {}).get(
            "tooltip",
            "Reads everything back after copying and checks it matches "
            "-- slower, but catches a bad SD card."))

        # Buttons -----------------------------------------------------
        btns = ttk.Frame(outer)
        btns.pack(fill="x", pady=(_theme.PAD_XL, 0))

        def _save():
            self.settings["text_scale"] = float(scale_var.get())
            self.settings["out_dir"] = out_var.get().strip() or \
                str(_settings_mod.DEFAULTS["out_dir"])
            self.settings["verify_after_copy"] = bool(verify_var.get())
            save_settings(self.settings)
            dlg.destroy()

        save_btn = ttk.Button(btns, text="Save", style="Accent.TButton",
                              command=_save)
        save_btn.pack(side="right")
        add_tooltip(save_btn, "Save these settings and close. Text size "
                              "applies on the next start.")
        cancel_btn = ttk.Button(btns, text="Cancel", command=dlg.destroy)
        cancel_btn.pack(side="right", padx=(0, _theme.PAD_S))
        add_tooltip(cancel_btn, "Close without saving any changes.")

        dlg.grab_set()
        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)
        entry.focus_set()


# ------------------------------------------------------------------
# Entry point helper (ports_builder.py stays thin by calling this)
# ------------------------------------------------------------------

def main():
    """Build the root, run the app, and route every unexpected
    exception through the plain-English crash policy."""
    root = tk.Tk()
    try:
        app = PortsBuilderApp(root)
    except Exception:
        handle_unexpected_exception(*sys.exc_info(), root=root)
        try:
            root.destroy()
        except Exception:
            pass
        return 1
    try:
        root.mainloop()
    except Exception:
        handle_unexpected_exception(*sys.exc_info(), root=root)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
