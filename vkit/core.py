"""Installs and removes the Vulkan emulators. Everything is relative to a root folder,
so the same code runs on the console and on a card image."""
import hashlib
import json
import mmap
import os
import shutil
import zipfile
import zlib

from vkit import VERSION

MUOS = "opt/muos"
STATE = MUOS + "/share/emulator/vulkan/installed.json"
PSP_HOME = MUOS + "/share/emulator/ppsspp-vulkan"
PSP_SYS = PSP_HOME + "/.config/ppsspp/PSP/SYSTEM"
STOCK_PSP = MUOS + "/share/emulator/ppsspp/.config/ppsspp/PSP"
SHARED = ("SAVEDATA", "GAME", "PPSSPP_STATE", "Cheats", "TEXTURES", "SCREENSHOT")
OWN_DIRS = (MUOS + "/share/emulator/vulkan", PSP_HOME)
# Files that were here before ours wait here until ours are removed
BACKUP = MUOS + "/share/emulator/vulkan-originals"
TESTED = "2612"
# Read from the console's own card: opt/muos/device/config/board/name
# muOS's own consoles with the H700 chip (Mali-G31), the one this driver was tried on
BOARDS = ("rg28xx-h", "rg34xx-h", "rg34xx-sp", "rg35xx-2024", "rg35xx-h", "rg35xx-plus", "rg35xx-pro", "rg35xx-sp",
          "rg40xx-h", "rg40xx-v", "rgcubexx-h", "rgsp")
KEEP = (".opt",)  # RetroArch rewrites these with the player's own choices
# muOS ships these itself: only put back when missing, never replaced nor removed
SHIPPED = (MUOS + "/share/emulator/retroarch/shaders/fsr/",)
FSR = (("Pickles", MUOS + "/share/shader/fsr1.frag"), ("RetroArch", SHIPPED[0]))

N64, PSP = "Nintendo/Nintendo N64.json", "Sony/Sony PlayStation Portable.json"
PS1, DC = "Sony/Sony PlayStation.json", "Sega/Sega Dreamcast.json"
# (manifest, group, key, entry). "libretro" entries open in RetroArch or in Pickles
ENTRIES = (
    (N64, "libretro", "mupen64plus vulkan core", {
        "name": "Mupen64Plus Vulkan",
        "core": "mupen64plus_vulkan_libretro.so",
        "config": "Mupen64Plus-pirry",
        "bios_required": 0,
    }),
    (PSP, "external", "ppsspp vulkan", {
        "name": "PPSSPP Vulkan",
        "core": "ext-ppsspp-vulkan",
        "launcher": "ppsspp-vulkan.sh",
        "control": "modern",
    }),
    (PS1, "libretro", "swanstation vulkan", {
        "name": "SwanStation Vulkan",
        "core": "swanstation_vulkan_libretro.so",
        "config": "SwanStation",
        "bios_required": 0,
    }),
    (DC, "external", "flycast vulkan", {
        "name": "Flycast Vulkan",
        "core": "ext-flycast-vulkan",
        "launcher": "flycast-vulkan.sh",
    }),
)
# Only these two become the system's default; the others are chosen by the player
DEFAULTS = {N64: ("mupen64plus vulkan core", "pickles"), PSP: ("ppsspp vulkan", "external")}
SYSTEMS = (N64, PSP, PS1, DC)
NAMES = {N64: "N64 Mupen64Plus", PSP: "PSP PPSSPP", PS1: "PS1 SwanStation", DC: "Dreamcast Flycast"}
# What else a file can belong to. BASE: needed by any of the emulators. DOCS: licences
BASE, DRIVER, DOCS = "base", "driver", "docs"
KIT = MUOS + "/share/emulator/vulkan/"
# The driver can be newer than this package: spkit/update.py brings it alone, as drivers.json in the repository says.
# The launchers, the cores, PixelTether and ports look for these files by name, so the name never changes: it is the
# place, and the version inside is the one written in DRIVER_FILE.
DRIVER_REV = 1  # the drivers in this package; the same number as in drivers.json when it was made
DRIVER_NAME = "malisx2 0.8.1"
DRIVER_FILE = KIT + "driver.json"
DRIVER_LIBS = {
    "lib/libvulkan_malisx2-0.8.1.so": "0.8.1",
    "lib/libvulkan_malisx2-0.7.1.so": "0.7.1",  # PSP
    "lib32/libvulkan_malisx2-0.8.1.so": "0.8.1",
}
# The first that matches; anything else is BASE
GROUPS = (
    (KIT + "licenses/", DOCS),
    (KIT + "lib/libvulkan", DRIVER), (KIT + "lib/libgbm", DRIVER), (KIT + "lib32/", DRIVER), (KIT + "malisx2", DRIVER),
    (DRIVER_FILE, DRIVER),
    (KIT + "flycast/layer/", BASE), (KIT + "flycast/lib/libvkpost", BASE),  # PSP uses them on the RG28XX
    (KIT + "flycast/", DC), (MUOS + "/script/launch/ext-flycast-vulkan", DC),
    (PSP_HOME + "/", PSP), (MUOS + "/script/launch/ext-ppsspp-vulkan", PSP),
    (KIT + "n64/", N64), (MUOS + "/share/core/mupen64plus_", N64),
    (MUOS + "/share/emulator/retroarch/info/mupen64plus_", N64), (MUOS + "/share/info/config/Mupen64Plus-pirry/", N64),
    (MUOS + "/share/core/swanstation_vulkan", PS1), (MUOS + "/share/emulator/retroarch/info/swanstation_vulkan", PS1),
)
# Where a muOS that brings its own Vulkan driver declares it
ICD_DIRS = ("usr/share/vulkan/icd.d", "etc/vulkan/icd.d", "usr/local/share/vulkan/icd.d")
LIB_DIRS = ("usr/lib", "usr/lib/aarch64-linux-gnu", "usr/local/lib", "lib")
# seed.sh copies these to the BIOS folder the first time an N64 game opens
SEEDS = KIT + "n64/shaders/"
SEED_INI = KIT + "n64/mupen64plus-pirry.ini"
BIOS = "run/muos/storage/bios/"
LOGS = {PSP: "vulkan_psp.txt", DC: "vulkan_dreamcast.txt"}
# Up to 1.0.0 N64 also had an external program; the core that opens in Pickles and RetroArch replaces it
OLD_N64 = "mupen64plus vulkan"
OLD_FILES = (MUOS + "/script/launch/ext-n64-vulkan.sh", MUOS + "/share/emulator/vulkan/retroarch",
             MUOS + "/share/emulator/vulkan/retroarch.vulkan.cfg") + tuple(
    MUOS + "/share/emulator/vulkan/licenses/" + n
    for n in ("RetroArch.txt", "LICENSE-Vulkan-Loader.txt", "Flycast.txt", "LICENSE-PPSSPP.txt"))
# muOS keeps here the emulator chosen for each folder (core.cfg) and for each game
CHOICES = MUOS + "/share/info/content"
PREFIX = {"pickles": "mu-", "libretro": "lr-", "external": "ext-"}
DC_FSR_OFF = MUOS + "/share/emulator/vulkan/flycast/no-fsr"
# (file, text) the launchers depend on
NEEDS = (
    ("script/var/launch.sh", ""),
    ("script/var/retro.sh", "CONFIGURE_RETROARCH()"),
    ("script/var/retro.sh", "DETECT_CONTROL_SWAP()"),
    ("script/var/display.sh", "SETUP_SDL_ENVIRONMENT()"),
    ("script/launch/lr-general.sh", ""),
    ("script/launch/ext-ppsspp.sh", ""),
    ("script/launch/ext-flycast.sh", ""),
    ("script/mux/launch.sh", "ext-"),
)
LAYOUT = {"Overlay": "VulkanKit/PSP", "DisplayStretch": "False", "DisplayOffsetX": "0.500000",
          "DisplayOffsetY": "0.500000", "DisplayScale": "1.000000", "DisplayIntegerScale": "False",
          "DisplayAspectRatio": "1.000000"}


class Kit:
    def __init__(self, payload, root="/", user_manifests="run/muos/storage/info/manifest/core"):
        self.payload, self.root = payload, root
        self.manifest_dirs = (MUOS + "/share/info/manifest/core", user_manifests)

    def p(self, rel):
        return os.path.join(self.root, rel)

    def text(self, rel):
        try:
            with open(self.p(rel), encoding="utf-8", errors="replace") as f:
                return f.read().strip()
        except OSError:
            return ""

    # ---- checks
    def version(self):
        return self.text(MUOS + "/config/system/version") or "desconocida"

    def tested_version(self):
        return self.version().startswith(TESTED)

    # ---- parts
    @staticmethod
    def group(rel):
        return next((g for start, g in GROUPS if rel.startswith(start)), BASE)

    def parts(self):
        """The emulators that are installed, whole or not"""
        state = self.manifest(STATE)
        if "parts" in state:
            return [p for p in SYSTEMS if p in state["parts"]]
        # up to 1.1.2 they were always installed together
        if state or os.path.isdir(self.p(OWN_DIRS[0])):
            return list(SYSTEMS)
        return []

    def system_driver(self):
        """Does this muOS bring its own Vulkan driver?"""
        for base in ICD_DIRS:
            try:
                names = sorted(os.listdir(self.p(base)))
            except OSError:
                continue
            for n in names:
                icd = self.manifest(base + "/" + n).get("ICD") if n.endswith(".json") else None
                lib = icd.get("library_path") if isinstance(icd, dict) else None
                if not isinstance(lib, str) or not lib:
                    continue
                if lib.startswith("/"):
                    places = [lib.lstrip("/")]
                elif "/" in lib:  # relative to the .json
                    places = [os.path.normpath(base + "/" + lib)]
                else:
                    places = [d + "/" + lib for d in LIB_DIRS]
                if any(self.is_driver(p) for p in places):
                    return True
        return False

    def is_driver(self, rel):
        """A Mali library can be there without Vulkan inside"""
        try:
            with open(self.p(rel), "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                return m.find(b"vk_icdGetInstanceProcAddr") >= 0
        except (OSError, ValueError):
            return False

    def driver(self):
        """'kit': ours is here. 'muos': the one of the system. '': none"""
        if any(os.path.isfile(self.p(rel)) for rel, _, _, _ in self.files() if self.group(rel) == DRIVER):
            return "kit"
        return "muos" if self.system_driver() else ""

    def new_driver(self):
        """What DRIVER_FILE says, if the driver on the card is newer than the one in this package"""
        data = self.manifest(DRIVER_FILE)
        try:
            files = {KIT + n: (str(f["sha256"]), int(f["size"])) for n, f in data["files"].items() if n in DRIVER_LIBS}
            return dict(data, lib=files) if int(data["rev"]) > DRIVER_REV and files else {}
        except (KeyError, TypeError, ValueError, AttributeError):
            return {}

    def put_driver(self, info, libs):
        """A newer driver, downloaded and checked. libs: {name: its data}"""
        if self.driver() != "kit" or not libs or set(libs) - set(DRIVER_LIBS):
            raise RuntimeError("Ese driver no es para esta instalacion")
        was = self.new_driver().get("files") or self.packed_driver()["files"]
        for n, data in libs.items():
            self.write(KIT + n, data, 0o755)
        # last: after a power cut the sizes do not match, and repairing puts back the ones of this package
        self.save_json(DRIVER_FILE, {"rev": info["rev"], "name": info["name"], "files": dict(was, **{
            n: {"version": info["files"][n]["version"], "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for n, data in libs.items()})})
        os.sync()

    def packed_driver(self):
        files = {rel[len(KIT):]: (sha, size) for rel, sha, size, _ in self.files()}
        return {"rev": DRIVER_REV, "name": DRIVER_NAME, "files": {
            n: {"version": v, "sha256": files[n][0], "size": files[n][1]} for n, v in DRIVER_LIBS.items() if n in files}}

    def drop_new_driver(self):
        """Back to the driver of this package. The newer one is not offered again"""
        new = self.new_driver()
        pack = zipfile.ZipFile(os.path.join(self.payload, "root.zip"))
        libs = []
        for rel, sha, _, mode in self.files():
            if rel in new.get("lib", {}):
                try:
                    data = pack.read(rel)
                except (KeyError, zipfile.BadZipFile, zlib.error):
                    data = b""
                if hashlib.sha256(data).hexdigest() != sha:
                    raise RuntimeError("El instalador esta danado: %s" % os.path.basename(rel))
                libs.append((rel, data, mode))
        for rel, data, mode in libs:
            self.write(rel, data, mode)
        if new:
            self.save_json(DRIVER_FILE, dict(self.packed_driver(), skip=new["rev"]))
        os.sync()

    def wanted(self, parts):
        """Files of these emulators and of what they need"""
        groups = set(parts) | {DOCS}
        if parts:
            groups.add(BASE)
        if self.driver() != "muos":
            groups.add(DRIVER)
        return [x for x in self.files() if self.group(x[0]) in groups]

    def problems(self, parts=SYSTEMS):
        out = []
        board = self.text(MUOS + "/device/config/board/name")
        if board not in BOARDS:
            return ["Vulkan es para consolas Anbernic H700 con muOS oficial. Esta es: %s" % (board or "desconocida")]
        for rel, needle in NEEDS:
            t = self.text(MUOS + "/" + rel)
            if not t or needle not in t:
                out.append("muOS ya no trae %s como se esperaba" % rel)
        for rel in parts:
            if not os.path.isfile(self.p(self.manifest_dirs[0] + "/" + rel)):
                out.append("Falta la ficha %s" % rel)
        if not os.path.isfile(self.p("usr/lib/libvulkan.so.1")):
            out.append("Falta libvulkan en muOS")
        if PS1 in parts and not os.path.isfile(self.p(MUOS + "/share/core/swanstation_libretro.so")):
            out.append("Falta el core SwanStation de muOS")
        for name in ("controls.ini", "ppsspp.ini"):
            if PSP in parts and not self.psp_source(name):
                out.append("No encuentro %s de muOS" % name)
        size = sum(n for rel, _, n, _ in self.wanted(parts) if not os.path.isfile(self.p(rel)))
        if shutil.disk_usage(self.p(MUOS)).free < size + (64 << 20):
            out.append("No hay espacio: hacen falta %d MB" % ((size >> 20) + 64))
        return out

    def files(self):
        with open(os.path.join(self.payload, "files.json"), encoding="utf-8") as f:
            return [tuple(x) for x in json.load(f)]

    def status(self):
        """'no', 'parcial', 'si', or 'driver' when only our driver is left"""
        if self.manifest(STATE).get("busy"):  # it was cut half way
            return "parcial"
        parts = self.parts()
        if not parts and not self.manifest(STATE):
            return "no"
        new = self.new_driver().get("lib", {})
        checks = [os.path.isfile(self.p(rel)) and (self.keep(rel) or os.path.getsize(self.p(rel)) == new.get(rel, (0, n))[1])
                  for rel, _, n, _ in self.wanted(parts) if not rel.startswith(SHIPPED)]
        for rel, group, key, entry in ENTRIES:
            if rel not in parts:
                continue
            data = self.manifest(self.manifest_dirs[0] + "/" + rel)
            checks.append(data.get(group, {}).get(key) == entry)
        if not all(checks) or (parts and not all(ok for _, ok in self.fsr())):
            return "parcial"
        return "si" if parts else "driver"

    def fsr(self):
        """[(program, True if its FSR1 shader is complete)]"""
        return [(name, all(os.path.isfile(self.p(rel)) for rel, _, _, _ in self.files() if rel.startswith(path)))
                for name, path in FSR]

    def dc_fsr(self):
        return not os.path.exists(self.p(DC_FSR_OFF))

    def set_dc_fsr(self, on):
        if on:
            try:
                os.remove(self.p(DC_FSR_OFF))
            except FileNotFoundError:
                pass
        else:
            self.write(DC_FSR_OFF, b"")

    # ---- helpers
    @staticmethod
    def keep(rel):
        return rel.endswith(KEEP) or rel.startswith(SHIPPED)

    def sha(self, rel):
        h = hashlib.sha256()
        with open(self.p(rel), "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()

    def ours(self, rel, sha, state):
        """Did we install the file that is now at rel? sha: the one in this package"""
        known = state.get("files")
        if known is None:
            # up to 1.0.1 no list was kept, and one that was cut left no state at all
            return bool(state) or (os.path.isdir(self.p(OWN_DIRS[0])) and self.sha(rel) == sha)
        return rel in known and (self.keep(rel) or self.sha(rel) in known[rel])

    def shared_files(self):
        """[(rel, sha)] outside our own folders, where a file of somebody else can be"""
        return [(rel, sha) for rel, sha, _, _ in self.files() if not rel.startswith(OWN_DIRS + SHIPPED)]

    def back_up(self, rel):
        with open(self.p(rel), "rb") as f:
            data = f.read()
        n = 0
        while True:  # never over an earlier backup
            name = BACKUP + "/" + rel + (".%d" % n if n else "")
            if not os.path.isfile(self.p(name)):
                self.write(name, data, os.stat(self.p(rel)).st_mode & 0o777)
                return
            if self.sha(name) == hashlib.sha256(data).hexdigest():
                return
            n += 1

    def remove(self, rel):
        try:
            os.remove(self.p(rel))
        except FileNotFoundError:
            pass

    def remove_half(self, rel):
        """What write() leaves when the power goes in the middle"""
        self.remove(rel + ".vkit")

    def manifest(self, rel):
        try:
            with open(self.p(rel), encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def write(self, rel, data, mode=0o644):
        dst = self.p(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".vkit"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, dst)

    def save_json(self, rel, data):
        self.write(rel, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())

    # ---- actions
    def same(self, rel, sha, size):
        path = self.p(rel)
        return os.path.isfile(path) and os.path.getsize(path) == size and self.sha(rel) == sha

    def install(self, progress=lambda text: None, parts=SYSTEMS):
        """Adds these emulators, and repairs or updates the ones that were already there"""
        had = self.parts()
        parts = [p for p in SYSTEMS if p in parts or p in had]
        bad = self.problems(parts)
        if bad:
            raise RuntimeError(bad[0])
        files = self.wanted(parts)
        shared = [x for x in self.shared_files() if x[0] in {f[0] for f in files}]
        # one file: names that differ only in case would clash on an exFAT card
        pack = zipfile.ZipFile(os.path.join(self.payload, "root.zip"))
        # the whole package is read before the first change
        for i, (rel, sha, _, _) in enumerate(files):
            if i % 40 == 0:
                progress("Comprobando %d de %d" % (i + 1, len(files)))
            try:
                good = hashlib.sha256(pack.read(rel)).hexdigest() == sha
            except (KeyError, zipfile.BadZipFile, zlib.error):
                good = False
            if not good:
                raise RuntimeError("El instalador esta danado: %s" % os.path.basename(rel))

        old = self.manifest(STATE)
        # Installed now for the first time: these become the default of their system. "first": up to 1.1.2
        new = set(SYSTEMS if not old or old.get("busy") == "first" else old.get("new", []))
        new.update(p for p in parts if p not in had)
        known = {}
        for rel, sha in shared:
            if os.path.isfile(self.p(rel)):
                if self.ours(rel, sha, old):
                    # until the end the file may be the earlier one or the new one
                    known[rel] = sorted({sha, self.sha(rel)})
                    continue
                if self.keep(rel):
                    continue
                self.back_up(rel)
            known[rel] = [sha]
        # From here on a power cut leaves "busy": the app says so, and installing or removing again finishes
        state = {"version": VERSION, "muos": self.version(), "busy": "install", "parts": parts,
                 "new": sorted(new), "before": old.get("before", {}), "files": known}
        self.save_json(STATE, state)
        kept = self.new_driver().get("lib", {})
        if not all(self.same(rel, *x) for rel, x in kept.items()):
            kept = {}  # damaged: all of them from this package
        for i, (rel, _, _, mode) in enumerate(files):
            if i % 40 == 0:
                progress("Copiando %d de %d" % (i + 1, len(files)))
            self.remove_half(rel)
            if rel in kept or (self.keep(rel) and os.path.isfile(self.p(rel))):
                continue
            if self.same(rel, files[i][1], files[i][2]):
                os.chmod(self.p(rel), mode)
                continue
            self.write(rel, pack.read(rel), mode)
        if not kept and any(self.group(x[0]) == DRIVER for x in files):
            data, skip = self.packed_driver(), self.manifest(DRIVER_FILE).get("skip")
            if isinstance(skip, int) and skip > DRIVER_REV:
                data["skip"] = skip
            self.save_json(DRIVER_FILE, data)
        if PSP in parts:
            progress("Ajustando la PSP")
            self.psp_settings()
        progress("Activando los emuladores")
        changed = {}
        for base in self.manifest_dirs:
            for rel in parts:
                name = base + "/" + rel
                data = self.manifest(name)
                if not data:
                    continue
                ext = data.get("external", {})
                if rel == N64 and ext.pop(OLD_N64, None) is not None and not ext:
                    data.pop("external")
                for file, group, key, entry in ENTRIES:
                    if file == rel:
                        data.setdefault(group, {})[key] = dict(entry)
                key, runtime = DEFAULTS.get(rel, (None, None))
                # an update keeps the emulator the player made the default since then
                if key and data.get("default") != key and (rel in new or name not in state["before"] or self.gone(data)):
                    if not self.gone(data):
                        state["before"][name] = {k: data.get(k) for k in ("default", "runtime")}
                    data["default"], data["runtime"] = key, runtime
                changed[name] = data
        self.save_json(STATE, state)  # what to give back, before it changes
        for name, data in changed.items():
            self.save_json(name, data)
        self.choices({"ext-n64-vulkan": ("mupen64plus_vulkan_libretro.so", "mu-mupen64plus vulkan core")})
        for rel in OLD_FILES:
            self.remove(rel)
        os.sync()
        del state["busy"], state["new"]
        state["files"] = {rel: [sha] for rel, sha in shared if rel in known}
        self.save_json(STATE, state)
        os.sync()

    def choices(self, new):
        """Folders and games set to an emulator that goes away; new = {its core: (core, id)}"""
        for base, _, names in os.walk(self.p(CHOICES)):
            for n in names:
                if not n.endswith(".cfg"):
                    continue
                path = os.path.join(base, n)
                with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
                    lines = f.read().split("\n")
                # folder: core, system, catalogue, lookup, id. Game: the same after its name
                i = 0 if n == "core.cfg" else 1
                if len(lines) > i + 4 and lines[i] in new:
                    lines[i], lines[i + 4] = new[lines[i]]
                    self.write(os.path.relpath(path, self.root),
                               "\n".join(lines).encode("utf-8", "surrogateescape"))

    @staticmethod
    def gone(data):
        return not any(data.get("default") in data.get(g, {}) for g in ("external", "libretro"))

    def psp_source(self, name):
        for src in (STOCK_PSP + "/SYSTEM/" + name, MUOS + "/device/control/ppsspp/" + name):
            if os.path.isfile(self.p(src)):
                return src

    def psp_settings(self):
        os.makedirs(self.p(PSP_SYS), exist_ok=True)
        for d in SHARED:
            link = self.p(PSP_HOME + "/.config/ppsspp/PSP/" + d)
            if not os.path.lexists(link):
                os.symlink("/" + STOCK_PSP + "/" + d, link)
        for name in ("controls.ini", "ppsspp.ini"):
            dst = PSP_SYS + "/" + name
            # the buttons always follow the original PPSSPP; the other settings are kept
            if name == "ppsspp.ini" and os.path.isfile(self.p(dst)):
                continue
            with open(self.p(self.psp_source(name)), "rb") as f:
                data = f.read()
            if name == "ppsspp.ini":
                t = data.decode("utf-8-sig")
                t = set_ini(t, "Graphics", {"GraphicsBackend": "3 (VULKAN)"},
                            drop=("FailedGraphicsBackends", "DisabledGraphicsBackends", "DisabledGraphicsBackend"))
                data = set_ini(t, "DisplayLayout.Landscape", LAYOUT).encode("utf-8-sig")
            self.write(dst, data)

    def uninstall(self, progress=lambda text: None, parts=SYSTEMS, driver=True):
        """Undoes what installing these emulators did; driver: ours too, when no emulator is left to use it"""
        state, had = self.manifest(STATE), self.parts()
        left = [p for p in had if p not in parts]
        if driver and left:
            raise RuntimeError("El driver lo usan los emuladores que quedan instalados")
        gone = set(parts)
        if not left:
            gone.add(BASE)
        if driver:
            gone.add(DRIVER)
        if driver or (not left and self.driver() != "kit"):
            gone.add(DOCS)
        everything = not left and DOCS in gone
        progress("Devolviendo los emuladores originales")
        if not state and os.path.isdir(self.p(OWN_DIRS[0])):  # cut by a version that wrote the list at the end
            state = {"version": VERSION, "muos": self.version(),
                     "files": {rel: [sha] for rel, sha in self.shared_files()
                               if os.path.isfile(self.p(rel)) and self.sha(rel) == sha}}
        before = state.setdefault("before", {}) if state else {}
        if state:
            if "files" not in state:  # up to 1.0.1: everything that is there is ours
                state["files"] = {rel: [self.sha(rel)] for rel, _ in self.shared_files() if os.path.isfile(self.p(rel))}
            # a cut here, then installing again: like the first time
            state.update(busy="remove", parts=had, new=sorted(set(parts) | set(state.get("new", []))))
            self.save_json(STATE, state)
        for base in self.manifest_dirs:
            for rel in SYSTEMS:
                self.remove_half(base + "/" + rel)
            for rel in parts:
                name = base + "/" + rel
                data = self.manifest(name)
                if not data:
                    continue
                ours, changed, cores = [], False, []
                for file, group, key, _ in ENTRIES:
                    if file != rel:
                        continue
                    ours.append(key)
                    entry = data.get(group, {}).pop(key, None)
                    if entry is not None:
                        cores.append(entry["core"])
                        changed = True
                    if group == "external" and data.get(group) == {}:
                        data.pop(group)
                if data.get("default") in ours:
                    old = before.get(name) or self.guess(data)
                    if old.get("default") in ours or not old.get("default"):
                        old = self.guess(data)
                    data["default"], data["runtime"] = old["default"], old["runtime"]
                    changed = True
                if changed:
                    self.save_json(name, data)
                    key, runtime = data["default"], data["runtime"]
                    group = "external" if runtime == "external" else "libretro"
                    core = data.get(group, {}).get(key, {}).get("core")
                    if core:
                        self.choices({c: (core, PREFIX.get(runtime, "lr-") + key) for c in cores})
        progress("Quitando archivos")
        if N64 in gone and N64 in had:
            self.unseed()
        mount = self.text(MUOS + "/device/config/storage/rom/mount").strip("/")
        for part in gone & set(had) & set(LOGS):
            if mount:
                self.remove(mount + "/MUOS/log/" + LOGS[part])
        for rel, _ in self.shared_files():
            self.remove_half(rel)
        given_back = []
        shared = [x for x in self.shared_files() if self.group(x[0]) in gone]
        for rel, sha in shared:
            saved = BACKUP + "/" + rel
            if os.path.isfile(self.p(rel)) and not self.ours(rel, sha, state):
                # the player's own file: it stays, and a copy that adds nothing goes
                if os.path.isfile(self.p(saved)) and self.sha(saved) == self.sha(rel):
                    given_back.append(saved)
                continue
            if state and os.path.isfile(self.p(saved)):
                with open(self.p(saved), "rb") as f:
                    self.write(rel, f.read(), os.stat(self.p(saved)).st_mode & 0o777)
                given_back.append(saved)
            else:
                self.remove(rel)
        os.sync()
        if state:
            for rel, _ in shared:  # what is there now is not ours, even if the bytes are the same
                state["files"].pop(rel, None)
            self.save_json(STATE, state)
        for saved in given_back:
            self.remove(saved)
        if N64 in gone:
            self.rmdir(MUOS + "/share/info/config/Mupen64Plus-pirry")
        for base, _, names in os.walk(self.p(BACKUP), topdown=False):
            for n in names:
                if n.endswith(".vkit"):  # half written when the power went
                    os.remove(os.path.join(base, n))
            try:
                os.rmdir(base)  # keeps a second version the player had, if any
            except OSError:
                pass
        if not everything:
            self.clean(gone)
            os.sync()
            if state:
                for base in self.manifest_dirs:
                    for rel in parts:
                        before.pop(base + "/" + rel, None)
                del state["busy"], state["new"]
                state["parts"] = left
                self.save_json(STATE, state)
                os.sync()
            return
        # the folder with the state goes last
        for d in reversed(OWN_DIRS):
            if os.path.isdir(self.p(d)):
                for n in sorted(os.listdir(self.p(d)), key=lambda n: n == os.path.basename(STATE)):
                    path = os.path.join(self.p(d), n)
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)  # does not follow the links to the shared saves
                    else:
                        os.remove(path)
                os.rmdir(self.p(d))
        os.sync()

    def rmdir(self, rel):
        try:
            os.rmdir(self.p(rel))
        except OSError:
            pass  # not there, or with something of the player's

    def clean(self, gone):
        """Our own folders, without what belongs to these groups (settings the emulators wrote included)"""
        for d in OWN_DIRS:
            for base, dirs, names in os.walk(self.p(d), topdown=False):
                rel = os.path.relpath(base, self.root).replace(os.sep, "/")
                links = [n for n in dirs if os.path.islink(os.path.join(base, n))]  # to the shared saves
                for n in names + links:
                    path = rel + "/" + n
                    if path != STATE and (self.group(path) in gone or n.endswith(".vkit")):  # or half written
                        os.remove(os.path.join(base, n))
                if self.group(rel + "/") in gone or rel.startswith(KIT):
                    self.rmdir(rel)

    def unseed(self):
        """Takes back what seed.sh copied to the BIOS folder, never a file that was there before or has changed"""
        mark = BIOS + "ParallelN64/shaders/.pirry"
        try:
            when = os.stat(self.p(mark)).st_mtime
        except OSError:
            when = None
        for rel, sha, size, _ in self.files():
            if when is not None and rel.startswith(SEEDS):
                path = BIOS + "ParallelN64/shaders/" + rel[len(SEEDS):]
                # seed.sh skips the ones it finds: ours were written just before the mark
                if self.same(path, sha, size) and -600 <= os.stat(self.p(path)).st_mtime - when <= 5:
                    self.remove(path)
            elif rel == SEED_INI:
                path = BIOS + "Mupen64plus/mupen64plus-pirry.ini"
                saved = path + ".before-vulkan"
                if os.path.isfile(self.p(saved)):
                    os.replace(self.p(saved), self.p(path))
                elif self.same(path, sha, size):
                    self.remove(path)
        self.remove(mark)
        for d in ("ParallelN64/shaders", "ParallelN64", "Mupen64plus"):
            self.rmdir(BIOS + d)

    @staticmethod
    def guess(data):
        for key, group, runtime in (("mupen64plus next", "libretro", "pickles"), ("pcsx rearmed", "libretro", "libretro"),
                                    ("flycast", "libretro", "libretro"), ("ppsspp", "external", "external")):
            if key in data.get(group, {}):
                return {"default": key, "runtime": runtime}
        return {"default": "ppsspp", "runtime": "external"}


def set_ini(text, section, values, drop=()):
    """Sets keys of one section and keeps everything else as it is."""
    left, out, inside, found = dict(values), [], False, False

    def flush():
        while out and inside and not out[-1].strip():
            out.pop()
        out.extend("%s = %s" % kv for kv in left.items())
        left.clear()

    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if inside:
                flush()
                out.append("")
            inside = s[1:-1] == section
            found = found or inside
        elif inside and "=" in s:
            key = s.split("=", 1)[0].strip()
            if key in drop or (key in values and key not in left):
                continue
            if key in left:
                line = "%s = %s" % (key, left.pop(key))
        out.append(line)
    if inside:
        flush()
    if not found:
        out += ["", "[%s]" % section]
        out.extend("%s = %s" % kv for kv in values.items())
    return "\n".join(out) + "\n"
