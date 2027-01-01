import os
from pathlib import Path
import subprocess
from typing import Dict, List, Optional, Tuple

import pytest

from spkit.patch import (
    DEVICE_PPSSPP_INI_TEMPLATE,
    PPSSPP_FRAME_ID,
    PPSSPP_FRAME_INI,
    PPSSPP_FRAME_KEYS,
    PPSSPP_INI_MISSING_NOTE,
    PPSSPP_SECTION,
    Paths,
    _ini_section,
    _ini_section_values,
    install,
    restore,
)
from tests.test_hook import _sh_bin
from tests.test_muos2612 import (
    _make_payload_2612,
    _sha256,
    _snapshot_protected,
    _snapshot_tree,
    make_fake_2612_root,
)

EXPECTED_FRAME_DICT = dict(PPSSPP_FRAME_KEYS)


def _make_ini(variant: str, nl: str) -> bytes:
    if variant == "no_section":
        lines = [
            "[General]",
            "FirstRun = False",
            "[Graphics]",
            "BufferFiltering = 2",
            "InternalScreenRotation = 3",
            "DisplayOffsetX = 0.500000",
            "DisplayOffsetY = 0.500000",
            "DisplayScale = 1.000000",
            "DisplayStretch = False",
            "FrameSkip = 0",
        ]
        return (nl.join(lines) + nl).encode("utf-8")
    if variant == "existing_section":
        lines = [
            "[General]",
            "FirstRun = False",
            "[Graphics]",
            "FrameSkip = 1",
            "[DisplayLayout.Landscape]",
            "BufferFiltering = 2",
            "IgnoreScreenInsets = False",
            "Overlay = ",
            "DisplayStretch = True",
            "DisplayOffsetX = 0.400000",
            "DisplayOffsetY = 0.300000",
            "DisplayScale = 1.250000",
            "DisplayIntegerScale = True",
            "DisplayAspectRatio = 1.333333",
            "CustomKeep = 99",
            "[DisplayLayout.Portrait]",
            "DisplayOffsetY = 0.250000",
            "Overlay = PortraitCustom",
        ]
        return b"\xef\xbb\xbf" + (nl.join(lines) + nl).encode("utf-8")
    raise ValueError(variant)


def _setup_root(tmp_path: Path, variant: str, nl: str) -> Tuple[Paths, Path, bytes]:
    paths, _ = make_fake_2612_root(tmp_path, with_stage_overlay=False)
    payload = _make_payload_2612(tmp_path)
    orig = _make_ini(variant, nl)
    paths.ppsspp_ini.write_bytes(orig)
    return paths, payload, orig


def _lines_outside_section(text: str, section: str) -> List[str]:
    lines = text.splitlines(keepends=True)
    span = _ini_section(lines, section)
    if span is None:
        return lines
    return lines[: span[0]] + lines[span[1] :]


def _assert_nl_style(data: bytes, nl: str) -> None:
    if nl == "\r\n":
        assert b"\r\n" in data
        assert b"\n" not in data.replace(b"\r\n", b"")
    else:
        assert b"\r" not in data


def _run_ppsspp_hook(paths: Paths, device_mode: Optional[str]) -> None:
    conf = paths.resolve("/opt/muos/config")
    dm = conf / "boot" / "device_mode"
    if device_mode is None:
        if dm.exists():
            dm.unlink()
    else:
        dm.parent.mkdir(parents=True, exist_ok=True)
        dm.write_text(device_mode + "\n", encoding="utf-8")
    env = dict(
        os.environ,
        SPKIT_CONF=conf.as_posix(),
        SPKIT_PPSSPP_INI=paths.ppsspp_ini.as_posix(),
    )
    proc = subprocess.run(
        [_sh_bin(), "-c", '. "$1"; echo alive', "sh", paths.ppsspp_hook_sh.as_posix()],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "alive"


@pytest.mark.parametrize("variant", ["no_section", "existing_section"])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_install_frame_and_legacy_keys(tmp_path: Path, variant: str, nl: str):
    paths, payload, orig = _setup_root(tmp_path, variant, nl)
    orig_text = orig.decode("utf-8")

    res = install(paths, payload)
    assert res.ok is True

    assert (paths.ppsspp_frame_dir / "psp.png").read_bytes() == (
        payload / "psp" / "lcd.png"
    ).read_bytes()
    assert (paths.ppsspp_frame_dir / "overlay.ini").read_bytes() == PPSSPP_FRAME_INI.encode(
        "ascii"
    )

    after_bytes = paths.ppsspp_ini.read_bytes()
    assert after_bytes.startswith(b"\xef\xbb\xbf") == orig.startswith(b"\xef\xbb\xbf")
    _assert_nl_style(after_bytes, nl)

    after_text = after_bytes.decode("utf-8")
    land = _ini_section_values(after_text, PPSSPP_SECTION)
    assert land is not None
    for k, v in EXPECTED_FRAME_DICT.items():
        assert land.get(k) == v

    if variant == "no_section":
        assert land.get("BufferFiltering") == "2"
        assert land.get("InternalScreenRotation") == "3"
        # Every original line (before the blank separator + new section) is unchanged
        assert after_text.startswith(orig_text)
    else:
        assert _lines_outside_section(after_text, PPSSPP_SECTION) == _lines_outside_section(
            orig_text, PPSSPP_SECTION
        )
        assert land.get("BufferFiltering") == "2"
        assert land.get("IgnoreScreenInsets") == "False"
        assert land.get("CustomKeep") == "99"
        portrait = _ini_section_values(after_text, "[DisplayLayout.Portrait]")
        assert portrait == {"DisplayOffsetY": "0.250000", "Overlay": "PortraitCustom"}


@pytest.mark.parametrize("variant", ["no_section", "existing_section"])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_reinstall_idempotent_and_restore_byte_identical(
    tmp_path: Path, variant: str, nl: str
):
    paths, payload, _orig = _setup_root(tmp_path, variant, nl)
    tree_before = _snapshot_tree(paths.root)

    assert install(paths, payload).ok is True
    tree_after1 = _snapshot_tree(paths.root)

    assert install(paths, payload).ok is True
    assert _snapshot_tree(paths.root) == tree_after1

    assert restore(paths).ok is True
    assert _snapshot_tree(paths.root) == tree_before


@pytest.mark.parametrize("variant", ["no_section", "existing_section"])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_hook_hdmi_lcd_user_choices_and_template_reset(
    tmp_path: Path, variant: str, nl: str
):
    paths, payload, orig = _setup_root(tmp_path, variant, nl)
    assert install(paths, payload).ok is True
    after_install = paths.ppsspp_ini.read_bytes()

    # HDMI -> Overlay empty, never 0.421875, BOM & newlines preserved
    _run_ppsspp_hook(paths, "1")
    after_hdmi = paths.ppsspp_ini.read_bytes()
    assert after_hdmi.startswith(b"\xef\xbb\xbf") == orig.startswith(b"\xef\xbb\xbf")
    _assert_nl_style(after_hdmi, nl)
    assert b"0.421875" not in after_hdmi
    land_hdmi = _ini_section_values(after_hdmi.decode("utf-8"), PPSSPP_SECTION)
    assert land_hdmi is not None and land_hdmi.get("Overlay") == ""
    for k, v in EXPECTED_FRAME_DICT.items():
        if k != "Overlay":
            assert land_hdmi.get(k) == v
    if variant == "existing_section":
        assert _ini_section_values(after_hdmi.decode("utf-8"), "[DisplayLayout.Portrait]") == {
            "DisplayOffsetY": "0.250000",
            "Overlay": "PortraitCustom",
        }

    # HDMI again -> no change
    _run_ppsspp_hook(paths, "1")
    assert paths.ppsspp_ini.read_bytes() == after_hdmi

    # LCD -> back to SPKit/PSP, byte-identical to ini after install
    _run_ppsspp_hook(paths, "0")
    assert paths.ppsspp_ini.read_bytes() == after_install
    assert b"0.421875" not in paths.ppsspp_ini.read_bytes()

    # Missing device_mode = LCD
    _run_ppsspp_hook(paths, "1")
    assert paths.ppsspp_ini.read_bytes() == after_hdmi
    _run_ppsspp_hook(paths, None)
    assert paths.ppsspp_ini.read_bytes() == after_install

    # User-chosen Overlay values are untouched in both modes
    for user_ov in ("VulkanKit/PSP", "mine.png"):
        chosen = after_install.replace(
            ("Overlay = " + PPSSPP_FRAME_ID).encode("utf-8"),
            ("Overlay = " + user_ov).encode("utf-8"),
        )
        paths.ppsspp_ini.write_bytes(chosen)
        _run_ppsspp_hook(paths, "1")
        assert paths.ppsspp_ini.read_bytes() == chosen
        _run_ppsspp_hook(paths, "0")
        assert paths.ppsspp_ini.read_bytes() == chosen

    # User emptied Overlay on LCD (no .hdmi marker) -> untouched in both modes
    emptied = after_install.replace(
        ("Overlay = " + PPSSPP_FRAME_ID).encode("utf-8"),
        b"Overlay = ",
    )
    paths.ppsspp_ini.write_bytes(emptied)
    _run_ppsspp_hook(paths, "0")
    assert paths.ppsspp_ini.read_bytes() == emptied
    _run_ppsspp_hook(paths, "1")
    assert paths.ppsspp_ini.read_bytes() == emptied
    _run_ppsspp_hook(paths, "0")
    assert paths.ppsspp_ini.read_bytes() == emptied

    # Ini reset to muOS template (no Landscape section) -> frame comes back
    template = _make_ini("no_section", nl)
    paths.ppsspp_ini.write_bytes(template)
    _run_ppsspp_hook(paths, "0")
    rebuilt = paths.ppsspp_ini.read_bytes()
    _assert_nl_style(rebuilt, nl)
    assert b"0.421875" not in rebuilt
    land_rebuilt = _ini_section_values(rebuilt.decode("utf-8"), PPSSPP_SECTION)
    assert land_rebuilt is not None
    for k, v in EXPECTED_FRAME_DICT.items():
        assert land_rebuilt.get(k) == v
    assert land_rebuilt.get("BufferFiltering") == "2"
    assert land_rebuilt.get("InternalScreenRotation") == "3"


@pytest.mark.parametrize("variant", ["no_section", "existing_section"])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
@pytest.mark.parametrize("from_mode", ["0", "1"])
def test_restore_from_lcd_and_hdmi(
    tmp_path: Path, variant: str, nl: str, from_mode: str
):
    paths, payload, orig = _setup_root(tmp_path, variant, nl)
    assert not paths.ppsspp_overlays_dir.exists()

    assert install(paths, payload).ok is True
    _run_ppsspp_hook(paths, from_mode)

    assert restore(paths).ok is True
    assert paths.ppsspp_ini.read_bytes() == orig
    assert not paths.ppsspp_frame_dir.exists()
    assert not paths.ppsspp_overlays_dir.exists()


@pytest.mark.parametrize("preexisting_dir", [False, True])
@pytest.mark.parametrize("with_user_file", [False, True])
def test_restore_overlays_dir_ownership_and_user_files(
    tmp_path: Path, preexisting_dir: bool, with_user_file: bool
):
    paths, payload, orig = _setup_root(tmp_path, "no_section", "\n")
    user_file = paths.ppsspp_overlays_dir / "mine.png"
    if preexisting_dir:
        paths.ppsspp_overlays_dir.mkdir(parents=True, exist_ok=True)
    if with_user_file and preexisting_dir:
        user_file.write_bytes(b"USER-PNG")

    assert install(paths, payload).ok is True
    if with_user_file and not preexisting_dir:
        user_file.write_bytes(b"USER-PNG")

    assert restore(paths).ok is True
    assert paths.ppsspp_ini.read_bytes() == orig
    assert not paths.ppsspp_frame_dir.exists()
    if with_user_file:
        assert user_file.read_bytes() == b"USER-PNG"
        assert paths.ppsspp_overlays_dir.is_dir()
    elif preexisting_dir:
        assert paths.ppsspp_overlays_dir.is_dir()
    else:
        assert not paths.ppsspp_overlays_dir.exists()


@pytest.mark.parametrize("variant", ["no_section", "existing_section"])
@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_restore_after_ppsspp_rewrote_section_only_reverts_7_keys(
    tmp_path: Path, variant: str, nl: str
):
    paths, payload, orig = _setup_root(tmp_path, variant, nl)
    assert install(paths, payload).ok is True

    # Simulate PPSSPP rewriting ppsspp.ini with extra keys inside [DisplayLayout.Landscape]
    text = paths.ppsspp_ini.read_bytes().decode("utf-8")
    text = text.replace(
        PPSSPP_SECTION + nl,
        PPSSPP_SECTION + nl + "NewPPSSPPKey = 42" + nl + "AnotherKey = True" + nl,
        1,
    )
    text = text.replace("FrameSkip = ", "FrameSkip = 9 # edited", 1)
    paths.ppsspp_ini.write_bytes(text.encode("utf-8"))

    assert restore(paths).ok is True
    restored_bytes = paths.ppsspp_ini.read_bytes()
    assert restored_bytes.startswith(b"\xef\xbb\xbf") == orig.startswith(b"\xef\xbb\xbf")
    _assert_nl_style(restored_bytes, nl)

    restored = restored_bytes.decode("utf-8")
    land = _ini_section_values(restored, PPSSPP_SECTION)
    assert land is not None
    assert land.get("NewPPSSPPKey") == "42"
    assert land.get("AnotherKey") == "True"
    assert "FrameSkip = 9 # edited" in restored

    if variant == "no_section":
        # Original [Graphics] had the 4 display keys and no Overlay/DisplayIntegerScale/DisplayAspectRatio
        assert "Overlay" not in land
        assert "DisplayIntegerScale" not in land
        assert "DisplayAspectRatio" not in land
        assert land.get("DisplayStretch") == "False"
        assert land.get("DisplayOffsetX") == "0.500000"
        assert land.get("DisplayOffsetY") == "0.500000"
        assert land.get("DisplayScale") == "1.000000"
        assert land.get("BufferFiltering") == "2"
        assert land.get("InternalScreenRotation") == "3"
    else:
        orig_land = _ini_section_values(orig.decode("utf-8"), PPSSPP_SECTION)
        assert orig_land is not None
        for k, _v in PPSSPP_FRAME_KEYS:
            assert land.get(k) == orig_land.get(k)
        assert land.get("CustomKeep") == "99"
        assert _ini_section_values(restored, "[DisplayLayout.Portrait]") == {
            "DisplayOffsetY": "0.250000",
            "Overlay": "PortraitCustom",
        }


def test_ini_missing_copies_template_or_warns_without_creating(tmp_path: Path):
    # Case 1: template exists -> copied and frame installed
    paths1, _ = make_fake_2612_root(tmp_path / "with_tpl", with_stage_overlay=False)
    payload = _make_payload_2612(tmp_path)
    paths1.ppsspp_ini.unlink()
    tpl = paths1.resolve(DEVICE_PPSSPP_INI_TEMPLATE)
    tpl.parent.mkdir(parents=True, exist_ok=True)
    tpl.write_bytes(_make_ini("no_section", "\r\n"))

    res1 = install(paths1, payload)
    assert res1.ok is True
    assert PPSSPP_INI_MISSING_NOTE not in res1.message
    assert paths1.ppsspp_ini.is_file()
    land = _ini_section_values(paths1.ppsspp_ini.read_text(encoding="utf-8"), PPSSPP_SECTION)
    assert land is not None and land.get("Overlay") == PPSSPP_FRAME_ID
    assert (paths1.ppsspp_frame_dir / "psp.png").is_file()

    # Case 2: template missing too -> note emitted and nothing created
    paths2, _ = make_fake_2612_root(tmp_path / "no_tpl", with_stage_overlay=False)
    paths2.ppsspp_ini.unlink()

    res2 = install(paths2, payload)
    assert res2.ok is True
    assert PPSSPP_INI_MISSING_NOTE in res2.message
    assert not paths2.ppsspp_ini.exists()
    assert not paths2.ppsspp_frame_dir.exists()
    assert not paths2.ppsspp_overlays_dir.exists()


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_existing_old_offset_and_spkit_overlay_without_record_restores_cleanly(
    tmp_path: Path, nl: str
):
    paths, _ = make_fake_2612_root(tmp_path, with_stage_overlay=False)
    payload = _make_payload_2612(tmp_path)
    ini_lines = [
        "[General]",
        "FirstRun = False",
        "[DisplayLayout.Landscape]",
        "Overlay=SPKit/PSP",
        "DisplayStretch = False",
        "DisplayOffsetX = 0.500000",
        "DisplayOffsetY = 0.421875",
        "DisplayScale = 1.000000",
        "DisplayIntegerScale = False",
        "DisplayAspectRatio = 1.000000",
    ]
    paths.ppsspp_ini.write_bytes((nl.join(ini_lines) + nl).encode("utf-8"))

    assert install(paths, payload).ok is True
    assert restore(paths).ok is True

    land = _ini_section_values(paths.ppsspp_ini.read_text(encoding="utf-8"), PPSSPP_SECTION)
    assert land is not None
    assert land.get("DisplayOffsetY") == "0.500000"
    assert land.get("Overlay") == ""


def test_vulkan_kit_and_protected_files_untouched(tmp_path: Path):
    paths, _ = make_fake_2612_root(tmp_path, with_pixeltether=True, with_stage_overlay=False)
    payload = _make_payload_2612(tmp_path)

    vk_root = paths.resolve("/opt/muos/share/emulator/ppsspp-vulkan/.config/ppsspp/PSP")
    vk_files = {
        vk_root / "SYSTEM" / "ppsspp.ini": (
            b"[DisplayLayout.Landscape]\r\n"
            b"Overlay = VulkanKit/PSP\r\n"
            b"DisplayOffsetY = 0.500000\r\n"
        ),
        vk_root / "OVERLAYS" / "VulkanKit" / "overlay.ini": b"[PSP]\nImage=vk.png\n",
        vk_root / "OVERLAYS" / "VulkanKit" / "vk.png": b"VK-PNG",
        paths.resolve("/opt/muos/script/launch/ext-ppsspp-vulkan.sh"): (
            b"#!/bin/sh\n./PPSSPP \"$FILE\"\n"
        ),
        paths.resolve("/opt/muos/script/launch/ext-n64-vulkan.sh"): (
            b"#!/bin/sh\nretroarch \"$FILE\"\n"
        ),
    }
    for p, data in vk_files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def _vk_hashes() -> Dict[str, str]:
        return {p.relative_to(paths.root).as_posix(): _sha256(p) for p in vk_files}

    vk_before = _vk_hashes()
    protected_before = _snapshot_protected(paths.root)
    assert protected_before

    assert install(paths, payload).ok is True
    assert _vk_hashes() == vk_before
    assert _snapshot_protected(paths.root) == protected_before

    _run_ppsspp_hook(paths, "1")
    assert _vk_hashes() == vk_before
    assert _snapshot_protected(paths.root) == protected_before

    _run_ppsspp_hook(paths, "0")
    assert _vk_hashes() == vk_before
    assert _snapshot_protected(paths.root) == protected_before

    assert restore(paths).ok is True
    assert _vk_hashes() == vk_before
    assert _snapshot_protected(paths.root) == protected_before
