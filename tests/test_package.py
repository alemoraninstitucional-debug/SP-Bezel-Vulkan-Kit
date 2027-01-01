from pathlib import Path
import stat
import zipfile

from spkit.fb import (
    ABS_HAT0Y,
    ABS_Y,
    BTN_DPAD_DOWN,
    BTN_DPAD_UP,
    BTN_EAST,
    BTN_NORTH,
    BTN_SOUTH,
    BTN_WEST,
    EV_ABS,
    EV_KEY,
    KEY_DOWN,
    KEY_ENTER,
    KEY_ESC,
    KEY_UP,
    Screen,
    map_event,
    read_fb_geometry,
)
from spkit.patch import Paths, install, status
from spkit.profiles import PROFILES
from spkit.ui import (
    ERROR_FALLBACK_MSG,
    UIApp,
    resolve_roms_root,
    status_label,
)
from tools.build_package import build_package

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_map_event_keys_and_axes():
    # Gamepad A/B primary and 308/307 alternatives
    assert map_event(EV_KEY, BTN_SOUTH, 1) == "a"
    assert map_event(EV_KEY, BTN_EAST, 1) == "b"
    assert map_event(EV_KEY, BTN_WEST, 1) == "a"
    assert map_event(EV_KEY, BTN_NORTH, 1) == "b"

    # Key release ignored; repeat ignored for confirm/cancel
    assert map_event(EV_KEY, BTN_SOUTH, 0) is None
    assert map_event(EV_KEY, BTN_SOUTH, 2) is None
    assert map_event(EV_KEY, BTN_EAST, 0) is None
    assert map_event(EV_KEY, BTN_EAST, 2) is None

    # Keyboard & D-pad EV_KEY
    assert map_event(EV_KEY, KEY_ENTER, 1) == "a"
    assert map_event(EV_KEY, KEY_ESC, 1) == "b"
    assert map_event(EV_KEY, KEY_UP, 1) == "up"
    assert map_event(EV_KEY, KEY_UP, 2) == "up"
    assert map_event(EV_KEY, KEY_UP, 0) is None
    assert map_event(EV_KEY, KEY_DOWN, 1) == "down"
    assert map_event(EV_KEY, BTN_DPAD_UP, 1) == "up"
    assert map_event(EV_KEY, BTN_DPAD_DOWN, 1) == "down"

    # Hat Y axis
    assert map_event(EV_ABS, ABS_HAT0Y, -1) == "up"
    assert map_event(EV_ABS, ABS_HAT0Y, 1) == "down"
    assert map_event(EV_ABS, ABS_HAT0Y, 0) is None

    # Analog Y axis with deadzone
    assert map_event(EV_ABS, ABS_Y, -20000) == "up"
    assert map_event(EV_ABS, ABS_Y, 20000) == "down"
    assert map_event(EV_ABS, ABS_Y, 0) is None
    assert map_event(EV_ABS, ABS_Y, 120) is None
    assert map_event(EV_ABS, ABS_Y, -120) is None

    # Unrelated events
    assert map_event(0, 0, 0) is None
    assert map_event(EV_KEY, 999, 1) is None
    assert map_event(EV_ABS, 99, 1) is None


def test_screen_geometry_fallback_and_drawing(tmp_path: Path):
    # Fallback when sysfs dir does not exist
    assert read_fb_geometry(str(tmp_path / "missing_fb0")) == (720, 480, 32, 720 * 4)

    sysfs = tmp_path / "fb0_sysfs"
    sysfs.mkdir()
    (sysfs / "virtual_size").write_text("320,240\n", encoding="utf-8")
    (sysfs / "bits_per_pixel").write_text("32\n", encoding="utf-8")
    (sysfs / "stride").write_text("1280\n", encoding="utf-8")

    fb_file = tmp_path / "fake_fb0"
    fb_file.write_bytes(b"\x00" * (1280 * 240))

    with Screen(fb_path=str(fb_file), sysfs_dir=str(sysfs)) as scr:
        assert (scr.width, scr.height, scr.bpp, scr.stride) == (320, 240, 32, 1280)
        scr.clear((0, 0, 0))
        scr.draw_text(8, 8, "SP Kit: ¡Instalación ñ?", (255, 255, 255), scale=2)
        scr.blit()

    rendered = fb_file.read_bytes()
    assert len(rendered) == 1280 * 240
    # Background was (0,0,0,255); white text wrote (255,255,255,255) pixels
    assert b"\xff\xff\xff\xff" in rendered


def test_ui_helpers_and_error_logging(tmp_path: Path):
    assert status_label("not_installed")[0] == "Marcos: no instalados"
    assert status_label("installed")[0] == "Marcos: instalados"
    assert (
        status_label("hook_missing")[0]
        == "Marcos: falta reaplicar, usa Reparar"
    )
    assert (
        status_label("files_missing")[0]
        == "Marcos: faltan en esta tarjeta, usa Reparar"
    )

    sd2 = tmp_path / "sdcard"
    sd1 = tmp_path / "mmc"
    (sd2 / "ROMS").mkdir(parents=True)
    (sd1 / "ROMS").mkdir(parents=True)
    mount_file = tmp_path / "rom_mount"

    # Missing mount file falls back to SD2/ROMS
    assert Path(resolve_roms_root(str(mount_file), str(sd2), str(sd1))) == sd2 / "ROMS"

    # Present mount file pointing to SD1 mount root
    mount_file.write_text(str(sd1) + "\n", encoding="utf-8")
    assert Path(resolve_roms_root(str(mount_file), str(sd2), str(sd1))) == sd1 / "ROMS"

    # Action exception must be logged to spkit.log and show Spanish fallback, never crash
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    scr = Screen(fb_path=None, sysfs_dir=str(tmp_path / "no_sysfs"))

    class BoomPaths(Paths):
        @property
        def lr_general(self) -> Path:
            raise RuntimeError("simulated disk error")

    app = UIApp(screen=scr, paths=BoomPaths(tmp_path / "root"), app_dir=app_dir)
    app.menu, app.selected = "bezels", 1  # "Quitar marcos"
    app.handle_action("a")

    assert app.mode == "result"
    assert app.result_ok is False
    assert ERROR_FALLBACK_MSG in app.result_lines
    log_file = app_dir / "spkit.log"
    assert log_file.is_file()
    log_text = log_file.read_text(encoding="utf-8")
    assert "simulated disk error" in log_text
    assert "Traceback" in log_text


def test_stage_overlay_warning_flag(tmp_path: Path):
    from spkit.ui import stage_overlay_disabled

    f = tmp_path / "stage_overlay"
    assert stage_overlay_disabled(str(f)) is False
    f.write_text("1\n")
    assert stage_overlay_disabled(str(f)) is False
    f.write_text("0\n")
    assert stage_overlay_disabled(str(f)) is True
    scr = Screen(fb_path=None, sysfs_dir=str(tmp_path / "no_sysfs"))
    UIApp(screen=scr, paths=Paths(tmp_path / "r"), app_dir=tmp_path,
          stage_overlay_file=str(f)).render_menu()


def test_mux_launch_script_lf_and_contents():
    mux_launch = REPO_ROOT / "device" / "mux_launch.sh"
    raw = mux_launch.read_bytes()
    assert b"\r" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert "# HELP: Marcos y emuladores Vulkan. Usar despues de PixelTether\n" in text
    assert "# ICON: retroarch\n" in text
    assert ". /opt/muos/script/var/func.sh\n" in text
    assert "SETUP_APP python3\n" in text
    assert "exec /usr/bin/python3 -m spkit.ui\n" in text


def test_package_zip_structure_permissions_and_install(tmp_path: Path):
    build_dir = REPO_ROOT / "build"
    has_overlays = (build_dir / "overlays" / "SPKit").is_dir()
    out_zip = tmp_path / "SP-Kit-1.1.2.muxapp"

    built = build_package(
        repo_root=REPO_ROOT,
        build_dir=build_dir if has_overlays else (tmp_path / "build"),
        out_path=out_zip,
        run_overlays=not has_overlays,
    )
    assert built == out_zip
    assert out_zip.is_file()

    expected_styles = sorted({p.style for p in PROFILES.values()})

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())

        # Every entry sits under "SP Kit/"
        assert names
        assert all(name.startswith("SP Kit/") for name in names)

        # Required top-level and spkit files
        assert "SP Kit/mux_launch.sh" in names
        assert "SP Kit/payload/hook.sh" in names
        assert "SP Kit/payload/profiles.tsv" in names
        assert "SP Kit/payload/ppsspp_hook.sh" in names
        assert "SP Kit/payload/pickles_hdmi.sh" in names
        for mod in ("__init__.py", "profiles.py", "folders.py", "patch.py", "fb.py", "ui.py"):
            assert f"SP Kit/spkit/{mod}" in names

        # One lcd.png (+ lcd.cfg, hdmi.png, hdmi.cfg) per style directly under payload/<style>/
        for style in expected_styles:
            assert f"SP Kit/payload/{style}/lcd.png" in names
            assert f"SP Kit/payload/{style}/lcd.cfg" in names
            assert f"SP Kit/payload/{style}/hdmi.png" in names
            assert f"SP Kit/payload/{style}/hdmi.cfg" in names

        # .sh entries keep LF and Unix 0755 exec bits
        for sh_entry in (
            "SP Kit/mux_launch.sh",
            "SP Kit/payload/hook.sh",
            "SP Kit/payload/ppsspp_hook.sh",
            "SP Kit/payload/pickles_hdmi.sh",
        ):
            raw = zf.read(sh_entry)
            assert b"\r" not in raw, f"CR found in {sh_entry}"
            info = zf.getinfo(sh_entry)
            unix_mode = info.external_attr >> 16
            assert stat.S_IMODE(unix_mode) == 0o755

        # Extract payload and verify spkit.patch.install() works directly with it
        extract_root = tmp_path / "extracted"
        zf.extractall(extract_root)

    fake_root = tmp_path / "device_root"
    paths = Paths(fake_root)
    screen = paths.resolve("/opt/muos/device/config/screen/internal")
    screen.mkdir(parents=True, exist_ok=True)
    (screen / "width").write_text("720")
    (screen / "height").write_text("480")
    paths.lr_general.parent.mkdir(parents=True, exist_ok=True)
    paths.lr_general.write_bytes(
        b"#!/bin/sh\nRA_ARGS=$(CONFIGURE_RETROARCH)\nretroarch -v -f $RA_ARGS\n"
    )

    extracted_payload = extract_root / "SP Kit" / "payload"
    res = install(paths, extracted_payload)
    assert res.ok is True
    assert status(paths) == "installed"
    assert (paths.spkit_dir / "hook.sh").is_file()
    assert (paths.spkit_dir / "ppsspp_hook.sh").is_file()
    assert (paths.spkit_dir / "profiles.tsv").is_file()
    assert (paths.spkit_dir / "snes" / "lcd.cfg").is_file()
    assert (paths.spkit_dir / "snes" / "lcd.png").is_file()
