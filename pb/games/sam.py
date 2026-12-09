"""Game specification for Serious Sam -- pure data, no logic.

Consumed by the generic wizard. All user-facing picker text is
referenced from pb.helptext.WIZARD_TEXT (never duplicated here):
the TFE picker uses "game_folder_sam_tfe" and the TSE picker uses
"game_folder_sam_tse".

The Second Encounter is OPTIONAL: one Sam CIA covers both
encounters, a TFE-only build is valid, and the port's own in-game
picker handles a missing TSE.
"""

from pb.helptext import WIZARD_TEXT

SPEC = {
    "key": "sam",
    "name": "Serious Sam",
    "parts": [
        {
            "manifest": "sam-tfe",
            "required": True,
            "picker_label": WIZARD_TEXT["game_folder_sam_tfe"]["label"],
            "picker_tip": WIZARD_TEXT["game_folder_sam_tfe"]["tooltip"],
        },
        {
            "manifest": "sam-tse",
            "required": False,
            "picker_label": WIZARD_TEXT["game_folder_sam_tse"]["label"],
            "picker_tip": WIZARD_TEXT["game_folder_sam_tse"]["tooltip"],
        },
    ],
    "templates": {
        # PersistentSymbols.ini is the port author's own file (written
        # for the port; the retail file of that name is an empty stub),
        # so it ships bundled like any other template.
        "sam-tfe": [
            ("templates/sam/PersistentSymbols.ini", "sam3ds/data/Scripts/PersistentSymbols.ini"),
        ],
        "sam-tse": [
            ("templates/sam/PersistentSymbols.ini", "sam3ds-tse/data/Scripts/PersistentSymbols.ini"),
        ],
    },
    # Controls0.ctl is NOT bundled: the controls file ships with the
    # retail game, so -- like the game data itself -- it is taken from
    # the user's own First Encounter install at build time. It is a
    # settings file, so the check is presence + sanity only, never a
    # hash: the user's own bindings are legitimate. One source file
    # feeds both encounters' folders (the TSE destination is only
    # written when TSE is part of the build).
    "user_files": [
        {
            "from_part": "sam-tfe",
            "src": "Controls/Controls0.ctl",
            "kind": "ctl",
            "text_key": "sam_controls_file",
            "dests": [
                ("sam3ds/data/Controls/Controls0.ctl", None),
                ("sam3ds-tse/data/Controls/Controls0.ctl", "sam-tse"),
            ],
        },
    ],
    "autodetect": [
        "C:/Program Files (x86)/Steam/steamapps/common",
        "C:/Program Files/Steam/steamapps/common",
        "C:/GOG Games",
        "C:/Program Files (x86)/GOG Galaxy/Games",
        "C:/Program Files/GOG Galaxy/Games",
    ],
    "placeholder": False,
}
