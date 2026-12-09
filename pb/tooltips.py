"""PORTS BUILDER -- hover tooltips.

Adapted directly from The Witness's wtooltip.py (same contract):

  * Shows after ~600 ms of hovering -- long enough that sweeping the
    mouse across the window doesn't flash notes at every control.
  * One or two short plain-English sentences. A tooltip is a nudge,
    not a manual.
  * Hides on leave, on click, and when the widget is destroyed.
  * NEVER crashes: hover help is decoration. If the widget died
    first, or Tk is mid-teardown, the tooltip quietly gives up.
  * Colours/fonts come from pb.theme, so a note always looks like
    it belongs to this window.

Import-safe headless: no Tk root is created at import.
Stdlib only. Python 3.12.
"""

import tkinter as tk

try:
    from . import theme as _theme
except ImportError:  # run as a loose module / script
    import theme as _theme  # type: ignore

TIP_BG = _theme.COLORS["panel_alt"]
TIP_FG = _theme.COLORS["fg"]
TIP_BORDER = _theme.COLORS["accent"]
TIP_FONT = _theme.get_fonts()["small"]
TIP_WRAP = 320          # px: short lines, no wide ribbons
TIP_DELAY_DEFAULT = 600  # ms


class Tooltip:
    """A small hover note attached to one widget."""

    def __init__(self, widget, text, delay_ms=TIP_DELAY_DEFAULT):
        self.widget = widget
        self.text = text or ""
        self.delay_ms = int(delay_ms)
        self._after_id = None
        self._tip = None
        # add="+" keeps any binding the widget already had.
        try:
            widget.bind("<Enter>", self._on_enter, add="+")
            widget.bind("<Leave>", self._on_leave, add="+")
            widget.bind("<ButtonPress>", self._on_press, add="+")
            widget.bind("<Destroy>", self._on_destroy, add="+")
        except tk.TclError:
            pass

    # -- events ------------------------------------------------------
    def _on_enter(self, _event=None):
        self._schedule()

    def _on_leave(self, _event=None):
        self.hide()

    def _on_press(self, _event=None):
        self.hide()

    def _on_destroy(self, _event=None):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        self._tip = None

    # -- show / hide ---------------------------------------------------
    def _schedule(self):
        self._cancel_timer()
        if not self.text:
            return
        try:
            self._after_id = self.widget.after(self.delay_ms, self._show)
        except tk.TclError:
            self._after_id = None

    def _cancel_timer(self):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self):
        self._after_id = None
        if self._tip is not None or not self.text:
            return
        try:
            if not self.widget.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.configure(background=TIP_BORDER)
            label = tk.Label(tip, text=self.text, background=TIP_BG,
                             foreground=TIP_FG, font=TIP_FONT,
                             justify="left", wraplength=TIP_WRAP,
                             padx=8, pady=5)
            label.pack(padx=1, pady=1)
            x = self.widget.winfo_rootx()
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
            tip.wm_geometry("+%d+%d" % (x, y))
            self._tip = tip
        except tk.TclError:
            self._tip = None

    def hide(self):
        """Hide now. Safe any time, any number of times, even after
        the widget has been destroyed."""
        self._cancel_timer()
        tip, self._tip = self._tip, None
        if tip is not None:
            try:
                tip.destroy()
            except tk.TclError:
                pass

    destroy = hide


def add_tooltip(widget, text, delay_ms=TIP_DELAY_DEFAULT):
    """Attach a tooltip to `widget` and return the Tooltip object.
    Empty/None text returns None (no tooltip, no fuss)."""
    if widget is None or not text:
        return None
    try:
        return Tooltip(widget, text, delay_ms=delay_ms)
    except Exception:
        return None


# Witness-compatible alias.
attach = add_tooltip
