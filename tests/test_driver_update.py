"""A newer Vulkan driver without a new app: what is downloaded, refused, kept and undone."""
import hashlib
import http.server
import json
import struct
import sys
import threading
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spkit import update  # noqa: E402
from tests import test_vkit_parts  # noqa: E402
from vkit import core  # noqa: E402
from vkit.core import DRIVER_REV, KIT, N64, PS1, PSP  # noqa: E402

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the installer runs on Linux")
LIB, LIB32, LIB_PSP = ("lib/libvulkan_malisx2-0.8.1.so", "lib32/libvulkan_malisx2-0.8.1.so", "lib/libvulkan_malisx2-0.7.1.so")


def elf(text, bits=64, note=3):
    """A file with one note: the build id, unless note says another kind"""
    wide = bits == 64
    size, entry = (64, 56) if wide else (52, 32)
    head = bytearray(b"\x7fELF" + bytes(size - 4))
    head[4], head[18] = (2, 183) if wide else (1, 40)
    struct.pack_into("<Q" if wide else "<I", head, 32 if wide else 28, size)
    struct.pack_into("<HH", head, 54 if wide else 42, entry, 1)
    own = hashlib.sha1(text).digest()
    # another note goes first, as in the real ones
    notes = struct.pack("<III", 4, 5, 1) + b"GNU\0" + b"12345" + bytes(3) + struct.pack("<III", 4, 20, note) + b"GNU\0" + own
    at, n = size + entry, len(notes)
    program = struct.pack("<IIQQQQQQ", 4, 4, at, at, at, n, n, 4) if wide else struct.pack("<8I", 4, at, at, at, n, n, 4, 4)
    return bytes(head) + program + notes + b"vk_icdGetInstanceProcAddr" + text


@pytest.fixture
def card(monkeypatch):
    c = test_vkit_parts.Parts("setUp")
    monkeypatch.setitem(test_vkit_parts.FILES, KIT + LIB32, b"driver 32")
    monkeypatch.setitem(test_vkit_parts.FILES, KIT + LIB_PSP, b"driver psp")
    c.setUp()
    monkeypatch.setattr(update, "loads", lambda path, d: b"too new" not in Path(path).read_bytes())
    web = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            web.setdefault("seen", []).append(self.path)
            body = web.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d/" % srv.server_port
    monkeypatch.setattr(update, "SAFE", (base,))
    monkeypatch.setattr(update, "DRIVER_FROM", (base,))
    monkeypatch.setattr(update, "DRIVERS_URL", base + "drivers.json")

    def publish(libs, rev=DRIVER_REV + 1, **change):
        files = []
        for i, (name, data) in enumerate(libs.items()):
            web["/%d" % i] = data
            files.append(dict({"file": name, "version": "9.0", "size": len(data), "url": base + str(i),
                               "sha256": hashlib.sha256(data).hexdigest()}, **change.pop("file", {})))
        web["/drivers.json"] = json.dumps(dict({"schema": 1, "rev": rev, "name": "malisx2 9.0", "min_app": "1.1.4",
                                                "files": files}, **change)).encode()

    c.publish, c.web = publish, web
    c.app = Path(c.tmp) / "app"
    c.app.mkdir()
    c.look = lambda: update.driver(c.app, c.kit())
    yield c
    srv.shutdown()
    srv.server_close()
    c.doCleanups()


def test_only_the_changed_driver_is_downloaded_and_written_down(card):
    card.kit().install(parts=[PS1, PSP])
    packed = json.loads(card.get(core.DRIVER_FILE))
    assert packed["rev"] == DRIVER_REV and packed["files"][LIB_PSP]["version"] == "0.7.1"
    before = card.tree()
    card.publish({LIB: elf(b"new"), LIB_PSP: b"driver psp"})
    assert card.look() == "malisx2 9.0"
    assert card.web["seen"] == ["/drivers.json", "/0"]  # the one of PSP is the same: not downloaded
    after = card.tree()
    assert {k for k in after if after[k] != before.get(k)} == {KIT + LIB, core.DRIVER_FILE}
    assert after[KIT + LIB] == elf(b"new")
    said = after[core.DRIVER_FILE]
    assert (said["rev"], said["files"][LIB]["version"], said["files"][LIB_PSP]["version"]) == (DRIVER_REV + 1, "9.0", "0.7.1")
    assert card.kit().status() == "si" and not list(card.app.iterdir())
    assert card.look() == ""  # already there


def test_installing_or_repairing_keeps_the_newer_driver(card):
    card.kit().install(parts=[PS1])
    card.publish({LIB: elf(b"new"), LIB32: elf(b"new", 32)})
    card.look()
    card.kit().install(parts=[N64])
    assert (card.get(KIT + LIB), card.get(KIT + LIB32)) == (elf(b"new"), elf(b"new", 32))
    assert card.kit().status() == "si" and card.kit().new_driver()
    # damaged: repairing puts back the ones of the package, both of them
    card.put(KIT + LIB, b"cut")
    assert card.kit().status() == "parcial"
    card.kit().install(parts=[])
    assert (card.get(KIT + LIB), card.get(KIT + LIB32)) == (b"driver", b"driver 32")
    assert card.kit().status() == "si" and not card.kit().new_driver()


def test_going_back_is_remembered(card):
    card.kit().install(parts=[PS1])
    before = card.tree()
    card.publish({LIB: elf(b"new")})
    card.look()
    card.kit().drop_new_driver()
    after = card.tree()
    assert after[core.DRIVER_FILE].pop("skip") == DRIVER_REV + 1
    assert after == before and card.kit().status() == "si"
    assert card.look() == ""
    card.kit().install(parts=[])
    assert card.look() == ""
    card.publish({LIB: elf(b"fixed")}, rev=DRIVER_REV + 2)
    assert card.look() and card.get(KIT + LIB) == elf(b"fixed")


def test_a_newer_app_brings_its_driver(card, monkeypatch):
    card.kit().install(parts=[PS1])
    card.publish({LIB: elf(b"new")})
    card.look()
    monkeypatch.setattr(core, "DRIVER_REV", DRIVER_REV + 2)
    assert card.kit().status() == "parcial"
    card.kit().install(parts=[])
    assert card.get(KIT + LIB) == b"driver" and card.kit().status() == "si"


def test_uninstalling_leaves_nothing(card):
    before = card.tree()
    card.kit().install(parts=[PS1])
    card.publish({LIB: elf(b"new")})
    card.look()
    card.kit().uninstall(parts=[PS1], driver=False)
    assert card.kit().status() == "driver" and card.get(KIT + LIB) == elf(b"new")
    card.kit().uninstall(parts=[], driver=True)
    assert card.tree() == before


def test_coming_from_an_app_without_the_list(card):
    card.kit().install(parts=[PS1])
    Path(card.path(core.DRIVER_FILE)).unlink()
    assert card.kit().status() == "si"
    card.publish({LIB: elf(b"new")})
    assert card.look() and card.kit().status() == "si"


@pytest.mark.parametrize("libs,change", [
    ({LIB: elf(b"new")}, {"file": {"sha256": "0" * 64}}),
    ({LIB: elf(b"new")}, {"file": {"size": 30}}),
    ({LIB: elf(b"new")}, {"file": {"size": 1 << 40}}),
    ({LIB: elf(b"new")}, {"file": {"url": "https://example.com/x.so"}}),
    ({LIB: elf(b"new")}, {"file": {"url": None}}),
    ({LIB: elf(b"new")}, {"file": {"file": "../../../../bin/sh"}}),
    ({LIB: elf(b"new")}, {"rev": "x"}),
    ({LIB: elf(b"new", 32)}, {}),
    ({LIB32: elf(b"new")}, {}),
    ({LIB: b"not a library"}, {}),
    ({LIB: elf(b"new", note=1)}, {}),  # without a build id
    ({LIB32: elf(b"new", 32, note=1)}, {}),
    ({LIB: elf(b"too new")}, {}),
    ({LIB: elf(b"new"), LIB32: b"bad"}, {}),
])
def test_a_bad_driver_changes_nothing(card, libs, change):
    card.kit().install(parts=[PS1])
    before = card.tree()
    card.publish(libs, **change)
    with pytest.raises(update.UpdateError):
        card.look()
    assert card.tree() == before and not list(card.app.iterdir())


@pytest.mark.parametrize("change", [{"schema": 2}, {"min_app": "99.0"}, {"rev": DRIVER_REV}])
def test_lists_that_are_not_for_this_app_are_ignored(card, change):
    card.kit().install(parts=[PS1])
    before = card.tree()
    card.publish({LIB: elf(b"new")}, **change)
    assert card.look() == "" and card.tree() == before
    card.web.pop("/drivers.json")  # nothing published
    assert card.look() == ""


def test_only_where_the_driver_is_ours(card):
    card.publish({LIB: elf(b"new")})
    assert card.look() == ""  # none
    card.system_driver()
    card.kit().install(parts=[PS1])
    assert card.look() == "" and "seen" not in card.web


@pytest.mark.parametrize("cut", range(3))
def test_a_power_cut_can_be_repaired(card, monkeypatch, cut):
    card.kit().install(parts=[PS1])
    good = card.tree()
    card.publish({LIB: elf(b"new"), LIB32: elf(b"new", 32)})
    real, left = core.Kit.write, [cut]

    def write(self, *a):
        if not left[0]:
            raise KeyboardInterrupt
        left[0] -= 1
        real(self, *a)

    monkeypatch.setattr(core.Kit, "write", write)
    with pytest.raises(KeyboardInterrupt):
        card.look()
    monkeypatch.setattr(core.Kit, "write", real)
    if cut:
        assert card.kit().status() == "parcial"
        card.kit().install(parts=[])
    assert card.tree() == good and card.kit().status() == "si"


@pytest.mark.parametrize("bits", [64, 32])
def test_the_build_id(bits):
    data = elf(b"new", bits)
    assert update.build_id(data) == hashlib.sha1(b"new").digest()
    for n in range(len(data)):  # a file cut anywhere never breaks it
        update.build_id(data[:n])


def test_the_packed_drivers_have_a_build_id_each():
    pack = ROOT / "build" / "vulkan" / "root.zip"
    if not pack.is_file():
        pytest.skip("not built")
    with zipfile.ZipFile(pack) as z:
        ids = [update.build_id(z.read(KIT + n)) for n in core.DRIVER_LIBS]
    assert all(ids) and len(set(ids)) == len(ids)


def test_the_published_list_is_right():
    from tests.test_vkit import M
    path = ROOT / "drivers.json"
    info = update.read_drivers(path, core.DRIVER_LIBS)
    assert info and info["rev"] >= DRIVER_REV
    for f in info["files"].values():
        assert info["rev"] == DRIVER_REV or f["url"].startswith(update.DRIVER_FROM)
    built = ROOT / "build" / "vulkan" / "files.json"
    if info["rev"] == DRIVER_REV and built.is_file():
        here = {rel: (sha, size) for rel, sha, size, _ in json.loads(built.read_text())}
        assert info["name"] == core.DRIVER_NAME
        assert {KIT + n: (f["sha256"], f["size"]) for n, f in info["files"].items()} == {
            KIT + n: here[KIT + n] for n in core.DRIVER_LIBS}
