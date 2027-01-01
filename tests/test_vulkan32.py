"""The 32-bit driver inside the package: right architecture, no library that muOS lacks in /usr/lib32."""
import json
import re
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "build" / "vulkan" / "root.zip"
KIT = "opt/muos/share/emulator/vulkan/"


@unittest.skipUnless(ROOT.is_file(), "run vulkan/build.py first")
class Driver32(unittest.TestCase):
    def test_architectures(self):
        with zipfile.ZipFile(ROOT) as z:
            for n in z.namelist():
                b = z.read(n)[:20]
                if b[:4] == b"\x7fELF":
                    want = (1, 40) if "/lib32/" in n else (2, 183)
                    self.assertEqual((b[4], b[18]), want, n)

    def test_json_names_the_driver(self):
        with zipfile.ZipFile(ROOT) as z:
            icd = json.loads(z.read(KIT + "malisx2-0.8.1-32.json"))["ICD"]
            self.assertEqual(icd["library_arch"], "32")
            data = z.read(icd["library_path"].lstrip("/"))
            self.assertIn(b"vk_icdGetInstanceProcAddr", data)
            needed = {s.decode() for s in re.findall(rb"\0(lib[\w+.-]+\.so[.\d]*)(?=\0)", data[:400000])}
            self.assertFalse({n for n in needed if "gbm" in n}, needed)


if __name__ == "__main__":
    unittest.main()
