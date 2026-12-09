"""Game specification for Jedi Academy -- pure data, no logic.

Consumed by the generic wizard. All user-facing picker text is
referenced from pb.helptext.WIZARD_TEXT (never duplicated here):
the picker uses "game_folder_jk".

One required part (jk-academy) and no templates: the port needs
only the game's own .pk3 archives, copied unchanged.
"""

from pb.helptext import WIZARD_TEXT

SPEC = {
    "key": "jk",
    "name": "Star Wars Jedi Knight: Jedi Academy",
    "parts": [
        {
            "manifest": "jk-academy",
            "required": True,
            "picker_label": WIZARD_TEXT["game_folder_jk"]["label"],
            "picker_tip": WIZARD_TEXT["game_folder_jk"]["tooltip"],
        },
    ],
    "templates": {},
    "autodetect": [
        "C:/Program Files (x86)/Steam/steamapps/common/Jedi Academy",
        "C:/Program Files (x86)/Steam/steamapps/common/Star Wars Jedi Knight - Jedi Academy",
        "C:/Program Files (x86)/Steam/steamapps/common",
        "C:/GOG Games",
        "C:/Program Files (x86)/GOG Galaxy/Games",
        "C:/Program Files/GOG Galaxy/Games",
    ],
    "placeholder": False,
}
