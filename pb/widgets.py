"""PORTS BUILDER -- reusable themed widgets.

Built on pb.theme (tokens + ttk styles) and pb.tooltips. Every
status in this module is shown as GLYPH + WORD in a colour -- never
colour alone (The Witness rule).

Widgets:
    GameCard      big clickable game-picker card (accent stripe,
                  title, tagline, status line, disabled state)
    PathPicker    label + entry + Browse + status line (file/folder)
    StepSidebar   vertical step list (todo / current / done / error)
    ProgressPane  determinate bar + % + current action + log area
    StatusPill    small glyph+word pill (ok / warn / error / info)

Every widget accepts tip= and wires pb.tooltips.add_tooltip.
Import-safe headless: no Tk root is created at import.
Stdlib only. Python 3.12.

Run directly (`python -m pb.widgets` or `python pb/widgets.py`) for
the visual demo / screenshot smoke window.
"""

import tkinter as tk
from tkinter import filedialog, ttk

try:
    from . import theme as _theme
    from .tooltips import add_tooltip
except ImportError:  # run as a loose module / script
    import theme as _theme  # type: ignore
    from tooltips import add_tooltip  # type: ignore

C = _theme.COLORS

# Pill fill colours: deepened solid fills carrying white text at
# >= 4.5:1 (the Witness STATE_TABLE approach), not the bright text
# tokens -- bright-on-bright pills would be illegible.
_PILL = {
    "ok": ("●", "#247346", "#FFFFFF"),
    "warn": ("◆", "#94650F", "#FFFFFF"),
    "error": ("■", "#B02318", "#FFFFFF"),
    "info": ("●", "#2E6DA4", "#FFFFFF"),
    "neutral": ("○", "#4A484F", "#FFFFFF"),
    "idle": ("○", "#4A484F", "#FFFFFF"),
    "disabled": ("□", "#4A484F", "#FFFFFF"),
}
_STATUS_FG = {"ok": C["ok"], "warn": C["warn"], "error": C["err"],
              "info": C["info"], "neutral": C["muted"],
              "idle": C["muted"], "disabled": C["muted"],
              "working": C["ok"], "loading": C["info"]}


def _status_parts(kind, text=None):
    """(glyph, word, fg) for a status kind, Witness-style."""
    glyph, word, _token = _theme.STATUS_KINDS.get(
        kind, _theme.STATUS_KINDS["info"])
    return glyph, (text if text is not None else word), _STATUS_FG.get(kind, C["info"])


def _bind_recursive(widget, sequence, func, add="+"):
    try:
        widget.bind(sequence, func, add=add)
    except tk.TclError:
        return
    for child in widget.winfo_children():
        _bind_recursive(child, sequence, func, add=add)


# ================================================================ StatusPill

class StatusPill(tk.Label):
    """Small pill: glyph + word on a solid, contrast-checked fill."""

    def __init__(self, master, kind="info", text=None, tip=None, **kw):
        glyph, word, bg, fg = self._parts(kind, text)
        fonts = _theme.get_fonts()
        super().__init__(master, text="%s %s" % (glyph, word),
                         background=bg, foreground=fg,
                         font=fonts["small_bold"], padx=8, pady=2, **kw)
        self._kind = kind
        if tip:
            add_tooltip(self, tip)

    @staticmethod
    def _parts(kind, text):
        glyph, bg, fg = _PILL.get(kind, _PILL["info"])
        default_word = {"ok": "OK", "warn": "Warning", "error": "Error",
                        "info": "Info", "neutral": "—", "idle": "Idle",
                        "disabled": "Unavailable"}.get(kind, "Info")
        return glyph, (text if text is not None else default_word), bg, fg

    def set_status(self, kind, text=None):
        glyph, word, bg, fg = self._parts(kind, text)
        self._kind = kind
        try:
            self.configure(text="%s %s" % (glyph, word), background=bg,
                           foreground=fg)
        except tk.TclError:
            pass


# ================================================================ GameCard

class GameCard(ttk.Frame):
    """Big clickable card for the game picker.

    Layout: [accent stripe] Title / tagline / ● status line.
    Disabled state (e.g. Jak): dimmed text, muted stripe, an
    "In development" badge, no hover highlight, clicks ignored.
    """

    def __init__(self, master, title, tagline="", status="Not started",
                 status_kind="idle", accent=None, game=None,
                 on_click=None, disabled=False, badge=None,
                 tip=None, **kw):
        kw.setdefault("style", "Card.TFrame")
        kw.setdefault("padding", _theme.PAD_CARD)
        super().__init__(master, **kw)
        self._on_click = on_click
        self._disabled = bool(disabled)
        if game and accent is None:
            accent = _theme.GAME_ACCENTS.get(game)
        self._accent = accent or C["accent"]
        fonts = _theme.get_fonts()
        panel = C["panel"]

        self._stripe = tk.Frame(self, width=6,
                                background=C["disabled_fg"] if self._disabled else self._accent)
        self._stripe.pack(side="left", fill="y", padx=(0, _theme.PAD_L))
        self._stripe.pack_propagate(False)

        body = tk.Frame(self, background=panel)
        body.pack(side="left", fill="both", expand=True)
        self._body = body

        title_fg = C["disabled_fg"] if self._disabled else C["fg"]
        self._title_lbl = tk.Label(body, text=title, background=panel,
                                   foreground=title_fg, font=fonts["h1"],
                                   anchor="w")
        self._title_lbl.pack(fill="x")
        self._tag_lbl = tk.Label(body, text=tagline, background=panel,
                                 foreground=C["disabled_fg"] if self._disabled else C["muted"],
                                 font=fonts["body"], anchor="w", wraplength=520,
                                 justify="left")
        if tagline:
            self._tag_lbl.pack(fill="x", pady=(2, 0))

        def _rewrap(event, lbl=self._tag_lbl, title=self._title_lbl):
            # Wrap the tagline to the card's real width (a fixed 520 px
            # wraplength clipped mid-word in a 3-across card row). The
            # title wraps too — "Star Wars Jedi Knight: Jedi Academy"
            # overflows a card-width line at H1 size.
            if event.width > 40:
                lbl.configure(wraplength=event.width - 4)
                title.configure(wraplength=event.width - 4)
        body.bind("<Configure>", _rewrap)

        row = tk.Frame(body, background=panel)
        row.pack(fill="x", pady=(6, 0))
        self._status_lbl = tk.Label(row, background=panel, font=fonts["small_bold"],
                                    anchor="w")
        self._status_lbl.pack(side="left")
        self._badge = None
        badge_text = badge or ("In development" if self._disabled else None)
        if badge_text:
            self._badge = tk.Label(row, text=badge_text, background=C["panel_alt"],
                                   foreground=C["muted"], font=fonts["small_bold"],
                                   padx=8, pady=2)
            self._badge.pack(side="right")
        self.set_status(status, status_kind)
        if self._disabled:
            self.set_status(status if status != "Not started" else "In development",
                            "disabled")

        self._hover_widgets = [self, body, self._title_lbl, self._tag_lbl,
                               row, self._status_lbl]
        _bind_recursive(self, "<Enter>", self._on_enter)
        _bind_recursive(self, "<Leave>", self._on_leave)
        _bind_recursive(self, "<Button-1>", self._on_press)
        self.configure(cursor="arrow" if self._disabled else "hand2")
        if tip:
            add_tooltip(self, tip)

    # -- behaviour -----------------------------------------------------
    def _set_bg(self, colour):
        for w in (self._body, self._title_lbl, self._tag_lbl, self._status_lbl):
            try:
                w.configure(background=colour)
            except tk.TclError:
                pass
        try:
            self._body.master.configure()  # no-op keepalive for ttk frame
        except tk.TclError:
            pass

    def _on_enter(self, _event=None):
        if self._disabled:
            return
        try:
            self.configure(style="CardHover.TFrame")
        except tk.TclError:
            pass
        self._set_bg(C["panel_alt"])

    def _on_leave(self, _event=None):
        if self._disabled:
            return
        try:
            self.configure(style="Card.TFrame")
        except tk.TclError:
            pass
        self._set_bg(C["panel"])

    def _on_press(self, _event=None):
        if self._disabled or self._on_click is None:
            return
        self._on_click()

    # -- public API ------------------------------------------------------
    def set_status(self, text, kind="info"):
        glyph, word, fg = _status_parts(kind, text)
        if self._disabled:
            fg = C["disabled_fg"]
        try:
            self._status_lbl.configure(text="%s %s" % (glyph, word), foreground=fg)
        except tk.TclError:
            pass

    def set_disabled(self, disabled=True, badge="In development"):
        self._disabled = bool(disabled)
        try:
            self._stripe.configure(
                background=C["disabled_fg"] if disabled else self._accent)
            self._title_lbl.configure(
                foreground=C["disabled_fg"] if disabled else C["fg"])
            self.configure(cursor="arrow" if disabled else "hand2")
        except tk.TclError:
            pass
        if disabled:
            self.set_status(badge, "disabled")


# ================================================================ PathPicker

class PathPicker(ttk.Frame):
    """Label + entry + Browse button + small status line.

    mode="folder" (default) or mode="file" (pass filetypes=).
    The entry is a plain ttk.Entry: pasting a path works natively,
    and it stretches to fill the row width.
    """

    def __init__(self, master, label="Path", mode="folder", initial="",
                 filetypes=None, browse_title=None, on_change=None,
                 tip=None, browse_tip=None, **kw):
        super().__init__(master, **kw)
        if mode not in ("folder", "file"):
            raise ValueError("mode must be 'folder' or 'file'")
        self._mode = mode
        self._filetypes = filetypes
        self._browse_title = browse_title or ("Choose a folder" if mode == "folder"
                                              else "Choose a file")
        self._on_change = on_change
        self.var = tk.StringVar(value=initial or "")
        if self._on_change:
            self.var.trace_add("write", lambda *_a: self._on_change(self.get()))

        ttk.Label(self, text=label, style="H2.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, _theme.PAD_S))
        self.entry = ttk.Entry(self, textvariable=self.var)
        self.entry.grid(row=1, column=0, sticky="ew")
        self.browse_btn = ttk.Button(self, text="Browse…", command=self._browse)
        self.browse_btn.grid(row=1, column=1, padx=(_theme.PAD_S, 0))
        self.columnconfigure(0, weight=1)
        self._status = tk.Label(self, background=C["bg"], foreground=C["muted"],
                                font=_theme.get_fonts()["small"], anchor="w",
                                wraplength=640, justify="left")
        self._status.grid(row=2, column=0, columnspan=3, sticky="ew",
                          pady=(_theme.PAD_XS, 0))

        def _rewrap_status(event, lbl=self._status):
            # Long status lines (e.g. the autodetect message) must wrap
            # to the picker width instead of running off the window edge.
            if event.width > 40:
                lbl.configure(wraplength=event.width - 4)
        self.bind("<Configure>", _rewrap_status)
        if tip:
            add_tooltip(self.entry, tip)
        if browse_tip:
            add_tooltip(self.browse_btn, browse_tip)
        elif tip:
            add_tooltip(self.browse_btn, tip)

    def _browse(self):
        initial = self.get() or None
        if self._mode == "folder":
            chosen = filedialog.askdirectory(title=self._browse_title,
                                             initialdir=initial)
        else:
            chosen = filedialog.askopenfilename(
                title=self._browse_title, initialdir=None,
                initialfile=None, filetypes=self._filetypes or
                (("All files", "*.*"),))
        if chosen:
            self.set(chosen)

    def get(self):
        return self.var.get().strip()

    def set(self, value):
        self.var.set(value or "")

    def set_status(self, text, kind=None):
        """Small line under the entry. kind colours it (glyph+word if
        you pass a full status text; plain text is shown as-is)."""
        fg = C["muted"] if kind is None else _STATUS_FG.get(kind, C["muted"])
        try:
            self._status.configure(text=text or "", foreground=fg)
        except tk.TclError:
            pass


# ================================================================ StepSidebar

class StepSidebar(ttk.Frame):
    """Vertical step list. Each row: glyph + title, with the state
    word in small text under it -- state is never colour alone.

    steps: list of titles (str) or (id, title) pairs.
    """

    def __init__(self, master, steps, tip=None, **kw):
        super().__init__(master, **kw)
        self._rows = {}   # id -> {"glyph": Label, "title": Label, "word": Label}
        self._order = []
        fonts = _theme.get_fonts()
        for i, step in enumerate(steps):
            sid, title = step if isinstance(step, (tuple, list)) else (str(i), step)
            sid = str(sid)
            self._order.append(sid)
            row = tk.Frame(self, background=C["bg"])
            row.pack(fill="x", pady=(_theme.PAD_XS, _theme.PAD_XS))
            glyph = tk.Label(row, background=C["bg"], width=2, anchor="center",
                             font=fonts["body_bold"])
            glyph.pack(side="left", anchor="n")
            texts = tk.Frame(row, background=C["bg"])
            texts.pack(side="left", fill="x", expand=True)
            title_lbl = tk.Label(texts, text=title, background=C["bg"],
                                 anchor="w", font=fonts["body"])
            title_lbl.pack(fill="x")
            word_lbl = tk.Label(texts, background=C["bg"], anchor="w",
                                font=fonts["small"])
            word_lbl.pack(fill="x")
            self._rows[sid] = {"glyph": glyph, "title": title_lbl, "word": word_lbl}
            self.set_state(sid, "todo")
        if tip:
            add_tooltip(self, tip)

    def set_state(self, step_id, state):
        row = self._rows.get(str(step_id))
        if row is None:
            return
        glyph, word, token = _theme.STEP_STATES.get(
            state, _theme.STEP_STATES["todo"])
        colour = C[token]
        fonts = _theme.get_fonts()
        try:
            row["glyph"].configure(text=glyph, foreground=colour)
            row["title"].configure(
                foreground=C["fg"] if state in ("current", "error") else
                (C["ok"] if state == "done" else C["muted"]),
                font=fonts["body_bold"] if state == "current" else fonts["body"])
            row["word"].configure(text=word, foreground=colour)
        except tk.TclError:
            pass

    def set_current(self, step_id):
        """Mark step_id current; steps before it done, after it todo
        (error rows are left alone)."""
        sid = str(step_id)
        if sid not in self._rows:
            return
        idx = self._order.index(sid)
        for i, other in enumerate(self._order):
            if other == sid:
                self.set_state(other, "current")
            elif i < idx:
                # don't resurrect an errored step as done
                if self._rows[other]["word"].cget("text") != "Error":
                    self.set_state(other, "done")
            else:
                self.set_state(other, "todo")


# ================================================================ ProgressPane

class ProgressPane(ttk.Frame):
    """Determinate progress: bar + % label + current-action label,
    plus an optional small muted mono log area."""

    def __init__(self, master, show_log=True, log_height=5, tip=None, **kw):
        kw.setdefault("style", "Card.TFrame")
        kw.setdefault("padding", _theme.PAD_CARD)
        super().__init__(master, **kw)
        fonts = _theme.get_fonts()
        top = tk.Frame(self, background=C["panel"])
        top.pack(fill="x")
        self._action = tk.Label(top, text="Ready", background=C["panel"],
                                foreground=C["fg"], font=fonts["body_bold"],
                                anchor="w")
        self._action.pack(side="left", fill="x", expand=True)
        self._pct = tk.Label(top, text="0%", background=C["panel"],
                             foreground=C["muted"], font=fonts["body_bold"])
        self._pct.pack(side="right")
        self._var = tk.DoubleVar(value=0.0)
        self.bar = ttk.Progressbar(self, mode="determinate", maximum=100,
                                   variable=self._var)
        self.bar.pack(fill="x", pady=(_theme.PAD_S, 0))
        self._log = None
        if show_log:
            self._log = tk.Text(self, height=log_height, wrap="word",
                                background=C["feed_bg"], foreground=C["feed_fg"],
                                font=fonts["mono"], relief="flat", borderwidth=0,
                                highlightthickness=1,
                                highlightbackground=C["border"],
                                highlightcolor=C["accent"],
                                state="disabled", padx=6, pady=4)
            self._log.pack(fill="both", expand=True, pady=(_theme.PAD_S, 0))
        if tip:
            add_tooltip(self, tip)

    def set_progress(self, percent, action=None):
        pct = max(0.0, min(100.0, float(percent)))
        self._var.set(pct)
        try:
            self._pct.configure(text="%d%%" % round(pct))
            if action is not None:
                self._action.configure(text=action)
        except tk.TclError:
            pass

    def set_action(self, text):
        try:
            self._action.configure(text=text or "")
        except tk.TclError:
            pass

    def log(self, line):
        if self._log is None:
            return
        try:
            self._log.configure(state="normal")
            self._log.insert("end", str(line) + "\n")
            self._log.see("end")
            self._log.configure(state="disabled")
        except tk.TclError:
            pass

    def clear_log(self):
        if self._log is None:
            return
        try:
            self._log.configure(state="normal")
            self._log.delete("1.0", "end")
            self._log.configure(state="disabled")
        except tk.TclError:
            pass


__all__ = ["GameCard", "PathPicker", "StepSidebar", "ProgressPane",
           "StatusPill"]


# ================================================================ demo

if __name__ == "__main__":
    root = tk.Tk()
    root.title("Ports Builder — design system demo")
    root.geometry("860x640")
    root.minsize(720, 560)
    _theme.enable_dpi_awareness(root)
    _theme.apply_theme(root)

    clicked = tk.StringVar(value="Click a game card…")
    outer = ttk.Frame(root, padding=_theme.PAD_XL)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Ports Builder", style="Title.TLabel").pack(anchor="w")
    ttk.Label(outer, text="Pick a game to build for your New 3DS.",
              style="Muted.TLabel").pack(anchor="w", pady=(0, _theme.PAD_M))

    cards = ttk.Frame(outer)
    cards.pack(fill="x")
    GameCard(cards, title="Serious Sam", game="sam",
             tagline="The First & Second Encounter — one combined install, "
                     "pick the game in the built-in selector.",
             status="Ready to build", status_kind="ok",
             on_click=lambda: clicked.set("Serious Sam selected"),
             tip="Build Serious Sam (TFE + TSE) as one combined New 3DS install."
             ).pack(fill="x", pady=(_theme.PAD_XS, _theme.PAD_S))
    GameCard(cards, title="Jedi Knight", game="jk",
             tagline="Jedi Outcast & Jedi Academy — one build, one testing place.",
             status="Needs game files", status_kind="warn",
             on_click=lambda: clicked.set("Jedi Knight selected"),
             tip="Build Star Wars Jedi Knight II / Academy for New 3DS."
             ).pack(fill="x", pady=(_theme.PAD_XS, _theme.PAD_S))
    GameCard(cards, title="Jak and Daxter", game="jak",
             tagline="The Precursor Legacy, via the OpenGOAL decompilation.",
             status="In development", status_kind="disabled", disabled=True,
             tip="Jak is still in development — this card is a placeholder."
             ).pack(fill="x", pady=(_theme.PAD_XS, _theme.PAD_S))
    ttk.Label(outer, textvariable=clicked, style="Small.TLabel").pack(
        anchor="w", pady=(0, _theme.PAD_M))

    middle = ttk.Frame(outer)
    middle.pack(fill="both", expand=True)
    sidebar = StepSidebar(middle, steps=[
        ("files", "Game files"), ("tools", "Build tools"),
        ("build", "Build"), ("install", "Install to SD card")],
        tip="The steps of a build, in order. The current step is marked as it runs.")
    sidebar.pack(side="left", fill="y", padx=(0, _theme.PAD_XL), anchor="n")
    sidebar.set_state("files", "done")
    sidebar.set_state("tools", "done")
    sidebar.set_state("build", "current")
    sidebar.set_state("install", "todo")

    right = ttk.Frame(middle)
    right.pack(side="left", fill="both", expand=True)
    picker = PathPicker(right, label="SD card", mode="folder",
                        tip="The top folder of your 3DS SD card — the one "
                            "with the 'Nintendo 3DS' folder in it.")
    picker.pack(fill="x")
    picker.set_status("● Looks like a 3DS SD card", kind="ok")
    pills = ttk.Frame(right)
    pills.pack(fill="x", pady=(_theme.PAD_M, 0))
    for kind, word in (("ok", "OK"), ("warn", "Warning"),
                       ("error", "Error"), ("info", "Info")):
        StatusPill(pills, kind=kind, text=word,
                   tip="Status: %s" % word).pack(side="left", padx=(0, _theme.PAD_S))
    progress = ProgressPane(right, tip="Build progress. The line under the "
                                       "bar is what the builder is doing now.")
    progress.pack(fill="both", expand=True, pady=(_theme.PAD_M, 0))
    progress.set_progress(62, action="Building — compiling the game…")
    progress.log("✓ Game files checked")
    progress.log("✓ Build tools ready")
    progress.log("● Compiling… (this is the long step)")

    root.mainloop()
