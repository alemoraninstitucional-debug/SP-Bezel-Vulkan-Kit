"""Installing and removing the Vulkan emulators one by one. Needs Linux: python3 -m unittest tests.test_vkit_parts"""
import itertools
import json
import os
import shutil
import sys
import unittest

from tests import test_vkit
from tests.test_vkit import M
from vkit import core
from vkit.core import DC, DRIVER, N64, PS1, PSP, SYSTEMS

K = M + "share/emulator/vulkan/"
B = core.BIOS
FILES = {
    M + "script/launch/ext-flycast-vulkan.sh": b"dc launcher", K + "flycast/flycast": b"flycast",
    K + "flycast/emu.cfg": b"cfg", K + "flycast/layer/vkpost.json": b"{}", K + "flycast/lib/libvkpost.so": b"post",
    M + "script/launch/ext-ppsspp-vulkan.sh": b"psp launcher", core.PSP_HOME + "/PPSSPP": b"ppsspp",
    M + "share/core/mupen64plus_pirry_libretro.so": b"pirry", M + "share/core/mupen64plus_vulkan_libretro.so": b"bridge",
    M + "share/info/config/Mupen64Plus-pirry/Mupen64Plus-pirry.opt": b"options",
    K + "n64/seed.sh": b"seed", K + "n64/shaders/A.pipes": b"shader a", K + "n64/shaders/B.pipes": b"shader b",
    K + "n64/mupen64plus-pirry.ini": b"ini",
    M + "share/core/swanstation_vulkan_libretro.so": b"bridge",
    K + "lib/libvulkan_malisx2-0.8.1.so": b"driver", K + "malisx2-0.8.1.json": b"{}", K + "lib/libgbm.so.1": b"gbm",
    K + "vulkan.sh": b"common", K + "lib/libhdmifix.so": b"hdmi", K + "licenses/GPL-2.0.txt": b"gpl",
    M + "share/shader/fsr1.frag": b"fsr", M + "share/emulator/retroarch/shaders/fsr/fsr.glslp": b"preset",
}
CHOICES = [c for n in range(1, 5) for c in itertools.combinations(SYSTEMS, n)]


@unittest.skipIf(sys.platform == "win32", "the installer runs on Linux")
class Parts(unittest.TestCase):
    pack, path, put, get, kit, tree = (getattr(test_vkit.Case, n) for n in ("pack", "path", "put", "get", "kit", "tree"))
    default, cut = test_vkit.Case.default, test_vkit.Case.cut

    def setUp(self):
        real, test_vkit.FILES = test_vkit.FILES, FILES
        try:
            test_vkit.Case.setUp(self)
        finally:
            test_vkit.FILES = real
        self.put(M + "device/config/storage/rom/mount", b"/mnt/mmc\n")
        self.put(M + "share/emulator/retroarch/shaders/fsr/fsr.glslp", b"preset")  # muOS ships it

    def groups(self):
        """What is on the card, by who it belongs to"""
        return {core.Kit.group(rel) for rel in FILES if self.get(rel) is not None and not rel.startswith(core.SHIPPED)}

    def system_driver(self, data=b"..vk_icdGetInstanceProcAddr..", lib="libmali.so.1"):
        self.put("usr/share/vulkan/icd.d/mali.json", json.dumps({"ICD": {"library_path": lib}}).encode())
        self.put("usr/lib/libmali.so.1", data)

    def seed(self):
        """What seed.sh does when an N64 game opens"""
        for n in ("A", "B"):
            if self.get(B + "ParallelN64/shaders/%s.pipes" % n) is None:
                self.put(B + "ParallelN64/shaders/%s.pipes" % n, self.get(K + "n64/shaders/%s.pipes" % n))
        self.put(B + "Mupen64plus/mupen64plus-pirry.ini", b"ini")
        self.put(B + "ParallelN64/shaders/.pirry", b"")

    # ---- install
    def test_only_what_was_chosen_is_installed(self):
        clean = self.root + ".clean"
        shutil.copytree(self.root, clean)
        for parts in CHOICES:
            shutil.rmtree(self.root)
            shutil.copytree(clean, self.root)
            self.kit().install(parts=parts)
            self.assertEqual(self.groups(), set(parts) | {core.BASE, DRIVER, core.DOCS}, parts)
            self.assertEqual((self.kit().parts(), self.kit().status()), ([p for p in SYSTEMS if p in parts], "si"))
            for rel, group, key, _ in core.ENTRIES:
                data = json.loads(self.get(M + "share/info/manifest/core/" + rel))
                self.assertEqual(key in data.get(group, {}), rel in parts)
                self.assertEqual(data["default"] == "stock", rel not in parts or rel not in core.DEFAULTS)

    def test_one_more_keeps_the_others(self):
        self.kit().install(parts=[PSP])
        name = M + "share/info/manifest/core/" + PSP
        data = json.loads(self.get(name))
        data["default"], data["runtime"] = "stock", "libretro"  # the player's choice since then
        self.put(name, json.dumps(data).encode())
        self.kit().install(parts=[N64])
        self.assertEqual(self.kit().parts(), [N64, PSP])
        self.assertEqual(self.default(PSP), "stock")
        self.assertEqual(self.default(N64), core.DEFAULTS[N64][0])

    def test_a_driver_that_is_there_is_not_written_again(self):
        self.kit().install(parts=[PS1])
        lib = self.path(K + "lib/libvulkan_malisx2-0.8.1.so")
        os.utime(lib, (1000, 1000))
        self.kit().install(parts=[DC])
        self.assertEqual(os.stat(lib).st_mtime, 1000)
        self.put(K + "lib/libvulkan_malisx2-0.8.1.so", b"cut")
        self.assertEqual(self.kit().status(), "parcial")
        self.kit().install(parts=[])
        self.assertEqual(self.get(K + "lib/libvulkan_malisx2-0.8.1.so"), b"driver")

    # ---- the driver of muOS itself
    def test_the_drivers_of_muos_are_found(self):
        self.assertEqual(self.kit().driver(), "")
        self.system_driver()
        self.assertEqual(self.kit().driver(), "muos")
        for lib in ("/usr/lib/libmali.so.1", "../../../lib/libmali.so.1"):
            self.system_driver(lib=lib)
            self.assertEqual(self.kit().driver(), "muos", lib)
        self.system_driver(data=b"OpenGL only")
        self.assertEqual(self.kit().driver(), "")
        self.system_driver(lib="missing.so")
        self.assertEqual(self.kit().driver(), "")
        self.put("usr/share/vulkan/icd.d/mali.json", b"not json")
        self.assertEqual(self.kit().driver(), "")

    def test_with_the_driver_of_muos_ours_is_not_installed(self):
        self.system_driver()
        before = self.tree()
        self.kit().install(parts=[N64, DC])
        self.assertEqual(self.groups(), {N64, DC, core.BASE, core.DOCS})
        self.assertEqual((self.kit().status(), self.kit().driver()), ("si", "muos"))
        self.kit().uninstall(parts=[N64, DC], driver=False)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.kit().status(), "no")

    # ---- uninstall
    def test_every_combination_is_undone(self):
        """Install some, remove some: the card is as if only the rest had been installed"""
        self.put(M + "share/core/mupen64plus_pirry_libretro.so", b"the player's core")
        clean = self.root + ".clean"
        shutil.copytree(self.root, clean)

        def start():
            shutil.rmtree(self.root)
            shutil.copytree(clean, self.root, symlinks=True)

        def card():
            out = self.tree()
            state = out.pop(core.STATE, None)
            return out, state and (state["parts"], state["files"], state["before"], "busy" in state)
        for have in CHOICES:
            for n in range(1, len(have) + 1):
                for off in itertools.combinations(have, n):
                    rest = [p for p in have if p not in off]
                    start()
                    self.kit().install(parts=have)
                    self.kit().uninstall(parts=off, driver=False)
                    got = card()
                    self.assertEqual(self.kit().status(), "si" if rest else "driver")
                    if not rest:
                        self.assertEqual(self.groups() - {N64}, {DRIVER, core.DOCS})
                        self.assertEqual(self.get(M + "share/core/mupen64plus_pirry_libretro.so"), b"the player's core")
                        self.kit().uninstall(parts=[], driver=True)
                        start_tree = self.tree()
                        start()
                        self.assertEqual(start_tree, self.tree(), (have, off))
                        continue
                    start()
                    self.kit().install(parts=rest)
                    self.assertEqual(got, card(), (have, off))

    def test_the_driver_stays_while_it_is_used(self):
        self.kit().install()
        before = self.tree()
        with self.assertRaises(RuntimeError):
            self.kit().uninstall(parts=[PSP], driver=True)
        self.assertEqual(self.tree(), before)

    def test_settings_go_and_saves_stay(self):
        save = core.STOCK_PSP + "/SAVEDATA/game/DATA.BIN"
        self.put(save, b"save")
        self.kit().install()
        self.put(K + "flycast/config/flycast/emu-v2.7.cfg", b"written by flycast")
        self.put("mnt/mmc/MUOS/log/vulkan_dreamcast.txt", b"log")
        self.put("mnt/mmc/MUOS/log/vulkan_psp.txt", b"log")
        self.kit().set_dc_fsr(False)
        self.kit().uninstall(parts=[DC], driver=False)
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, K + "flycast"))), ["layer", "lib"])
        self.assertIsNone(self.get("mnt/mmc/MUOS/log/vulkan_dreamcast.txt"))
        self.assertEqual(self.get("mnt/mmc/MUOS/log/vulkan_psp.txt"), b"log")
        self.assertTrue(self.kit().dc_fsr())
        self.kit().uninstall(parts=[PSP], driver=False)
        self.assertFalse(os.path.exists(os.path.join(self.root, core.PSP_HOME)))
        self.assertEqual(self.get(save), b"save")

    def test_games_set_to_a_removed_emulator_go_back(self):
        self.kit().install()
        cfg = core.CHOICES + "/ROMS/%s/core.cfg"
        self.put(cfg % "PSP", b"ext-ppsspp-vulkan\nsystem\ncat\n1\next-ppsspp vulkan")
        self.put(cfg % "DC", b"ext-flycast-vulkan\nsystem\ncat\n1\next-flycast vulkan")
        self.kit().uninstall(parts=[DC], driver=False)
        self.assertEqual(self.get(cfg % "DC").split(b"\n")[0], b"stock_libretro.so")
        self.assertEqual(self.get(cfg % "PSP").split(b"\n")[0], b"ext-ppsspp-vulkan")

    def test_what_n64_copied_to_the_bios_folder_is_taken_back(self):
        self.kit().install()
        self.seed()
        self.kit().uninstall(parts=[N64], driver=False)
        self.assertEqual([k for k in self.tree() if k.startswith(B)], [])

    def test_the_players_bios_files_stay(self):
        self.put(B + "ParallelN64/shaders/A.pipes", b"shader a")  # same bytes, but from before
        os.utime(self.path(B + "ParallelN64/shaders/A.pipes"), (1000, 1000))
        self.put(B + "Mupen64plus/mupen64plus-pirry.ini.before-vulkan", b"the player's ini")
        self.put(B + "gba_bios.bin", b"bios")
        self.kit().install()
        self.seed()
        self.kit().uninstall(parts=[N64], driver=False)
        self.assertEqual({k: v for k, v in self.tree().items() if k.startswith(B)}, {
            B + "ParallelN64/shaders/A.pipes": b"shader a", B + "gba_bios.bin": b"bios",
            B + "Mupen64plus/mupen64plus-pirry.ini": b"the player's ini"})

    # ---- coming from 1.1.2, which had no parts
    def old_state(self, **extra):
        self.kit().install()
        state = self.kit().manifest(core.STATE)
        del state["parts"]
        state.update(extra)
        self.put(core.STATE, json.dumps(state).encode())

    def test_from_1_1_2(self):
        before = self.tree()
        for extra in ({}, {"busy": "first"}, {"busy": "update"}):
            self.old_state(**extra)
            self.assertEqual(self.kit().parts(), list(SYSTEMS))
            self.kit().uninstall(parts=[PSP, PS1], driver=False)
            self.assertEqual((self.kit().parts(), self.kit().status()), ([N64, DC], "si"))
            self.kit().uninstall(parts=[N64, DC], driver=True)
            self.assertEqual(self.tree(), before)

    def test_from_1_0_1_one_by_one(self):
        before = self.tree()
        self.kit().install()
        state = self.kit().manifest(core.STATE)
        self.put(core.STATE, json.dumps({"version": "1.0.1", "before": state["before"]}).encode())
        for p in SYSTEMS:
            self.kit().uninstall(parts=[p], driver=False)
        self.assertEqual(self.kit().status(), "driver")
        self.kit().uninstall(parts=[], driver=True)
        self.assertEqual(self.tree(), before)

    # ---- power cuts
    def test_power_cut_while_adding_or_removing(self):
        """Cut before every change, then finish it, or do the opposite"""
        self.put(M + "share/core/mupen64plus_pirry_libretro.so", b"the player's core")
        self.kit().install(parts=[PSP])
        few = self.tree()
        small = self.root + ".few"
        shutil.copytree(self.root, small, symlinks=True)
        self.kit().install(parts=[N64])
        many = self.tree()
        big = self.root + ".many"
        shutil.copytree(self.root, big, symlinks=True)

        def add():
            self.kit().install(parts=[N64])

        def remove():
            self.kit().uninstall(parts=[N64], driver=False)
        for start, action in ((small, add), (big, remove)):
            for then, want in ((add, many), (remove, few)):
                n = 0
                while True:
                    shutil.rmtree(self.root)
                    shutil.copytree(start, self.root, symlinks=True)
                    if self.cut(n, action):
                        break
                    then()
                    self.assertEqual(self.tree(), want, (action.__name__, then.__name__, n))
                    n += 1
                self.assertGreater(n, 8)


if __name__ == "__main__":
    unittest.main()
