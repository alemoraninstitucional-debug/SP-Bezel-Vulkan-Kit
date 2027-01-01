"""Installs and removes the Vulkan emulators. Everything is relative to a root folder,
so the same code runs on the console and on a card image."""
import hashlib
import json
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

    def problems(self):
        out = []
        board = self.text(MUOS + "/device/config/board/name")
        if board not in BOARDS:
            return ["Vulkan es para consolas Anbernic H700 con muOS oficial. Esta es: %s" % (board or "desconocida")]
        for rel, needle in NEEDS:
            t = self.text(MUOS + "/" + rel)
            if not t or needle not in t:
                out.append("muOS ya no trae %s como se esperaba" % rel)
        for rel in SYSTEMS:
            if not os.path.isfile(self.p(self.manifest_dirs[0] + "/" + rel)):
                out.append("Falta la ficha %s" % rel)
        if not os.path.isfile(self.p("usr/lib/libvulkan.so.1")):
            out.append("Falta libvulkan en muOS")
        if not os.path.isfile(self.p(MUOS + "/share/core/swanstation_libretro.so")):
            out.append("Falta el core SwanStation de muOS")
        for name in ("controls.ini", "ppsspp.ini"):
            if not self.psp_source(name):
                out.append("No encuentro %s de muOS" % name)
        size = sum(n for _, _, n, _ in self.files())
        if shutil.disk_usage(self.p(MUOS)).free < size + (64 << 20):
            out.append("No hay espacio: hacen falta %d MB" % ((size >> 20) + 64))
        return out

    def files(self):
        with open(os.path.join(self.payload, "files.json"), encoding="utf-8") as f:
            return [tuple(x) for x in json.load(f)]

    def status(self):
        """'no', 'parcial' or 'si'"""
        if self.manifest(STATE).get("busy"):  # it was cut half way
            return "parcial"
        checks = [os.path.isfile(self.p(rel)) and (self.keep(rel) or os.path.getsize(self.p(rel)) == n)
                  for rel, _, n, _ in self.files() if not rel.startswith(SHIPPED)]
        for rel, group, key, entry in ENTRIES:
            data = self.manifest(self.manifest_dirs[0] + "/" + rel)
            checks.append(data.get(group, {}).get(key) == entry)
        if all(checks) and all(ok for _, ok in self.fsr()):
            return "si"
        return "parcial" if any(checks) else "no"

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
    def install(self, progress=lambda text: None):
        bad = self.problems()
        if bad:
            raise RuntimeError(bad[0])
        files = self.files()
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
        first = not old or old.get("busy") == "first"
        known = {}
        for rel, sha in self.shared_files():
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
        state = {"version": VERSION, "muos": self.version(), "busy": "first" if first else "update",
                 "before": old.get("before", {}), "files": known}
        self.save_json(STATE, state)
        for i, (rel, _, _, mode) in enumerate(files):
            if i % 40 == 0:
                progress("Copiando %d de %d" % (i + 1, len(files)))
            if self.keep(rel) and os.path.isfile(self.p(rel)):
                continue
            self.write(rel, pack.read(rel), mode)
        progress("Ajustando la PSP")
        self.psp_settings()
        progress("Activando los emuladores")
        changed = {}
        for base in self.manifest_dirs:
            for rel in SYSTEMS:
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
                if key and data.get("default") != key and (first or name not in state["before"] or self.gone(data)):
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
        del state["busy"]
        state["files"] = {rel: [sha] for rel, sha in self.shared_files() if rel in known}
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

    def uninstall(self, progress=lambda text: None):
        progress("Devolviendo los emuladores originales")
        state = self.manifest(STATE)
        before = state.get("before", {})
        if state:
            state["busy"] = "first"  # a cut here, then installing again: like the first time
            self.save_json(STATE, state)
        for base in self.manifest_dirs:
            for rel in SYSTEMS:
                name = base + "/" + rel
                data = self.manifest(name)
                if not data:
                    continue
                self.remove_half(name)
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
        given_back = []
        for rel, sha in self.shared_files():
            saved = BACKUP + "/" + rel
            self.remove_half(rel)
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
            state["files"] = {}  # what is there now is not ours, even if the bytes are the same
            self.save_json(STATE, state)
        for saved in given_back:
            self.remove(saved)
        for base, _, names in os.walk(self.p(BACKUP), topdown=False):
            for n in names:
                if n.endswith(".vkit"):  # half written when the power went
                    os.remove(os.path.join(base, n))
            try:
                os.rmdir(base)  # keeps a second version the player had, if any
            except OSError:
                pass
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
