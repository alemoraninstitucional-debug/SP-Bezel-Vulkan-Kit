import json
import os
from pathlib import Path

from spkit.fb import Screen
from spkit.folders import (
    auto_assign_cores,
    create_rom_folders,
    find_assign_json,
    load_systems,
    pick_roms_root,
)
from spkit.patch import Paths
from spkit.romtree import CFW_FOLDERS, VERTICAL_FOLDERS
from spkit.ui import UIApp, run_create_folders


def test_load_systems_merge_override_and_skip_malformed(tmp_path: Path):
    base_dir = tmp_path / "base"
    override_dir = tmp_path / "override"
    missing_dir = tmp_path / "does_not_exist"
    base_dir.mkdir()
    override_dir.mkdir()

    (base_dir / "01-nintendo.json").write_text(
        json.dumps(
            {
                "Nintendo SNES": {"friendly": ["SNES", "snes"]},
                "Nintendo Game Boy": {"friendly": ["GB", "Game Boy"]},
            }
        ),
        encoding="utf-8",
    )
    (base_dir / "99-broken.json").write_text("{not valid json", encoding="utf-8")
    (base_dir / "98-non-dict.json").write_text('["not", "a", "dict"]', encoding="utf-8")

    (override_dir / "override.json").write_text(
        json.dumps(
            {
                "Nintendo SNES": {"friendly": ["SFC", "SNES"]},
                "Arcade": {"friendly": ["Arcade", "MAME"]},
            }
        ),
        encoding="utf-8",
    )

    systems = load_systems([str(base_dir), str(missing_dir), str(override_dir)])
    assert systems == {
        "Nintendo SNES": ["SFC", "SNES"],
        "Nintendo Game Boy": ["GB", "Game Boy"],
        "Arcade": ["Arcade", "MAME"],
    }


def test_pick_roms_root(tmp_path: Path):
    sd2 = tmp_path / "sdcard"
    sd1 = tmp_path / "mmc"
    sd2.mkdir()
    sd1.mkdir()

    # SD2 mounted without ROMS -> falls back to SD1/ROMS
    assert Path(pick_roms_root(str(sd2), str(sd1))) == sd1 / "ROMS"

    # SD2 has ROMS -> uses SD2/ROMS
    (sd2 / "ROMS").mkdir()
    assert Path(pick_roms_root(str(sd2), str(sd1))) == sd2 / "ROMS"


def test_create_rom_folders_snes_gbc_skips_existing_ci_and_idempotent(tmp_path: Path):
    roms_root = tmp_path / "ROMS"
    roms_root.mkdir()
    # Existing uppercase "SNES" folder must prevent creating "snes"
    (roms_root / "SNES").mkdir()

    created = create_rom_folders(roms_root)
    actual_names = {entry.name for entry in os.scandir(roms_root) if entry.is_dir()}

    assert "SNES" in actual_names
    assert "snes" not in actual_names
    assert "snes" not in created
    assert "gbc" in actual_names
    assert "gbc" in created
    assert (roms_root / "gbc").is_dir()

    # Every other CFW folder exists on disk
    actual_lower = {name.lower() for name in actual_names}
    for folder, _profile_key in CFW_FOLDERS:
        assert folder in actual_lower

    # Second run changes nothing
    assert create_rom_folders(roms_root) == []
    actual_after = {entry.name for entry in os.scandir(roms_root) if entry.is_dir()}
    assert actual_after == actual_names


def test_create_rom_folders_creates_snes_and_gbc_on_fresh_root(tmp_path: Path):
    roms_root = tmp_path / "ROMS"
    created = create_rom_folders(roms_root)
    actual_names = {entry.name for entry in os.scandir(roms_root) if entry.is_dir()}

    assert "snes" in created
    assert "gbc" in created
    assert "snes" in actual_names
    assert "gbc" in actual_names
    assert create_rom_folders(roms_root) == []


def test_create_rom_folders_vertical_subfolders(tmp_path: Path):
    roms_root = tmp_path / "ROMS"
    roms_root.mkdir()
    # Pre-existing uppercase folder should keep its casing and still get Vertical/
    (roms_root / "MAME").mkdir()

    created = create_rom_folders(roms_root)

    for folder in ("arcade", "fbneo", "wswan", "wswanc", "lynx"):
        assert (roms_root / folder / "Vertical").is_dir()
        assert f"{folder}/Vertical" in created

    assert (roms_root / "MAME" / "Vertical").is_dir()
    assert "MAME/Vertical" in created
    assert "mame" not in created

    # Non-vertical folders (including vectrex which is always vertical) must not get Vertical/
    for folder in ("snes", "gbc", "nes", "gba", "psx", "vectrex"):
        assert not (roms_root / folder / "Vertical").exists()

    # Idempotent on second run
    assert create_rom_folders(roms_root) == []


def test_load_systems_single_core_json_file(tmp_path: Path):
    core_data = {
        "Nintendo SNES-SFC": {"friendly": ["SNES", "SFC"]},
        "Nintendo Game Boy": {"friendly": ["GB", "Game Boy"]},
    }

    # Direct file path accepted by load_systems
    direct_core = tmp_path / "core.json"
    direct_core.write_text(json.dumps(core_data), encoding="utf-8")
    assert load_systems([str(direct_core)]) == {
        "Nintendo SNES-SFC": ["SNES", "SFC"],
        "Nintendo Game Boy": ["GB", "Game Boy"],
    }

    # 2606 layout under /opt/muos/share/info/manifest/core.json
    root = tmp_path / "root"
    bundled = root / "opt" / "muos" / "share" / "info" / "manifest" / "core.json"
    bundled.parent.mkdir(parents=True)
    bundled.write_text(json.dumps(core_data), encoding="utf-8")
    assert load_systems(root=root) == {
        "Nintendo SNES-SFC": ["SNES", "SFC"],
        "Nintendo Game Boy": ["GB", "Game Boy"],
    }

    # Fallback to <rom mount>/MUOS/info/manifest/core.json
    root2 = tmp_path / "root2"
    mount_core = root2 / "mnt" / "sdcard" / "MUOS" / "info" / "manifest" / "core.json"
    mount_core.parent.mkdir(parents=True)
    mount_core.write_text(
        json.dumps({"Sega Mega Drive": {"friendly": ["MD", "Genesis"]}}),
        encoding="utf-8",
    )
    assert load_systems(root=root2, rom_mount=root2 / "mnt" / "sdcard") == {
        "Sega Mega Drive": ["MD", "Genesis"],
    }


def test_load_systems_user_core_json_wins_over_bundled(tmp_path: Path):
    root = tmp_path / "root"
    bundled = root / "opt" / "muos" / "share" / "info" / "manifest" / "core.json"
    user = root / "run" / "muos" / "storage" / "info" / "manifest" / "core.json"
    bundled.parent.mkdir(parents=True)
    user.parent.mkdir(parents=True)

    bundled.write_text(
        json.dumps(
            {
                "Nintendo SNES": {"friendly": ["SNES"]},
                "Bundled Only": {"friendly": ["BND"]},
            }
        ),
        encoding="utf-8",
    )
    user.write_text(
        json.dumps(
            {
                "Nintendo SNES": {"friendly": ["SFC", "SNES"]},
            }
        ),
        encoding="utf-8",
    )

    assert load_systems(root=root) == {
        "Nintendo SNES": ["SFC", "SNES"],
    }


def test_load_systems_assign_json_fallback_inverted(tmp_path: Path):
    root = tmp_path / "root"
    assign_file = root / "run" / "muos" / "storage" / "info" / "manifest" / "assign.json"
    assign_file.parent.mkdir(parents=True)
    assign_file.write_text(
        json.dumps(
            {
                "SNES": "Nintendo SNES-SFC",
                "SFC": "Nintendo SNES-SFC",
                "GB": "Nintendo Game Boy",
                "bad/folder": "Ignored System",
            }
        ),
        encoding="utf-8",
    )

    expected = {
        "Nintendo SNES-SFC": ["SNES", "SFC"],
        "Nintendo Game Boy": ["GB"],
    }
    assert load_systems(root=root) == expected
    assert load_systems([str(assign_file)]) == expected


def test_load_systems_nothing_present_still_creates_cfw_folders(tmp_path: Path):
    root = tmp_path / "empty_root"
    root.mkdir()
    sd1 = root / "mnt" / "mmc"
    sd2 = root / "mnt" / "sdcard"
    mount_file = root / "run" / "muos" / "device" / "storage" / "rom" / "mount"
    app_dir = tmp_path / "app"

    tried = []
    assert load_systems(
        root=root,
        rom_mount=sd1,
        rom_mount_file=mount_file,
        sd2=sd2,
        sd1=sd1,
        tried=tried,
    ) == {}
    assert tried
    assert any(p.endswith("core.json") for p in tried)
    assert any(p.endswith("assign.json") for p in tried)

    res, created, assign_res = run_create_folders(
        rom_mount_file=str(mount_file),
        sd2=str(sd2),
        sd1=str(sd1),
        root=root,
        app_dir=app_dir,
    )
    assert res.ok is True
    assert len(created) == len(CFW_FOLDERS) + len(VERTICAL_FOLDERS)
    assert assign_res.assigned == {}
    assert len(assign_res.needs_manual) == len(CFW_FOLDERS)
    assert "Auto-asignadas: 0" in res.message
    assert f"Asignación manual: {len(CFW_FOLDERS)}" in res.message


def test_auto_assign_snes_writes_backup_and_is_idempotent(tmp_path: Path):
    root = tmp_path / "device"
    manifest_dir = root / "run" / "muos" / "storage" / "info" / "manifest"
    manifest_dir.mkdir(parents=True)

    core_json = manifest_dir / "core.json"
    core_json.write_text(
        json.dumps(
            {
                "Nintendo SNES-SFC": {"friendly": ["SNES"]},
                "Nintendo Game Boy Color": {"friendly": ["GBC"]},
            }
        ),
        encoding="utf-8",
    )

    original_assign_text = json.dumps({"SNES": "Nintendo SNES-SFC"}, indent=2) + "\n"
    assign_json = manifest_dir / "assign.json"
    assign_json.write_text(original_assign_text, encoding="utf-8")

    roms_root = root / "mnt" / "sdcard" / "ROMS"
    app_dir = tmp_path / "app"
    backup_dir = app_dir / "backup"

    create_rom_folders(roms_root)
    systems = load_systems(root=root)

    res1 = auto_assign_cores(
        roms_root,
        systems,
        backup_dir=backup_dir,
        root=root,
    )
    assert res1.error is None
    assert res1.assign_path == assign_json
    assert res1.assigned["snes"] == "Nintendo SNES-SFC"
    assert res1.assigned["gbc"] == "Nintendo Game Boy Color"
    assert res1.backup_path is not None
    assert res1.backup_path.is_file()
    assert res1.backup_path.read_text(encoding="utf-8") == original_assign_text

    updated_assign = json.loads(assign_json.read_text(encoding="utf-8"))
    assert updated_assign["SNES"] == "Nintendo SNES-SFC"
    assert updated_assign["snes"] == "Nintendo SNES-SFC"
    assert updated_assign["gbc"] == "Nintendo Game Boy Color"

    assign_bytes_after_first = assign_json.read_bytes()
    backup_bytes_after_first = res1.backup_path.read_bytes()

    # Running twice changes nothing the second time
    assert create_rom_folders(roms_root) == []
    res2 = auto_assign_cores(
        roms_root,
        systems,
        backup_dir=backup_dir,
        root=root,
    )
    assert res2.error is None
    assert res2.assigned == {}
    assert "snes" in res2.already_assigned
    assert "gbc" in res2.already_assigned
    assert assign_json.read_bytes() == assign_bytes_after_first
    assert res1.backup_path.read_bytes() == backup_bytes_after_first


def test_auto_assign_ambiguous_mapping_skipped_and_reported(tmp_path: Path):
    root = tmp_path / "device"
    manifest_dir = root / "run" / "muos" / "storage" / "info" / "manifest"
    manifest_dir.mkdir(parents=True)

    # Two distinct systems both map to profile "snes" -> ambiguous
    (manifest_dir / "core.json").write_text(
        json.dumps(
            {
                "Nintendo SNES": {"friendly": ["SNES"]},
                "Super Nintendo Entertainment System": {"friendly": ["SNES2"]},
                "Nintendo Game Boy Color": {"friendly": ["GBC"]},
            }
        ),
        encoding="utf-8",
    )
    assign_json = manifest_dir / "assign.json"
    assign_json.write_text("{}\n", encoding="utf-8")

    roms_root = root / "mnt" / "mmc" / "ROMS"
    create_rom_folders(roms_root)
    systems = load_systems(root=root)

    res = auto_assign_cores(
        roms_root,
        systems,
        backup_dir=tmp_path / "app" / "backup",
        root=root,
    )
    assert res.error is None
    assert "snes" not in res.assigned
    assert "snes" in res.ambiguous
    assert res.ambiguous["snes"] == [
        "Nintendo SNES",
        "Super Nintendo Entertainment System",
    ]
    assert "snes" in res.needs_manual
    assert res.assigned["gbc"] == "Nintendo Game Boy Color"

    written = json.loads(assign_json.read_text(encoding="utf-8"))
    assert "snes" not in written
    assert written["gbc"] == "Nintendo Game Boy Color"


def test_find_assign_json_fallback_to_rom_mount(tmp_path: Path):
    root = tmp_path / "device"
    mount_assign = root / "mnt" / "sdcard" / "MUOS" / "info" / "manifest" / "assign.json"
    mount_assign.parent.mkdir(parents=True)
    mount_assign.write_text("{}\n", encoding="utf-8")

    found = find_assign_json(root=root, rom_mount=root / "mnt" / "sdcard")
    assert found == mount_assign


def test_ui_folders_action_reports_counts_and_runs_twice_cleanly(tmp_path: Path):
    root = tmp_path / "device"
    manifest_dir = root / "run" / "muos" / "storage" / "info" / "manifest"
    manifest_dir.mkdir(parents=True)
    (manifest_dir / "core.json").write_text(
        json.dumps({"Nintendo SNES-SFC": {"friendly": ["SNES"]}}),
        encoding="utf-8",
    )
    assign_json = manifest_dir / "assign.json"
    assign_json.write_text("{}\n", encoding="utf-8")

    sd1 = root / "mnt" / "mmc"
    sd2 = root / "mnt" / "sdcard"
    (sd2 / "ROMS").mkdir(parents=True)
    mount_file = root / "run" / "muos" / "device" / "storage" / "rom" / "mount"
    app_dir = tmp_path / "app"

    scr = Screen(fb_path=None, sysfs_dir=str(tmp_path / "no_sysfs"))
    app = UIApp(
        screen=scr,
        paths=Paths(root),
        app_dir=app_dir,
        rom_mount_file=str(mount_file),
        sd2=str(sd2),
        sd1=str(sd1),
    )

    # First run via "Crear carpetas de ROMs"
    app.selected = 2
    app.handle_action("a")
    assert app.mode == "result"
    assert app.result_ok is True
    joined = "\n".join(app.result_lines)
    assert f"Carpetas creadas: {len(CFW_FOLDERS) + len(VERTICAL_FOLDERS)}" in joined
    assert "Auto-asignadas: 2" in joined  # snes + satellaview -> Nintendo SNES-SFC
    assert "Asignación manual:" in joined
    assert (app_dir / "backup" / "assign.json.bak").is_file()

    # Back to menu, run a second time: 0 created, 0 auto-assigned
    app.handle_action("b")
    assert app.mode == "menu"
    app.handle_action("a")
    assert app.mode == "result"
    assert app.result_ok is True
    joined2 = "\n".join(app.result_lines)
    assert "Carpetas creadas: 0" in joined2
    assert "Auto-asignadas: 0" in joined2
