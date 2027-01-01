import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
from typing import Dict, List, Optional, Tuple

import pytest

from spkit.fb import Screen
from spkit.folders import (
    DEFAULT_ROM_MOUNT_FILE,
    LEGACY_ROM_MOUNT_FILE,
    _detect_rom_mount,
    load_systems,
    rom_mount_candidates,
)
from spkit.patch import (
    BLOCK_END,
    BLOCK_START,
    LR_GENERAL_UNEXPECTED_MSG,
    PIXELTETHER_MISSING_NOTE,
    PPSSPP_FRAME_ID,
    PPSSPP_SECTION,
    Paths,
    _ini_section_values,
    install,
    pixeltether_cores,
    restore,
    stage_overlay_supported,
    status,
)
from spkit.profiles import profile_for, write_tsv
from spkit.ui import (
    COL_TEXT_DIM,
    COL_WARN,
    PIXELTETHER_MISSING_WARNING,
    PIXELTETHER_READY_HINT,
    STAGE_OVERLAY_WARNING,
    UIApp,
    resolve_roms_root,
    stage_overlay_disabled,
)
from tests.test_hook import REPO_ROOT, _parse_cfg, _sh_bin

REAL_2612_LR_GENERAL = (
    "#!/bin/sh\n"
    "\n"
    ". /opt/muos/script/var/retro.sh\n"
    ". /opt/muos/script/var/launch.sh\n"
    "\n"
    "SETUP_SDL_ENVIRONMENT skip_blitter\n"
    "\n"
    'SET_VAR "system" "foreground_process" "retroarch"\n'
    "\n"
    "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
    "IS_SWAP=$(DETECT_CONTROL_SWAP)\n"
    "\n"
    "set -- -v -f\n"
    '[ -n "$RA_ARGS" ] && set -- "$@" "$RA_ARGS"\n'
    'retroarch "$@" -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
    "RC=$?\n"
    "\n"
    '[ "$IS_SWAP" -eq 1 ] && DETECT_CONTROL_SWAP\n'
    "\n"
    'exit "$RC"\n'
)

REAL_2612_EXT_PPSSPP = (
    "#!/bin/sh\n"
    "\n"
    ". /opt/muos/script/var/display.sh\n"
    ". /opt/muos/script/var/launch.sh\n"
    "\n"
    'PPSSPP_DIR="$MUOS_SHARE_DIR/emulator/ppsspp"\n'
    "\n"
    "SETUP_SDL_ENVIRONMENT\n"
    "\n"
    'cd "$PPSSPP_DIR" || exit\n'
    "\n"
    'SET_VAR "system" "foreground_process" "PPSSPP"\n'
    "\n"
    './PPSSPP --pause-menu-exit "$FILE"\n'
)

PPSSPP_INI_2612 = (
    b"[General]\r\n"
    b"FirstRun = False\r\n"
    b"[Graphics]\r\n"
    b"DisplayOffsetX = 0.500000\r\n"
    b"DisplayOffsetY = 0.500000\r\n"
    b"DisplayScale = 1.000000\r\n"
    b"DisplayStretch = False\r\n"
    b"FrameSkip = 0\r\n"
)


def _transparent_png() -> bytes:
    import io
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (16, 8), (0, 0, 0, 0)).save(buf, "PNG")
    return buf.getvalue()


def _make_payload_2612(tmp_path: Path) -> Path:
    payload = tmp_path / "payload"
    payload.mkdir(exist_ok=True)
    (payload / "hook.sh").write_bytes((REPO_ROOT / "device" / "hook.sh").read_bytes())
    (payload / "ppsspp_hook.sh").write_bytes(
        (REPO_ROOT / "device" / "ppsspp_hook.sh").read_bytes()
    )
    for style in ("gba", "gb", "snes", "sfc", "n64", "psp", "generic"):
        sdir = payload / style
        sdir.mkdir(exist_ok=True)
        (sdir / "lcd.cfg").write_bytes(b"overlays = 1\n")
        (sdir / "hdmi.cfg").write_bytes(b"overlays = 1\n")
        (sdir / "lcd.png").write_bytes(
            _transparent_png() if style == "gba" else ("LCD-" + style).encode("utf-8")
        )
        (sdir / "hdmi.png").write_bytes(("HDMI-" + style).encode("utf-8"))
    return payload


def _bundled_manifests_2612() -> Dict[str, dict]:
    return {
        "Nintendo/Nintendo Game Boy Advance.json": {
            "catalogue": "Nintendo Game Boy Advance",
            "friendly": ["gba", "gameboyadvance"],
            "libretro": {
                "gpsp": {"name": "gpSP", "core": "gpsp_libretro.so", "config": "gpSP"},
                "mgba": {"name": "mGBA", "core": "mgba_libretro.so", "config": "mGBA"},
            },
            "runtime": "libretro",
        },
        "Nintendo/Nintendo Game Boy.json": {
            "catalogue": "Nintendo Game Boy",
            "friendly": ["gb", "gameboy"],
            "libretro": {
                "gambatte": {
                    "name": "Gambatte",
                    "core": "gambatte_libretro.so",
                    "config": "Gambatte",
                },
            },
            "runtime": "libretro",
        },
        "Nintendo/Nintendo SNES - SFC.json": {
            "catalogue": "Nintendo SNES - SFC",
            "friendly": ["snes", "sfc"],
            "libretro": {
                "snes9x": {
                    "name": "Snes9x",
                    "core": "snes9x_libretro.so",
                    "config": "Snes9x",
                },
            },
            "runtime": "libretro",
        },
        "Nintendo/Nintendo N64.json": {
            "catalogue": "Nintendo N64",
            "friendly": ["n64"],
            "libretro": {
                "mupen64plus next": {
                    "name": "Mupen64Plus Next",
                    "core": "mupen64plus_next_libretro.so",
                    "config": "Mupen64Plus-Next",
                },
            },
            "runtime": "pickles",
        },
        "Sony/Sony PlayStation Portable.json": {
            "catalogue": "Sony PlayStation Portable",
            "friendly": ["psp", "ppsspp"],
            "libretro": {
                "ppsspp": {
                    "name": "PPSSPP",
                    "core": "ppsspp_libretro.so",
                    "config": "PPSSPP",
                },
            },
            "external": {
                "ppsspp": {
                    "name": "PPSSPP",
                    "core": "ext-ppsspp",
                    "launcher": "ppsspp.sh",
                },
            },
            "runtime": "external",
        },
        "Sony/Sony PlayStation 2.json": {
            "catalogue": "Sony PlayStation 2",
            "friendly": ["ps2"],
            "libretro": {
                "armsx2": {
                    "name": "ArmSX2",
                    "core": "armsx2_libretro.so",
                    "config": "armsx2",
                },
            },
            "runtime": "libretro",
        },
    }


def make_fake_2612_root(
    tmp_path: Path,
    *,
    with_pixeltether: bool = True,
    with_stage_overlay: bool = False,
    device_mode: str = "0",
    hdmi_cable: str = "0",
    rom_mount: str = "/mnt/sdcard",
    lr_general_text: str = REAL_2612_LR_GENERAL,
    ext_ppsspp_text: Optional[str] = REAL_2612_EXT_PPSSPP,
) -> Tuple[Paths, Path]:
    """Build a fake muOS 2612 device root in tmp_path (no /run/muos/device, no assign.json, no stage_overlay)."""
    root = tmp_path / "muos2612_root"
    paths = Paths(root)

    def _w(rel: str, data: bytes) -> Path:
        p = root / rel.lstrip("/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    # Fake sysfs HDMI cable node inside tmp_path
    hdmi_node = _w("sys/class/extcon/hdmi/cable.0/state", (hdmi_cable + "\n").encode("utf-8"))

    # /opt/muos/device/config/*
    _w("opt/muos/device/config/screen/width", b"720")
    _w("opt/muos/device/config/screen/height", b"480")
    _w("opt/muos/device/config/screen/internal/width", b"720")
    _w("opt/muos/device/config/screen/internal/height", b"480")
    _w("opt/muos/device/config/screen/external/width", b"1280")
    _w("opt/muos/device/config/screen/external/height", b"720")
    _w("opt/muos/device/config/screen/hdmi", hdmi_node.as_posix().encode("utf-8"))
    _w("opt/muos/device/config/storage/rom/mount", rom_mount.encode("utf-8"))
    _w("opt/muos/device/config/cpu/governor", b"/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    _w("opt/muos/device/config/cpu/max_freq", b"/sys/devices/system/cpu/cpu0/cpufreq/scaling_max_freq")
    _w("opt/muos/device/config/cpu/default", b"schedutil")

    # /opt/muos/config/boot/device_mode (no stage_overlay file!)
    _w("opt/muos/config/boot/device_mode", device_mode.encode("utf-8"))

    # Launch scripts and script/var/*.sh
    lr_path = _w("opt/muos/script/launch/lr-general.sh", lr_general_text.encode("utf-8"))
    try:
        os.chmod(str(lr_path), 0o755)
    except OSError:
        pass
    if ext_ppsspp_text is not None:
        ext_txt = ext_ppsspp_text
        if with_stage_overlay and "SETUP_STAGE_OVERLAY" not in ext_txt:
            ext_txt = ext_txt.replace(
                "SETUP_SDL_ENVIRONMENT\n",
                "SETUP_SDL_ENVIRONMENT\nSETUP_STAGE_OVERLAY\n",
                1,
            )
        ext_path = _w("opt/muos/script/launch/ext-ppsspp.sh", ext_txt.encode("utf-8"))
        try:
            os.chmod(str(ext_path), 0o755)
        except OSError:
            pass

    _w("opt/muos/script/var/launch.sh", b"#!/bin/sh\n# muOS 2612 launch helpers\n")
    _w("opt/muos/script/var/retro.sh", b"#!/bin/sh\n# muOS 2612 retro helpers\n")
    _w("opt/muos/script/var/display.sh", b"#!/bin/sh\n# muOS 2612 display helpers\n")

    # Existing RetroArch overlays and config dirs + ppsspp.ini
    (root / "opt/muos/share/emulator/retroarch/overlays").mkdir(parents=True, exist_ok=True)
    (root / "opt/muos/share/info/config").mkdir(parents=True, exist_ok=True)
    _w(
        "opt/muos/share/emulator/ppsspp/.config/ppsspp/PSP/SYSTEM/ppsspp.ini",
        PPSSPP_INI_2612,
    )

    # Bundled namespace manifests
    bundled = _bundled_manifests_2612()
    for rel_manifest, payload_obj in bundled.items():
        _w(
            "opt/muos/share/info/manifest/core/" + rel_manifest,
            (json.dumps(payload_obj, indent=2) + "\n").encode("utf-8"),
        )

    # Core .so and .info files
    stock_cores = {
        "gpsp_libretro": "gpSP",
        "mgba_libretro": "mGBA",
        "gambatte_libretro": "Gambatte",
        "snes9x_libretro": "Snes9x",
        "mupen64plus_next_libretro": "Mupen64Plus-Next",
        "ppsspp_libretro": "PPSSPP",
    }
    for stem, corename in stock_cores.items():
        _w("opt/muos/share/core/" + stem + ".so", ("ELF-" + stem).encode("utf-8"))
        _w(
            "opt/muos/share/emulator/retroarch/info/" + stem + ".info",
            ('corename = "%s"\n' % corename).encode("utf-8"),
        )

    if with_pixeltether:
        # User manifests from PixelTether in /run/muos/storage/info/manifest/core/Nintendo/
        gba_user = json.loads(json.dumps(bundled["Nintendo/Nintendo Game Boy Advance.json"]))
        gba_user["libretro"]["gpsp_pixeltether"] = {
            "name": "PixelTether Link (gpSP)",
            "core": "gpsp_pixeltether_libretro.so",
            "config": "PixelTether Link (gpSP)",
        }
        _w(
            "run/muos/storage/info/manifest/core/Nintendo/Nintendo Game Boy Advance.json",
            (json.dumps(gba_user, indent=2) + "\n").encode("utf-8"),
        )

        gb_user = json.loads(json.dumps(bundled["Nintendo/Nintendo Game Boy.json"]))
        gb_user["libretro"]["gambatte_pixeltether"] = {
            "name": "PixelTether Link (Gambatte)",
            "core": "gambatte_pixeltether_libretro.so",
            "config": "PixelTether Link (Gambatte)",
        }
        _w(
            "run/muos/storage/info/manifest/core/Nintendo/Nintendo Game Boy.json",
            (json.dumps(gb_user, indent=2) + "\n").encode("utf-8"),
        )

        _w("opt/muos/share/core/gpsp_pixeltether_libretro.so", b"ELF-gpsp-pt")
        _w("opt/muos/share/core/gambatte_pixeltether_libretro.so", b"ELF-gambatte-pt")
        _w("opt/muos/share/core/gpsp_pixeltether_stock.so", b"ELF-gpsp-stock")
        _w("opt/muos/share/core/gambatte_pixeltether_stock.so", b"ELF-gambatte-stock")
        _w(
            "opt/muos/share/emulator/retroarch/info/gpsp_pixeltether_libretro.info",
            b'corename = "PixelTether Link (gpSP)"\n',
        )
        _w(
            "opt/muos/share/emulator/retroarch/info/gambatte_pixeltether_libretro.info",
            b'corename = "PixelTether Link (Gambatte)"\n',
        )

    # Governor profiles under /opt/muos/share/info/content/<sys>/
    for sys_name in ("Nintendo Game Boy Advance", "Nintendo SNES - SFC"):
        base = "opt/muos/share/info/content/" + sys_name
        _w(base + "/core.gov", b"performance\n")
        _w(base + "/core.con", b"modern\n")
        _w(base + "/core.rac", b"retroarch.cfg\n")
        _w(base + "/game.gov", b"ondemand\n")

    assert not (root / "run/muos/device").exists()
    assert not list(root.rglob("assign.json"))
    assert not (root / "opt/muos/config/settings/advanced/stage_overlay").exists()
    return paths, hdmi_node


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_tree(root: Path) -> Tuple[List[str], Dict[str, bytes]]:
    dirs: List[str] = []
    files: Dict[str, bytes] = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            dirs.append(rel)
        elif p.is_file():
            files[rel] = p.read_bytes()
    return dirs, files


def _snapshot_protected(root: Path) -> Dict[str, str]:
    protected_prefixes = (
        "opt/muos/share/core/",
        "opt/muos/share/info/content/",
        "opt/muos/device/config/cpu/",
        "opt/muos/share/info/manifest/core/",
        "run/muos/storage/info/manifest/core/",
    )
    hashes: Dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if rel.startswith(protected_prefixes) or rel.endswith(".info"):
            hashes[rel] = _sha256(p)
    return hashes


def test_full_order_install_reinstall_restore_and_immutables(tmp_path: Path):
    paths, _hdmi = make_fake_2612_root(tmp_path, with_pixeltether=True)
    payload = _make_payload_2612(tmp_path)

    assert pixeltether_cores(paths) == ["gambatte_pixeltether", "gpsp_pixeltether"]
    assert stage_overlay_supported(paths) is False

    protected_before = _snapshot_protected(paths.root)
    assert protected_before
    tree_before = _snapshot_tree(paths.root)

    # 1. First install
    res1 = install(paths, payload)
    assert res1.ok is True
    assert status(paths) == "installed"
    assert PIXELTETHER_MISSING_NOTE not in res1.message
    assert _snapshot_protected(paths.root) == protected_before

    lr_text1 = paths.lr_general.read_text(encoding="utf-8")
    assert lr_text1.count(BLOCK_START) == 1
    assert lr_text1.count(BLOCK_END) == 1
    ext_text1 = paths.ext_ppsspp.read_text(encoding="utf-8")
    assert ext_text1.count(BLOCK_START) == 1
    assert ext_text1.count(BLOCK_END) == 1
    assert ext_text1.index(BLOCK_START) < ext_text1.index("./PPSSPP")
    land1 = _ini_section_values(
        paths.ppsspp_ini.read_text(encoding="utf-8"), PPSSPP_SECTION
    )
    assert land1 is not None and land1.get("Overlay") == PPSSPP_FRAME_ID
    assert (paths.pickles_core_dir / "gpsp_pixeltether.ini").is_file()
    assert (paths.pickles_core_dir / "gambatte_pixeltether.ini").is_file()
    assert not (paths.pickles_core_dir / "gpsp_pixeltether_stock.ini").exists()
    assert not (paths.pickles_core_dir / "gambatte_pixeltether_stock.ini").exists()

    tree_after_first = _snapshot_tree(paths.root)

    # 2. Reinstall: single SPKIT block, identical tree to first install
    res2 = install(paths, payload)
    assert res2.ok is True
    assert _snapshot_protected(paths.root) == protected_before
    lr_text2 = paths.lr_general.read_text(encoding="utf-8")
    assert lr_text2.count(BLOCK_START) == 1
    assert lr_text2.count(BLOCK_END) == 1
    ext_text2 = paths.ext_ppsspp.read_text(encoding="utf-8")
    assert ext_text2.count(BLOCK_START) == 1
    assert ext_text2.count(BLOCK_END) == 1
    assert _snapshot_tree(paths.root) == tree_after_first

    # 3. Restore: whole tree identical (paths + bytes) to before
    res3 = restore(paths)
    assert res3.ok is True
    assert status(paths) == "not_installed"
    assert _snapshot_protected(paths.root) == protected_before
    assert _snapshot_tree(paths.root) == tree_before


def test_install_without_pixeltether_then_cores_appear_and_reinstall(tmp_path: Path):
    paths, _hdmi = make_fake_2612_root(tmp_path, with_pixeltether=False)
    payload = _make_payload_2612(tmp_path)
    lr_orig = paths.lr_general.read_bytes()

    assert pixeltether_cores(paths) == []

    # First install without PixelTether cores: note present, ok=True
    res1 = install(paths, payload)
    assert res1.ok is True
    assert PIXELTETHER_MISSING_NOTE in res1.message
    assert not (paths.pickles_core_dir / "gpsp_pixeltether.ini").exists()
    assert not (paths.pickles_core_dir / "gambatte_pixeltether.ini").exists()

    # User adds a custom key to an existing Pickles ini between installs
    snes_ini = paths.pickles_core_dir / "snes9x.ini"
    assert snes_ini.is_file()
    snes_ini.write_text(
        snes_ini.read_text(encoding="utf-8") + "user_custom_key=keep_me\n",
        encoding="utf-8",
    )

    # PixelTether cores appear in /opt/muos/share/core (even without manifests listing them)
    (paths.core_dir / "gpsp_pixeltether_libretro.so").write_bytes(b"ELF-gpsp-pt")
    (paths.core_dir / "gambatte_pixeltether_libretro.so").write_bytes(b"ELF-gb-pt")
    (paths.core_dir / "gpsp_pixeltether_stock.so").write_bytes(b"ELF-gpsp-stock")
    assert pixeltether_cores(paths) == ["gambatte_pixeltether", "gpsp_pixeltether"]

    # Also test a pre-existing user key in gpsp_pixeltether.ini before second install
    gpsp_ini = paths.pickles_core_dir / "gpsp_pixeltether.ini"
    gpsp_orig = b"[settings]\nuser_pt_key=42\n"
    gpsp_ini.write_bytes(gpsp_orig)

    # Reinstall adds the missing Pickles inis without duplicating keys/blocks
    res2 = install(paths, payload)
    assert res2.ok is True
    assert PIXELTETHER_MISSING_NOTE not in res2.message
    assert paths.lr_general.read_text(encoding="utf-8").count(BLOCK_START) == 1
    assert paths.lr_general_backup.read_bytes() == lr_orig

    for core in ("gpsp_pixeltether", "gambatte_pixeltether"):
        txt = (paths.pickles_core_dir / (core + ".ini")).read_text(encoding="utf-8")
        assert txt.count("[settings]") == 1
        assert txt.count("overlay_source=2") == 1
        assert txt.count("overlay_opacity=100") == 1
    assert not (paths.pickles_core_dir / "gpsp_pixeltether_stock.ini").exists()

    # User keys survive
    snes_after = snes_ini.read_text(encoding="utf-8")
    assert "user_custom_key=keep_me" in snes_after
    assert snes_after.count("overlay_source=2") == 1
    assert snes_after.count("overlay_opacity=100") == 1
    assert "user_pt_key=42" in gpsp_ini.read_text(encoding="utf-8")

    # Restore restores pre-existing gpsp_pixeltether.ini and removes created gambatte_pixeltether.ini
    assert restore(paths).ok is True
    assert gpsp_ini.read_bytes() == gpsp_orig
    assert not (paths.pickles_core_dir / "gambatte_pixeltether.ini").exists()


@pytest.mark.parametrize(
    "bad_lr",
    [
        # No anchor
        "#!/bin/sh\nretroarch -v -f -L \"$MUOS_SHARE_DIR/core/$CORE\" \"$FILE\"\n",
        # Two anchors
        (
            "#!/bin/sh\n"
            "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
            "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
            'retroarch "$@" -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
        ),
        # Missing shebang
        'RA_ARGS=$(CONFIGURE_RETROARCH)\nretroarch -v -f "$FILE"\n',
        # No later non-comment retroarch line
        "#!/bin/sh\nRA_ARGS=$(CONFIGURE_RETROARCH)\n# retroarch -v -f $RA_ARGS\necho done\n",
    ],
)
def test_unexpected_lr_general_refuses_and_leaves_tree_unchanged(tmp_path: Path, bad_lr: str):
    paths, _hdmi = make_fake_2612_root(tmp_path, lr_general_text=bad_lr)
    payload = _make_payload_2612(tmp_path)
    tree_before = _snapshot_tree(paths.root)

    res = install(paths, payload)
    assert res.ok is False
    assert res.message == LR_GENERAL_UNEXPECTED_MSG
    assert _snapshot_tree(paths.root) == tree_before


def test_muos_updates_lr_general_reinstall_and_restore(tmp_path: Path):
    # Case 1: update -> reinstall -> restore gives UPDATED bytes
    paths1, _ = make_fake_2612_root(tmp_path / "case1")
    payload = _make_payload_2612(tmp_path)
    assert install(paths1, payload).ok is True

    updated_lr = (
        "#!/bin/sh\n"
        "# muOS 2612.1 update\n"
        "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
        'retroarch -v -f "$@" -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
    ).encode("utf-8")
    paths1.lr_general.write_bytes(updated_lr)
    assert status(paths1) == "hook_missing"

    assert install(paths1, payload).ok is True
    assert paths1.lr_general_backup.read_bytes() == updated_lr
    assert restore(paths1).ok is True
    assert paths1.lr_general.read_bytes() == updated_lr

    # Case 2: update WITHOUT reinstall -> restore keeps UPDATED bytes
    paths2, _ = make_fake_2612_root(tmp_path / "case2")
    assert install(paths2, payload).ok is True
    paths2.lr_general.write_bytes(updated_lr)
    assert restore(paths2).ok is True
    assert paths2.lr_general.read_bytes() == updated_lr

    # Case 3: trailing newline preservation when backup equals clean modulo newline
    no_nl_lr = (
        "#!/bin/sh\n"
        "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
        'retroarch -v -f "$FILE"'
    )
    paths3, _ = make_fake_2612_root(tmp_path / "case3", lr_general_text=no_nl_lr)
    orig_no_nl = paths3.lr_general.read_bytes()
    assert install(paths3, payload).ok is True
    assert install(paths3, payload).ok is True
    assert paths3.lr_general_backup.read_bytes() == orig_no_nl
    assert restore(paths3).ok is True
    assert paths3.lr_general.read_bytes() == orig_no_nl


def test_stage_overlay_2612_vs_2606_and_upgrade_cleanup(tmp_path: Path):
    payload = _make_payload_2612(tmp_path)

    # 2612 without stage overlay installs the native PPSSPP frame + hook block
    paths2612, _ = make_fake_2612_root(tmp_path / "r2612", with_stage_overlay=False)
    assert stage_overlay_supported(paths2612) is False

    res2612 = install(paths2612, payload)
    assert res2612.ok is True
    ext2612 = paths2612.ext_ppsspp.read_text(encoding="utf-8")
    assert ext2612.count(BLOCK_START) == 1
    assert ext2612.count(BLOCK_END) == 1
    assert ext2612.index(BLOCK_START) < ext2612.index("./PPSSPP")
    land2612 = _ini_section_values(
        paths2612.ppsspp_ini.read_text(encoding="utf-8"), PPSSPP_SECTION
    )
    assert land2612 is not None
    assert land2612.get("Overlay") == PPSSPP_FRAME_ID
    assert not list(paths2612.catalogue.rglob("ext-*.png"))
    assert not paths2612.ppsspp_ini_backup.exists()

    # 2606-like root with SETUP_STAGE_OVERLAY still patches ext-ppsspp.sh
    paths2606, _ = make_fake_2612_root(tmp_path / "r2606", with_stage_overlay=True)
    ext2606_orig = paths2606.ext_ppsspp.read_bytes()
    assert stage_overlay_supported(paths2606) is True

    res2606 = install(paths2606, payload)
    assert res2606.ok is True
    ext2606_patched = paths2606.ext_ppsspp.read_text(encoding="utf-8")
    assert ext2606_patched.count(BLOCK_START) == 1
    assert ext2606_patched.index(BLOCK_START) < ext2606_patched.index("./PPSSPP")
    assert list(paths2606.catalogue.rglob("ext-ppsspp.png"))
    assert not paths2606.ppsspp_frame_dir.exists()

    # Partial ppsspp.ini restore: put back only 4 display keys, preserve other changes
    modified_ini = (
        b"[General]\r\n"
        b"FirstRun = False\r\n"
        b"[Graphics]\r\n"
        b"DisplayOffsetX = 0.500000\r\n"
        b"DisplayOffsetY = 0.421875\r\n"
        b"DisplayScale = 1.250000\r\n"
        b"DisplayStretch = True\r\n"
        b"FrameSkip = 2\r\n"
        b"UserNewKey = Keep\r\n"
    )
    paths2606.ppsspp_ini.write_bytes(modified_ini)
    assert restore(paths2606).ok is True
    assert paths2606.ext_ppsspp.read_bytes() == ext2606_orig
    restored_ini = paths2606.ppsspp_ini.read_bytes()
    assert b"DisplayOffsetY = 0.500000\r\n" in restored_ini
    assert b"DisplayScale = 1.000000\r\n" in restored_ini
    assert b"DisplayStretch = False\r\n" in restored_ini
    assert b"FrameSkip = 2\r\n" in restored_ini
    assert b"UserNewKey = Keep\r\n" in restored_ini

    # Missing current ppsspp.ini stays missing on restore
    paths_miss, _ = make_fake_2612_root(tmp_path / "rmiss", with_stage_overlay=True)
    assert install(paths_miss, payload).ok is True
    paths_miss.ppsspp_ini.unlink()
    assert restore(paths_miss).ok is True
    assert not paths_miss.ppsspp_ini.exists()

    # Upgrade from 2606 (old SP Kit block in ext-ppsspp.sh) to 2612 (no SETUP_STAGE_OVERLAY):
    # restores [Graphics] display keys, drops ppsspp_ini_backup, installs native frame,
    # keeps old manifest entries for restore
    paths_up, _ = make_fake_2612_root(tmp_path / "rup", with_stage_overlay=True)
    assert install(paths_up, payload).ok is True
    assert paths_up.ppsspp_ini_backup.is_file()
    old_ext_ov = list(paths_up.catalogue.rglob("ext-ppsspp.png"))
    assert len(old_ext_ov) == 1
    # Simulate 2612 keeping block in ext-ppsspp.sh without SETUP_STAGE_OVERLAY + hook modified ini
    paths_up.ext_ppsspp.write_text(
        paths_up.ext_ppsspp.read_text(encoding="utf-8").replace("SETUP_STAGE_OVERLAY\n", ""),
        encoding="utf-8",
    )
    paths_up.ppsspp_ini.write_bytes(modified_ini)
    assert stage_overlay_supported(paths_up) is False

    res_up = install(paths_up, payload)
    assert res_up.ok is True
    up_ext = paths_up.ext_ppsspp.read_text(encoding="utf-8")
    assert up_ext.count(BLOCK_START) == 1
    assert up_ext.count(BLOCK_END) == 1
    assert up_ext.index(BLOCK_START) < up_ext.index("./PPSSPP")
    assert not paths_up.ppsspp_ini_backup.exists()
    up_ini_text = paths_up.ppsspp_ini.read_text(encoding="utf-8")
    assert _ini_section_values(up_ini_text, "[Graphics]") == {
        "DisplayOffsetX": "0.500000",
        "DisplayOffsetY": "0.500000",
        "DisplayScale": "1.000000",
        "DisplayStretch": "False",
        "FrameSkip": "2",
        "UserNewKey": "Keep",
    }
    up_land = _ini_section_values(up_ini_text, PPSSPP_SECTION)
    assert up_land is not None
    assert up_land.get("Overlay") == PPSSPP_FRAME_ID
    assert (paths_up.ppsspp_frame_dir / "psp.png").read_bytes() == (
        payload / "psp" / "lcd.png"
    ).read_bytes()
    assert (paths_up.ppsspp_frame_dir / "overlay.ini").is_file()
    # Old manifest created entry preserved -> restore still deletes old ext-ppsspp.png
    assert restore(paths_up).ok is True
    assert not old_ext_ov[0].exists()
    assert not paths_up.ppsspp_frame_dir.exists()

    # stage_overlay_supported also checks /opt/muos/script/var/*.sh and ext-*.sh
    paths_var, _ = make_fake_2612_root(tmp_path / "rvar", with_stage_overlay=False)
    assert stage_overlay_supported(paths_var) is False
    (paths_var.resolve("/opt/muos/script/var/display.sh")).write_bytes(
        b"#!/bin/sh\nSETUP_STAGE_OVERLAY() { :; }\n"
    )
    assert stage_overlay_supported(paths_var) is True

    # Unexpected ext-ppsspp.sh (two ./PPSSPP lines) on 2606 is left untouched with a note
    bad_ext = (
        "#!/bin/sh\n"
        "SETUP_STAGE_OVERLAY\n"
        './PPSSPP "$FILE"\n'
        './PPSSPP --alt "$FILE"\n'
    )
    paths_bad_ext, _ = make_fake_2612_root(
        tmp_path / "rbadext", with_stage_overlay=True, ext_ppsspp_text=bad_ext
    )
    bad_ext_orig = paths_bad_ext.ext_ppsspp.read_bytes()
    res_bad_ext = install(paths_bad_ext, payload)
    assert res_bad_ext.ok is True
    assert "PPSSPP" in res_bad_ext.message
    assert paths_bad_ext.ext_ppsspp.read_bytes() == bad_ext_orig


def _run_hook_2612(
    paths: Paths,
    *,
    rom_file: str,
    core: str,
    use_conf: bool = True,
    ra_args: str = "",
) -> Tuple[subprocess.CompletedProcess, Path]:
    spkit_dir = paths.spkit_dir
    spkit_dir.mkdir(parents=True, exist_ok=True)
    if not paths.profiles_tsv.is_file():
        write_tsv(paths.profiles_tsv)
    out_cfg = paths.root / "tmp" / "spkit.cfg"
    out_cfg.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["SPKIT_DIR"] = spkit_dir.as_posix()
    env["SPKIT_DEV"] = paths.resolve("/opt/muos/device/config").as_posix()
    if use_conf:
        env["SPKIT_CONF"] = paths.resolve("/opt/muos/config").as_posix()
    else:
        env.pop("SPKIT_CONF", None)
    env["SPKIT_OUT"] = out_cfg.as_posix()
    env["SPKIT_RAINFO"] = paths.resolve("/opt/muos/share/emulator/retroarch/info").as_posix()
    env["SPKIT_RACFG"] = paths.ra_config.as_posix()
    env["SPKIT_LOGDIR"] = (paths.root / "logs").as_posix()
    env["FILE"] = rom_file
    env["CORE"] = core
    env["RA_ARGS"] = ra_args

    proc = subprocess.run(
        [_sh_bin(), "-c", '. device/hook.sh; printf %s "$RA_ARGS"'],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc, out_cfg


@pytest.mark.parametrize(
    "core,folder,rom_name,core_dir,style,gba_console_disabled",
    [
        ("gpsp_pixeltether_libretro.so", "GBA", "minish.gba", "PixelTether Link (gpSP)", "gba", True),
        ("gambatte_pixeltether_libretro.so", "GB", "tetris.gb", "PixelTether Link (Gambatte)", "gb", False),
        ("mupen64plus_next_libretro.so", "N64", "sm64.z64", "Mupen64Plus-Next", "n64", False),
        ("snes9x_libretro.so", "SFC", "chrono.sfc", "Snes9x", "sfc", False),
    ],
)
@pytest.mark.parametrize("device_mode", ["0", "1"])
def test_hook_sh_on_fake_2612_root(
    tmp_path: Path,
    core: str,
    folder: str,
    rom_name: str,
    core_dir: str,
    style: str,
    gba_console_disabled: bool,
    device_mode: str,
):
    paths, _hdmi = make_fake_2612_root(tmp_path, device_mode=device_mode, hdmi_cable="0")
    rom_file = "/mnt/sdcard/ROMS/%s/%s" % (folder, rom_name)

    proc, out_cfg = _run_hook_2612(paths, rom_file=rom_file, core=core)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "--appendconfig=" + out_cfg.as_posix()

    ovr = paths.ra_config / core_dir / (folder + ".cfg")
    assert ovr.is_file()
    ovr_text = ovr.read_text(encoding="utf-8")
    assert ovr_text.splitlines()[0] == "# SPKIT managed"

    lower = ovr_text.lower()
    for forbidden in ("run_ahead", "rewind", "preempt", "audio", "video_threaded"):
        assert forbidden not in lower

    cfg = _parse_cfg(ovr)
    assert cfg == _parse_cfg(out_cfg)

    if gba_console_disabled and device_mode == "0":
        assert cfg["input_overlay_enable"] == "false"
        assert "input_overlay" not in cfg
    else:
        expected_cfg = "%s/%s.cfg" % (style, "hdmi" if device_mode == "1" else "lcd")
        assert cfg["input_overlay_enable"] == "true"
        assert cfg["input_overlay"].endswith(expected_cfg)


def test_hook_sh_mode_switching_and_device_mode_precedence(tmp_path: Path):
    paths, hdmi_node = make_fake_2612_root(tmp_path, device_mode="0", hdmi_cable="1")
    dm_file = paths.resolve("/opt/muos/config/boot/device_mode")
    rom_file = "/mnt/sdcard/ROMS/GBA/metroid.gba"
    core = "gpsp_pixeltether_libretro.so"
    ovr = paths.ra_config / "PixelTether Link (gpSP)" / "GBA.cfg"

    # device_mode=0 wins over cable=1 -> console (overlay disabled for GBA)
    proc, _ = _run_hook_2612(paths, rom_file=rom_file, core=core, use_conf=True)
    assert proc.returncode == 0, proc.stderr
    assert _parse_cfg(ovr)["input_overlay_enable"] == "false"

    # device_mode=1 wins over cable=0 -> HDMI (overlay enabled with gba/hdmi.cfg)
    hdmi_node.write_text("0\n", encoding="utf-8")
    dm_file.write_text("1\n", encoding="utf-8")
    proc, _ = _run_hook_2612(paths, rom_file=rom_file, core=core, use_conf=True)
    assert proc.returncode == 0, proc.stderr
    cfg_hdmi = _parse_cfg(ovr)
    assert cfg_hdmi["input_overlay_enable"] == "true"
    assert cfg_hdmi["input_overlay"].endswith("gba/hdmi.cfg")

    # Switch back to device_mode=0 -> switches override back to console
    dm_file.write_text("0\n", encoding="utf-8")
    proc, _ = _run_hook_2612(paths, rom_file=rom_file, core=core, use_conf=True)
    assert proc.returncode == 0, proc.stderr
    assert _parse_cfg(ovr)["input_overlay_enable"] == "false"

    # Without SPKIT_CONF, cable state decides in both directions
    hdmi_node.write_text("1\n", encoding="utf-8")
    proc, _ = _run_hook_2612(paths, rom_file=rom_file, core=core, use_conf=False)
    assert proc.returncode == 0, proc.stderr
    assert _parse_cfg(ovr)["input_overlay_enable"] == "true"
    assert _parse_cfg(ovr)["input_overlay"].endswith("gba/hdmi.cfg")

    hdmi_node.write_text("0\n", encoding="utf-8")
    proc, _ = _run_hook_2612(paths, rom_file=rom_file, core=core, use_conf=False)
    assert proc.returncode == 0, proc.stderr
    assert _parse_cfg(ovr)["input_overlay_enable"] == "false"


def test_mupen64plus_pirry_profile_override_and_restore(tmp_path: Path):
    paths, _ = make_fake_2612_root(tmp_path, device_mode="0")
    payload = _make_payload_2612(tmp_path)
    assert install(paths, payload).ok is True

    rom_file = "/mnt/sdcard/ROMS/misc/mario.z64"
    core = "mupen64plus_pirry_libretro.so"
    assert profile_for("", rom_file, core).key == "n64"

    proc, out_cfg = _run_hook_2612(paths, rom_file=rom_file, core=core)
    assert proc.returncode == 0, proc.stderr

    ovr = paths.ra_config / "Mupen64Plus-pirry" / "misc.cfg"
    assert ovr.is_file()
    assert ovr.read_text(encoding="utf-8").splitlines()[0] == "# SPKIT managed"
    cfg = _parse_cfg(ovr)
    assert cfg == _parse_cfg(out_cfg)
    assert cfg["input_overlay_enable"] == "true"
    assert cfg["input_overlay"].endswith("n64/lcd.cfg")
    assert cfg["video_aspect_ratio"] == "1.333333"
    log_text = (paths.root / "logs" / "spkit_last_launch.txt").read_text(encoding="utf-8")
    assert "profile=n64" in log_text

    assert restore(paths).ok is True
    assert not ovr.exists()
    assert not ovr.parent.exists()


def test_folders_rom_mount_fallback_and_ps2_not_psx(tmp_path: Path):
    assert rom_mount_candidates() == [DEFAULT_ROM_MOUNT_FILE, LEGACY_ROM_MOUNT_FILE]

    # New 2612 ROM mount path wins over legacy /run/muos/device path
    root_new = tmp_path / "new_mount"
    new_mount_file = root_new / DEFAULT_ROM_MOUNT_FILE.lstrip("/")
    old_mount_file = root_new / LEGACY_ROM_MOUNT_FILE.lstrip("/")
    new_mount_file.parent.mkdir(parents=True)
    old_mount_file.parent.mkdir(parents=True)
    new_mount_file.write_text("/mnt/sdcard\n", encoding="utf-8")
    old_mount_file.write_text("/mnt/mmc\n", encoding="utf-8")
    assert _detect_rom_mount(root=root_new) == root_new / "mnt" / "sdcard"

    # Falls back to legacy /run/muos/device when 2612 path is missing
    root_old = tmp_path / "old_mount"
    legacy_file = root_old / LEGACY_ROM_MOUNT_FILE.lstrip("/")
    legacy_file.parent.mkdir(parents=True)
    legacy_file.write_text("/mnt/sdcard\n", encoding="utf-8")
    assert _detect_rom_mount(root=root_old) == root_old / "mnt" / "sdcard"

    # Also loads systems from <rom_mount>/MUOS/info/manifest/core.json via fallback mount
    mount_core = root_old / "mnt/sdcard/MUOS/info/manifest/core.json"
    mount_core.parent.mkdir(parents=True)
    mount_core.write_text(
        json.dumps({"Nintendo SNES - SFC": {"friendly": ["snes"]}}),
        encoding="utf-8",
    )
    assert load_systems(root=root_old) == {"Nintendo SNES - SFC": ["snes"]}

    # resolve_roms_root also uses explicit path when provided
    assert Path(resolve_roms_root(rom_mount_file=str(new_mount_file))) == Path("/mnt/sdcard/ROMS")

    # PS2 must NOT get the psx profile in Python or in hook.sh
    assert profile_for("Sony PlayStation 2", "", "").key != "psx"
    assert profile_for("Sony PlayStation 2", "", "").key == "generic"
    assert profile_for("", "/mnt/sdcard/ROMS/ps2/game.iso", "").key != "psx"
    assert profile_for("", "/mnt/sdcard/ROMS/ps2/game.iso", "").key == "generic"
    assert profile_for("Sony PlayStation 2", "/mnt/sdcard/ROMS/PS2/game.iso", "armsx2_libretro.so").key == "generic"

    paths_hook, _ = make_fake_2612_root(tmp_path / "hook_ps2", device_mode="0")
    proc, out_cfg = _run_hook_2612(
        paths_hook,
        rom_file="/mnt/sdcard/ROMS/ps2/shadow.iso",
        core="armsx2_libretro.so",
    )
    assert proc.returncode == 0, proc.stderr
    cfg = _parse_cfg(out_cfg)
    assert cfg["input_overlay"].endswith("generic/lcd.cfg")
    assert not cfg["input_overlay"].endswith("psx/lcd.cfg")


def test_ui_pixeltether_notices_layout_and_install_without_cores(tmp_path: Path):
    # 1. Missing PixelTether cores -> COL_WARN warning; install still works
    paths_empty, _ = make_fake_2612_root(tmp_path / "ui_empty", with_pixeltether=False)
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    payload = _make_payload_2612(app_dir)
    assert payload == app_dir / "payload"

    class RecordingScreen(Screen):
        def __init__(self) -> None:
            super().__init__(fb_path=None, sysfs_dir=str(tmp_path / "no_sysfs"))
            self.wrapped_calls: List[Tuple[int, int, str, Tuple[int, int, int], int, int]] = []

        def draw_wrapped_text(self, x, y, max_w, text, color, scale=2, line_gap=6):
            end_y = super().draw_wrapped_text(
                x, y, max_w, text, color, scale=scale, line_gap=line_gap
            )
            self.wrapped_calls.append((y, end_y - line_gap, text, color, scale, line_gap))
            return end_y

    scr = RecordingScreen()
    stage_file = tmp_path / "missing_stage_overlay"
    assert stage_overlay_disabled(str(stage_file)) is False

    app = UIApp(
        screen=scr,
        paths=paths_empty,
        app_dir=app_dir,
        stage_overlay_file=str(stage_file),
    )
    app.menu = "bezels"
    app.render_menu()
    pt_calls = [c for c in scr.wrapped_calls if c[2] == PIXELTETHER_MISSING_WARNING]
    assert len(pt_calls) == 1
    assert pt_calls[0][3] == COL_WARN
    assert all(c[1] < 150 for c in scr.wrapped_calls)

    # Install still works without PixelTether cores
    app.selected = 0
    app.handle_action("a")
    assert app.mode == "result"
    assert app.result_ok is True

    # 2. PixelTether cores present -> COL_TEXT_DIM hint
    paths_pt, _ = make_fake_2612_root(tmp_path / "ui_pt", with_pixeltether=True)
    scr2 = RecordingScreen()
    app2 = UIApp(
        screen=scr2,
        paths=paths_pt,
        app_dir=app_dir,
        stage_overlay_file=str(stage_file),
    )
    app2.menu = "bezels"
    app2.render_menu()
    pt_ready = [c for c in scr2.wrapped_calls if c[2] == PIXELTETHER_READY_HINT]
    assert len(pt_ready) == 1
    assert pt_ready[0][3] == COL_TEXT_DIM
    assert all(c[1] < 150 for c in scr2.wrapped_calls)

    # 3. Both PixelTether notice AND Stage Overlay warning fit above y=150 (no card overlap)
    stage_disabled = tmp_path / "stage_overlay_0"
    stage_disabled.write_text("0\n", encoding="utf-8")
    for p_root, expected_text in (
        (paths_empty, PIXELTETHER_MISSING_WARNING),
        (paths_pt, PIXELTETHER_READY_HINT),
    ):
        scr3 = RecordingScreen()
        app3 = UIApp(
            screen=scr3,
            paths=p_root,
            app_dir=app_dir,
            stage_overlay_file=str(stage_disabled),
        )
        app3.menu = "bezels"
        app3.render_menu()
        texts = [c[2] for c in scr3.wrapped_calls]
        assert expected_text in texts
        assert STAGE_OVERLAY_WARNING in texts
        assert all(c[1] < 150 for c in scr3.wrapped_calls), scr3.wrapped_calls
