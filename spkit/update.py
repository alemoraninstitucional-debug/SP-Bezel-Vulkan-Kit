"""Updates the app from its GitHub releases. Nothing installed changes until the download is checked."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import zipfile

from spkit import VERSION

REPO = "alemoraninstitucional-debug/SP-Bezel-Vulkan-Kit"
LATEST_URL = "https://api.github.com/repos/%s/releases/latest" % REPO
AGENT = "SP-Kit"
SAFE = ("https://",)
CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/ssl/cert.pem", "/etc/pki/tls/certs/ca-bundle.crt")
MAX_PACKAGE = 200 << 20
MAX_UNPACKED = 600 << 20
TOP = "SP Kit/"
NEEDED = ("mux_launch.sh", "spkit/ui.py", "spkit/__init__.py", "vkit/core.py", "payload/hook.sh",
          "vulkan/files.json", "vulkan/root.zip")
WORK = ".update"


class UpdateError(Exception):
    """Its text is shown to the player."""


class _NoCertificates(Exception):
    pass


def numbers(version):
    m = re.match(r"v?(\d+(?:\.\d+)*)$", str(version).strip())
    return tuple(int(n) for n in m.group(1).split(".")) if m else ()


def _context():
    try:
        import ssl
    except ImportError:
        raise _NoCertificates("no ssl")
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats().get("x509_ca"):
        for path in CA_FILES:
            if os.path.isfile(path):
                ctx.load_verify_locations(cafile=path)
                break
    return ctx


def _offline():
    return UpdateError("No pude conectar con GitHub. Revisa el WiFi y la fecha de la consola.")


def _http_error(code):
    if code == 404:
        return UpdateError("Todavía no hay ninguna versión publicada.")
    if code in (403, 429):
        return UpdateError("GitHub no acepta más consultas ahora. Prueba dentro de una hora.")
    return UpdateError("GitHub respondió con el error %s." % code)


def _with_python(url, out, limit, step):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20, context=_context()) as resp:
            if not resp.geturl().startswith(SAFE):
                raise UpdateError("La descarga no es segura.")
            total = 0
            while True:
                block = resp.read(1 << 18)
                if not block:
                    return
                total += len(block)
                if total > limit:
                    raise UpdateError("La descarga es más grande de lo esperado.")
                out.write(block)
                step(total)
    except urllib.error.HTTPError as exc:
        raise _http_error(exc.code)
    except urllib.error.URLError as exc:
        if "CERTIFICATE" in str(exc.reason).upper():
            raise _NoCertificates(str(exc.reason))
        raise _offline()


def fetch(url, path, limit, step=lambda total: None):
    """Downloads url to path, always checking the certificate."""
    if not url.startswith(SAFE):
        raise UpdateError("La descarga no es segura.")
    try:
        with open(path, "wb") as out:
            _with_python(url, out, limit, step)
    except _NoCertificates:
        # curl may have its own certificates; it checks them too
        curl = shutil.which("curl")
        if not curl:
            raise _offline()
        done = subprocess.run([curl, "-fsSL", "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "20",
                               "--speed-time", "30", "--speed-limit", "1000", "--max-filesize", str(limit), "-A", AGENT,
                               "-o", path, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if done.returncode == 22:
            raise UpdateError("Todavía no hay ninguna versión publicada.")
        if done.returncode:
            raise _offline()


def latest(work):
    """The newest published release: version, url, size and sha256."""
    path = os.path.join(work, "latest.json")
    fetch(LATEST_URL, path, 4 << 20)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        version = str(data["tag_name"]).lstrip("v")
        asset = [a for a in data["assets"] if a["name"].lower().endswith(".muxapp")][0]
        kind, digest = str(asset["digest"]).split(":")
        found = {"version": version, "url": asset["browser_download_url"], "size": int(asset["size"]), "sha256": digest}
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise UpdateError("La versión publicada no trae un instalador válido.")
    if not numbers(version) or kind != "sha256" or not 0 < found["size"] <= MAX_PACKAGE:
        raise UpdateError("La versión publicada no trae un instalador válido.")
    return found


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def unpack(package, dest, version):
    """Extracts a checked package. Returns its top-level names."""
    bad = UpdateError("El instalador descargado está dañado. No se cambió nada.")
    try:
        with zipfile.ZipFile(package) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            names = [i.filename for i in files]
            if any(not n.startswith(TOP) or "\\" in n or ":" in n or ".." in n.split("/") for n in names):
                raise bad
            if any(TOP + n not in names for n in NEEDED) or sum(i.file_size for i in files) > MAX_UNPACKED:
                raise bad
            if '"%s"' % version not in z.read(TOP + "spkit/__init__.py").decode("utf-8"):
                raise bad
            for info in files:
                path = os.path.join(dest, *info.filename[len(TOP):].split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with z.open(info) as src, open(path, "wb") as out:  # reading to the end checks the CRC
                    shutil.copyfileobj(src, out, 1 << 20)
                os.chmod(path, 0o755 if path.endswith(".sh") else 0o644)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeDecodeError, EOFError, RuntimeError, NotImplementedError):
        raise bad
    return sorted(os.listdir(dest))


def swap(app_dir, new, old):
    """Puts the new files in place. If one fails, the old ones come back."""
    os.makedirs(old)
    moved = []
    try:
        for name in sorted(os.listdir(new)):
            here = os.path.join(app_dir, name)
            had = os.path.lexists(here)
            if had:
                os.rename(here, os.path.join(old, name))
            moved.append((name, had))
            os.rename(os.path.join(new, name), here)
    except OSError:
        for name, had in reversed(moved):
            here = os.path.join(app_dir, name)
            if os.path.isdir(here):
                shutil.rmtree(here)
            elif os.path.lexists(here):
                os.remove(here)
            if had:
                os.rename(os.path.join(old, name), here)
        os.rmdir(old)
        raise UpdateError("No pude cambiar los archivos. Sigue la versión que tenías.")


def update(app_dir, busy=lambda text: None):
    """Installs the newest release. Returns its version, or "" when this one is already the newest."""
    app_dir = str(app_dir)
    work = os.path.join(app_dir, WORK)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        busy("Buscando la última versión...")
        new = latest(work)
        if numbers(new["version"]) <= numbers(VERSION):
            return ""
        # Package, unpacked copy and some room
        if shutil.disk_usage(app_dir).free < new["size"] * 3 + (32 << 20):
            raise UpdateError("No hay espacio: hacen falta %d MB libres." % (new["size"] * 3 // (1 << 20) + 33))
        package = os.path.join(work, "package.zip")
        shown = [0.0]

        def step(total):
            if time.monotonic() - shown[0] >= 0.5:
                shown[0] = time.monotonic()
                busy("Descargando la %s: %d%%" % (new["version"], min(100, total * 100 // new["size"])))

        step(0)
        fetch(new["url"], package, new["size"], step)
        busy("Comprobando la descarga...")
        if os.path.getsize(package) != new["size"] or _sha256(package) != new["sha256"].lower():
            raise UpdateError("La descarga no llegó completa. No se cambió nada.")
        busy("Instalando la %s..." % new["version"])
        fresh = os.path.join(work, "new")
        os.makedirs(fresh)
        unpack(package, fresh, new["version"])
        if hasattr(os, "sync"):
            os.sync()
        old = os.path.join(work, "old")
        swap(app_dir, fresh, old)
        if hasattr(os, "sync"):
            os.sync()
        shutil.rmtree(old, ignore_errors=True)
        return new["version"]
    except OSError as exc:
        import errno
        if exc.errno == errno.ENOSPC:
            raise UpdateError("No hay espacio en la tarjeta. No se cambió nada.")
        if isinstance(exc, (ConnectionError, TimeoutError)) or "timed out" in str(exc):
            raise _offline()
        raise
    finally:
        # Old files still waiting there means the card failed while putting them back: keep them
        if not os.path.isdir(os.path.join(work, "old")):
            shutil.rmtree(work, ignore_errors=True)
