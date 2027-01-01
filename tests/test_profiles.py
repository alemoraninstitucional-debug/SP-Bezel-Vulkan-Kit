from pathlib import Path

from spkit.profiles import PROFILES, Profile, profile_for, viewport, write_tsv


def test_viewport_values():
    p_4_3 = Profile("test_4_3", (4, 3), "side", "nes")
    p_10_9 = Profile("test_10_9", (10, 9), "side", "gb")
    p_3_2 = Profile("test_3_2", (3, 2), "none", "gba")
    p_3_4 = Profile("test_3_4", (3, 4), "side", "vertical")
    p_psp = Profile("test_psp", (16, 9), "top", "psp")

    # 720x480 panel
    assert viewport(p_4_3, 720, 480) == (40, 0, 640, 480)
    assert viewport(p_10_9, 720, 480) == (93, 0, 533, 480)
    assert viewport(p_3_2, 720, 480) == (0, 0, 720, 480)
    assert viewport(p_3_4, 720, 480) == (180, 0, 360, 480)
    assert viewport(p_psp, 720, 480) == (0, 0, 720, 405)

    # 1280x720 HDMI
    assert viewport(p_psp, 1280, 720) == (0, 0, 1280, 720)
    assert viewport(p_4_3, 1280, 720) == (160, 0, 960, 720)
    assert viewport(p_3_2, 1280, 720) == (100, 0, 1080, 720)
    assert viewport(p_3_4, 1280, 720) == (370, 0, 540, 720)


def test_profile_for():
    assert (
        profile_for(
            "Nintendo Game Boy",
            "/mnt/sdcard/ROMS/GB/x.gb",
            "gambatte_libretro.so",
        ).key
        == "gb"
    )
    assert (
        profile_for(
            "Arcade",
            "/ROMS/Arcade/Vertical/1942.zip",
            "fbneo_libretro.so",
        ).key
        == "vertical"
    )
    assert (
        profile_for(
            "Unknown Thing",
            "/ROMS/zzz/a.bin",
            "x.so",
        ).key
        == "generic"
    )
    assert (
        profile_for(
            "GCE - Vectrex",
            "/mnt/sdcard/ROMS/Vectrex/minestorm.vec",
            "vecx_libretro.so",
        ).key
        == "vertical"
    )

    gba = profile_for(
        "Nintendo Game Boy Advance",
        "/mnt/sdcard/ROMS/GBA/metroid.gba",
        "mgba_libretro.so",
    )
    assert gba.key == "gba"
    assert gba.layout == "none"
    assert viewport(gba, 720, 480) == (0, 0, 720, 480)


def test_profile_specificity_and_fallbacks():
    # Longest / most specific keyword wins
    assert profile_for("Nintendo Game Boy Color", "/ROMS/GBC/zelda.gbc", "gambatte_libretro.so").key == "gbc"
    assert profile_for("Nintendo Game Boy Advance", "/ROMS/GBA/minish.gba", "mgba_libretro.so").key == "gba"
    assert profile_for("Sega - Mega Drive - Genesis", "/ROMS/Genesis/sonic.md", "genesis_plus_gx_libretro.so").key == "md"
    assert profile_for("Sega - Mega-CD - Sega CD", "/ROMS/MegaCD/soniccd.chd", "genesis_plus_gx_libretro.so").key == "megacd"
    assert profile_for("Nintendo - Super Famicom", "/ROMS/SFC/chrono.sfc", "snes9x_libretro.so").key == "sfc"
    assert profile_for("Nintendo - Famicom Disk System", "/ROMS/FDS/zelda.fds", "fceumm_libretro.so").key == "fds"
    assert profile_for("NEC - PC Engine CD - TurboGrafx-CD", "/ROMS/PCECD/rondo.chd", "mednafen_pce_fast_libretro.so").key == "pcecd"
    assert profile_for("NEC - PC Engine SuperGrafx", "/ROMS/SGFX/ghouls.sgx", "mednafen_supergrafx_libretro.so").key == "sgfx"
    assert profile_for("SNK - Neo Geo Pocket Color", "/ROMS/NGPC/match.ngc", "mednafen_ngp_libretro.so").key == "ngpc"
    assert profile_for("SNK - Neo Geo CD", "/ROMS/NGCD/slug.chd", "neocd_libretro.so").key == "ngcd"
    assert profile_for("Bandai - WonderSwan Color", "/ROMS/WSC/ff.wsc", "mednafen_wswan_libretro.so").key == "wsc"
    assert profile_for("Sony - PlayStation Portable", "/ROMS/PSP/patapon.iso", "ppsspp_libretro.so").key == "psp"
    assert profile_for("Sony - PlayStation", "/ROMS/PS1/ff7.chd", "pcsx_rearmed_libretro.so").key == "psx"

    # Case-insensitive /TATE/ path wins
    assert profile_for("WonderSwan", "/mnt/sdcard/ROMS/WS/tate/gunpey.ws", "mednafen_wswan_libretro.so").key == "vertical"
    # Filename containing 'Vertical' must not force vertical profile
    assert profile_for("Virtual Boy", "/ROMS/VB/Vertical Force.vb", "mednafen_vb_libretro.so").key == "vb"

    # Folder-only match (empty system_name, as in launch hook)
    assert profile_for("", "/mnt/sdcard/ROMS/SNES/smw.sfc", "snes9x_libretro.so").key == "snes"
    assert profile_for("", "/mnt/sdcard/ROMS/PICO-8/celeste.p8", "fake08_libretro.so").key == "pico8"

    # Core-only fallback when system name and folder are unknown
    assert profile_for("", "/ROMS/misc/game.bin", "pcsx_rearmed_libretro.so").key == "psx"
    assert profile_for("", "/ROMS/misc/game.bin", "handy_libretro.so").key == "lynx"
    assert profile_for("", "/ROMS/misc/game.bin", "vecx_libretro.so").key == "vertical"


def test_profiles_table_and_invariants():
    expected_keys = {
        "nes", "famicom", "fds", "snes", "sfc", "n64",
        "gb", "gbc", "gba", "vb", "pokemini",
        "sms", "gg", "md", "megacd", "32x", "saturn", "dc", "sg1000",
        "pce", "pcecd", "sgfx", "pcfx",
        "neogeo", "ngcd", "ngp", "ngpc",
        "ws", "wsc", "lynx",
        "a2600", "a5200", "a7800", "jaguar", "atarist",
        "coleco", "intv", "odyssey2",
        "msx", "c64", "amiga", "zx", "cpc",
        "psx", "psp", "3do", "arcade", "dos", "scummvm", "pico8",
        "generic", "vertical",
    }
    assert expected_keys.issubset(set(PROFILES.keys()))
    assert PROFILES["pokemini"].aspect == (3, 2)
    assert PROFILES["pokemini"].layout == "side"
    assert PROFILES["psp"].aspect == (16, 9)
    assert PROFILES["psp"].layout == "top"
    assert PROFILES["pico8"].aspect == (1, 1)
    assert PROFILES["vb"].aspect == (384, 224)
    assert PROFILES["lynx"].aspect == (160, 102)
    assert PROFILES["ws"].aspect == (14, 9)
    assert PROFILES["wsc"].aspect == (14, 9)
    assert PROFILES["ngp"].aspect == (20, 19)
    assert PROFILES["ngpc"].aspect == (20, 19)

    for key, prof in PROFILES.items():
        assert prof.key == key
        assert prof.layout in ("side", "top", "none")
        assert prof.aspect[0] > 0 and prof.aspect[1] > 0
        for out_w, out_h in ((720, 480), (1280, 720)):
            x, y, w, h = viewport(prof, out_w, out_h)
            assert 0 <= x and 0 <= y
            assert w > 0 and h > 0
            assert x + w <= out_w
            assert y + h <= out_h


def test_write_tsv(tmp_path: Path):
    tsv_path = tmp_path / "profiles.tsv"
    write_tsv(tsv_path)
    raw = tsv_path.read_bytes()
    assert b"\r\n" not in raw

    lines = raw.decode("utf-8").splitlines()
    assert len(lines) == len(PROFILES)
    seen = set()
    for line in lines:
        cols = line.split("\t")
        assert len(cols) == 7
        key, aw, ah, layout, style, _kws, _cores = cols
        assert key in PROFILES
        seen.add(key)
        prof = PROFILES[key]
        assert (int(aw), int(ah)) == prof.aspect
        assert layout == prof.layout
        assert style == prof.style
    assert seen == set(PROFILES.keys())


def test_pixeltether_link_cores():
    from spkit.profiles import profile_for
    cases = {
        "gpsp_pixeltether_libretro.so": "gba",
        "gambatte_pixeltether_libretro.so": "gb",
        "nes_pixeltether_libretro.so": "nes",
        "snes_pixeltether_libretro.so": "snes",
        "neogeo_pixeltether_libretro.so": "neogeo",
        "psx_pixeltether_libretro.so": "psx",
        "n64_pixeltether_libretro.so": "n64",
        "n64vk_pixeltether_libretro.so": "n64",
        "n64gl_pixeltether_libretro.so": "n64",
        "psxvk_pixeltether_libretro.so": "psx",
        "psxgl_pixeltether_libretro.so": "psx",
    }
    for core, key in cases.items():
        assert profile_for("", "/mnt/sdcard/ROMS/zzz/game.bin", core).key == key, core
    # GBC content keeps its folder-based profile even on the shared Gambatte link core
    assert profile_for("", "/mnt/sdcard/ROMS/GBC/game.gbc", "gambatte_pixeltether_libretro.so").key == "gbc"
