from spkit.profiles import PROFILES
from spkit.romtree import CFW_FOLDERS, VERTICAL_FOLDERS


def test_cfw_folders_valid_and_unique():
    assert isinstance(CFW_FOLDERS, list)
    assert len(CFW_FOLDERS) >= 70

    seen_lower = set()
    for folder, profile_key in CFW_FOLDERS:
        assert isinstance(folder, str) and folder
        assert folder == folder.lower()
        assert folder.strip() == folder
        assert "/" not in folder and "\\" not in folder and " " not in folder
        assert folder not in seen_lower, f"Duplicate folder: {folder}"
        seen_lower.add(folder)

        assert profile_key in PROFILES, (
            f"Folder {folder!r} references unknown profile {profile_key!r}"
        )


def test_cfw_folders_covers_knulli_batocera_systems():
    folder_map = dict(CFW_FOLDERS)
    required = {
        "3do",
        "amiga",
        "amstradcpc",
        "arcade",
        "arduboy",
        "atari2600",
        "atari5200",
        "atari7800",
        "atari800",
        "atarist",
        "atomiswave",
        "c64",
        "cavestory",
        "chip8",
        "colecovision",
        "doom",
        "dos",
        "dreamcast",
        "easyrpg",
        "fbneo",
        "fds",
        "gamegear",
        "gb",
        "gba",
        "gbc",
        "gw",
        "intellivision",
        "jaguar",
        "lynx",
        "mame",
        "mastersystem",
        "megadrive",
        "megaduck",
        "msx1",
        "msx2",
        "n64",
        "naomi",
        "nds",
        "neogeo",
        "neogeocd",
        "nes",
        "ngp",
        "ngpc",
        "odyssey2",
        "openbor",
        "pc98",
        "pce",
        "pcecd",
        "pcfx",
        "pico8",
        "pokemini",
        "ports",
        "psp",
        "psx",
        "quake",
        "saturn",
        "scummvm",
        "sega32x",
        "segacd",
        "sg1000",
        "sgb",
        "snes",
        "supergrafx",
        "supervision",
        "tic80",
        "vb",
        "vectrex",
        "vic20",
        "wswan",
        "wswanc",
        "x68000",
        "zxspectrum",
    }
    missing = required - set(folder_map.keys())
    assert not missing, f"Missing expected CFW folders: {sorted(missing)}"

    # Spot-check key profile mappings
    assert folder_map["snes"] == "snes"
    assert folder_map["gbc"] == "gbc"
    assert folder_map["gb"] == "gb"
    assert folder_map["gba"] == "gba"
    assert folder_map["megadrive"] == "md"
    assert folder_map["mastersystem"] == "sms"
    assert folder_map["gamegear"] == "gg"
    assert folder_map["segacd"] == "megacd"
    assert folder_map["sega32x"] == "32x"
    assert folder_map["dreamcast"] == "dc"
    assert folder_map["amstradcpc"] == "cpc"
    assert folder_map["zxspectrum"] == "zx"
    assert folder_map["neogeocd"] == "ngcd"
    assert folder_map["supergrafx"] == "sgfx"
    assert folder_map["wswan"] == "ws"
    assert folder_map["wswanc"] == "wsc"
    assert folder_map["vectrex"] == "vertical"
    assert folder_map["nds"] == "generic"
    assert folder_map["ports"] == "generic"


def test_vertical_folders_set():
    folder_names = {folder for folder, _ in CFW_FOLDERS}
    expected = {"arcade", "fbneo", "mame", "wswan", "wswanc", "lynx"}
    assert VERTICAL_FOLDERS == expected
    assert VERTICAL_FOLDERS.issubset(folder_names)
