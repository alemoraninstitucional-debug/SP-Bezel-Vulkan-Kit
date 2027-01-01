"""Build the muOS .muxapp package for SP Kit (PC-only).

Runs tools/make_overlays.py into build/, writes payload/profiles.tsv via
spkit.profiles.write_tsv, and assembles dist/SP-Kit-1.1.4.muxapp as a zip
whose top-level folder is "SP Kit/".
"""

from __future__ import annotations

from pathlib import Path
import stat
import sys
import time
from typing import Optional, Union
import zipfile

# Allow running directly as ``python tools/build_package.py`` from repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from spkit import VERSION
from spkit.profiles import write_tsv
from tools import make_overlays

PACKAGE_VERSION = VERSION
APP_FOLDER_NAME = "SP Kit"
DEFAULT_OUTPUT_NAME = f"SP-Kit-{PACKAGE_VERSION}.muxapp"

_UNIX_SYSTEM = 3
_MODE_EXEC = (stat.S_IFREG | 0o755) << 16
_MODE_FILE = (stat.S_IFREG | 0o644) << 16
# The build time: with a fixed date, Python on the console could keep running the old compiled files
_ZIP_DATE_TIME = time.localtime()[:6]


def _to_lf_bytes(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _write_zip_entry(
    zf: zipfile.ZipFile,
    arcname: str,
    data: bytes,
    executable: bool = False,
) -> None:
    info = zipfile.ZipInfo(filename=arcname, date_time=_ZIP_DATE_TIME)
    info.create_system = _UNIX_SYSTEM
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = _MODE_EXEC if executable else _MODE_FILE
    zf.writestr(info, data)


def build_package(
    repo_root: Optional[Union[str, Path]] = None,
    build_dir: Optional[Union[str, Path]] = None,
    out_path: Optional[Union[str, Path]] = None,
    run_overlays: bool = True,
) -> Path:
    """Generate overlays, stage profiles.tsv, and assemble the .muxapp zip."""
    root = Path(repo_root) if repo_root is not None else _REPO_ROOT
    bdir = Path(build_dir) if build_dir is not None else (root / "build")
    target = (
        Path(out_path)
        if out_path is not None
        else (root / "dist" / DEFAULT_OUTPUT_NAME)
    )

    if run_overlays:
        make_overlays.main(bdir)

    overlays_root = bdir / "overlays" / "SPKit"
    if not overlays_root.is_dir():
        raise FileNotFoundError(f"Overlay output directory not found: {overlays_root}")

    mux_launch = root / "device" / "mux_launch.sh"
    hook_sh = root / "device" / "hook.sh"
    ppsspp_hook_sh = root / "device" / "ppsspp_hook.sh"
    pickles_hdmi_sh = root / "device" / "pickles_hdmi.sh"
    spkit_dir = root / "spkit"
    vkit_dir = root / "vkit"
    vulkan = bdir / "vulkan"  # made by vulkan/build.py

    if not mux_launch.is_file():
        raise FileNotFoundError(f"Missing launcher script: {mux_launch}")
    if not hook_sh.is_file():
        raise FileNotFoundError(f"Missing hook script: {hook_sh}")
    if not ppsspp_hook_sh.is_file():
        raise FileNotFoundError(f"Missing PPSSPP hook script: {ppsspp_hook_sh}")
    if not pickles_hdmi_sh.is_file():
        raise FileNotFoundError(f"Missing Pickles HDMI script: {pickles_hdmi_sh}")
    if not (vulkan / "files.json").is_file():
        raise FileNotFoundError(f"Missing Vulkan payload: {vulkan}")
    if not spkit_dir.is_dir():
        raise FileNotFoundError(f"Missing spkit package directory: {spkit_dir}")

    payload_stage = bdir / "payload"
    payload_stage.mkdir(parents=True, exist_ok=True)
    tsv_path = payload_stage / "profiles.tsv"
    write_tsv(tsv_path)

    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = APP_FOLDER_NAME + "/"

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. Launcher script (LF + Unix 0755)
        _write_zip_entry(
            zf,
            prefix + "mux_launch.sh",
            _to_lf_bytes(mux_launch.read_bytes()),
            executable=True,
        )

        # 2. On-device Python package (spkit/*.py)
        for py_file in sorted(spkit_dir.glob("*.py")):
            if py_file.is_file():
                _write_zip_entry(
                    zf,
                    prefix + "spkit/" + py_file.name,
                    _to_lf_bytes(py_file.read_bytes()),
                    executable=False,
                )

        for py_file in sorted(vkit_dir.glob("*.py")):
            _write_zip_entry(zf, prefix + "vkit/" + py_file.name, _to_lf_bytes(py_file.read_bytes()))
        _write_zip_entry(zf, prefix + "vulkan/files.json", (vulkan / "files.json").read_bytes())
        _write_zip_entry(zf, prefix + "vulkan/root.zip", (vulkan / "root.zip").read_bytes())

        # 3. Payload hook.sh (LF + Unix 0755) and profiles.tsv (LF)
        _write_zip_entry(
            zf,
            prefix + "payload/hook.sh",
            _to_lf_bytes(hook_sh.read_bytes()),
            executable=True,
        )
        _write_zip_entry(
            zf,
            prefix + "payload/ppsspp_hook.sh",
            _to_lf_bytes(ppsspp_hook_sh.read_bytes()),
            executable=True,
        )
        _write_zip_entry(
            zf,
            prefix + "payload/pickles_hdmi.sh",
            _to_lf_bytes(pickles_hdmi_sh.read_bytes()),
            executable=True,
        )
        _write_zip_entry(
            zf,
            prefix + "payload/profiles.tsv",
            _to_lf_bytes(tsv_path.read_bytes()),
            executable=False,
        )

        # 4. Payload overlay style directories directly under payload/<style>/
        for style_dir in sorted(p for p in overlays_root.iterdir() if p.is_dir()):
            style_name = style_dir.name
            for asset in sorted(p for p in style_dir.iterdir() if p.is_file()):
                raw = asset.read_bytes()
                if asset.suffix.lower() == ".cfg":
                    raw = _to_lf_bytes(raw)
                _write_zip_entry(
                    zf,
                    f"{prefix}payload/{style_name}/{asset.name}",
                    raw,
                    executable=False,
                )

    return target


def main() -> int:
    out = build_package()
    print(f"Built package: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
