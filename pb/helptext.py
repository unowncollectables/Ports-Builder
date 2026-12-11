"""Ports Builder -- every piece of words the app shows the user.

This module is pure data: dictionaries and strings only, no GUI
code and no logic. The window code reads its labels, explanations,
tooltips, help pages and error messages from here, so all of the
writing lives in one place and can be read (and fixed) on its own.

House rules for this text, borrowed from the Pokemon 3DS Builder:

  * Plain English, friendly, written for someone who has never
    done this before.
  * No jargon without a plain explanation right next to it.
  * Every error says what went wrong AND what to do about it.
  * Honest about what the app does: it checks the game files you
    already own and copies them into the right places. It does not
    include any game, it does not download any game, and it does
    not change (patch or convert) your Serious Sam or Jedi Academy
    files -- it only checks them and copies them.
"""

# ------------------------------------------------------------------
# Home screen
# ------------------------------------------------------------------

APP_INTRO = (
    "Ports Builder takes game files from games you already own on "
    "this PC and puts them together into a package for your New "
    "Nintendo 3DS: the game data goes into folders for the SD card, "
    "and the builder makes the game's installer file (a .cia) "
    "itself, right here on this PC, so the game can appear on your "
    "HOME Menu. You need your own copy of each game -- nothing from "
    "any game is included in this app, and the app does not "
    "download game files from anywhere."
)

APP_TITLE = "Ports Builder"

APP_SUBTITLE = "Your own PC games, ready to play on your New 3DS."

HOME_PICK_GAME = "Pick a game to get started:"

HOME_FOOTNOTE = (
    "Not sure where anything goes? Open the Help tab at any time -- "
    "it explains every step in plain English."
)

# ------------------------------------------------------------------
# The three games
# ------------------------------------------------------------------

GAMES_TEXT = {
    "sam": {
        "name": "Serious Sam",
        "tagline": "Serious Sam: The First Encounter and The Second Encounter, on your New 3DS.",
        "about": (
            "This is a New Nintendo 3DS version of the classic PC "
            "shooter Serious Sam, covering both halves of the "
            "original game: The First Encounter and The Second "
            "Encounter. You can build either half on its own, or "
            "both together -- one installer covers both, and you "
            "pick which encounter to play inside the game itself. "
            "The builder checks the game archives (the big .gro "
            "files) from your own PC copy of Serious Sam, then "
            "copies them unchanged into the right folders for the "
            "SD card."
        ),
        "needs": [
            "Your own copy of Serious Sam: The First Encounter and/or Serious Sam: The Second Encounter for PC -- for example from Steam, from GOG, or installed from the original discs.",
            "The game installed on this PC, or its files in a folder you can point to. The First Encounter folder contains a file called 1_00c.gro; The Second Encounter folder contains one called SE1_00.gro.",
            "A New Nintendo 3DS (or New 3DS XL / New 2DS XL) with custom firmware -- the kind of setup that can run FBI (explained in Help).",
            "The microSD card from your 3DS, or a spare folder on this PC to hold the finished package for now.",
            "About 700 MB of free space on the SD card if you build both encounters (about 320 MB for The First Encounter alone, about 380 MB for The Second Encounter alone).",
        ],
        "next_steps": [
            "Copy the finished folders to the top (the root) of your 3DS SD card -- not inside any other folder. The First Encounter lands in a folder called sam3ds, and The Second Encounter lands in a folder called sam3ds-tse.",
            "Put the installer file, sam3ds.cia, in the cias folder at the top of the SD card. Make the cias folder first if there is not one already.",
            "Put the SD card back in your 3DS and turn it on.",
            "Open FBI on the 3DS, go to SD, then cias, pick sam3ds.cia, and choose Install and delete CIA. Wait for it to finish -- this only needs doing once.",
            "Go back to the HOME Menu and launch Serious Sam. If you built both encounters, the game itself asks which one you want to play -- there is only one icon, because one installer covers both games.",
            "You can delete the sam3ds.cia file from the cias folder once FBI has installed it. Keep the sam3ds and sam3ds-tse folders -- the game reads its data from them every time it runs.",
        ],
    },
    "jk": {
        "name": "Star Wars Jedi Knight: Jedi Academy",
        "tagline": "Star Wars Jedi Knight: Jedi Academy, lightsaber and all, on your New 3DS.",
        "about": (
            "This is a New Nintendo 3DS version of Star Wars Jedi "
            "Knight: Jedi Academy, the PC game where you build your "
            "own Jedi and take a lightsaber through the single-player "
            "story. The builder checks the four game archives (files "
            "called assets0.pk3, assets1.pk3, assets2.pk3 and "
            "assets3.pk3) from your own PC copy of Jedi Academy, "
            "then copies them unchanged into the right folder for "
            "the SD card. It does not change the files in any way."
        ),
        "needs": [
            "Your own copy of Star Wars Jedi Knight: Jedi Academy for PC -- for example from Steam, from GOG, or installed from the original discs.",
            "The game installed on this PC, or its files in a folder you can point to. You need the base folder inside the install -- that is the folder that contains assets0.pk3, assets1.pk3, assets2.pk3 and assets3.pk3.",
            "A New Nintendo 3DS (or New 3DS XL / New 2DS XL) with custom firmware -- the kind of setup that can run FBI (explained in Help).",
            "The microSD card from your 3DS, or a spare folder on this PC to hold the finished package for now.",
            "About 1.3 GB of free space on the SD card -- Jedi Academy is the biggest of these games.",
        ],
        "next_steps": [
            "Copy the finished jka folder to the top (the root) of your 3DS SD card -- not inside any other folder. The game data sits inside it, in jka/base, which is exactly where the game looks for it.",
            "Put the installer file, jka3ds.cia, in the cias folder at the top of the SD card. Make the cias folder first if there is not one already.",
            "Put the SD card back in your 3DS and turn it on.",
            "Open FBI on the 3DS, go to SD, then cias, pick jka3ds.cia, and choose Install and delete CIA. Wait for it to finish -- this only needs doing once.",
            "Go back to the HOME Menu and launch Jedi Academy from its icon.",
            "You can delete the jka3ds.cia file from the cias folder once FBI has installed it. Keep the jka folder -- the game reads its data from jka/base every time it runs.",
        ],
    },
    "jak": {
        "name": "Jak and Daxter",
        "tagline": "Jak and Daxter -- still in development. Nothing to build yet.",
        "about": (
            "The New Nintendo 3DS version of Jak and Daxter is "
            "still being worked on, and the way its game files are "
            "put together is still settling -- it is not finished "
            "enough to say exactly which files you will need or "
            "what shape they will be in. So there is nothing to do "
            "for this game yet: the builder cannot check or copy "
            "any Jak and Daxter files, and picking it will not make "
            "a package. This card is here so you can see it is "
            "coming; when the port is ready, this is where it will "
            "live."
        ),
        "needs": [
            "Nothing yet -- there is nothing to have ready for Jak and Daxter right now.",
            "When the port is ready, you will need your own copy of the game, like the other games here. Exactly which files, and in what form, will be listed here then.",
        ],
        "next_steps": [
            "There are no steps yet -- Jak and Daxter is still in development, so the builder does not make a package for it.",
            "When a build is ready, the steps for putting it on your SD card and installing it will appear here.",
        ],
    },
}

# ------------------------------------------------------------------
# The wizard: labels, one-line explanations and tooltips
#
# Each control gets a "label" (what is printed on it), an
# "explanation" (the one plain line shown beside or under it) and
# a "tooltip" (the extra help shown when the mouse rests on it).
# ------------------------------------------------------------------

WIZARD_TEXT = {
    "steps_heading": {
        "label": "How this works",
        "explanation": "Pick the game, point the builder at the folders it lives in on this PC (or let it look for you), let it check your files, then choose where the finished package should go.",
        "tooltip": "Four short steps. You can go back at any time -- nothing is copied until you press Build.",
    },
    "game_folder": {
        "label": "Game folder",
        "explanation": "Point the builder at the folder each game is installed in -- use the Browse buttons to pick them yourself. Not sure where a game lives? Press Find it for me under the folders and the builder will look in the usual places for you.",
        "tooltip": "You pick the folders yourself, with the Browse buttons. The label over each box says which file to look for inside that game's folder. If you would rather not hunt for them, press Find it for me under the folders and the builder will look in the usual places (like Steam's folders) and fill the boxes in for you to check.",
    },
    "game_folder_sam": {
        "label": "Serious Sam folder",
        "explanation": "The folder your game is installed in — the one that contains 1_00c.gro",
        "tooltip": "Use Browse to pick the folder your game is installed in — the one that contains 1_00c.gro. That file is The First Encounter's main game archive. If your copy has both encounters in one install, this same folder usually holds The Second Encounter's files too.",
    },
    "game_folder_sam_tfe": {
        "label": "The First Encounter folder",
        "explanation": "The folder your game is installed in — the one that contains 1_00c.gro",
        "tooltip": "Use Browse to pick the folder your game is installed in — the one that contains 1_00c.gro. The .gro files are the game's archives: everything the game needs is packed inside them.",
    },
    "game_folder_sam_tse": {
        "label": "The Second Encounter folder",
        "explanation": "The folder your game is installed in -- the one that contains SE1_00.gro",
        "tooltip": "Use Browse to pick the folder your game is installed in -- the one that contains SE1_00.gro. Leave this empty if you only own, or only want, The First Encounter.",
    },
    "sam_controls_file": {
        "label": "Your controls file (Controls0.ctl)",
        "explanation": "Taken from your own First Encounter folder (inside Controls) -- it is part of your copy of the game, so the builder never bundles it.",
        "tooltip": "The port needs the controls settings file, Controls0.ctl. It ships with your own copy of Serious Sam, so the builder takes it from your First Encounter folder (in the Controls subfolder) and puts it in both encounters' folders. Your own key bindings come along: the builder only checks the file is there and looks like a controls file, never that it matches a fixed copy.",
    },
    "game_folder_jk": {
        "label": "Jedi Academy folder",
        "explanation": "The base folder inside your Jedi Academy install -- the one that contains assets0.pk3",
        "tooltip": "Use Browse to pick the folder called base inside your Jedi Academy install -- the one that contains assets0.pk3, assets1.pk3, assets2.pk3 and assets3.pk3. The .pk3 files are the game's archives. If you pick the folder above base, the builder will tell you and ask you to pick base itself.",
    },
    "game_folder_jak": {
        "label": "Jak and Daxter folder",
        "explanation": "Not available yet -- this port is still in development.",
        "tooltip": "There is nothing to pick yet. The way this port's files are put together is still settling, so the builder cannot check or copy them. This box will wake up when the port is ready.",
    },
    "browse": {
        "label": "Browse...",
        "explanation": "Opens a window for picking the folder on this PC.",
        "tooltip": "Look through this PC's folders and pick the one the game is installed in.",
    },
    "check_my_files": {
        "label": "Check my files",
        "explanation": "Checks every file the game needs is there and is exactly right, without copying anything.",
        "tooltip": "The builder reads each needed file and compares it with the known-good copy, size and all. Nothing is copied or changed. If a file is missing or different, it tells you which one and what to do.",
    },
    "check_ok": "Everything checks out -- all the files the game needs are here and match.",
    "check_running": "Checking your files... this can take a minute or two on a big game, because every file is read all the way through.",
    "output_heading": {
        "label": "Where should the finished package go?",
        "explanation": "Pick one. You can always build again later and choose a different one.",
        "tooltip": "The finished package is the game-data folders plus the installer file (.cia). All three choices build exactly the same package -- they only differ in where it ends up.",
    },
    "output_folder": {
        "label": "A folder on this PC",
        "description": "Saves the package in a folder you pick. You copy it to the SD card yourself afterwards.",
        "tooltip": "Good if your SD card is not handy right now. The Done screen explains exactly what to copy where.",
    },
    "output_zip": {
        "label": "A single .zip file",
        "description": "Packs the whole package into one .zip file, ready to unzip straight onto the SD card.",
        "tooltip": "A .zip file is one file that holds the whole package squeezed together. Unzip it at the top of the SD card and the folders land in the right places.",
    },
    "output_sd": {
        "label": "Straight onto my SD card",
        "description": "Copies the package directly onto the 3DS SD card, in the right places, ready to use.",
        "tooltip": "Pick the top of the SD card (the drive itself, not a folder inside it). The builder puts the game folders at the top of the card and the installer in the cias folder for you.",
    },
    "output_folder_picker": {
        "label": "Output folder",
        "explanation": "The folder the finished package will be saved into.",
        "tooltip": "Pick any folder with enough free space. The builder makes a clearly named folder for the package inside it and never overwrites your game install.",
    },
    "output_sd_picker": {
        "label": "SD card",
        "explanation": "The top of your 3DS SD card -- pick the drive itself, not a folder inside it.",
        "tooltip": "Your SD card shows up as a drive (for example E:) when it is plugged into this PC. Pick that drive. If it is not listed, plug the card in and try again.",
    },
    "verify_after_copying": {
        "label": "Verify after copying",
        "explanation": "Reads everything back and checks it matches — slower, but catches a bad SD card",
        "tooltip": "Reads everything back and checks it matches — slower, but catches a bad SD card. Worth leaving on for SD cards; you can turn it off for a folder on this PC if you are in a hurry.",
    },
    "build": {
        "label": "Build",
        "explanation": "Checks your files, then makes the package in the place you chose.",
        "tooltip": "Starts the build. Your original game files are only read, never changed. You can keep using the PC while it works, but do not unplug the SD card until it says it is done.",
    },
    "build_running": "Building... making your installer first, then copying. Big games can take several minutes.",
    "back": {
        "label": "Back",
        "explanation": "Goes back one step. Nothing you picked is lost.",
        "tooltip": "Back to the step before this one.",
    },
    "next": {
        "label": "Next",
        "explanation": "Goes on to the next step.",
        "tooltip": "On to the next step. If something still needs fixing on this step, the builder will say what it is instead of moving on.",
    },
    "cancel": {
        "label": "Cancel",
        "explanation": "Stops what the builder is doing. A half-finished copy is tidied up, never left behind.",
        "tooltip": "Stops the check or the build. Your original game files are never touched, so cancelling is always safe.",
    },
    "done_heading": {
        "label": "Done -- your package is ready",
        "explanation": "Everything checked out and the package is in the place you chose. The steps for your game are on this screen -- follow them to play.",
        "tooltip": "The build finished. Nothing else is sent anywhere, and no game files were downloaded -- the package was made entirely from your own copy of the game.",
    },
    "done_open_output_folder": {
        "label": "Open output folder",
        "explanation": "Opens the folder holding the finished package, so you can see it and copy it.",
        "tooltip": "Opens the folder in File Explorer. From there you can copy the package to your SD card, following the steps on this screen.",
    },
    "done_build_another": {
        "label": "Build another game",
        "explanation": "Goes back to the start so you can build a different game.",
        "tooltip": "Back to the game picker. Building one game never removes or changes a package you already built.",
    },
    "done_close": {
        "label": "Close",
        "explanation": "Closes Ports Builder. Your finished package stays where you put it.",
        "tooltip": "You can close the app now -- the package is finished and saved.",
    },
}

# ------------------------------------------------------------------
# Auto-detect: "we think we found your game"
# ------------------------------------------------------------------

AUTODETECT_TEXT = {
    "find_button": "Find it for me",
    "find_button_tip": (
        "Press this only if you are not sure where the game is "
        "installed. The builder looks in the usual places (like "
        "Steam's install folders) and fills the folder boxes in for "
        "you. Nothing is looked for until you press it -- if you "
        "know where your game lives, just pick the folders yourself "
        "with the Browse buttons above."
    ),
    "found_heading": "We found a likely install",
    "found_one": (
        "We found a likely install of {game} here: {path}. Check "
        "the folder is right -- or use Browse above to pick a "
        "different one."
    ),
    "found_checking": (
        "We found a likely install — check the folders are right, "
        "and change any that are not. This is only a suggestion "
        "based on where games usually live -- the builder still "
        "checks every file before anything is copied."
    ),
    "already_picked": (
        "You have already picked the folders above, so there is "
        "nothing left to look for. Find it for me only fills in "
        "boxes that are still empty."
    ),
    "use_this_folder": "Use this folder",
    "not_this_one": "Not this one -- I will pick myself",
    "looking": "Looking in the usual places (Steam's default install folders) for your games...",
    "nothing_found": (
        "We could not find one — sorry, the builder looked in the "
        "usual places and did not find this game there. That is "
        "fine, and it does not mean the game is missing: it may be "
        "installed on another drive, in a second Steam library, or "
        "from a disc or GOG. Use the Browse buttons above and point "
        "the builder at the folder yourself; Help explains where "
        "games usually live."
    ),
    "found_wrong_files": (
        "There is a folder where {game} would usually be ({path}), "
        "but the files inside do not look right -- some may be "
        "missing. Press Check my files and the builder will say "
        "exactly which ones."
    ),
}

# ------------------------------------------------------------------
# Help tab
#
# A list of (title, body) pairs, in the order they are shown.
# Bodies use plain paragraphs; numbered steps are written out as
# "1. ... 2. ..." lines.
# ------------------------------------------------------------------

HELP_SECTIONS = [
    (
        "What do I need?",
        "Three things:\n\n"
        "1. Your own copy of the game for PC. Serious Sam (The First "
        "Encounter and/or The Second Encounter) or Star Wars Jedi "
        "Knight: Jedi Academy -- bought from Steam or GOG, or "
        "installed from the original discs. This app includes no "
        "game data at all, so there is nothing to play without your "
        "own copy.\n\n"
        "2. A New Nintendo 3DS, New 3DS XL or New 2DS XL with custom "
        "firmware -- that is, a console already set up to run "
        "homebrew (software made by fans, like these ports), with "
        "an app called FBI on it for installing games. If you "
        "already play homebrew on your console, you have this.\n\n"
        "3. The console's microSD card, plugged into this PC (or a "
        "folder on this PC, if you would rather copy the files "
        "across yourself later).\n\n"
        "That is all. The builder checks your game files and copies "
        "them into the right places -- it does not change them, and "
        "it does not need the internet.",
    ),
    (
        "Where does my game live on my PC?",
        "It depends on where you got the game:\n\n"
        "Steam: games usually live in the Steam library folder, at "
        "C:\\Program Files (x86)\\Steam\\steamapps\\common -- there "
        "is a folder in there for each game. If you added a second "
        "Steam library on another drive, look in steamapps\\common "
        "on that drive instead. In Steam itself, you can also "
        "right-click the game, choose Manage, then Browse local "
        "files, and it will open the exact folder.\n\n"
        "GOG: games usually live at C:\\GOG Games, in a folder named "
        "after the game (or in the folder you picked when you "
        "installed it).\n\n"
        "Disc installs: games usually live under C:\\Program Files "
        "or C:\\Program Files (x86), in a folder named after the "
        "game or its maker.\n\n"
        "Whichever one you have, you are looking for one folder: for "
        "Serious Sam, the folder containing 1_00c.gro (and, for The "
        "Second Encounter, SE1_00.gro). For Jedi Academy, the folder "
        "called base, containing assets0.pk3, assets1.pk3, "
        "assets2.pk3 and assets3.pk3 -- base sits inside the game's "
        "main folder (often called GameData). On the game's files "
        "step you pick the folder yourself with Browse. If you are "
        "not sure where it lives, press Find it for me on that step "
        "and the builder will look in the usual places and fill the "
        "folder in for you to check -- it only looks when you press "
        "it. And Check my files will always tell you if you picked "
        "the wrong folder.",
    ),
    (
        "What does the builder put on my SD card?",
        "Two kinds of thing, always in the same places:\n\n"
        "The game data folders, at the top (the root) of the card. "
        "For Serious Sam: sam3ds for The First Encounter and "
        "sam3ds-tse for The Second Encounter, with the game's own "
        "files inside them, copied unchanged from your PC. For Jedi "
        "Academy: jka, with the game's files inside jka\\base.\n\n"
        "The installer file, in the cias folder at the top of the "
        "card: sam3ds.cia for Serious Sam (one file covers both "
        "encounters) or jka3ds.cia for Jedi Academy. A .cia is the "
        "3DS's installer package -- FBI uses it to put the game's "
        "icon on your HOME Menu. The builder makes that installer "
        "itself during the build, on this PC, from the port's own "
        "files -- no finished installer is sitting inside the app "
        "waiting to be copied out.\n\n"
        "One small extra for Serious Sam: the port also needs the "
        "controls settings file, Controls0.ctl. That file is part of "
        "your own copy of the game, so the builder takes it from your "
        "First Encounter folder (inside the Controls subfolder) and "
        "puts a copy in each encounter's folder. Your own key bindings "
        "come along -- the builder only checks that the file is there "
        "and looks like a controls file; it never compares it against "
        "a fixed copy.\n\n"
        "The builder never deletes or overwrites your saves. Copy to SD "
        "keeps any existing Serious Sam controls and settings. If you "
        "have an install and are copying a folder or .zip by hand, "
        "back up your files and install just the updated .cia.",
    ),
    (
        "Installing the .cia with FBI",
        "The installer file (the .cia) only needs installing once. "
        "FBI is the app on your 3DS that installs it.\n\n"
        "1. Put the SD card back in your 3DS and turn the console "
        "on.\n"
        "2. Open FBI from the HOME Menu.\n"
        "3. Choose SD, then open the cias folder.\n"
        "4. Pick the installer: sam3ds.cia for Serious Sam, or "
        "jka3ds.cia for Jedi Academy.\n"
        "5. Choose Install and delete CIA, then confirm. Deleting "
        "the .cia afterwards is safe -- the installed game does not "
        "need it.\n"
        "6. Wait until FBI says it is done, then press HOME. The "
        "game's icon will be on your HOME Menu (sometimes wrapped "
        "like a present -- tap it to unwrap it).\n"
        "7. Launch the game from that icon. Keep the data folders "
        "(sam3ds, sam3ds-tse or jka) on the card -- the game reads "
        "them every time it runs.\n\n"
        "If FBI is not on your console, your custom firmware setup "
        "is missing a step -- follow the guide you used to set the "
        "console up, and install FBI before coming back to this.",
    ),
    (
        "It says a file is wrong -- now what?",
        "The builder compares every needed file with the known-good "
        "version, so a file can be flagged for a few different "
        "reasons. Each one has a different fix:\n\n"
        "Missing: the file is not in the folder you picked. You may "
        "have picked the wrong folder (for Jedi Academy, pick the "
        "base folder, not the one above it), or the game may not be "
        "fully installed. In Steam, right-click the game, choose "
        "Properties, then Installed Files, then Verify integrity of "
        "game files, and let Steam repair it.\n\n"
        "Different edition: some copies of a game are not the same "
        "as others -- a different regional release, a re-release, "
        "or a bundle version can ship slightly different files. "
        "These ports were built and tested against the standard PC "
        "releases sold on Steam and GOG. If your copy is a different "
        "edition, its files will not match, and there is no setting "
        "that fixes that -- you need a copy of the standard release.\n\n"
        "Corrupt (damaged): the file is there but its contents do "
        "not match -- it may have been damaged on the disk. Verify "
        "the game in Steam or GOG as above, or reinstall the game, "
        "then run Check my files again.\n\n"
        "Modded (changed on purpose): if you have installed mods "
        "or fan patches that replace the game's main archives (the "
        ".gro or .pk3 files), those files will not match, because "
        "they are no longer the originals. Reinstall a clean, "
        "unmodded copy of the game -- or point the builder at a "
        "second, clean install -- and check again.\n\n"
        "In every case, your original files are safe: the builder "
        "only reads them, and it stops before copying anything if "
        "a check fails.",
    ),
    (
        "Is any game data included or downloaded?",
        "No. None at all.\n\n"
        "Ports Builder contains the ports' own program code and "
        "nothing from the games themselves -- no levels, no music, "
        "no artwork, nothing. It never downloads game files, from "
        "anywhere, at any point. Everything on the finished SD card "
        "package that comes from a game was copied from your own "
        "copy of that game, on this PC, by you.\n\n"
        "That is on purpose: the games belong to the people who "
        "made and published them, and the fair way to play one on "
        "another machine is with a copy you own. If you do not own "
        "a game here, the builder cannot make it for you -- you "
        "would need to buy your own copy first (both Serious Sam "
        "and Jedi Academy are sold cheaply on Steam and GOG).",
    ),
    (
        "Jak and Daxter greyed out?",
        "That is expected -- it is not a fault with your PC or the "
        "app.\n\n"
        "The Jak and Daxter port is still in development. The way "
        "its game files are put together is still settling, so "
        "nobody can say yet exactly which files you will need or "
        "what the builder should check. Rather than guess and get "
        "it wrong, the builder leaves the game switched off until "
        "the port is ready.\n\n"
        "There is nothing you need to do, and nothing you can "
        "install to unlock it. When the port is ready, an updated "
        "Ports Builder will switch the game on, and its card will "
        "list exactly what to have ready.",
    ),
    (
        "About",
        "Ports Builder, version {version}.\n\n"
        "Built by Ghost for Nate / Unown Collectables.\n\n"
        "Ports Builder pulls together New Nintendo 3DS ports of "
        "Serious Sam and Star Wars Jedi Knight: Jedi Academy (with "
        "Jak and Daxter in development). The ports are built on the "
        "games' openly released engine source code -- Serious "
        "Engine for Serious Sam and the Jedi Academy engine code -- "
        "which are published under the GNU General Public License "
        "(GPL), the licence that lets anyone study, change and "
        "share that code as long as they share their changes the "
        "same way. The ports follow that licence.\n\n"
        "The games themselves are not covered by that licence and "
        "are not included: Serious Sam is a product of Croteam and "
        "its publishers, and Jedi Academy is a product of Raven "
        "Software, LucasArts and their successors. You need your "
        "own copy of each game, and this app works only with files "
        "from your own copy.",
    ),
]

# ------------------------------------------------------------------
# Error messages for the app's own failures
#
# Templates: the app fills in the {placeholders} with the real
# names. Every message says what happened and how to fix it.
# ------------------------------------------------------------------

ERROR_TEXT = {
    "no_space": (
        "There is not enough free space to finish. {needed} is "
        "needed, but only {free} is free on {where}. Nothing was "
        "left half-copied. Fix: free up some space -- delete "
        "something you no longer need from {where}, or pick a "
        "different place to build to -- then press Build again."
    ),
    "no_space_sd": (
        "The SD card ran out of space, so the copy stopped. "
        "Nothing was left half-copied, and nothing already on the "
        "card was deleted. Fix: take the card back to the PC, "
        "delete something you no longer need (old game data is "
        "usually the biggest), then press Build again. Serious Sam "
        "needs about 700 MB free for both encounters; Jedi Academy "
        "needs about 1.3 GB."
    ),
    "sd_removed": (
        "The SD card disappeared while copying -- it may have been "
        "unplugged, or the reader lost contact with it. The copy "
        "did not finish, so do not use what is on the card yet. "
        "Fix: plug the card back in firmly (try a different USB "
        "port or reader if it keeps dropping out), wait a few "
        "seconds for it to appear, then press Build again. The "
        "builder starts the copy fresh, so nothing half-copied can "
        "slip through."
    ),
    "permission_denied": (
        "Windows said this app is not allowed to write to {where}. "
        "The build stopped, and nothing was changed there. Fix: "
        "close any program that has that folder or the SD card open "
        "(including a File Explorer window looking at it), check "
        "the SD card is not set to read-only -- some card readers "
        "and full-size adapters have a small lock switch on the "
        "side; slide it to unlocked -- then plug the card back in "
        "and press Build again. If it is a folder on this PC, pick "
        "a folder inside your own Documents instead."
    ),
    "output_not_writable": (
        "The output folder ({path}) cannot be written to, so the "
        "package cannot be saved there. Fix: pick a different "
        "output folder -- one inside your own Documents folder "
        "always works -- then press Build again. Nothing was "
        "written, and your game files were not touched."
    ),
    "output_missing": (
        "The output folder ({path}) is not there any more -- it may "
        "have been moved, renamed or deleted, or the drive it is on "
        "was unplugged. Fix: plug the drive back in, or pick a new "
        "output folder, then press Build again."
    ),
    "game_folder_missing": (
        "That folder ({path}) is not there any more -- it may have "
        "been moved, or the drive it is on was unplugged. Fix: "
        "press Browse and pick the game's folder again, then press "
        "Check my files."
    ),
    "file_missing": (
        "A file the game needs is missing: {file} ({what}) should "
        "be in {path}, and it is not there. Fix: if the game is on "
        "Steam, right-click it, choose Properties, then Installed "
        "Files, then Verify integrity of game files. If you picked "
        "the folder yourself, check you picked the right one -- "
        "then press Check my files again."
    ),
    "file_wrong": (
        "A file does not match the version this port needs: {file} "
        "({what}) is there, but its contents are different. It may "
        "be a different edition of the game, a damaged file, or a "
        "file changed by a mod. Fix: verify or reinstall a clean, "
        "unmodded copy of the game (in Steam: right-click the game, "
        "Properties, Installed Files, Verify integrity of game "
        "files), then press Check my files again. See Help -- "
        "'It says a file is wrong -- now what?' -- for more."
    ),
    "wrong_folder": (
        "That folder does not look like {game}. The builder looked "
        "for {anchor} in it and did not find it. Fix: press Browse "
        "and pick the folder that contains {anchor} -- Help's "
        "'Where does my game live on my PC?' shows the usual "
        "places."
    ),
    "wrong_game_part": (
        "That folder holds {found}, not {wanted} -- the two look "
        "alike, but their files are different. Fix: press Browse "
        "and pick the {wanted} folder, then press Check my files "
        "again. Nothing was copied."
    ),
    "copy_failed": (
        "Copying {file} failed ({reason}). The package is not "
        "finished, so do not use it yet. Fix: check the SD card (or "
        "the output folder) is still plugged in and has space, "
        "then press Build again -- the builder re-checks every "
        "file, so a fresh run is always safe."
    ),
    "verify_failed": (
        "The copy finished, but reading it back did not match the "
        "original ({file}). That usually means the SD card is "
        "failing or lost contact while writing. Fix: do not use "
        "this copy. Try again with the card plugged in firmly -- "
        "and if it happens twice, use a different SD card, because "
        "this one cannot be trusted with your games."
    ),
    "generic": (
        "Something went wrong while {doing}. The app stopped "
        "safely -- your game files and your SD card were not "
        "changed by the part that failed. Fix: press the button "
        "again. If it keeps happening, note down this message "
        "({detail}) and ask for help with it."
    ),
}
