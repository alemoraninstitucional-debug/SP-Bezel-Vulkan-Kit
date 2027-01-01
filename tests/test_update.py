"""The updater against a local server: what it installs, what it refuses, and what it leaves alone."""
import hashlib
import http.server
import json
import os
import sys
import threading
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from spkit import VERSION, ui, update  # noqa: E402
from spkit.fb import Screen  # noqa: E402
from spkit.patch import Paths  # noqa: E402


def package(path, version="99.0", drop="", extra=None):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in update.NEEDED:
            if name != drop:
                z.writestr("SP Kit/" + name, 'VERSION = "%s"\n' % version if name == "spkit/__init__.py" else "new " + name)
        if extra:
            z.writestr(extra, "x")
    return path.read_bytes()


@pytest.fixture
def app(tmp_path):
    d = tmp_path / "SP Kit"
    for name in update.NEEDED + ("backup/mine", "spkit.log", "payload/gone.png"):
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text("old " + name)
    return d


@pytest.fixture
def server(tmp_path, monkeypatch):
    web = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = web.get(self.path)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % srv.server_port
    monkeypatch.setattr(update, "LATEST_URL", base + "/latest")
    monkeypatch.setattr(update, "SAFE", (base,))

    def publish(data, tag="v99.0", sha=None, size=None):
        web["/app"] = data
        web["/latest"] = json.dumps({"tag_name": tag, "assets": [
            {"name": "notes.txt"},
            {"name": "SP-Kit.muxapp", "size": size or len(data), "browser_download_url": base + "/app",
             "digest": "sha256:" + (sha or hashlib.sha256(data).hexdigest())}]}).encode()

    yield publish
    srv.shutdown()
    srv.server_close()


def tree(d):
    return {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}


def test_installs_the_newest_and_keeps_what_is_the_players(app, server, tmp_path):
    server(package(tmp_path / "p.zip"))
    seen = []
    assert update.update(app, seen.append) == "99.0"
    assert (app / "spkit/ui.py").read_text() == "new spkit/ui.py"
    assert not (app / "payload/gone.png").exists()
    assert (app / "backup/mine").read_text() == "old backup/mine"
    assert (app / "spkit.log").read_text() == "old spkit.log"
    assert not (app / update.WORK).exists()
    assert any("Descargando" in t for t in seen)
    if os.name != "nt":
        assert os.access(app / "mux_launch.sh", os.X_OK)


@pytest.mark.parametrize("tag", ["v" + VERSION, VERSION, "v1.0.9"])
def test_same_or_older_changes_nothing(app, server, tmp_path, tag):
    before = tree(app)
    server(package(tmp_path / "p.zip"), tag=tag)
    assert update.update(app) == ""
    assert tree(app) == before


def test_version_order():
    assert update.numbers("v1.1.10") > update.numbers("1.1.9") > update.numbers("1.1")
    assert update.numbers("prueba") == ()


@pytest.mark.parametrize("case", ["nothing", "sha", "short", "broken", "missing", "outside", "traversal", "version", "tag"])
def test_refuses_and_changes_nothing(app, server, tmp_path, case):
    before = tree(app)
    p = tmp_path / "p.zip"
    if case == "sha":
        server(package(p), sha="0" * 64)
    elif case == "short":
        server(package(p), size=10 ** 6)
    elif case == "broken":
        server(b"not a zip")
    elif case == "missing":
        server(package(p, drop="vkit/core.py"))
    elif case == "outside":
        server(package(p, extra="other/file"))
    elif case == "traversal":
        server(package(p, extra="SP Kit/../../evil"))
    elif case == "version":
        server(package(p, version="98.0"))
    elif case == "tag":
        server(package(p), tag="prueba")
    with pytest.raises(update.UpdateError):
        update.update(app)
    assert tree(app) == before
    assert not (tmp_path / "evil").exists()


def test_a_failed_swap_brings_the_old_files_back(app, server, tmp_path, monkeypatch):
    before = tree(app)
    server(package(tmp_path / "p.zip"))
    real = os.rename

    def rename(a, b):
        if Path(a).parent.name == "new" and Path(a).name == "vkit":
            raise OSError("card error")
        real(a, b)

    monkeypatch.setattr(os, "rename", rename)
    with pytest.raises(update.UpdateError):
        update.update(app)
    assert tree(app) == before
    assert not (app / update.WORK).exists()


def test_old_files_survive_when_they_cannot_be_put_back(app, server, tmp_path, monkeypatch):
    server(package(tmp_path / "p.zip"))
    real, broken = os.rename, []

    def rename(a, b):
        if broken or Path(a).parent.name == "new" and Path(a).name == "vkit":
            broken.append(a)
            raise OSError("card error")
        real(a, b)

    monkeypatch.setattr(os, "rename", rename)
    with pytest.raises(OSError):
        update.update(app)
    assert (app / update.WORK / "old/vkit/core.py").read_text() == "old vkit/core.py"


def test_only_https(app, monkeypatch):
    assert update.LATEST_URL.startswith("https://")
    with pytest.raises(update.UpdateError):
        update.fetch("http://example.com/x", str(app / "x"), 10)


def test_no_network(app, monkeypatch):
    before = tree(app)
    monkeypatch.setattr(update, "LATEST_URL", "http://127.0.0.1:9/latest")
    monkeypatch.setattr(update, "SAFE", ("http://127.0.0.1",))
    with pytest.raises(update.UpdateError, match="WiFi"):
        update.update(app)
    assert tree(app) == before


def test_menu_closes_after_updating_and_says_why_it_failed(app, server, tmp_path):
    scr = Screen(fb_path=None, sysfs_dir=str(tmp_path / "none"))
    a = ui.UIApp(scr, paths=Paths(tmp_path / "r"), app_dir=app)
    a.selected = [k for k, _ in ui.MAIN_ITEMS].index("update")
    a.handle_action("a")
    assert not a.result_ok and "publicada" in a.result_lines[0]
    a.handle_action("b")
    assert a.running and a.mode == "menu"
    server(package(tmp_path / "p.zip"))
    a.handle_action("a")
    assert a.result_ok and "99.0" in a.result_lines[0]
    a.handle_action("a")
    assert not a.running
