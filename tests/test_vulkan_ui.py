"""The lists of emulators to install and remove, as the player uses them."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spkit import ui  # noqa: E402
from spkit.fb import Screen  # noqa: E402
from spkit.patch import Paths, forget_cores  # noqa: E402
from tests.test_screens import console, framebuffer  # noqa: E402
from vkit.core import DC, DRIVER, N64, PS1, PSP, SYSTEMS  # noqa: E402


class FakeKit:
    def __init__(self, parts=(), driver=""):
        self.have, self.drv, self.calls = list(parts), driver, []
        self.newer = False

    def parts(self):
        return [p for p in SYSTEMS if p in self.have]

    def driver(self):
        return self.drv

    def status(self):
        return "si" if self.have else "driver" if self.drv == "kit" else "no"

    def version(self):
        return "2612"

    def tested_version(self):
        return True

    def dc_fsr(self):
        return True

    def new_driver(self):
        return {"name": "malisx2 9", "rev": 2} if self.newer else {}

    def drop_new_driver(self):
        self.newer = False

    def install(self, progress, parts):
        self.calls.append(("install", parts))

    def uninstall(self, progress, parts, driver):
        self.calls.append(("uninstall", parts, driver))


@pytest.fixture
def app(tmp_path):
    scr, _ = framebuffer(tmp_path, 720, 480)
    a = ui.UIApp(scr, paths=console(tmp_path, 720, 480), app_dir=tmp_path)
    yield a
    scr.close()


def enter(app, key, *kit):
    app.kit = FakeKit(*kit)
    app.menu, app.mode = "vulkan", "menu"
    app.selected = [k for k, _ in ui.VULKAN_ITEMS].index(key)
    app.handle_action("a")
    return app.kit


def go(app, row):
    while app.rows[app.selected] != row:
        app.handle_action("down")
    app.handle_action("a")


def test_install_only_the_checked_ones(app):
    kit = enter(app, "vk_install")
    assert (app.rows, app.checked) == (list(SYSTEMS) + [ui.GO], [])
    assert "se instala solo" in app._list_notice()[0]
    go(app, ui.GO)
    assert (kit.calls, app.mode) == ([], "list")  # nothing chosen: nothing happens
    for row in (DC, PSP, N64, PSP):
        go(app, row)
    assert app._list_button() == "Instalar (2)"
    go(app, ui.GO)
    assert kit.calls == [("install", [N64, DC])]
    assert app.result_lines == ["N64: ya con Vulkan al abrir un juego.", "Dreamcast: elige Flycast Vulkan en la lista de cores."]


def test_installed_ones_cannot_be_unchecked_there(app):
    kit = enter(app, "vk_install", [PSP], "kit")
    assert "ya instalado" in app._list_notice()[0]
    assert app._list_button() == "Reparar los instalados"
    go(app, PSP)
    assert app.checked == [PSP]
    go(app, ui.GO)
    assert kit.calls == [("install", [PSP])]


def test_remove_some_and_keep_the_driver(app):
    kit = enter(app, "vk_remove", SYSTEMS, "kit")
    assert app.rows == list(SYSTEMS) + [DRIVER, ui.GO]
    go(app, PS1)
    go(app, ui.GO)
    assert kit.calls == [("uninstall", [PS1], False)]


def test_the_driver_takes_the_emulators_with_it(app):
    kit = enter(app, "vk_remove", [N64, PSP], "kit")
    go(app, DRIVER)
    assert set(app.checked) == {N64, PSP, DRIVER}
    go(app, N64)
    assert app.checked == [PSP]
    go(app, DRIVER)
    go(app, ui.GO)
    assert kit.calls == [("uninstall", [N64, PSP], True)]


def test_the_driver_alone(app):
    kit = enter(app, "vk_remove", [], "kit")
    go(app, DRIVER)
    go(app, ui.GO)
    assert kit.calls == [("uninstall", [], True)]


def test_the_driver_of_muos_cannot_be_removed(app):
    enter(app, "vk_remove", [N64], "muos")
    assert app.rows == [N64, ui.GO]
    enter(app, "vk_remove", [], "muos")
    assert (app.mode, app.result_lines) == ("result", ["No hay nada que desinstalar."])
    enter(app, "vk_install", [], "muos")
    assert "el de tu muOS" in app._list_notice()[0]


def test_back_changes_nothing(app):
    kit = enter(app, "vk_remove", SYSTEMS, "kit")
    go(app, DRIVER)
    app.handle_action("b")
    assert (app.mode, app.menu, ui.VULKAN_ITEMS[app.selected][0], kit.calls) == ("menu", "vulkan", "vk_remove", [])


@pytest.mark.parametrize("size", [(720, 480), (640, 480), (720, 720), (480, 640)])
def test_the_lists_fit(tmp_path, monkeypatch, size):
    scr, _ = framebuffer(tmp_path, *size)
    app = ui.UIApp(scr, paths=console(tmp_path, max(size), min(size)), app_dir=tmp_path)
    texts, boxes = [], []
    real, rect = Screen.draw_text, Screen.draw_rect

    def spy(self, x, y, text, color, scale=2, bg=None):
        texts.append((x, y, x + len(text) * 8 * scale, y + 8 * scale, text))
        real(self, x, y, text, color, scale=scale, bg=bg)

    def spy_rect(self, x, y, w, h, color, thickness=1):
        boxes.append((x, y, x + w, y + h))
        rect(self, x, y, w, h, color, thickness=thickness)
    monkeypatch.setattr(Screen, "draw_text", spy)
    monkeypatch.setattr(Screen, "draw_rect", spy_rect)
    for key in ("vk_install", "vk_remove"):
        for have in ((), SYSTEMS):
            for driver in ("", "kit", "muos"):
                enter(app, key, have, driver)
                if app.mode != "list":
                    continue
                for check in (False, True):
                    if check:
                        for row in app.rows[:-1]:
                            if row not in app.checked:
                                app._toggle(row)
                    for app.selected in range(len(app.rows)):
                        texts.clear(), boxes.clear()
                        app.render_list()
                        for t in texts:
                            assert 0 <= t[0] and t[2] <= scr.width and t[3] <= scr.height, t
                            for o in texts:  # no text over another
                                assert t is o or t[2] <= o[0] or o[2] <= t[0] or t[3] <= o[1] or o[3] <= t[1], (t, o)
                        assert max(b[3] for b in boxes) <= scr.height - 44
                        assert max(t[3] for t in texts if t[1] < min(b[1] for b in boxes)) <= min(b[1] for b in boxes)
    scr.close()


def test_frames_of_a_removed_core_go(tmp_path):
    paths = Paths(tmp_path)
    for p in (paths.pickles_core_dir, paths.ra_config / "Mupen64Plus-pirry", paths.manifest.parent):
        p.mkdir(parents=True, exist_ok=True)
    ours, theirs, other = (paths.pickles_core_dir / (n + ".ini") for n in
                           ("mupen64plus_vulkan", "swanstation_vulkan", "gambatte"))
    for p in (ours, theirs, other):
        p.write_text("new")
    backup = tmp_path / "backup.ini"
    backup.write_text("the player's")
    from spkit.patch import _rel
    rel = [_rel(paths, p) for p in (ours, theirs, other, backup)]
    paths.manifest.write_text(json.dumps({"pickles": {
        "created": [rel[0], rel[2]], "backed_up": [{"path": rel[1], "backup": rel[3]}], "placed": rel[:3],
        "originals": {rel[0]: {}, rel[1]: {}}}}))
    folder = paths.ra_config / "Mupen64Plus-pirry"
    (folder / "N64.cfg").write_text("# SPKIT managed\nx\n")
    (folder / "mine.cfg").write_text("mine\n")
    forget_cores(paths, ["mupen64plus_vulkan", "swanstation_vulkan"], ["Mupen64Plus-pirry"])
    assert not ours.exists() and theirs.read_text() == "the player's" and other.read_text() == "new"
    assert [p.name for p in folder.iterdir()] == ["mine.cfg"]
    left = json.loads(paths.manifest.read_text())["pickles"]
    assert (left["created"], left["placed"], left["backed_up"], left["originals"]) == ([rel[2]], [rel[2]], [], {})


@pytest.mark.skipif(sys.platform == "win32", reason="needs sh")
@pytest.mark.parametrize("ours", [True, False])
def test_launchers_use_the_driver_of_muos_without_ours(tmp_path, ours):
    if ours:
        (tmp_path / "malisx2-0.8.1.json").write_text("{}")
    script = """READ_VAR() { eval "$1=0"; }
. "%s"; VK_DIR="%s"
VK_ENV malisx2-0.8.1 ""; echo "${VK_DRIVER_FILES:-system}|${VK_ICD_FILENAMES:-system}" """ % (
        ROOT / "vulkan" / "src" / "vulkan.sh", tmp_path)
    out = subprocess.run(["sh", "-c", script], capture_output=True, text=True, check=True, env={"PATH": "/usr/bin:/bin"})
    want = "%s/malisx2-0.8.1.json" % tmp_path if ours else "system"
    assert out.stdout.strip() == want + "|" + want


def test_removing_the_driver_says_only_what_stops_working(app):
    enter(app, "vk_remove", (), "kit")
    app.checked.append(DRIVER)
    cores = app.paths.core_dir
    cores.mkdir(parents=True, exist_ok=True)
    assert "PixelTether" not in app._list_notice()[0]
    (cores / "psxgl_pixeltether_libretro.so").write_bytes(b"x")
    assert "PixelTether" not in app._list_notice()[0]  # OpenGL: it needs no driver
    (cores / "psxvk_pixeltether_libretro.so").write_bytes(b"x")
    assert "PixelTether" in app._list_notice()[0]
    (cores / "malisx2_pixeltether_driver.so").write_bytes(b"x")
    assert "PixelTether" not in app._list_notice()[0]  # it brought its own
    assert "God of War" in app._list_notice()[0]


def test_the_entry_to_go_back_is_there_only_with_a_newer_driver(app):
    kit = app.kit = FakeKit([PS1], "kit")
    app.menu, app.mode, app.selected = "vulkan", "menu", 0
    assert "vk_old_driver" not in [k for k, _ in app._items()]
    kit.newer = True
    app.render_menu()
    app.selected = [k for k, _ in app._items()].index("vk_old_driver")
    app.handle_action("a")
    assert app.result_ok and not kit.newer
    app.handle_action("a")
    assert (app.mode, app.menu) == ("menu", "vulkan") and app.selected < len(app._items())


@pytest.mark.parametrize("found,ok,text", [("", True, "última"), ("malisx2 9", True, "malisx2 9"), (None, False, "WiFi")])
def test_update_looks_for_the_driver_when_the_app_is_the_newest(app, monkeypatch, found, ok, text):
    def driver(*a):
        if found is None:
            raise ui.update.UpdateError("Revisa el WiFi")
        return found

    monkeypatch.setattr(ui.update, "update", lambda *a: "")
    monkeypatch.setattr(ui.update, "driver", driver)
    app.menu, app.selected = "main", [k for k, _ in ui.MAIN_ITEMS].index("update")
    app.handle_action("a")
    assert app.result_ok is ok and text in " ".join(app.result_lines) and not app.updated
