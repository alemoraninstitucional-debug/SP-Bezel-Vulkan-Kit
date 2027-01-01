import os
from pathlib import Path
import shutil
import subprocess
from typing import Dict, Optional

import pytest

from spkit.profiles import profile_for, viewport, write_tsv

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_PATH = REPO_ROOT / "device" / "hook.sh"


def _sh_bin() -> str:
    sh = shutil.which("sh")
    assert sh is not None, "POSIX sh executable not found on PATH"
    return sh


def _setup_env(
    tmp_path: Path,
    *,
    hdmi_state: Optional[str] = "0",
    hdmi_node_exists: bool = True,
    ext_w: Optional[str] = "1280",
    ext_h: Optional[str] = "720",
    lcd_w: Optional[str] = "720",
    lcd_h: Optional[str] = "480",
    write_profiles: bool = True,
) -> Dict[str, Path]:
    spkit_dir = tmp_path / "spkit"
    spkit_dir.mkdir(parents=True, exist_ok=True)
    if write_profiles:
        write_tsv(spkit_dir / "profiles.tsv")

    dev_dir = tmp_path / "dev"
    screen_dir = dev_dir / "screen"
    ext_dir = screen_dir / "external"
    ext_dir.mkdir(parents=True, exist_ok=True)

    hdmi_node = tmp_path / "hdmi_cable_state"
    if hdmi_node_exists and hdmi_state is not None:
        hdmi_node.write_text(f"{hdmi_state}\n", encoding="utf-8", newline="\n")

    if hdmi_state is not None or not hdmi_node_exists:
        (screen_dir / "hdmi").write_text(
            f"{hdmi_node.as_posix()}\n", encoding="utf-8", newline="\n"
        )

    if ext_w is not None:
        (ext_dir / "width").write_text(f"{ext_w}\n", encoding="utf-8", newline="\n")
    if ext_h is not None:
        (ext_dir / "height").write_text(f"{ext_h}\n", encoding="utf-8", newline="\n")
    if lcd_w is not None:
        (screen_dir / "width").write_text(f"{lcd_w}\n", encoding="utf-8", newline="\n")
    if lcd_h is not None:
        (screen_dir / "height").write_text(f"{lcd_h}\n", encoding="utf-8", newline="\n")

    out_cfg = tmp_path / "spkit.cfg"
    ra_info = tmp_path / "ra_info"
    ra_info.mkdir(parents=True, exist_ok=True)
    ra_cfg = tmp_path / "ra_cfg"
    ra_cfg.mkdir(parents=True, exist_ok=True)
    return {
        "spkit_dir": spkit_dir,
        "dev_dir": dev_dir,
        "out_cfg": out_cfg,
        "ra_info": ra_info,
        "ra_cfg": ra_cfg,
    }


def _run_hook(
    paths: Dict[str, Path],
    *,
    rom_file: str,
    core: str = "",
    ra_args: str = "",
) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["SPKIT_DIR"] = paths["spkit_dir"].as_posix()
    env["SPKIT_DEV"] = paths["dev_dir"].as_posix()
    env["SPKIT_OUT"] = paths["out_cfg"].as_posix()
    if "ra_info" in paths:
        env["SPKIT_RAINFO"] = paths["ra_info"].as_posix()
    if "ra_cfg" in paths:
        env["SPKIT_RACFG"] = paths["ra_cfg"].as_posix()
    if "log_dir" in paths:
        env["SPKIT_LOGDIR"] = paths["log_dir"].as_posix()
    env["FILE"] = rom_file
    env["CORE"] = core
    env["RA_ARGS"] = ra_args

    return subprocess.run(
        [_sh_bin(), "-c", '. device/hook.sh; printf %s "$RA_ARGS"'],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _parse_cfg(path: Path) -> Dict[str, str]:
    data: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, val = line.split("=", 1)
        data[key.strip()] = val.strip().strip('"')
    return data


def test_hook_has_lf_line_endings():
    raw = HOOK_PATH.read_bytes()
    assert b"\r\n" not in raw
    assert raw.endswith(b"\n")


def test_hdmi_active_snes(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="1", ext_w="1280", ext_h="720")
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/Super Mario World.sfc",
        core="snes9x_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"

    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    assert 'aspect_ratio_index = "20"' in cfg_text
    assert 'video_aspect_ratio = "1.333333"' in cfg_text

    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_scale_integer"] == "false"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay_enable"] == "true"
    assert cfg["input_overlay_opacity"] == "1.000000"
    assert cfg["input_overlay"].endswith("snes/hdmi.cfg")


def test_hdmi_inactive_uses_lcd(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_scale_integer"] == "false"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay_enable"] == "true"
    assert cfg["input_overlay"].endswith("snes/lcd.cfg")


def test_hdmi_node_missing_falls_back_to_lcd(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state=None, hdmi_node_exists=False)
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("snes/lcd.cfg")


def test_empty_size_files_fall_back_to_720x480_lcd(tmp_path: Path):
    paths = _setup_env(
        tmp_path,
        hdmi_state="1",
        ext_w="",
        ext_h="",
        lcd_w=None,
        lcd_h=None,
    )
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("snes/lcd.cfg")


def test_appends_to_existing_ra_args(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
        ra_args="--appendconfig=/a.cfg",
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig=/a.cfg|{paths['out_cfg'].as_posix()}"


def test_unknown_folder_falls_back_to_generic(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/zzz/a.bin",
        core="x.so",
    )
    assert res.returncode == 0, res.stderr
    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay_enable"] == "true"
    assert cfg["input_overlay"].endswith("generic/lcd.cfg")


def test_gba_layout_none_on_lcd_and_overlay_on_hdmi(tmp_path: Path):
    # On 720x480 LCD, 3:2 fills full screen -> overlay disabled
    paths_lcd = _setup_env(tmp_path / "lcd", hdmi_state="0")
    res_lcd = _run_hook(
        paths_lcd,
        rom_file="/mnt/sdcard/ROMS/GBA/metroid.gba",
        core="mgba_libretro.so",
    )
    assert res_lcd.returncode == 0, res_lcd.stderr
    cfg_lcd = _parse_cfg(paths_lcd["out_cfg"])
    assert cfg_lcd["aspect_ratio_index"] == "20"
    assert cfg_lcd["video_aspect_ratio"] == "1.500000"
    assert cfg_lcd["video_scale_integer"] == "false"
    assert cfg_lcd["video_viewport_bias_x"] == "0.500000"
    assert cfg_lcd["video_viewport_bias_y"] == "0.500000"
    assert cfg_lcd["input_overlay_enable"] == "false"

    # On 1280x720 HDMI, 3:2 is 1080x720 -> overlay enabled
    paths_hdmi = _setup_env(tmp_path / "hdmi", hdmi_state="1")
    res_hdmi = _run_hook(
        paths_hdmi,
        rom_file="/mnt/sdcard/ROMS/GBA/metroid.gba",
        core="mgba_libretro.so",
    )
    assert res_hdmi.returncode == 0, res_hdmi.stderr
    cfg_hdmi = _parse_cfg(paths_hdmi["out_cfg"])
    assert cfg_hdmi["aspect_ratio_index"] == "20"
    assert cfg_hdmi["video_aspect_ratio"] == "1.500000"
    assert cfg_hdmi["video_scale_integer"] == "false"
    assert cfg_hdmi["video_viewport_bias_x"] == "0.500000"
    assert cfg_hdmi["video_viewport_bias_y"] == "0.500000"
    assert cfg_hdmi["input_overlay_enable"] == "true"
    assert cfg_hdmi["input_overlay"].endswith("gba/hdmi.cfg")


def test_missing_tsv_leaves_ra_args_unchanged_and_exits_zero(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0", write_profiles=False)
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
        ra_args="--appendconfig=/orig.cfg",
    )
    assert res.returncode == 0
    assert res.stdout == "--appendconfig=/orig.cfg"
    assert not paths["out_cfg"].exists()


def test_psp_top_layout_lcd_and_fullscreen_hdmi(tmp_path: Path):
    paths_lcd = _setup_env(tmp_path / "lcd", hdmi_state="0")
    res_lcd = _run_hook(
        paths_lcd,
        rom_file="/mnt/sdcard/ROMS/PSP/patapon.iso",
        core="ppsspp_libretro.so",
    )
    assert res_lcd.returncode == 0, res_lcd.stderr
    assert "custom_viewport" not in paths_lcd["out_cfg"].read_text(encoding="utf-8")
    cfg_lcd = _parse_cfg(paths_lcd["out_cfg"])
    assert cfg_lcd["aspect_ratio_index"] == "20"
    assert cfg_lcd["video_aspect_ratio"] == "1.777778"
    assert cfg_lcd["video_scale_integer"] == "false"
    assert cfg_lcd["video_viewport_bias_x"] == "0.500000"
    assert cfg_lcd["video_viewport_bias_y"] == "0.000000"
    assert cfg_lcd["input_overlay_enable"] == "true"
    assert cfg_lcd["input_overlay"].endswith("psp/lcd.cfg")

    paths_hdmi = _setup_env(tmp_path / "hdmi", hdmi_state="1")
    res_hdmi = _run_hook(
        paths_hdmi,
        rom_file="/mnt/sdcard/ROMS/PSP/patapon.iso",
        core="ppsspp_libretro.so",
    )
    assert res_hdmi.returncode == 0, res_hdmi.stderr
    assert "custom_viewport" not in paths_hdmi["out_cfg"].read_text(encoding="utf-8")
    cfg_hdmi = _parse_cfg(paths_hdmi["out_cfg"])
    assert cfg_hdmi["aspect_ratio_index"] == "20"
    assert cfg_hdmi["video_aspect_ratio"] == "1.777778"
    assert cfg_hdmi["video_scale_integer"] == "false"
    assert cfg_hdmi["video_viewport_bias_x"] == "0.500000"
    assert cfg_hdmi["video_viewport_bias_y"] == "0.500000"
    assert cfg_hdmi["input_overlay_enable"] == "false"


def test_vertical_tate_and_nested_folder_and_core_matching(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")

    # /Vertical/ segment wins
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/Arcade/Vertical/1942.zip",
        core="fbneo_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "0.750000"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("vertical/lcd.cfg")

    # /tate/ case-insensitive segment wins
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/WS/tate/gunpey.ws",
        core="mednafen_wswan_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["video_aspect_ratio"] == "0.750000"
    assert cfg["input_overlay"].endswith("vertical/lcd.cfg")

    # Filename containing 'Vertical' does NOT trigger vertical; VB keeps 384:224 centered
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/VB/Vertical Force.vb",
        core="mednafen_vb_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["video_aspect_ratio"] == "1.714286"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("vb/lcd.cfg")

    # Subfolder walking up to folder right below ROMS
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/Favorites/GBC/USA/zelda.gbc",
        core="gambatte_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["video_aspect_ratio"] == "1.111111"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("gbc/lcd.cfg")

    # Core prefix fallback (longest prefix wins: mesen-s -> snes, not nes)
    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/misc/game.sfc",
        core="mesen-s_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["input_overlay"].endswith("snes/lcd.cfg")


def test_safe_under_strict_set_eu_and_unwritable_out(tmp_path: Path):
    # Missing TSV with strict set -eu and unset RA_ARGS must exit 0 without error
    paths = _setup_env(tmp_path / "missing", hdmi_state="0", write_profiles=False)
    env = os.environ.copy()
    env["SPKIT_DIR"] = paths["spkit_dir"].as_posix()
    env["SPKIT_DEV"] = paths["dev_dir"].as_posix()
    env["SPKIT_OUT"] = paths["out_cfg"].as_posix()
    env["FILE"] = "/mnt/sdcard/ROMS/SNES/smw.sfc"
    env["CORE"] = "snes9x_libretro.so"
    env.pop("RA_ARGS", None)

    res = subprocess.run(
        [_sh_bin(), "-c", 'set -eu; . device/hook.sh; printf %s "${RA_ARGS:-}"'],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == ""

    # Unwritable SPKIT_OUT (parent dir missing) must leave RA_ARGS untouched and exit 0
    paths2 = _setup_env(tmp_path / "badout", hdmi_state="0")
    paths2["out_cfg"] = tmp_path / "no_such_dir" / "spkit.cfg"
    res2 = _run_hook(
        paths2,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
        ra_args="--appendconfig=/keep.cfg",
    )
    assert res2.returncode == 0
    assert res2.stdout == "--appendconfig=/keep.cfg"


def test_device_files_without_trailing_newline(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="1", ext_w="1280", ext_h="720")
    hdmi_node = tmp_path / "hdmi_cable_state"
    hdmi_node.write_text("1", encoding="utf-8")
    (paths["dev_dir"] / "screen" / "hdmi").write_text(
        hdmi_node.as_posix(), encoding="utf-8"
    )
    (paths["dev_dir"] / "screen" / "external" / "width").write_text("1280", encoding="utf-8")
    (paths["dev_dir"] / "screen" / "external" / "height").write_text("720", encoding="utf-8")

    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay"].endswith("snes/hdmi.cfg")


@pytest.mark.parametrize(
    "rom_file,core,hdmi_state,out_size",
    [
        ("/mnt/sdcard/ROMS/GB/tetris.gb", "gambatte_libretro.so", "0", (720, 480)),
        ("/mnt/sdcard/ROMS/GB/tetris.gb", "gambatte_libretro.so", "1", (1280, 720)),
        ("/mnt/sdcard/ROMS/WS/klonoa.ws", "mednafen_wswan_libretro.so", "0", (720, 480)),
        ("/mnt/sdcard/ROMS/Lynx/chips.lnx", "handy_libretro.so", "0", (720, 480)),
        ("/mnt/sdcard/ROMS/Lynx/chips.lnx", "handy_libretro.so", "1", (1280, 720)),
        ("/mnt/sdcard/ROMS/PICO-8/celeste.p8", "fake08_libretro.so", "0", (720, 480)),
        ("/mnt/sdcard/ROMS/NGPC/match.ngc", "mednafen_ngp_libretro.so", "0", (720, 480)),
        ("/mnt/sdcard/ROMS/Vectrex/minestorm.vec", "vecx_libretro.so", "1", (1280, 720)),
    ],
)
def test_matches_python_profile_for_and_viewport(
    tmp_path: Path, rom_file: str, core: str, hdmi_state: str, out_size
):
    out_w, out_h = out_size
    paths = _setup_env(
        tmp_path,
        hdmi_state=hdmi_state,
        ext_w=str(out_w),
        ext_h=str(out_h),
        lcd_w=str(out_w),
        lcd_h=str(out_h),
    )
    res = _run_hook(paths, rom_file=rom_file, core=core)
    assert res.returncode == 0, res.stderr

    expected_prof = profile_for("", rom_file, core)
    expected_vp = viewport(expected_prof, out_w, out_h)
    expected_mode = "hdmi" if hdmi_state == "1" else "lcd"
    expected_ar = f"{expected_prof.aspect[0] / expected_prof.aspect[1]:.6f}"
    expected_bias_y = (
        "0.000000"
        if expected_prof.layout == "top"
        and expected_mode == "lcd"
        and expected_vp[3] < out_h
        else "0.500000"
    )
    cfg_text = paths["out_cfg"].read_text(encoding="utf-8")
    assert "custom_viewport" not in cfg_text
    cfg = _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == expected_ar
    assert cfg["video_scale_integer"] == "false"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == expected_bias_y

    if expected_vp[2] < out_w or expected_vp[3] < out_h:
        assert cfg["input_overlay_enable"] == "true"
        assert cfg["input_overlay"].endswith(f"{expected_prof.style}/{expected_mode}.cfg")
    else:
        assert cfg["input_overlay_enable"] == "false"


# ---------------------------------------------------------------------------
# Task 10: content-directory override written by the hook
# ---------------------------------------------------------------------------


def test_override_written_from_info_file_and_rewritten_for_hdmi(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0", ext_w="1280", ext_h="720")
    (paths["ra_info"] / "gambatte_libretro.info").write_text(
        'display_name = "Nintendo - Game Boy / Color (Gambatte)"\n'
        'corename = "Gambatte"\n',
        encoding="utf-8",
        newline="\n",
    )

    rom_file = "/ROMS/GB/x.gb"
    res = _run_hook(paths, rom_file=rom_file, core="gambatte_libretro.so")
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"

    ovr = paths["ra_cfg"] / "Gambatte" / "GB.cfg"
    assert ovr.is_file()
    ovr_text = ovr.read_text(encoding="utf-8")
    assert "custom_viewport" not in ovr_text
    lines = ovr_text.splitlines()
    assert lines[0] == "# SPKIT managed"

    cfg = _parse_cfg(ovr)
    assert cfg == _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.111111"
    assert cfg["video_scale_integer"] == "false"
    assert cfg["video_viewport_bias_x"] == "0.500000"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert cfg["input_overlay_enable"] == "true"
    assert cfg["input_overlay_opacity"] == "1.000000"
    assert cfg["input_overlay"].endswith("gb/lcd.cfg")

    # Second launch in HDMI mode rewrites our managed file with HDMI values
    (tmp_path / "hdmi_cable_state").write_text("1\n", encoding="utf-8", newline="\n")
    res_hdmi = _run_hook(paths, rom_file=rom_file, core="gambatte_libretro.so")
    assert res_hdmi.returncode == 0, res_hdmi.stderr

    hdmi_text = ovr.read_text(encoding="utf-8")
    assert "custom_viewport" not in hdmi_text
    hdmi_lines = hdmi_text.splitlines()
    assert hdmi_lines[0] == "# SPKIT managed"
    cfg_hdmi = _parse_cfg(ovr)
    assert cfg_hdmi == _parse_cfg(paths["out_cfg"])
    assert cfg_hdmi["aspect_ratio_index"] == "20"
    assert cfg_hdmi["video_aspect_ratio"] == "1.111111"
    assert cfg_hdmi["video_viewport_bias_x"] == "0.500000"
    assert cfg_hdmi["video_viewport_bias_y"] == "0.500000"
    assert cfg_hdmi["input_overlay_enable"] == "true"
    assert cfg_hdmi["input_overlay"].endswith("gb/hdmi.cfg")


@pytest.mark.parametrize(
    "core,rom_file,expected_corename,expected_dir",
    [
        ("gpsp_pixeltether_libretro.so", "/ROMS/GBA/minish.gba", "PixelTether Link (gpSP)", "GBA"),
        ("gambatte_pixeltether_libretro.so", "/ROMS/GB/tetris.gb", "PixelTether Link (Gambatte)", "GB"),
        ("nes_pixeltether_libretro.so", "/ROMS/NES/smb.nes", "PixelTether Link (FCEUmm)", "NES"),
        ("snes_pixeltether_libretro.so", "/ROMS/SNES/smw.sfc", "PixelTether Link (Snes9x)", "SNES"),
        ("neogeo_pixeltether_libretro.so", "/ROMS/NEOGEO/mslug.zip", "PixelTether Link (FBNeo)", "NEOGEO"),
        ("psx_pixeltether_libretro.so", "/ROMS/PSX/ff7.chd", "PixelTether Link (PCSX-ReARMed)", "PSX"),
        ("n64_pixeltether_libretro.so", "/ROMS/N64/sm64.z64", "PixelTether Link (Mupen64Plus-Next)", "N64"),
        ("n64vk_pixeltether_libretro.so", "/ROMS/N64/sm64.z64", "PixelTether Link (Parallel N64 Vulkan)", "N64"),
        ("n64gl_pixeltether_libretro.so", "/ROMS/N64/sm64.z64", "PixelTether Link (Parallel N64 OpenGL)", "N64"),
        ("psxvk_pixeltether_libretro.so", "/ROMS/PSX/ff7.chd", "PixelTether Link (SwanStation Vulkan)", "PSX"),
        ("psxgl_pixeltether_libretro.so", "/ROMS/PSX/ff7.chd", "PixelTether Link (SwanStation OpenGL)", "PSX"),
    ],
)
def test_override_pixeltether_map_without_info_file(
    tmp_path: Path, core: str, rom_file: str, expected_corename: str, expected_dir: str
):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(paths, rom_file=rom_file, core=core)
    assert res.returncode == 0, res.stderr

    ovr = paths["ra_cfg"] / expected_corename / f"{expected_dir}.cfg"
    assert ovr.is_file()
    ovr_text = ovr.read_text(encoding="utf-8")
    lines = ovr_text.splitlines()
    assert lines[0] == "# SPKIT managed"
    cfg = _parse_cfg(ovr)
    assert cfg == _parse_cfg(paths["out_cfg"])
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_scale_integer"] == "false"

    lower_text = ovr_text.lower()
    for forbidden in ("run_ahead", "rewind", "preempt", "audio", "video_threaded"):
        assert forbidden not in lower_text

    # No core-level <name>/<name>.cfg or .opt files
    assert not (paths["ra_cfg"] / expected_corename / f"{expected_corename}.cfg").exists()
    assert list(paths["ra_cfg"].rglob("*.opt")) == []


def test_override_replaced_gpsp_and_gambatte_write_both_folders_and_log(tmp_path: Path):
    # gpsp_libretro.so writes to both gpSP and PixelTether Link (gpSP)
    paths_gpsp = _setup_env(tmp_path / "gpsp", hdmi_state="1", ext_w="1280", ext_h="720")
    (paths_gpsp["ra_info"] / "gpsp_libretro.info").write_text(
        'corename = "gpSP"\n', encoding="utf-8", newline="\n"
    )
    paths_gpsp["log_dir"] = tmp_path / "gpsp_logs"

    res = _run_hook(paths_gpsp, rom_file="/ROMS/GBA/minish.gba", core="gpsp_libretro.so")
    assert res.returncode == 0, res.stderr

    stock_ovr = paths_gpsp["ra_cfg"] / "gpSP" / "GBA.cfg"
    pt_ovr = paths_gpsp["ra_cfg"] / "PixelTether Link (gpSP)" / "GBA.cfg"
    assert stock_ovr.is_file()
    assert pt_ovr.is_file()
    assert stock_ovr.read_text(encoding="utf-8") == pt_ovr.read_text(encoding="utf-8")
    assert stock_ovr.read_text(encoding="utf-8").splitlines()[0] == "# SPKIT managed"
    assert _parse_cfg(stock_ovr) == _parse_cfg(paths_gpsp["out_cfg"])
    for forbidden in ("run_ahead", "rewind", "preempt", "audio", "video_threaded"):
        assert forbidden not in stock_ovr.read_text(encoding="utf-8").lower()
    assert list(paths_gpsp["ra_cfg"].rglob("*.opt")) == []
    assert not (paths_gpsp["ra_cfg"] / "gpSP" / "gpSP.cfg").exists()
    assert not (paths_gpsp["ra_cfg"] / "PixelTether Link (gpSP)" / "PixelTether Link (gpSP).cfg").exists()

    log_text = (paths_gpsp["log_dir"] / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert stock_ovr.as_posix() in log_text
    assert pt_ovr.as_posix() in log_text

    # gambatte_libretro.so writes to both Gambatte and PixelTether Link (Gambatte)
    paths_gb = _setup_env(tmp_path / "gambatte", hdmi_state="0")
    (paths_gb["ra_info"] / "gambatte_libretro.info").write_text(
        'corename = "Gambatte"\n', encoding="utf-8", newline="\n"
    )
    paths_gb["log_dir"] = tmp_path / "gb_logs"

    res_gb = _run_hook(paths_gb, rom_file="/ROMS/GB/tetris.gb", core="gambatte_libretro.so")
    assert res_gb.returncode == 0, res_gb.stderr

    gb_stock = paths_gb["ra_cfg"] / "Gambatte" / "GB.cfg"
    gb_pt = paths_gb["ra_cfg"] / "PixelTether Link (Gambatte)" / "GB.cfg"
    assert gb_stock.is_file()
    assert gb_pt.is_file()
    assert gb_stock.read_text(encoding="utf-8") == gb_pt.read_text(encoding="utf-8")
    gb_log = (paths_gb["log_dir"] / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert gb_stock.as_posix() in gb_log
    assert gb_pt.as_posix() in gb_log


def test_override_replaced_core_preserves_user_file_in_one_folder_and_writes_other(tmp_path: Path):
    user_bytes = b'aspect_ratio_index = "22"\ninput_overlay_enable = "false"\n'

    # Case 1: user file in stock folder (gpSP), PixelTether folder should still be written
    paths1 = _setup_env(tmp_path / "case1", hdmi_state="0")
    (paths1["ra_info"] / "gpsp_libretro.info").write_text(
        'corename = "gpSP"\n', encoding="utf-8", newline="\n"
    )
    paths1["log_dir"] = tmp_path / "logs1"
    stock1 = paths1["ra_cfg"] / "gpSP" / "GBA.cfg"
    stock1.parent.mkdir(parents=True, exist_ok=True)
    stock1.write_bytes(user_bytes)

    res1 = _run_hook(paths1, rom_file="/ROMS/GBA/minish.gba", core="gpsp_libretro.so")
    assert res1.returncode == 0, res1.stderr
    assert stock1.read_bytes() == user_bytes
    pt1 = paths1["ra_cfg"] / "PixelTether Link (gpSP)" / "GBA.cfg"
    assert pt1.is_file()
    assert pt1.read_text(encoding="utf-8").splitlines()[0] == "# SPKIT managed"
    assert _parse_cfg(pt1) == _parse_cfg(paths1["out_cfg"])
    log1 = (paths1["log_dir"] / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert stock1.as_posix() in log1
    assert pt1.as_posix() in log1

    # Case 2: user file in PixelTether folder, stock folder (gpSP) should still be written
    paths2 = _setup_env(tmp_path / "case2", hdmi_state="0")
    (paths2["ra_info"] / "gpsp_libretro.info").write_text(
        'corename = "gpSP"\n', encoding="utf-8", newline="\n"
    )
    paths2["log_dir"] = tmp_path / "logs2"
    pt2 = paths2["ra_cfg"] / "PixelTether Link (gpSP)" / "GBA.cfg"
    pt2.parent.mkdir(parents=True, exist_ok=True)
    pt2.write_bytes(user_bytes)

    res2 = _run_hook(paths2, rom_file="/ROMS/GBA/minish.gba", core="gpsp_libretro.so")
    assert res2.returncode == 0, res2.stderr
    assert pt2.read_bytes() == user_bytes
    stock2 = paths2["ra_cfg"] / "gpSP" / "GBA.cfg"
    assert stock2.is_file()
    assert stock2.read_text(encoding="utf-8").splitlines()[0] == "# SPKIT managed"
    assert _parse_cfg(stock2) == _parse_cfg(paths2["out_cfg"])
    log2 = (paths2["log_dir"] / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert stock2.as_posix() in log2
    assert pt2.as_posix() in log2


@pytest.mark.parametrize(
    "core",
    [
        "gpsp_pixeltether_stock.so",
        "gambatte_pixeltether_stock.so",
        "gpsp_libretro_pixeltether_stock.so",
        "gpsp_pixeltether_stock_libretro.so",
        "n64vk_pixeltether_stock.so",
        "n64gl_pixeltether_stock.so",
        "psxvk_pixeltether_stock.so",
        "psxgl_pixeltether_stock.so",
    ],
)
def test_override_pixeltether_stock_gets_no_pixeltether_folder(tmp_path: Path, core: str):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(paths, rom_file="/ROMS/GBA/minish.gba", core=core)
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"
    assert list(paths["ra_cfg"].rglob("*")) == []


@pytest.mark.parametrize(
    "core,expected_profile,expected_corename",
    [
        ("psx_pixeltether_libretro.so", "psx", "PixelTether Link (PCSX-ReARMed)"),
        ("n64_pixeltether_libretro.so", "n64", "PixelTether Link (Mupen64Plus-Next)"),
        ("n64vk_pixeltether_libretro.so", "n64", "PixelTether Link (Parallel N64 Vulkan)"),
        ("n64gl_pixeltether_libretro.so", "n64", "PixelTether Link (Parallel N64 OpenGL)"),
        ("psxvk_pixeltether_libretro.so", "psx", "PixelTether Link (SwanStation Vulkan)"),
        ("psxgl_pixeltether_libretro.so", "psx", "PixelTether Link (SwanStation OpenGL)"),
    ],
)
def test_pixeltether_psx_and_n64_profiles_via_hook(
    tmp_path: Path, core: str, expected_profile: str, expected_corename: str
):
    paths = _setup_env(tmp_path, hdmi_state="0")
    paths["log_dir"] = tmp_path / "logs"
    res = _run_hook(paths, rom_file="/mnt/sdcard/ROMS/zzz/game.bin", core=core)
    assert res.returncode == 0, res.stderr

    ovr = paths["ra_cfg"] / expected_corename / "zzz.cfg"
    assert ovr.is_file()
    cfg = _parse_cfg(ovr)
    assert cfg["input_overlay"].endswith(f"{expected_profile}/lcd.cfg")
    log_text = (paths["log_dir"] / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert f"profile={expected_profile}" in log_text


def test_override_preserves_existing_user_file_without_marker(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    (paths["ra_info"] / "gambatte_libretro.info").write_text(
        'corename = "Gambatte"\n', encoding="utf-8", newline="\n"
    )

    user_ovr = paths["ra_cfg"] / "Gambatte" / "GB.cfg"
    user_ovr.parent.mkdir(parents=True, exist_ok=True)
    user_bytes = b'aspect_ratio_index = "22"\r\ninput_overlay_enable = "false"\r\n'
    user_ovr.write_bytes(user_bytes)

    res = _run_hook(paths, rom_file="/ROMS/GB/x.gb", core="gambatte_libretro.so")
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"
    assert user_ovr.read_bytes() == user_bytes


def test_override_missing_info_and_unknown_core_still_appends_config(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    res = _run_hook(
        paths,
        rom_file="/ROMS/GB/x.gb",
        core="mystery_core_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"
    assert paths["out_cfg"].is_file()
    assert list(paths["ra_cfg"].rglob("*")) == []


def test_override_unwritable_racfg_still_appends_config(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("file\n", encoding="utf-8", newline="\n")
    paths["ra_cfg"] = blocker

    res = _run_hook(
        paths,
        rom_file="/ROMS/GBA/minish.gba",
        core="gpsp_pixeltether_libretro.so",
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig={paths['out_cfg'].as_posix()}"
    assert paths["out_cfg"].is_file()


# ---------------------------------------------------------------------------
# Task 14: diagnostics log (spkit_last_launch.txt)
# ---------------------------------------------------------------------------


def test_diagnostic_log_written_to_spkit_logdir(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    (paths["ra_info"] / "gambatte_libretro.info").write_text(
        'corename = "Gambatte"\n', encoding="utf-8", newline="\n"
    )
    paths["log_dir"] = tmp_path / "logs"

    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/GB/tetris.gb",
        core="gambatte_libretro.so",
    )
    assert res.returncode == 0, res.stderr

    ovr = paths["ra_cfg"] / "Gambatte" / "GB.cfg"
    assert ovr.is_file()
    assert _parse_cfg(ovr) == _parse_cfg(paths["out_cfg"])

    log_file = paths["log_dir"] / "spkit_last_launch.txt"
    assert log_file.is_file()
    log_text = log_file.read_text(encoding="utf-8")
    assert "gambatte_libretro.so" in log_text
    assert "Gambatte" in log_text
    assert "GB" in log_text
    assert ovr.as_posix() in log_text
    assert "720x480" in log_text
    assert "profile=gb" in log_text
    assert 'video_aspect_ratio = "1.111111"' in log_text
    assert "custom_viewport" not in log_text


def test_diagnostic_log_records_reason_when_override_skipped(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    paths["log_dir"] = tmp_path / "logs"

    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="mystery_core_libretro.so",
    )
    assert res.returncode == 0, res.stderr

    log_file = paths["log_dir"] / "spkit_last_launch.txt"
    assert log_file.is_file()
    log_text = log_file.read_text(encoding="utf-8")
    assert "mystery_core_libretro.so" in log_text
    assert "skipped:" in log_text
    assert "profile=snes" in log_text
    assert 'video_aspect_ratio = "1.333333"' in log_text


def test_unwritable_logdir_does_not_change_ra_args_or_override(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    (paths["ra_info"] / "snes9x_libretro.info").write_text(
        'corename = "Snes9x"\n', encoding="utf-8", newline="\n"
    )
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("file\n", encoding="utf-8", newline="\n")
    paths["log_dir"] = blocker

    res = _run_hook(
        paths,
        rom_file="/mnt/sdcard/ROMS/SNES/smw.sfc",
        core="snes9x_libretro.so",
        ra_args="--appendconfig=/orig.cfg",
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == f"--appendconfig=/orig.cfg|{paths['out_cfg'].as_posix()}"
    assert paths["out_cfg"].is_file()

    ovr = paths["ra_cfg"] / "Snes9x" / "SNES.cfg"
    assert ovr.is_file()
    assert _parse_cfg(ovr) == _parse_cfg(paths["out_cfg"])
    cfg = _parse_cfg(ovr)
    assert cfg["aspect_ratio_index"] == "20"
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_viewport_bias_y"] == "0.500000"
    assert blocker.read_text(encoding="utf-8") == "file\n"


def test_diagnostic_log_uses_get_var_rom_mount_when_logdir_unset(tmp_path: Path):
    paths = _setup_env(tmp_path, hdmi_state="0")
    (paths["ra_info"] / "snes9x_libretro.info").write_text(
        'corename = "Snes9x"\n', encoding="utf-8", newline="\n"
    )
    fake_mount = tmp_path / "sdcard"
    fake_mount.mkdir()

    env = os.environ.copy()
    env["SPKIT_DIR"] = paths["spkit_dir"].as_posix()
    env["SPKIT_DEV"] = paths["dev_dir"].as_posix()
    env["SPKIT_OUT"] = paths["out_cfg"].as_posix()
    env["SPKIT_RAINFO"] = paths["ra_info"].as_posix()
    env["SPKIT_RACFG"] = paths["ra_cfg"].as_posix()
    env.pop("SPKIT_LOGDIR", None)
    env["FILE"] = "/mnt/sdcard/ROMS/SNES/smw.sfc"
    env["CORE"] = "snes9x_libretro.so"
    env["RA_ARGS"] = ""
    env["FAKE_MOUNT"] = fake_mount.as_posix()

    res = subprocess.run(
        [
            _sh_bin(),
            "-c",
            'GET_VAR() { [ "$1" = "device" ] && [ "$2" = "storage/rom/mount" ] && printf %s "$FAKE_MOUNT"; }; '
            '. device/hook.sh; printf %s "$RA_ARGS"',
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    log_file = fake_mount / "MUOS" / "log" / "spkit_last_launch.txt"
    assert log_file.is_file()
    log_text = log_file.read_text(encoding="utf-8")
    assert "Snes9x" in log_text
    assert (paths["ra_cfg"] / "Snes9x" / "SNES.cfg").as_posix() in log_text
