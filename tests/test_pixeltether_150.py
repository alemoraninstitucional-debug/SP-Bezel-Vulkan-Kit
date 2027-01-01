"""PixelTether app 0.10.23 / cores 1.5.0: new N64 and PS1 cores, and the two that leave."""

import json
import shutil

import pytest

from spkit.patch import install, pixeltether_cores, restore, status
from tests.test_muos2612 import (
    _make_payload_2612,
    _parse_cfg,
    _run_hook_2612,
    _snapshot_protected,
    _snapshot_tree,
    make_fake_2612_root,
)

# core id: (library name, .info corename, ROM folder, bezel)
NEW = {
    "n64vk": ("Parallel N64 Vulkan", "N64 Vulkan", "N64", "n64"),
    "n64gl": ("Parallel N64 OpenGL", "N64 OpenGL", "N64", "n64"),
    "psxvk": ("SwanStation Vulkan", "PS1 Vulkan", "PSX", "psx"),
    "psxgl": ("SwanStation OpenGL", "PS1 OpenGL", "PSX", "psx"),
}
RETIRED = ("n64", "psx")
CORE = "%s_pixeltether_libretro.so"
STOCK = "%s_pixeltether_stock.so"


def _add_core(paths, cid, info=""):
    (paths.core_dir / (CORE % cid)).write_bytes(b"ELF-" + cid.encode())
    (paths.core_dir / (STOCK % cid)).write_bytes(b"ELF-stock-" + cid.encode())
    if info:
        ra_info = paths.resolve("/opt/muos/share/emulator/retroarch/info")
        (ra_info / (cid + "_pixeltether_libretro.info")).write_text(
            'corename = "PixelTether Link (%s)"\n' % info, encoding="utf-8"
        )


def _retire(paths, cid):
    (paths.core_dir / (CORE % cid)).unlink()
    (paths.core_dir / (STOCK % cid)).unlink()


def _ini(paths, cid):
    return paths.pickles_core_dir / (cid + "_pixeltether.ini")


@pytest.mark.parametrize("device_mode,mode", [("0", "lcd"), ("1", "hdmi")])
@pytest.mark.parametrize("cid", sorted(NEW))
@pytest.mark.parametrize("known_folder", [True, False])
def test_new_core_gets_its_bezel_in_retroarch(tmp_path, cid, device_mode, mode, known_folder):
    paths, _node = make_fake_2612_root(tmp_path, device_mode=device_mode)
    library, info, folder, style = NEW[cid]
    _add_core(paths, cid, info)
    folder = folder if known_folder else "zzz"
    proc, out_cfg = _run_hook_2612(
        paths, rom_file="/mnt/sdcard/ROMS/%s/game.bin" % folder, core=CORE % cid
    )
    assert proc.returncode == 0, proc.stderr
    ovr = paths.ra_config / ("PixelTether Link (%s)" % library) / (folder + ".cfg")
    cfg = _parse_cfg(ovr)
    assert cfg == _parse_cfg(out_cfg)
    assert cfg["input_overlay"].endswith("%s/%s.cfg" % (style, mode))
    assert cfg["input_overlay_enable"] == "true"
    # 4:3 by ratio: 640x480 at 720x480 and 960x720 on HDMI, whatever the core draws
    assert cfg["video_aspect_ratio"] == "1.333333"
    assert cfg["video_scale_integer"] == "false"
    # the .info name is not a RetroArch config folder
    assert [d.name for d in paths.ra_config.iterdir()] == ["PixelTether Link (%s)" % library]


def test_update_from_retired_to_new_cores(tmp_path):
    paths, _node = make_fake_2612_root(tmp_path)
    payload = _make_payload_2612(tmp_path)
    for cid in RETIRED:
        _add_core(paths, cid)
    user_ini = b"[settings]\noverlay_source=0\nmine=1\n"
    _ini(paths, "n64").parent.mkdir(parents=True, exist_ok=True)
    _ini(paths, "n64").write_bytes(user_ini)
    before = _snapshot_tree(paths.root)

    assert install(paths, payload).ok
    assert status(paths) == "installed"
    for cid in RETIRED:
        assert "overlay_source=2" in _ini(paths, cid).read_text(encoding="utf-8")
    backups = json.loads(paths.manifest.read_text(encoding="utf-8"))["pickles"]["backed_up"]

    # PixelTether installs the successors and takes the old ones out
    for cid in NEW:
        _add_core(paths, cid)
    for cid in RETIRED:
        _retire(paths, cid)
    assert status(paths) == "installed"
    protected = _snapshot_protected(paths.root)

    for _again in range(2):
        res = install(paths, payload)
        assert res.ok, res.message
        assert status(paths) == "installed"
        assert _snapshot_protected(paths.root) == protected
        for cid in NEW:
            text = _ini(paths, cid).read_text(encoding="utf-8")
            assert "overlay_source=2" in text and "overlay_opacity=100" in text
        assert not [p for p in paths.pickles_core_dir.iterdir() if "stock" in p.name]
        now = json.loads(paths.manifest.read_text(encoding="utf-8"))["pickles"]
        assert all(b in now["backed_up"] for b in backups)

    assert restore(paths).ok
    assert _ini(paths, "n64").read_bytes() == user_ini
    for cid in NEW:
        _retire(paths, cid)
    for cid in RETIRED:
        _add_core(paths, cid)
    assert _snapshot_tree(paths.root) == before


def test_retired_core_whose_settings_are_gone_is_not_an_error(tmp_path):
    paths, _node = make_fake_2612_root(tmp_path)
    payload = _make_payload_2612(tmp_path)
    for cid in RETIRED:
        _add_core(paths, cid)
    assert install(paths, payload).ok
    for cid in RETIRED:
        _retire(paths, cid)
        _ini(paths, cid).unlink()
    assert status(paths) == "installed"
    assert install(paths, payload).ok
    assert status(paths) == "installed"
    assert restore(paths).ok
    assert status(paths) == "not_installed"


def test_missing_settings_still_noticed(tmp_path):
    """Only a PixelTether core that left is excused, never the rest."""
    paths, _node = make_fake_2612_root(tmp_path)
    for cid in NEW:
        _add_core(paths, cid)
    assert install(paths, _make_payload_2612(tmp_path)).ok
    _ini(paths, "n64vk").unlink()
    assert status(paths) == "files_missing"  # core present: its settings are needed
    _retire(paths, "n64vk")
    assert status(paths) == "installed"
    (paths.pickles_core_dir / "snes9x.ini").unlink()
    assert status(paths) == "files_missing"


def test_changed_card_still_noticed(tmp_path):
    paths, _node = make_fake_2612_root(tmp_path)
    assert install(paths, _make_payload_2612(tmp_path)).ok
    shutil.rmtree(str(paths.pickles_core_dir))
    assert status(paths) == "files_missing"


def test_all_cores_are_found_and_stock_ones_are_not(tmp_path):
    paths, _node = make_fake_2612_root(tmp_path)
    for cid in tuple(NEW) + RETIRED + ("nes", "snes", "neogeo"):
        _add_core(paths, cid)
    assert pixeltether_cores(paths) == sorted(
        c + "_pixeltether"
        for c in tuple(NEW) + RETIRED + ("nes", "snes", "neogeo", "gpsp", "gambatte")
    )
