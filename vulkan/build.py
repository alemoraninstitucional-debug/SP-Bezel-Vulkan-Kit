"""Makes ../build/vulkan (files.json and root.zip) from this folder alone.

    apt install gcc-aarch64-linux-gnu python3-pil      (Debian 13, gcc 14.2)
    python3 vulkan/build.py

Every outside file is checked against externos.tsv; a missing one is downloaded when it has an address.
The libraries of src/ are compiled here. The same input always gives the same root.zip.
"""
import hashlib
import io
import json
import lzma
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "src"))
import frame  # noqa: E402

GCC = os.environ.get("CC", "aarch64-linux-gnu-gcc")
FLAGS = ("-Wall", "-Wextra", "-Wno-missing-field-initializers", "-Wno-unused-parameter", "-shared", "-fPIC", "-s",
         "-I" + HERE + "/include")
LIBS = {  # name: (source, options)
    "vkbridge.so": ("vkbridge.c", ("-O3", "-fvisibility=hidden", "-ldl", "-lpthread")),
    "libsdl2vk.so": ("sdl2vk.c", ("-O2", "-ldl")),
    "libvkpost.so": ("vkpost.c", ("-O2", "-fvisibility=hidden", "-lpthread")),
    "libsdl3turn.so": ("sdl3turn.c", ("-O2", "-ldl")),
    "libhdmifix.so": ("hdmifix.c", ("-O2", "-Wl,-soname,libhdmifix.so")),
    "libgbm.so.1": ("gbm.c", ("-O2", "-Wl,-soname,libgbm.so.1")),
}
SHARE = "opt/muos/share/"
KIT = SHARE + "emulator/vulkan/"
PSP = SHARE + "emulator/ppsspp-vulkan/"
INFO = SHARE + "emulator/retroarch/info/"
OPTS = SHARE + "info/config/Mupen64Plus-pirry/"
XMB = "APPS/PSP-2.0-XMB-dados/"


def read(rel):
    with open(os.path.join(HERE, rel), "rb") as f:
        return f.read()


def outside():
    """{file: bytes}, checked"""
    out = {}
    for line in read("externos.tsv").decode().splitlines():
        if not line or line.startswith("#"):
            continue
        name, sha, _, _, url = line.split("\t")
        path = os.path.join(HERE, "externos", name)
        if not os.path.isfile(path):
            if url == "-":
                raise SystemExit("Falta externos/%s (ver LEEME.md)" % name)
            print("descargando", url)
            data = urllib.request.urlopen(url, timeout=60).read()
        else:
            data = read("externos/" + name)
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit("externos/%s no es el archivo esperado" % name)
        if not os.path.isfile(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        out[name] = data
    return out


def compile_libs():
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, (src, opts) in LIBS.items():
            args = [o for o in opts if not o.startswith("-l")]
            libs = [o for o in opts if o.startswith("-l")]
            dst = os.path.join(tmp, name)
            subprocess.run([GCC, *FLAGS, *args, src, "-o", dst, *libs], cwd=HERE + "/src", check=True)
            with open(dst, "rb") as f:
                out[name] = f.read()
    return out


def bridge_info(text, title):
    text = re.sub(r"(?m)^required_hw_api.*\n", "", text)
    text = re.sub(r"(?m)^hw_render = .*", 'hw_render = "false"', text)
    return re.sub(r"(?m)^display_name = .*", 'display_name = "%s"' % title, text).encode()


def flycast_settings():
    text = read("src/flycast-emu.cfg").decode()
    for key, value in ((r"backend", "auto"), (r"pvr\.rend", "4"), (r"ta\.skip", "0"),
                       (r"Dreamcast\.Auto(?:Load|Save)(?:State|state)", "no")):
        text, n = re.subn(r"(?m)^(%s) = .*" % key, r"\g<1> = " + value, text)
        assert n, key
    return text.encode()


def collect():
    """{path on the console: (bytes, executable)}"""
    ext, libs, out = outside(), compile_libs(), {}

    def put(rel, data, run=False):
        assert rel not in out, rel
        out[rel] = (data, run)

    # programs that start the emulators
    for n in ("ext-ppsspp-vulkan.sh", "ext-flycast-vulkan.sh"):
        put("opt/muos/script/launch/" + n, read("src/" + n), True)
    put(KIT + "vulkan.sh", read("src/vulkan.sh"))

    # drivers
    xmb = zipfile.ZipFile(io.BytesIO(ext["ppsspp-xmb-h700-v0.3-beta.zip"]))
    with tarfile.open(fileobj=io.BytesIO(ext["malisx2-0.8.1-aarch64.tar.gz"])) as t:
        member = [m for m in t.getmembers() if m.name.endswith("libvulkan_malisx2.so")]
        assert len(member) == 1
        new = t.extractfile(member[0]).read()
    # 0.7.1 is the one PPSSPP was published and tried with on the H700: see LEEME.md
    for version, data in (("0.8.1", new), ("0.7.1", xmb.read(XMB + "lib/libvulkan_malisx2.so"))):
        lib = KIT + "lib/libvulkan_malisx2-%s.so" % version
        put(lib, data, True)
        put(KIT + "malisx2-%s.json" % version, (
            '{"file_format_version": "1.0.1", "ICD": {"library_path": "/%s", "library_arch": "64", '
            '"api_version": "1.1.0"}}\n' % lib).encode())
    # 32-bit programs (armhf ports such as God of War). Experimental: nothing in muOS uses it by itself
    put(KIT + "lib32/libvulkan_malisx2-0.8.1.so", lzma.decompress(ext["malisx2-0.8.1-sp-armhf.xz"]), True)
    put(KIT + "lib32/vkprobe32", ext["vkprobe32"], True)
    put(KIT + "malisx2-0.8.1-32.json", (
        '{"file_format_version": "1.0.1", "ICD": {"library_path": "/%slib32/libvulkan_malisx2-0.8.1.so", '
        '"library_arch": "32", "api_version": "1.1.0"}}\n' % KIT).encode())
    for n in ("libgbm.so.1", "libhdmifix.so", "libsdl3turn.so"):
        put(KIT + "lib/" + n, libs[n], True)

    # Nintendo 64 and PlayStation
    pirry = zipfile.ZipFile(io.BytesIO(ext["Mupen64Plus-pirry-1.5.1.zip"]))
    with tarfile.open(fileobj=io.BytesIO(pirry.read("mupen64plus-pirry-1.5.1.tgz"))) as t:
        n64 = {m.name[2:]: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}
    get = n64.__getitem__
    put(SHARE + "core/mupen64plus_pirry_libretro.so", get("cores/mupen64plus_pirry_libretro.so"))
    info = get("cores/mupen64plus_pirry_libretro.info")
    put(INFO + "mupen64plus_pirry_libretro.info", info)
    put(INFO + "mupen64plus_vulkan_libretro.info", bridge_info(info.decode(), "Nintendo - Nintendo 64 (Mupen64Plus Vulkan)"))
    put(INFO + "swanstation_vulkan_libretro.info",
        bridge_info(read("src/swanstation_libretro.info").decode(), "Sony - PlayStation (SwanStation Vulkan)"))
    for core in ("mupen64plus", "swanstation"):
        put(SHARE + "core/%s_vulkan_libretro.so" % core, libs["vkbridge.so"])
    put(KIT + "n64/seed.sh", read("src/seed.sh"))
    put(KIT + "n64/defaults.opt", get("kernoptionen.cfg"))
    put(KIT + "n64/mupen64plus-pirry.ini", get("config/Mupen64Plus-pirry/mupen64plus-pirry.ini"))
    put(OPTS + "Mupen64Plus-pirry.opt", get("kernoptionen.cfg"))
    for n, data in n64.items():
        if n.startswith("shaders/"):
            put(KIT + "n64/" + n, data)
        elif n.startswith("config/Mupen64Plus-pirry/") and n.endswith(".opt") and OPTS + n.split("/")[-1] not in out:
            put(OPTS + n.split("/")[-1], data)

    # Dreamcast
    put(KIT + "flycast/flycast", lzma.decompress(ext["flycast.xz"]), True)
    put(KIT + "flycast/lib/liblua.so.5.4.8", lzma.decompress(ext["liblua.so.5.4.8.xz"]), True)
    for n in ("libsdl2vk.so", "libvkpost.so"):
        put(KIT + "flycast/lib/" + n, libs[n], True)
    put(KIT + "flycast/layer/vkpost.json", read("src/vkpost.json"))
    put(KIT + "flycast/emu.cfg", flycast_settings())
    overlays = os.path.join(HERE, "..", "build", "overlays", "SPKit")
    for n, size in (("lcd", "720x480"), ("hdmi", "1280x720"), ("hdmi576", "720x576")):
        put(KIT + "flycast/frames/%s.gz" % size, frame.make(os.path.join(overlays, "dc", n + ".png")))

    # PSP
    put(PSP + "PPSSPP", lzma.decompress(ext["PPSSPPSDL.xz"]), True)
    for n in xmb.namelist():
        if n.startswith(XMB + "assets/") and not n.endswith("/"):
            put(PSP + n[len(XMB):], xmb.read(n))
    for n in ("libSDL3.so.0", "libSDL3_ttf.so.0"):
        put(PSP + "lib/" + n, xmb.read(XMB + "lib/" + n), True)
    with open(os.path.join(overlays, "psp", "lcd.png"), "rb") as f:
        put(PSP + ".config/ppsspp/PSP/OVERLAYS/VulkanKit/psp.png", f.read())
    put(PSP + ".config/ppsspp/PSP/OVERLAYS/VulkanKit/overlay.ini",
        b"[PSP]\nName=PSP - SP Kit\nImage=psp.png\nLayer=Foreground\nHole=0,0,720,405\n")

    # FSR 1
    put(SHARE + "shader/fsr1.frag", read("shaders/fsr1.frag"))
    for base, _, files in os.walk(os.path.join(HERE, "shaders", "fsr")):
        for n in files:
            rel = os.path.relpath(os.path.join(base, n), HERE + "/shaders").replace(os.sep, "/")
            put(SHARE + "emulator/retroarch/shaders/" + rel, read("shaders/" + rel))

    # licences, and the source of what is ours
    for n in ("LICENSE-malisx2.txt", "LICENSE-SDL3.txt", "LICENSE-SDL3_ttf.txt"):
        put(KIT + "licenses/" + n, xmb.read(XMB + n))
    put(KIT + "licenses/Mupen64Plus-pirry.txt", get("README.txt"))
    for n in sorted(os.listdir(HERE + "/licencias")):
        put(KIT + "licenses/" + n, read("licencias/" + n))
    for n in ("vkbridge.c", "vkpost.c", "vkpost_spv.h", "sdl2vk.c", "sdl3turn.c", "gbm.c", "hdmifix.c", "vkprobe.c", "malisx2-0.8.1-sp.patch", "malisx2-armhf.ini", "frame.py", "spv/glsl.py", "spv/spv.c"):
        put(KIT + "licenses/src/" + n, read("src/" + n))
    put(KIT + "licenses/src/build.py", read("build.py"))
    put(KIT + "licenses/src/externos.tsv", read("externos.tsv"))
    return out


def main():
    dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "vulkan")
    os.makedirs(dst, exist_ok=True)
    files = sorted(collect().items())
    lists = [[rel, hashlib.sha256(b).hexdigest(), len(b), 0o755 if run else 0o644] for rel, (b, run) in files]
    with open(dst + "/files.json", "w", newline="\n") as f:
        json.dump(lists, f, indent=0)
    with zipfile.ZipFile(dst + "/root.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for (rel, (data, run)) in files:
            i = zipfile.ZipInfo(rel, (2026, 12, 30, 0, 0, 0))
            i.compress_type, i.create_system = zipfile.ZIP_DEFLATED, 3
            i.external_attr = (0o100755 if run else 0o100644) << 16
            z.writestr(i, data)
    print(len(files), "archivos,", sum(x[2] for x in lists) >> 20, "MB")


if __name__ == "__main__":
    main()
