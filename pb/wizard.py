"""PORTS BUILDER -- the generic per-game build wizard.

One wizard class, driven entirely by a GameSpec dict, walks a single
game through four steps:

    1 Your files -> 2 Check -> 3 Build -> 4 Done

GameSpec contract (written by the games lane; this module only reads):

    SPEC = {
        "key":       str,                       # e.g. "sam"
        "name":      str,                       # e.g. "Serious Sam"
        "parts":     [{"manifest": <manifest id>, "required": bool,
                       "picker_label": str, "picker_tip": str}],
        "templates": {manifest_id: [(template_rel_path, dest_rel), ...]},
        "user_files": [{"from_part": manifest_id, "src": rel_path,
                        "kind": str, "text_key": helptext key,
                        "dests": [(dest_rel, manifest_id | None), ...]}],
        "autodetect": [candidate folders],
        "placeholder": bool,
    }

    "user_files" are files that ship with the user's own copy of the
    game (never bundled): the wizard looks for each one inside the
    folder of its "from_part", sanity-checks it (presence and shape
    only -- a settings file is never hash-compared), and copies it to
    each destination whose part tag is None or part of the build.

All user-visible words come from pb.helptext (WIZARD_TEXT, GAMES_TEXT,
AUTODETECT_TEXT, ERROR_TEXT) -- see FALLBACK_TEXT below for the handful
of strings helptext does not (yet) carry; they are listed in one place
so the text lane can lift them into helptext later.

Threading rule (the patch-builder pattern): every long job runs in a
worker thread that only puts events on a queue; a Tk after() pump is
the only thing that touches widgets. Workers never touch Tk.

Stdlib only. Python 3.12.
"""

import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, ttk

try:  # package import (python -m pb.wizard, or the app)
    from . import theme as _theme
    from .helptext import AUTODETECT_TEXT, ERROR_TEXT, GAMES_TEXT, WIZARD_TEXT
    from .manifests import load_manifest
    from .output import (OutputError, assemble, copy_to_sd, make_zip,
                         plan_copies, verify_tree)
    from .cia import CiaError, assemble_cia_to_file
    from .pins import payload_path, pin_for, verify_payload
    from .settings import save_settings
    from .tooltips import add_tooltip
    from .validate import (check_settings_file, find_file, find_root,
                           validate_part)
    from .widgets import PathPicker, ProgressPane, StatusPill, StepSidebar
except ImportError:  # loose script (python pb/wizard.py)
    import theme as _theme  # type: ignore
    from helptext import AUTODETECT_TEXT, ERROR_TEXT, GAMES_TEXT, WIZARD_TEXT  # type: ignore
    from manifests import load_manifest  # type: ignore
    from output import (OutputError, assemble, copy_to_sd, make_zip,  # type: ignore
                        plan_copies, verify_tree)
    from cia import CiaError, assemble_cia_to_file  # type: ignore
    from pins import payload_path, pin_for, verify_payload  # type: ignore
    from settings import save_settings  # type: ignore
    from tooltips import add_tooltip  # type: ignore
    from validate import (check_settings_file, find_file, find_root,  # type: ignore
                          validate_part)
    from widgets import PathPicker, ProgressPane, StatusPill, StepSidebar  # type: ignore

C = _theme.COLORS
_PAD = _theme.PAD_M
_PAD_L = _theme.PAD_L
_PAD_XL = _theme.PAD_XL

# ---------------------------------------------------------------------------
# Strings helptext does not carry yet (reported to the text lane; every
# fallback string the wizard uses lives here and ONLY here).
# ---------------------------------------------------------------------------
FALLBACK_TEXT = {
    "step_files": "Your files",
    "step_check": "Check",
    "step_build": "Build",
    "step_done": "Done",
    "required_suffix": " (required)",
    "skip_part": "Skip — I don't have this game",
    "skip_part_tip": "Tick this if you do not own this part of the game. "
                     "The builder will leave it out of the package.",
    "check_again": "Check again",
    "all_ok": "✓ All {found} files OK",
    "problems": "{count} problems",
    "ok_count_line": "✓ {found} of {needed} files checked and OK — the ones "
                     "that passed are not listed, to keep this short.",
    "skipped_line": "Skipped — you said you do not have this part.",
    "not_checked": "Not checked yet.",
    "check_failed_action": "Some files did not check out — the problems "
                           "are listed below.",
    "output_here": "Your package is here: {path}",
    "cia_check_doing": "checking the port files that come with Ports Builder",
    "build_doing": "building your package",
    "check_doing": "checking your files",
    "user_file_ok_line": "Taken from your own copy: {path}",
    "user_file_missing": "Not found: {src} inside the folder you picked "
                         "for {part}. This settings file is part of your "
                         "own copy of the game, so the builder takes it "
                         "from there rather than bundling it. Check that "
                         "the folder is a complete install of the game "
                         "(the file sits in its Controls subfolder), "
                         "then check again.",
    "user_file_no_part": "Could not be checked, because the folder it "
                         "comes from did not check out. Fix that folder "
                         "first, then check again.",
    "files_missing": "Before the check can run, pick the folder for: "
                     "{parts}. Use the Browse... button next to each "
                     "one and point it at the folder that game is "
                     "installed in. If the game is not installed on "
                     "this PC, press Back to pick a different game.",
    "back_home_tip": "Back to the game picker, to choose a different game.",
    "no_parts_heading": "This copy of Ports Builder is missing something",
    "no_parts_body": "The file steps for {game} are not in this copy "
                     "of Ports Builder, so there is nothing to pick "
                     "here. Nothing was copied or changed, and your "
                     "game files are untouched. Please download Ports "
                     "Builder again and run the new copy.",
}

_STEP_IDS = ("files", "check", "build", "done")


def _wt(key):
    """A WIZARD_TEXT entry as a dict (some entries are plain strings)."""
    entry = WIZARD_TEXT.get(key) or {}
    return entry if isinstance(entry, dict) else {"label": entry}


def _expand(path):
    return os.path.expanduser(str(path or "")).strip()


# ===========================================================================
# The wizard
# ===========================================================================

class GameWizard(ttk.Frame):
    """The four-step build wizard for one game, driven by `spec`.

    __init__(parent, spec, settings, on_finish): `settings` is the
    app's settings dict (mutated in place and saved via
    pb.settings.save_settings); `on_finish()` returns to home.
    """

    def __init__(self, parent, spec, settings, on_finish):
        super().__init__(parent)
        self.spec = spec or {}
        self.settings = settings if isinstance(settings, dict) else {}
        if not isinstance(self.settings.get("paths"), dict):
            self.settings["paths"] = {}
        self.on_finish = on_finish
        self.key = str(self.spec.get("key") or "")
        self.game_name = str(self.spec.get("name")
                             or (GAMES_TEXT.get(self.key) or {}).get("name")
                             or self.key)
        self._busy = False
        self._queue = queue.Queue()
        self._pump_id = None
        self._step = 0
        self._check_passed = False
        self._check_dirty = True       # inputs changed since last check
        self._validated = []           # [(manifest, root)] that passed
        self._user_files = []          # user-supplied file check results
        self._output_location = ""
        self._output_open_target = ""
        self._broken = False

        if self.spec.get("placeholder"):
            self._build_placeholder()
            return

        # Per-part runtime state, in spec order.
        self._parts = []
        for part_spec in self.spec.get("parts") or []:
            state = {
                "spec": part_spec,
                "manifest_id": str(part_spec.get("manifest") or ""),
                "required": bool(part_spec.get("required", True)),
                "manifest": None,
                "manifest_error": None,
                "picker": None,
                "skip_var": None,
                "skip_check": None,
                "report": None,
                "root": None,
            }
            try:
                state["manifest"] = load_manifest(state["manifest_id"])
            except Exception as exc:  # surfaced on the Check step
                state["manifest_error"] = str(exc)
            self._parts.append(state)

        if not self._parts:
            # A non-placeholder game with no file steps means this
            # copy of the app is broken (in v0.1.0 the frozen .exe
            # shipped without the game modules, so EVERY game landed
            # here and the step rendered empty). Say so plainly, with
            # a way home -- never render a silent, empty step.
            self._broken = True
            self._build_broken()
            return

        self._build_chrome()
        self._build_step_files()
        self._build_step_check()
        self._build_step_build()
        self._build_step_done()
        self.show_step(0)

    # ------------------------------------------------------------------
    # Placeholder (Jak): no steps, just the in-development text.
    # ------------------------------------------------------------------
    def _build_placeholder(self):
        fonts = _theme.get_fonts()
        frame = ttk.Frame(self, padding=_PAD_XL)
        frame.pack(fill="both", expand=True)
        game_text = GAMES_TEXT.get(self.key) or {}
        ttk.Label(frame, text=game_text.get("name", self.game_name),
                  style="Title.TLabel").pack(anchor="w")
        tagline = game_text.get("tagline")
        if tagline:
            ttk.Label(frame, text=tagline, style="Muted.TLabel",
                      wraplength=640, justify="left").pack(
                          anchor="w", pady=(_PAD, 0))
        about = game_text.get("about")
        if about:
            lbl = tk.Label(frame, text=about, background=C["bg"],
                           foreground=C["fg"], font=fonts["body"],
                           wraplength=640, justify="left", anchor="w")
            lbl.pack(fill="x", pady=(_PAD, 0))
        btn = ttk.Button(frame, text=_wt("done_build_another")["label"],
                         command=self.on_finish)
        btn.pack(anchor="w", pady=(_PAD_XL, 0))
        add_tooltip(btn, _wt("done_build_another").get("tooltip"))

    def _build_broken(self):
        """Explained stand-in for a spec that arrived with no file
        steps: plain English about what is wrong, and a way home.
        This panel is a safety net -- with the game modules bundled
        correctly it is never reached."""
        fonts = _theme.get_fonts()
        frame = ttk.Frame(self, padding=_PAD_XL)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=FALLBACK_TEXT["no_parts_heading"],
                  style="Title.TLabel").pack(anchor="w")
        lbl = tk.Label(frame,
                       text=FALLBACK_TEXT["no_parts_body"].format(
                           game=self.game_name),
                       background=C["bg"], foreground=C["fg"],
                       font=fonts["body"], wraplength=640,
                       justify="left", anchor="w")
        lbl.pack(fill="x", pady=(_PAD, 0))
        btn = ttk.Button(frame, text=_wt("done_build_another")["label"],
                         command=self.on_finish)
        btn.pack(anchor="w", pady=(_PAD_XL, 0))
        add_tooltip(btn, _wt("done_build_another").get("tooltip"))

    # ------------------------------------------------------------------
    # Chrome: sidebar + content + nav buttons
    # ------------------------------------------------------------------
    def _build_chrome(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        side = ttk.Frame(self, padding=(_PAD_XL, _PAD_XL, _PAD, _PAD))
        side.grid(row=0, column=0, sticky="ns")
        steps_text = _wt("steps_heading")
        ttk.Label(side, text=steps_text.get("label", ""), style="H2.TLabel",
                  wraplength=180, justify="left").pack(anchor="w")
        self._sidebar = StepSidebar(
            side,
            steps=[("files", FALLBACK_TEXT["step_files"]),
                   ("check", FALLBACK_TEXT["step_check"]),
                   ("build", FALLBACK_TEXT["step_build"]),
                   ("done", FALLBACK_TEXT["step_done"])],
            tip=steps_text.get("tooltip"))
        self._sidebar.pack(anchor="w", pady=(_PAD, 0))
        side_expl = steps_text.get("explanation")
        if side_expl:
            ttk.Label(side, text=side_expl, style="Small.TLabel",
                      wraplength=180, justify="left").pack(
                          anchor="w", pady=(_PAD, 0))

        self._content = ttk.Frame(self, padding=_PAD_XL)
        self._content.grid(row=0, column=1, sticky="nsew")
        self._step_frames = {}

        nav = ttk.Frame(self, padding=(_PAD_XL, _PAD, _PAD_XL, _PAD_XL))
        nav.grid(row=1, column=0, columnspan=2, sticky="ew")
        self._build_btn = ttk.Button(
            nav, text=_wt("build")["label"], style="Accent.TButton",
            command=self._start_build)
        add_tooltip(self._build_btn, _wt("build").get("tooltip"))
        self._next_btn = ttk.Button(
            nav, text=_wt("next")["label"], style="Accent.TButton",
            command=self._go_next)
        add_tooltip(self._next_btn, _wt("next").get("tooltip"))
        self._back_btn = ttk.Button(
            nav, text=_wt("back")["label"], command=self._go_back)
        self._back_tip = add_tooltip(self._back_btn,
                                     _wt("back").get("tooltip"))
        # Bottom-right cluster: Back, then Next / Build.
        self._build_btn.pack(side="right")
        self._next_btn.pack(side="right", padx=(0, _PAD))
        self._back_btn.pack(side="right", padx=(0, _PAD))

    def _step_frame(self, step_id, heading_key=None, heading_text=None):
        frame = ttk.Frame(self._content)
        self._step_frames[step_id] = frame
        title = heading_text
        tip = None
        if heading_key:
            entry = _wt(heading_key)
            title = title or entry.get("label")
            tip = entry.get("tooltip")
            expl = entry.get("explanation")
        else:
            expl = None
        if title:
            lbl = ttk.Label(frame, text=title, style="H1.TLabel")
            lbl.pack(anchor="w")
            if tip:
                add_tooltip(lbl, tip)
        if expl:
            ttk.Label(frame, text=expl, style="Muted.TLabel",
                      wraplength=680, justify="left").pack(
                          anchor="w", pady=(_PAD, 0))
        return frame

    # ------------------------------------------------------------------
    # Step 1 -- Your files
    # ------------------------------------------------------------------
    def _build_step_files(self):
        frame = self._step_frame("files", heading_text="%s — %s" % (
            FALLBACK_TEXT["step_files"], self.game_name))
        intro = _wt("game_folder")
        if intro.get("explanation"):
            ttk.Label(frame, text=intro["explanation"], style="Muted.TLabel",
                      wraplength=680, justify="left").pack(
                          anchor="w", pady=(0, _PAD))
        # Pick-first: the folder pickers are the step's primary
        # content and render the moment it opens. Nothing is looked
        # for automatically -- detection lives behind the "Find it
        # for me" button under the pickers (see _find_it_for_me),
        # and only folders the user picked on an earlier run are
        # prefilled (see _prefill_remembered).
        for state in self._parts:
            part_spec = state["spec"]
            label = str(part_spec.get("picker_label") or state["manifest_id"])
            if state["required"]:
                label += FALLBACK_TEXT["required_suffix"]
            picker = PathPicker(
                frame, label=label, mode="folder",
                tip=part_spec.get("picker_tip") or intro.get("tooltip"),
                browse_title=_wt("browse").get("label"))
            picker.pack(fill="x", pady=(_PAD, 0))
            state["picker"] = picker
            picker.var.trace_add("write", lambda *_a: self._files_changed())
            if not state["required"]:
                var = tk.BooleanVar(value=False)
                chk = ttk.Checkbutton(
                    frame, text=FALLBACK_TEXT["skip_part"], variable=var,
                    command=lambda s=state: self._toggle_skip(s))
                chk.pack(anchor="w", pady=(_PAD, 0))
                add_tooltip(chk, FALLBACK_TEXT["skip_part_tip"])
                state["skip_var"] = var
                state["skip_check"] = chk
        # The on-demand assist, under the pickers: detection runs
        # only when this button is pressed, never on step entry.
        self._find_btn = ttk.Button(
            frame, text=AUTODETECT_TEXT["find_button"],
            command=self._find_it_for_me)
        add_tooltip(self._find_btn, AUTODETECT_TEXT["find_button_tip"])
        self._find_btn.pack(anchor="w", pady=(_PAD, 0))
        # The find-it note (found / could-not-find) lives under the
        # button. It stays empty until the user presses the button.
        self._autodetect_lbl = ttk.Label(frame, text="", style="Small.TLabel",
                                         wraplength=680, justify="left")
        self._autodetect_lbl.pack(anchor="w", pady=(0, _PAD))

    def _toggle_skip(self, state):
        skipped = bool(state["skip_var"].get())
        picker = state["picker"]
        if picker is not None:
            widget_state = ["disabled"] if skipped else ["!disabled"]
            try:
                picker.entry.state(widget_state)
                picker.browse_btn.state(widget_state)
            except tk.TclError:
                pass
            if skipped:
                picker.set_status(FALLBACK_TEXT["skipped_line"])
        self._files_changed()

    def _files_changed(self):
        self._check_dirty = True
        self._check_passed = False

    def _part_skipped(self, state):
        return (not state["required"] and state["skip_var"] is not None
                and bool(state["skip_var"].get()))

    def _remembered_path(self, state):
        return self.settings["paths"].get(
            "%s:%s" % (self.key, state["manifest_id"])) or ""

    def _prefill_remembered(self):
        """Prefill pickers from the user's OWN earlier picks only.

        This runs on step entry. A remembered folder is not a
        detection -- it is what the user picked last time -- so it
        may be restored silently. Spec autodetect candidates are
        NEVER consulted here; looking for an install happens only
        when the user presses Find it for me (_find_it_for_me).
        The find-it note is left empty: nothing has been looked
        for yet, so there is nothing to report.
        """
        for state in self._parts:
            if self._part_skipped(state):
                continue
            picker = state["picker"]
            if picker is None or picker.get():
                continue
            remembered = self._remembered_path(state)
            if not remembered:
                continue
            found = None
            if state["manifest"] is not None:
                try:
                    found = find_root(state["manifest"],
                                      _expand(remembered))
                except Exception:
                    found = None
            picker.set(found or remembered)

    def _find_it_for_me(self):
        """The on-demand assist behind the Find it for me button.

        Looks through the spec's autodetect candidates (the usual
        install places) and fills any EMPTY picker it can. Pickers
        the user already filled are their own picks and are never
        overwritten. Success shows the found-it note; finding
        nothing shows the friendly could-not-find note, which
        points back at the Browse buttons above.
        """
        found_any = False
        any_empty = False
        for state in self._parts:
            if self._part_skipped(state):
                continue
            picker = state["picker"]
            if picker is None or picker.get():
                continue
            any_empty = True
            manifest = state["manifest"]
            candidates = list(self.spec.get("autodetect") or [])
            remembered = self._remembered_path(state)
            if remembered:
                candidates.append(remembered)
            found = None
            if manifest is not None:
                for candidate in candidates:
                    try:
                        found = find_root(manifest, _expand(candidate))
                    except Exception:
                        found = None
                    if found:
                        break
            if found:
                picker.set(found)
                picker.set_status(
                    AUTODETECT_TEXT["found_one"].format(
                        game=self.game_name, path=found), kind="info")
                found_any = True
        if found_any:
            self._autodetect_lbl.configure(
                text=AUTODETECT_TEXT["found_checking"])
        elif any_empty:
            self._autodetect_lbl.configure(
                text=AUTODETECT_TEXT["nothing_found"])
        else:
            self._autodetect_lbl.configure(
                text=AUTODETECT_TEXT["already_picked"])

    # Backwards-compatible name: detection used to run on entry
    # under this name; it is now the button's handler and nothing
    # calls it automatically.
    _autodetect = _find_it_for_me

    def _save_paths(self):
        for state in self._parts:
            picker = state["picker"]
            if picker is not None:
                value = picker.get()
                if value:
                    self.settings["paths"][
                        "%s:%s" % (self.key, state["manifest_id"])] = value
        save_settings(self.settings)

    # ------------------------------------------------------------------
    # Step 2 -- Check
    # ------------------------------------------------------------------
    def _build_step_check(self):
        frame = self._step_frame("check", heading_key="check_my_files")
        self._check_progress = ProgressPane(
            frame, tip=_wt("check_my_files").get("tooltip"))
        self._check_progress.pack(fill="x", pady=(_PAD, 0))
        self._check_results = ttk.Frame(frame)
        self._check_results.pack(fill="both", expand=True, pady=(_PAD, 0))
        self._recheck_btn = ttk.Button(
            frame, text=FALLBACK_TEXT["check_again"],
            command=self._start_check)
        add_tooltip(self._recheck_btn, _wt("check_my_files").get("tooltip"))
        self._recheck_btn.pack(anchor="e", pady=(_PAD, 0))

    def _start_check(self):
        if self._busy:
            return
        jobs = []
        for state in self._parts:
            state["report"] = None
            state["root"] = None
            if self._part_skipped(state):
                continue
            picked = state["picker"].get() if state["picker"] else ""
            jobs.append((state, picked))
        self._validated = []
        self._user_files = []
        self._check_passed = False
        self._render_check_results()  # clears old results
        self._check_progress.clear_log()
        self._check_progress.set_progress(0, action=WIZARD_TEXT["check_running"])
        self._check_progress.log(WIZARD_TEXT["check_running"])
        self._set_busy(True)

        def work(push):
            results = []
            total = max(1, len(jobs))
            for index, (state, picked) in enumerate(jobs):
                manifest = state["manifest"]
                label = state["manifest_id"]
                if manifest is None:
                    results.append((state, None, {
                        "ok": False, "root": None, "found": 0, "needed": 0,
                        "items": [{"src": "", "status": "missing",
                                   "message": state["manifest_error"] or
                                   "The file list for this part could not be loaded.",
                                   "file": {}}]}))
                    continue

                def prog(frac, msg, _i=index, _label=label):
                    push(("progress", (_i + frac) / total,
                          "Checking %s — %s" % (_label, msg)))

                root = find_root(manifest, _expand(picked)) if picked else None
                if root is None:
                    anchors = manifest.get("anchor_files") or [""]
                    if picked and os.path.isdir(_expand(picked)):
                        message = ERROR_TEXT["wrong_folder"].format(
                            game=self.game_name, anchor=anchors[0])
                    elif picked:
                        message = ERROR_TEXT["game_folder_missing"].format(
                            path=picked)
                    else:
                        message = ERROR_TEXT["wrong_folder"].format(
                            game=self.game_name, anchor=anchors[0])
                    report = {"ok": False, "root": None, "found": 0,
                              "needed": len(manifest.get("files") or []),
                              "items": [{"src": anchors[0], "status": "missing",
                                         "message": message, "file": {}}]}
                else:
                    report = validate_part(manifest, root, progress=prog)
                results.append((state, root, report))
                push(("progress", (index + 1) / total,
                      "Checked %s." % label))
            # User-supplied files: taken from the user's own game
            # folder (never bundled), sanity-checked only.
            roots = {}
            labels = {}
            for state, root, report in results:
                roots[state["manifest_id"]] = (
                    root if report and report.get("ok") else None)
                labels[state["manifest_id"]] = str(
                    state["spec"].get("picker_label") or state["manifest_id"])
            user_results = []
            for entry in self.spec.get("user_files") or []:
                text = _wt(entry.get("text_key") or "")
                item = {
                    "label": text.get("label") or entry.get("src") or "",
                    "tip": text.get("tooltip"),
                    "src": entry.get("src") or "",
                    "dests": entry.get("dests") or [],
                    "abs": None,
                    "ok": False,
                    "message": "",
                }
                from_root = roots.get(entry.get("from_part"))
                if from_root is None:
                    item["message"] = FALLBACK_TEXT["user_file_no_part"]
                else:
                    found = find_file(from_root, item["src"])
                    if found is None:
                        item["message"] = FALLBACK_TEXT[
                            "user_file_missing"].format(
                                src=item["src"],
                                part=labels.get(entry.get("from_part"),
                                                entry.get("from_part")))
                    else:
                        ok, message = check_settings_file(
                            found, entry.get("kind") or "ctl")
                        item["abs"] = found
                        item["ok"] = ok
                        item["message"] = (
                            FALLBACK_TEXT["user_file_ok_line"].format(
                                path=found) if ok else message)
                user_results.append(item)
            return results, user_results

        self._run_worker(work, self._check_done, self._check_failed)

    def _check_done(self, outcome):
        results, user_results = outcome
        self._set_busy(False)
        self._check_dirty = False
        passed = True
        self._validated = []
        self._user_files = user_results
        for item in user_results:
            if not item["ok"]:
                passed = False
        for state, root, report in results:
            state["root"] = root
            state["report"] = report
            if report and report.get("ok"):
                self._validated.append((state["manifest"], root))
            elif state["required"]:
                passed = False
        # Skipped parts never block; non-skipped optional parts that ran
        # and failed DO block until fixed or skipped (they are not "ok
        # OR skipped").
        for state in self._parts:
            if self._part_skipped(state):
                continue
            report = state["report"]
            if not (report and report.get("ok")):
                passed = False
        self._check_passed = passed
        self._check_progress.set_progress(
            100, action=WIZARD_TEXT["check_ok"] if passed else
            FALLBACK_TEXT["check_failed_action"])
        self._render_check_results()
        if not passed:
            self._sidebar.set_state("check", "error")
        self._refresh_nav()

    def _check_failed(self, exc):
        self._set_busy(False)
        self._check_progress.set_progress(0, action="")
        self._sidebar.set_state("check", "error")
        messagebox.showerror(
            self.game_name,
            ERROR_TEXT["generic"].format(
                doing=FALLBACK_TEXT["check_doing"], detail=str(exc)))
        self._refresh_nav()

    def _render_check_results(self):
        for child in self._check_results.winfo_children():
            child.destroy()
        fonts = _theme.get_fonts()
        for state in self._parts:
            part_spec = state["spec"]
            label = str(part_spec.get("picker_label") or state["manifest_id"])
            row = ttk.Frame(self._check_results)
            row.pack(fill="x", pady=(_PAD, 0))
            ttk.Label(row, text=label, style="H2.TLabel").pack(side="left")
            if self._part_skipped(state):
                StatusPill(row, kind="neutral",
                           text="Skipped").pack(side="left", padx=(_PAD, 0))
                ttk.Label(self._check_results,
                          text=FALLBACK_TEXT["skipped_line"],
                          style="Small.TLabel").pack(anchor="w")
                continue
            report = state["report"]
            if report is None:
                StatusPill(row, kind="idle",
                           text=FALLBACK_TEXT["not_checked"]).pack(
                               side="left", padx=(_PAD, 0))
                continue
            problems = [i for i in report["items"] if i["status"] != "ok"]
            if report.get("ok"):
                StatusPill(row, kind="ok", text=FALLBACK_TEXT["all_ok"].format(
                    found=report["found"]).replace("✓ ", "")).pack(
                        side="left", padx=(_PAD, 0))
                ttk.Label(self._check_results,
                          text=FALLBACK_TEXT["ok_count_line"].format(
                              found=report["found"], needed=report["needed"]),
                          style="Small.TLabel").pack(anchor="w")
            else:
                StatusPill(row, kind="error",
                           text=FALLBACK_TEXT["problems"].format(
                               count=len(problems))).pack(
                                   side="left", padx=(_PAD, 0))
                box = ttk.Frame(self._check_results)
                box.pack(fill="x", pady=(_PAD, 0))
                text = tk.Text(box, height=min(6, max(2, len(problems))),
                               wrap="word", background=C["feed_bg"],
                               foreground=C["feed_fg"], font=fonts["small"],
                               relief="flat", borderwidth=0,
                               highlightthickness=1,
                               highlightbackground=C["border"],
                               state="disabled", padx=6, pady=4)
                scroll = ttk.Scrollbar(box, orient="vertical",
                                       command=text.yview)
                text.configure(yscrollcommand=scroll.set)
                text.pack(side="left", fill="x", expand=True)
                scroll.pack(side="right", fill="y")
                text.configure(state="normal")
                for item in problems:
                    text.insert("end", "■ %s\n" % item["message"])
                text.configure(state="disabled")
        for item in self._user_files:
            row = ttk.Frame(self._check_results)
            row.pack(fill="x", pady=(_PAD, 0))
            lbl = ttk.Label(row, text=item["label"], style="H2.TLabel")
            lbl.pack(side="left")
            if item.get("tip"):
                add_tooltip(lbl, item["tip"])
            if item["ok"]:
                StatusPill(row, kind="ok", text="OK").pack(
                    side="left", padx=(_PAD, 0))
            else:
                StatusPill(row, kind="error", text="Problem").pack(
                    side="left", padx=(_PAD, 0))
            ttk.Label(self._check_results, text=item["message"],
                      style="Small.TLabel", wraplength=680,
                      justify="left").pack(anchor="w")

    # ------------------------------------------------------------------
    # Step 3 -- Build
    # ------------------------------------------------------------------
    def _build_step_build(self):
        frame = self._step_frame("build", heading_key="output_heading")
        self._output_var = tk.StringVar(value="folder")
        options = (("folder", "output_folder"), ("zip", "output_zip"),
                   ("sd", "output_sd"))
        self._radio_buttons = []
        for value, text_key in options:
            entry = _wt(text_key)
            radio = ttk.Radiobutton(
                frame, text=entry.get("label", value), value=value,
                variable=self._output_var, command=self._output_mode_changed)
            radio.pack(anchor="w", pady=(_PAD, 0))
            add_tooltip(radio, entry.get("tooltip"))
            self._radio_buttons.append(radio)
            if entry.get("description"):
                ttk.Label(frame, text=entry["description"],
                          style="Small.TLabel", wraplength=680,
                          justify="left").pack(anchor="w", padx=(24, 0))
        out_entry = _wt("output_folder_picker")
        self._out_picker = PathPicker(
            frame, label=out_entry.get("label", "Output folder"),
            mode="folder", initial=_expand(self.settings.get("out_dir")),
            tip=out_entry.get("tooltip"))
        self._out_picker.pack(fill="x", pady=(_PAD, 0))
        sd_entry = _wt("output_sd_picker")
        self._sd_picker = PathPicker(
            frame, label=sd_entry.get("label", "SD card"), mode="folder",
            initial=_expand(self.settings.get("sd_root")),
            tip=sd_entry.get("tooltip"))
        verify_entry = _wt("verify_after_copying")
        self._verify_var = tk.BooleanVar(
            value=bool(self.settings.get("verify_after_copy", True)))
        self._verify_check = ttk.Checkbutton(
            frame, text=verify_entry.get("label"), variable=self._verify_var)
        add_tooltip(self._verify_check, verify_entry.get("tooltip"))
        self._verify_check.pack(anchor="w", pady=(_PAD, 0))
        if verify_entry.get("explanation"):
            ttk.Label(frame, text=verify_entry["explanation"],
                      style="Small.TLabel", wraplength=680,
                      justify="left").pack(anchor="w")
        self._build_progress = ProgressPane(
            frame, tip=_wt("build").get("tooltip"))
        self._build_progress.pack(fill="both", expand=True, pady=(_PAD, 0))
        self._output_mode_changed()

    def _output_mode_changed(self):
        mode = self._output_var.get()
        if mode in ("folder", "zip"):
            self._out_picker.pack(fill="x", pady=(_PAD, 0),
                                  before=self._verify_check)
            self._sd_picker.pack_forget()
        else:
            self._sd_picker.pack(fill="x", pady=(_PAD, 0),
                                 before=self._verify_check)
            self._out_picker.pack_forget()

    def _resolve_template(self, rel_path):
        """Absolute path for a spec template path (several sane bases)."""
        if os.path.isabs(rel_path):
            return rel_path
        try:
            from .pins import project_root
        except ImportError:
            from pins import project_root  # type: ignore
        root = project_root()
        candidates = [
            os.path.join(root, rel_path),
            os.path.join(root, "templates", rel_path),
            os.path.join(root, "templates", self.key, rel_path),
            os.path.join(root, "templates", self.key,
                         os.path.basename(rel_path)),
        ]
        for candidate in candidates:
            if os.path.isfile(candidate):
                return candidate
        return candidates[0]

    def _start_build(self):
        if self._busy or self._step != 2:
            return
        mode = self._output_var.get()
        verify = bool(self._verify_var.get())
        out_dir = _expand(self._out_picker.get())
        sd_root = _expand(self._sd_picker.get())
        if mode in ("folder", "zip") and not out_dir:
            messagebox.showerror(
                self.game_name,
                ERROR_TEXT["output_missing"].format(
                    path=out_dir or "(none picked)"))
            return
        if mode == "sd" and not sd_root:
            messagebox.showerror(
                self.game_name,
                ERROR_TEXT["generic"].format(
                    doing=FALLBACK_TEXT["build_doing"],
                    detail="No SD card folder was picked."))
            return

        # The installer (.cia) is assembled during the build from the
        # port payload that comes with Ports Builder -- no finished
        # installer is bundled. Refuse to build if the payload fails
        # its own checksum manifest.
        payload_dir = None
        out_name = None
        try:
            payload_dir = payload_path(self.key)
            out_name = pin_for(self.key).get("out_name")
        except Exception:
            payload_dir = None
        if payload_dir is not None:
            if not verify_payload(self.key):
                messagebox.showerror(
                    self.game_name,
                    ERROR_TEXT["generic"].format(
                        doing=FALLBACK_TEXT["cia_check_doing"],
                        detail="The port files that come with Ports Builder "
                               "do not match their recorded checksums, so "
                               "nothing was built. Reinstall Ports Builder "
                               "and try again."))
                return

        # Persist the build choices.
        self.settings["out_dir"] = out_dir or self.settings.get("out_dir", "")
        self.settings["sd_root"] = sd_root or self.settings.get("sd_root", "")
        self.settings["verify_after_copy"] = verify
        save_settings(self.settings)

        parts = list(self._validated)
        templates = []
        templates_spec = self.spec.get("templates") or {}
        for manifest, _root in parts:
            for rel_path, dest_rel in templates_spec.get(
                    manifest.get("id"), []) or []:
                templates.append((self._resolve_template(rel_path), dest_rel))
        # User-supplied files ride the same copy list: sourced from
        # the user's own game folder, one entry per destination whose
        # part is in this build (or untagged).
        included_ids = {manifest.get("id") for manifest, _root in parts}
        for item in self._user_files:
            if not item.get("ok") or not item.get("abs"):
                continue
            for dest_rel, only_part in item.get("dests") or []:
                if only_part is None or only_part in included_ids:
                    templates.append((item["abs"], dest_rel))

        package_name = "%s Package" % self.game_name
        self._build_progress.clear_log()
        self._build_progress.set_progress(0, action=WIZARD_TEXT["build_running"])
        self._build_progress.log(WIZARD_TEXT["build_running"])
        self._set_busy(True)

        def work(push):
            def seg(lo, hi):
                def prog(frac, msg):
                    push(("progress", lo + (hi - lo) * frac, msg))
                return prog

            # First, make the installer: assemble the CIA from the
            # port payload, here on this PC. Its progress messages
            # ("Building your CIA: ...") lead the build pane.
            cia_share = 0.12
            cia = None
            if payload_dir is not None and out_name:
                cia_dir = tempfile.mkdtemp(prefix="ports-builder-cia-")
                cia_file = os.path.join(cia_dir, str(out_name))
                try:
                    assemble_cia_to_file(payload_dir, cia_file,
                                         progress=seg(0.0, cia_share))
                except CiaError as exc:
                    raise OutputError(str(exc))
                cia = (cia_file, "cias/" + str(out_name))
            copies = plan_copies(parts, templates, cia)
            if mode == "folder":
                dest = os.path.join(out_dir, package_name)
                assemble(copies, dest, seg(cia_share, 0.92))
                if verify:
                    problems = verify_tree(copies, dest, seg(0.92, 1.0))
                    if problems:
                        raise OutputError(ERROR_TEXT["verify_failed"].format(
                            file=problems[0]))
                return {"location": dest, "open": dest}
            staging = tempfile.mkdtemp(prefix="ports-builder-")
            assemble(copies, staging, seg(cia_share, 0.62))
            if verify and mode == "zip":
                problems = verify_tree(copies, staging, seg(0.62, 0.76))
                if problems:
                    raise OutputError(ERROR_TEXT["verify_failed"].format(
                        file=problems[0]))
            if mode == "zip":
                zip_path = os.path.join(out_dir, package_name + ".zip")
                make_zip(staging, zip_path, seg(0.76, 1.0))
                return {"location": zip_path, "open": out_dir}
            # SD: copy_to_sd does its own verify when asked.
            copy_to_sd(staging, sd_root, seg(0.62, 1.0), verify=verify)
            return {"location": sd_root, "open": sd_root}

        self._run_worker(work, self._build_done, self._build_failed)

    def _build_done(self, result):
        self._set_busy(False)
        self._output_location = result.get("location", "")
        self._output_open_target = result.get("open", "")
        self._build_progress.set_progress(100, action=WIZARD_TEXT["check_ok"])
        self._fill_done()
        self.show_step(3)

    def _build_failed(self, exc):
        self._set_busy(False)
        self._sidebar.set_state("build", "error")
        if isinstance(exc, OutputError):
            message = str(exc)
        else:
            message = ERROR_TEXT["generic"].format(
                doing=FALLBACK_TEXT["build_doing"], detail=str(exc))
        messagebox.showerror(self.game_name, message)
        self._refresh_nav()

    # ------------------------------------------------------------------
    # Step 4 -- Done
    # ------------------------------------------------------------------
    def _build_step_done(self):
        frame = self._step_frame("done", heading_key="done_heading")
        self._done_pill = StatusPill(frame, kind="ok",
                                     text=_wt("done_heading").get("label"))
        self._done_pill.pack(anchor="w", pady=(_PAD, 0))
        self._done_where = ttk.Label(frame, text="", style="Body.TLabel",
                                     wraplength=680, justify="left")
        self._done_where.pack(anchor="w", pady=(0, _PAD))
        self._done_steps = ttk.Frame(frame)
        self._done_steps.pack(fill="x", pady=(_PAD, 0))
        open_entry = _wt("done_open_output_folder")
        self._open_btn = ttk.Button(frame, text=open_entry.get("label"),
                                    command=self._open_output)
        add_tooltip(self._open_btn, open_entry.get("tooltip"))
        self._open_btn.pack(anchor="w", pady=(_PAD, 0))
        another_entry = _wt("done_build_another")
        btn = ttk.Button(frame, text=another_entry.get("label"),
                         style="Accent.TButton", command=self.on_finish)
        add_tooltip(btn, another_entry.get("tooltip"))
        btn.pack(anchor="w", pady=(_PAD, 0))

    def _fill_done(self):
        self._done_where.configure(text=FALLBACK_TEXT["output_here"].format(
            path=self._output_location))
        for child in self._done_steps.winfo_children():
            child.destroy()
        steps = (GAMES_TEXT.get(self.key) or {}).get("next_steps") or []
        for i, step_text in enumerate(steps, start=1):
            ttk.Label(self._done_steps, text="%d. %s" % (i, step_text),
                      style="Body.TLabel", wraplength=680,
                      justify="left").pack(anchor="w", pady=(_PAD, 0))

    def _open_output(self):
        target = self._output_open_target or self._output_location
        if not target:
            return
        try:
            if hasattr(os, "startfile"):  # Windows
                os.startfile(target)  # noqa: S606 - user's own output folder
                return
        except OSError:
            pass
        try:
            subprocess.Popen(["xdg-open", target])
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Worker plumbing: thread -> queue -> after() pump (never Tk from
    # the worker thread).
    # ------------------------------------------------------------------
    def _run_worker(self, work, on_done, on_error):
        def runner():
            def push(event):
                self._queue.put(event)
            try:
                result = work(push)
            except Exception as exc:  # delivered to the UI thread
                self._queue.put(("error", exc))
            else:
                self._queue.put(("done", result))

        threading.Thread(target=runner, daemon=True).start()
        self._pump(on_done, on_error)

    def _pump(self, on_done, on_error):
        try:
            while True:
                event = self._queue.get_nowait()
                kind = event[0]
                if kind == "progress":
                    _tag, frac, msg = event
                    pane = (self._check_progress if self._step == 1
                            else self._build_progress)
                    pane.set_progress(frac * 100.0, action=msg)
                    pane.log(msg)
                elif kind == "done":
                    on_done(event[1])
                    return
                elif kind == "error":
                    on_error(event[1])
                    return
        except queue.Empty:
            pass
        try:
            self._pump_id = self.after(
                100, lambda: self._pump(on_done, on_error))
        except tk.TclError:
            self._pump_id = None

    # ------------------------------------------------------------------
    # Navigation / busy state
    # ------------------------------------------------------------------
    def _set_busy(self, busy):
        self._busy = bool(busy)
        self._refresh_nav()
        state = ["disabled"] if busy else ["!disabled"]
        for widget in (getattr(self, "_recheck_btn", None),
                       getattr(self, "_find_btn", None),
                       getattr(self, "_verify_check", None)):
            if widget is not None:
                try:
                    widget.state(state)
                except tk.TclError:
                    pass
        for radio in getattr(self, "_radio_buttons", []) or []:
            try:
                radio.state(state)
            except tk.TclError:
                pass

    def _refresh_nav(self):
        if not hasattr(self, "_next_btn"):
            return
        busy = ["disabled"] if self._busy else ["!disabled"]
        try:
            # Back is enabled on EVERY step, including the first:
            # there it returns to the game picker (see _go_back).
            # Before v0.1.1 it was disabled on step 1, which trapped
            # anyone who had opened the wrong game -- or a broken one.
            self._back_btn.state(busy)
            if self._step == 1:      # Check: Next only when the check passed
                self._next_btn.state(
                    ["!disabled"] if (not self._busy and self._check_passed)
                    else ["disabled"])
                self._next_btn.pack(side="right", padx=(0, _PAD))
                self._build_btn.pack_forget()
            elif self._step == 2:    # Build: the Build button replaces Next
                self._next_btn.pack_forget()
                self._build_btn.pack(side="right")
                self._build_btn.state(busy)
            elif self._step == 3:    # Done: neither
                self._next_btn.pack_forget()
                self._build_btn.pack_forget()
            else:                    # Your files
                self._build_btn.pack_forget()
                self._next_btn.pack(side="right", padx=(0, _PAD))
                self._next_btn.state(busy)
        except tk.TclError:
            pass

    def show_step(self, index):
        if self.spec.get("placeholder") or getattr(self, "_broken", False):
            return
        self._step = max(0, min(3, int(index)))
        for step_id, frame in self._step_frames.items():
            frame.pack_forget()
        self._step_frames[_STEP_IDS[self._step]].pack(fill="both", expand=True)
        self._sidebar.set_current(_STEP_IDS[self._step])
        if getattr(self, "_back_tip", None) is not None:
            # On the first step Back goes home, not "one step back";
            # the hover note follows the behaviour.
            self._back_tip.text = (
                FALLBACK_TEXT["back_home_tip"] if self._step == 0
                else (_wt("back").get("tooltip") or ""))
        if self._step == 0:
            # Entry restores the user's own earlier picks only --
            # no detection runs here (that is the button's job).
            self._prefill_remembered()
        elif self._step == 1:
            # The Check step always runs on entry: the files on disk
            # are the truth, and a stale pass would be a lie.
            self.after(50, self._start_check)
        self._refresh_nav()

    def _go_back(self):
        if self._busy:
            return
        if self._step == 0:
            # First step: Back is the way out -- return to the game
            # picker so the user can choose a different game.
            self.on_finish()
            return
        self.show_step(self._step - 1)

    def _go_next(self):
        if self._busy:
            return
        if self._step == 0:
            # A required folder left empty must explain itself here,
            # in plain words, instead of advancing to a Check step
            # that can only fail against a folder nobody picked.
            missing = []
            for state in self._parts:
                if not state["required"] or self._part_skipped(state):
                    continue
                picker = state["picker"]
                if picker is None or not picker.get():
                    missing.append(str(state["spec"].get("picker_label")
                                       or state["manifest_id"]))
            if missing:
                messagebox.showerror(
                    self.game_name,
                    FALLBACK_TEXT["files_missing"].format(
                        parts=", ".join(missing)))
                return
            self._save_paths()
            self.show_step(1)
        elif self._step == 1 and self._check_passed:
            self.show_step(2)


__all__ = ["GameWizard", "FALLBACK_TEXT"]


# ===========================================================================
# Demo / smoke run: the Sam wizard.
# ===========================================================================

def _demo_sam_spec():
    """The Sam spec from pb.games if that lane has landed; otherwise a
    minimal equivalent built from the real manifests + helptext, so
    this demo can be smoke-run either way."""
    games = None
    try:
        if __package__:
            from . import games as games  # type: ignore
        else:
            import games  # type: ignore
    except Exception:
        try:
            import pb.games as games  # type: ignore
        except Exception:
            games = None
    if games is not None:
        for attr in ("GAMES", "SPECS", "GAME_SPECS"):
            table = getattr(games, attr, None)
            if isinstance(table, dict) and "sam" in table:
                return table["sam"]
        for attr in ("get_spec", "spec_for", "get_game"):
            fn = getattr(games, attr, None)
            if callable(fn):
                try:
                    return fn("sam")
                except Exception:
                    pass
    return {
        "key": "sam",
        "name": "Serious Sam",
        "parts": [
            {"manifest": "sam-tfe", "required": True,
             "picker_label": _wt("game_folder_sam_tfe").get("label"),
             "picker_tip": _wt("game_folder_sam_tfe").get("tooltip")},
            {"manifest": "sam-tse", "required": False,
             "picker_label": _wt("game_folder_sam_tse").get("label"),
             "picker_tip": _wt("game_folder_sam_tse").get("tooltip")},
        ],
        "templates": {},
        "user_files": [],
        "autodetect": [],
        "placeholder": False,
    }


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
    try:
        from pb.settings import load_settings
    except ImportError:
        from settings import load_settings  # type: ignore

    _root = tk.Tk()
    _root.title("Ports Builder — wizard demo (Serious Sam)")
    _root.geometry("960x640")
    _theme.enable_dpi_awareness(_root)
    _theme.apply_theme(_root)
    _wizard = GameWizard(_root, _demo_sam_spec(), load_settings(),
                         on_finish=_root.destroy)
    _wizard.pack(fill="both", expand=True)
    _root.mainloop()
