"""Vulkan installer on a small made-up muOS. Needs Linux: python3 -m unittest tests.test_vkit"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vkit import core
from vkit.core import Kit

M = "opt/muos/"
PIRRY = M + "share/core/mupen64plus_pirry_libretro.so"
OPT = M + "share/info/config/Mupen64Plus-pirry/Mupen64Plus-pirry.opt"
DRIVER = M + "share/emulator/vulkan/lib/driver.so"
LAST = M + "share/shader/fsr1.frag"
FSR = M + "share/emulator/retroarch/shaders/fsr/fsr.glslp"
FILES = {PIRRY: b"kit core", OPT: b"kit options", DRIVER: b"driver", LAST: b"shader", FSR: b"preset"}


class PowerCut(BaseException):
    pass


@unittest.skipIf(sys.platform == "win32", "the installer runs on Linux")
class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.root = os.path.join(self.tmp, "root")
        self.payload = self.pack("a", FILES)
        for rel, needle in core.NEEDS:
            with open(self.path(M + rel), "a") as f:
                f.write("# %s\n" % needle)
        for rel in core.SYSTEMS:
            data = {"default": "stock", "runtime": "libretro", "libretro": {"stock": {"core": "stock_libretro.so"}}}
            self.put(M + "share/info/manifest/core/" + rel, json.dumps(data).encode())
        self.put("usr/lib/libvulkan.so.1", b"x")
        self.put(M + "share/core/swanstation_libretro.so", b"x")
        self.put(M + "config/system/version", b"2612_SUPERNOVA")
        self.put(M + "device/config/board/name", b"rg34xx-sp")
        for n in ("controls.ini", "ppsspp.ini"):
            self.put(core.STOCK_PSP + "/SYSTEM/" + n, b"[Graphics]\n")

    def path(self, rel):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def put(self, rel, data):
        with open(self.path(rel), "wb") as f:
            f.write(data)

    def get(self, rel):
        try:
            with open(os.path.join(self.root, rel), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def pack(self, name, files, bad=None):
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        with zipfile.ZipFile(d + "/root.zip", "w") as z:
            for rel, data in files.items():
                z.writestr(rel, data)
        with open(d + "/files.json", "w") as f:
            json.dump([[r, "0" * 64 if r == bad else hashlib.sha256(b).hexdigest(), len(b), 0o644]
                       for r, b in files.items()], f)
        return d

    def kit(self, payload=None):
        return Kit(payload or self.payload, self.root)

    def tree(self):
        out = {}
        for base, _, names in os.walk(self.root):
            for n in names:
                p = os.path.join(base, n)
                rel = os.path.relpath(p, self.root)
                if os.path.islink(p):
                    out[rel] = os.readlink(p)
                    continue
                with open(p, "rb") as f:
                    out[rel] = f.read()
                if rel.endswith(".json"):
                    out[rel] = json.loads(out[rel])
        return out

    def default(self, rel=core.N64):
        return json.loads(self.get(M + "share/info/manifest/core/" + rel))["default"]

    # ---- 1. hardware
    def test_other_consoles_are_refused_and_untouched(self):
        for name in (b"rg35xx-og", b"rg300x", b"tui-brick", b"rk-g350-v", b"rk-r35s-p0", b""):
            self.put(M + "device/config/board/name", name)
            before = self.tree()
            with self.assertRaises(RuntimeError):
                self.kit().install()
            self.assertEqual(self.tree(), before)

    def test_unknown_console_is_refused(self):
        os.remove(self.path(M + "device/config/board/name"))
        self.assertTrue(self.kit().problems())

    def test_the_twelve_h700_consoles_are_accepted(self):
        self.assertEqual(len(set(core.BOARDS)), 12)
        for name in core.BOARDS:
            self.put(M + "device/config/board/name", name.encode() + b"\n")
            self.assertEqual(self.kit().problems(), [], name)

    # ---- 2. files that were there before
    def test_uninstall_gives_back_every_file(self):
        self.put(PIRRY, b"the player's core")
        self.put(OPT, b"the player's options")
        self.put(LAST, b"the player's shader")
        before = self.tree()
        self.kit().install()
        self.assertEqual(self.get(PIRRY), b"kit core")
        self.kit().uninstall()
        left = self.tree()
        self.assertEqual(left.pop(FSR), b"preset")  # part of muOS: put back when missing, never removed
        self.assertEqual(left, before)

    def test_same_bytes_from_the_player_survive(self):
        self.put(PIRRY, b"kit core")
        self.kit().install()
        self.kit().uninstall()
        self.assertEqual(self.get(PIRRY), b"kit core")

    def test_update_keeps_the_first_backup(self):
        self.put(PIRRY, b"the player's core")
        self.kit().install()
        new = self.pack("b", dict(FILES, **{PIRRY: b"kit core 2"}))
        self.kit(new).install()
        self.kit(new).install()
        self.assertEqual(self.get(PIRRY), b"kit core 2")
        self.kit(new).uninstall()
        self.assertEqual(self.get(PIRRY), b"the player's core")

    def test_core_changed_by_the_player_later_is_not_lost(self):
        self.put(PIRRY, b"first")
        self.kit().install()
        self.put(PIRRY, b"second")
        self.kit().install()
        kept = [v for k, v in self.tree().items() if "mupen64plus_pirry" in k]
        for data in (b"first", b"second", b"kit core"):
            self.assertIn(data, kept)
        self.kit().uninstall()
        self.assertEqual(self.get(PIRRY), b"first")
        self.assertIn(b"second", self.tree().values())

    def test_core_changed_by_the_player_stays_on_uninstall(self):
        self.kit().install()
        self.put(PIRRY, b"newer")
        self.kit().uninstall()
        self.assertEqual(self.get(PIRRY), b"newer")

    def test_update_from_1_0_1(self):
        """1.0.1 kept no list of files: everything it installed is ours"""
        self.put(PIRRY, b"kit core 1.0.1")
        self.put(OPT, b"changed in RetroArch")
        self.put(core.STATE, json.dumps({"version": "1.0.1", "muos": "2612", "before": {}}).encode())
        self.kit().install()
        self.assertEqual(self.get(PIRRY), b"kit core")
        self.assertEqual(self.get(OPT), b"changed in RetroArch")
        self.kit().uninstall()
        self.assertIsNone(self.get(PIRRY))
        self.assertIsNone(self.get(OPT))

    def test_uninstall_without_install_removes_nothing(self):
        self.put(PIRRY, b"kit core")
        before = self.tree()
        self.kit().uninstall()
        self.assertEqual(self.tree(), before)

    # ---- 3. damaged package, power cuts
    def test_damaged_package_changes_nothing(self):
        bad = self.pack("bad", FILES, bad=FSR)
        before = self.tree()
        with self.assertRaises(RuntimeError):
            self.kit(bad).install()
        self.assertEqual(self.tree(), before)

    def test_power_cut_at_any_point(self):
        """Cut before every single change on the card, then either finish or go back"""
        for action in ("install", "uninstall"):
            for then in ("install", "uninstall"):
                cut = 0
                while True:
                    shutil.rmtree(self.root)
                    self.setUp()
                    self.put(PIRRY, b"the player's core")
                    before = self.tree()
                    if action == "uninstall":
                        self.kit().install()
                    done = self.cut(cut, getattr(self.kit(), action))
                    where = "%s, cut %d, %s" % (action, cut, then)
                    if done:
                        break
                    if action == "install" and self.kit().manifest(core.STATE):
                        self.assertEqual(self.kit().status(), "parcial", where)
                    getattr(self.kit(), then)()
                    if then == "install":
                        self.assertEqual(self.kit().status(), "si", where)
                        self.assertEqual(self.get(PIRRY), b"kit core", where)
                        self.assertEqual(self.default(), core.DEFAULTS[core.N64][0], where)
                        self.kit().uninstall()
                    left = self.tree()
                    self.assertEqual({k: left.get(k) for k in before}, before, where)
                    self.assertEqual([k for k in left if k not in before and not k.startswith(core.SHIPPED)], [], where)
                    cut += 1
                self.assertGreater(cut, 5)

    def cut(self, n, action):
        """Runs action and stops it before its change number n. True if it ended first"""
        real = {k: getattr(os, k) for k in ("replace", "remove", "unlink", "symlink")}
        count = [0]

        def wrap(f):
            def g(*a, **k):
                if count[0] == n:
                    raise PowerCut()
                count[0] += 1
                return f(*a, **k)
            return g
        try:
            for k, f in real.items():
                setattr(os, k, wrap(f))
            action()
            return True
        except PowerCut:
            return False
        finally:
            for k, f in real.items():
                setattr(os, k, f)

    def test_the_players_default_survives_a_cut_update(self):
        self.kit().install()
        name = M + "share/info/manifest/core/" + core.N64
        data = json.loads(self.get(name))
        data["default"], data["runtime"] = "stock", "libretro"
        self.put(name, json.dumps(data).encode())
        n = 0
        while not self.cut(n, self.kit().install):
            self.kit().install()
            self.assertEqual(self.default(), "stock")
            n += 1


if __name__ == "__main__":
    unittest.main()
