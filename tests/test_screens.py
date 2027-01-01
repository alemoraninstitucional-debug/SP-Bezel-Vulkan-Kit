"""The app on the screens of the twelve H700 consoles: 3:2, 4:3, square, and the panel mounted on its side."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spkit import ui  # noqa: E402
from spkit.fb import Screen  # noqa: E402
from spkit.patch import Paths, install, screen_problem  # noqa: E402

CONFIG = "opt/muos/device/config/screen/"


def console(tmp_path, width, height, internal=None):
    for rel, size in ((CONFIG, (width, height)), (CONFIG + "internal/", internal or (width, height))):
        d = tmp_path / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / "width").write_text(str(size[0]))
        (d / "height").write_text(str(size[1]))
    return Paths(tmp_path)


def framebuffer(tmp_path, width, height, bpp=32):
    fb, sysfs = tmp_path / "fb0", tmp_path / "sysfs"
    sysfs.mkdir()
    fb.write_bytes(bytes(width * height * bpp // 8))
    (sysfs / "virtual_size").write_text("%d,%d" % (width, height))
    (sysfs / "bits_per_pixel").write_text(str(bpp))
    (sysfs / "stride").write_text(str(width * bpp // 8))
    return Screen(fb_path=str(fb), sysfs_dir=str(sysfs)), fb


def test_frames_only_ask_for_a_3_2_screen(tmp_path):
    assert screen_problem(console(tmp_path, 720, 480)) == ""
    # muOS changes width and height while HDMI is on, not internal/
    assert screen_problem(console(tmp_path, 1280, 720, (720, 480))) == ""
    for size in ((640, 480), (720, 720)):
        paths = console(tmp_path, *size)
        assert "%dx%d" % size in screen_problem(paths)
        before = sorted(tmp_path.rglob("*"))
        assert not install(paths, ROOT / "build" / "payload").ok
        assert sorted(tmp_path.rglob("*")) == before
    assert screen_problem(Paths(tmp_path / "nothing"))


@pytest.mark.parametrize("size", [(720, 480), (640, 480), (720, 720), (480, 640)])
def test_every_page_fits(tmp_path, monkeypatch, size):
    scr, _fb = framebuffer(tmp_path, *size)
    up = (max(size), min(size))
    assert (scr.width, scr.height) == up
    paths = console(tmp_path, *up)
    out = []
    real = Screen.draw_text

    def spy(self, x, y, text, color, scale=2, bg=None):
        if x < 0 or x + len(text) * 8 * scale > self.width or y + 8 * scale > self.height:
            out.append((x, y, text))
        real(self, x, y, text, color, scale=scale, bg=bg)

    monkeypatch.setattr(Screen, "draw_text", spy)
    app = ui.UIApp(scr, paths=paths, app_dir=tmp_path)
    for menu in ui.MENUS:
        app.menu = menu
        for app.selected in range(len(ui.MENUS[menu])):
            app.render_menu()
    app._open("main")
    app.selected = 0
    app._execute_selected()
    assert (app.mode == "menu") == (up == (720, 480))
    if up != (720, 480):
        assert "3:2" in app.result_lines[0]
    app.render_busy("No apagues", "Restaurando configuraci\u00f3n original...")
    scr.close()
    assert not out


@pytest.mark.parametrize("bpp", [32, 16])
def test_side_mounted_panel_gets_the_picture_turned_left(tmp_path, bpp):
    scr, fb = framebuffer(tmp_path, 480, 640, bpp)
    n = bpp // 8
    scr.clear((0, 0, 0))
    scr.fill_rect(600, 10, 5, 3, (255, 255, 255))
    scr.blit()
    scr.close()
    data = fb.read_bytes()
    lit = {(i % 480, i // 480) for i in range(480 * 640) if data[i * n: i * n + 2] == b"\xff\xff"}
    assert lit == {(y, 639 - x) for x in range(600, 605) for y in range(10, 13)}


@pytest.mark.skipif(sys.platform == "win32", reason="needs sh")
@pytest.mark.parametrize("size,orientation,hdmi,want", [
    ("720 480", "0", "0", "straight frame"), ("640 480", "0", "0", "straight plain"),
    ("720 720", "", "0", "straight plain"), ("640 480", "90", "0", "turned plain"),
    ("640 480", "90", "1", "straight plain")])
def test_launchers_know_the_screen(size, orientation, hdmi, want):
    w, h = size.split()
    script = """READ_VAR() { case "$3" in screen/orientation) V="%s" ;; screen/internal/width) V=%s ;;
screen/internal/height) V=%s ;; boot/device_mode) V=%s ;; esac; eval "$1=\\$V"; }
. "%s"
VK_TURNED && A=turned || A=straight
VK_SCREEN_3X2 && B=frame || B=plain
echo $A $B""" % (orientation, w, h, hdmi, ROOT / "vulkan" / "src" / "vulkan.sh")
    out = subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=True, env=dict(os.environ))
    assert out.stdout.strip() == want
