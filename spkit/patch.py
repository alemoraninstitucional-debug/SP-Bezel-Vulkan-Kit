"""Overlay patch install, restore, and status management for muOS SP Kit.

Compatible with Python 3.8+ using stdlib only (runs on RG34XXSP device).
Touches ``lr-general.sh`` and ``ext-ppsspp.sh`` (one marked block each), the
SPKit overlay folders of RetroArch and PPSSPP, the muxretro call of the
``mu-*.sh`` launchers (PICKLES-HDMI blocks), the display layout section of
muOS's own ``ppsspp.ini``, the Pickles core settings and the catalogue.
"""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import zlib
from typing import Dict, List, Optional, Tuple, Union

from spkit.folders import load_systems
from spkit.profiles import PROFILES, profile_for, write_tsv

DEVICE_LR_GENERAL = "/opt/muos/script/launch/lr-general.sh"
DEVICE_SPKIT_DIR = "/opt/muos/share/emulator/retroarch/overlays/SPKit"
DEVICE_HOOK_SH = "/opt/muos/share/emulator/retroarch/overlays/SPKit/hook.sh"

DEVICE_EXT_PPSSPP = "/opt/muos/script/launch/ext-ppsspp.sh"
DEVICE_PPSSPP_INI = (
    "/opt/muos/share/emulator/ppsspp/.config/ppsspp/PSP/SYSTEM/ppsspp.ini"
)
DEVICE_PPSSPP_INI_TEMPLATE = "/opt/muos/device/control/ppsspp/ppsspp.ini"
DEVICE_CATALOGUE = "/run/muos/storage/info/catalogue"
DEVICE_RA_CONFIG = "/opt/muos/share/info/config"
DEVICE_CORE_DIR = "/opt/muos/share/core"
DEVICE_SCRIPT_VAR_DIR = "/opt/muos/script/var"
DEVICE_SCRIPT_LAUNCH_DIR = "/opt/muos/script/launch"
STAGE_OVERLAY_TOKEN = b"SETUP_STAGE_OVERLAY"
PPSSPP_INI_MISSING_NOTE = (
    "falta ppsspp.ini: abre un juego de PSP y repite la instalacion"
)
PPSSPP_FRAME_ID = "SPKit/PSP"
PPSSPP_SECTION = "[DisplayLayout.Landscape]"
PPSSPP_FRAME_KEYS = (
    ("Overlay", PPSSPP_FRAME_ID),
    ("DisplayStretch", "False"),
    ("DisplayOffsetX", "0.500000"),
    ("DisplayOffsetY", "0.500000"),
    ("DisplayScale", "1.000000"),
    ("DisplayIntegerScale", "False"),
    ("DisplayAspectRatio", "1.000000"),
)
# PPSSPP reads these from [Graphics] only while PPSSPP_SECTION is missing, so
# they move along when the section is created.
PPSSPP_LEGACY_KEYS = (
    "BufferFiltering",
    "IgnoreScreenInsets",
    "InternalScreenRotation",
    "RotateControlsWithScreen",
    "EnableCardboardVR",
    "CardboardScreenSize",
    "CardboardXShift",
    "CardboardYShift",
    "ImmersiveMode",
)
# Left by SP Kit up to 0.8.0
PPSSPP_OLD_OFFSET_Y = "0.421875"
PPSSPP_FRAME_INI = (
    "[PSP]\n"
    "Name=PSP - SP Kit\n"
    "Image=psp.png\n"
    "Layer=Foreground\n"
    "Hole=0,0,720,405\n"
)
LR_GENERAL_UNEXPECTED_MSG = (
    "lr-general.sh no es el esperado: no se ha modificado nada"
)
PIXELTETHER_VULKAN = ("n64vk_pixeltether", "psxvk_pixeltether")
PIXELTETHER_DRIVER = "malisx2_pixeltether_driver.so"  # next to its cores, from 0.10.25
PPSSPP_DISPLAY_KEYS = (
    "DisplayOffsetX",
    "DisplayOffsetY",
    "DisplayScale",
    "DisplayStretch",
)
MANAGED_MARKER = "# SPKIT managed"
_MANAGED_MARKER_BYTES = MANAGED_MARKER.encode("utf-8")
OVERLAY_DIM = "720x480"
HDMI_DIM = "1280x720"
# Pickles only: RetroArch scales hdmi.png to any HDMI size
HDMI576_DIM = "720x576"

# Pickles HDMI fix: around the muxretro call of these launchers
DEVICE_PICKLES_HDMI = "/opt/muos/script/var/pickles_hdmi.sh"
PICKLES_LAUNCHERS = (
    "mu-general.sh",
    "mu-easyrpg.sh",
    "mu-ecwolf.sh",
    "mu-nxengine.sh",
    "mu-prboom.sh",
    "mu-scummvm.sh",
)
PICKLES_CALL_PREFIX = "/opt/muos/frontend/module/muxretro "
PICKLES_BLOCK_BEGIN = "# PICKLES-HDMI BEGIN"
PICKLES_BLOCK_END = "# PICKLES-HDMI END"
PICKLES_BEFORE = (
    "[ -r %s ] && . %s && PICKLES_HDMI_ON" % (DEVICE_PICKLES_HDMI, DEVICE_PICKLES_HDMI),
)
PICKLES_AFTER = (
    "RC=$?",
    "command -v PICKLES_HDMI_OFF >/dev/null 2>&1 && PICKLES_HDMI_OFF",
    'exit "$RC"',
)
DEVICE_PICKLES_CORE_DIR = "/run/muos/storage/pickles/settings/core"
PICKLES_SETTINGS = (("overlay_source", "2"), ("overlay_opacity", "100"))

PPSSPP_ANCHOR_PREFIX = "./PPSSPP"
PPSSPP_HOOK_LINE = (
    '[ -r "/opt/muos/share/emulator/retroarch/overlays/SPKit/ppsspp_hook.sh" ]'
    ' && . "/opt/muos/share/emulator/retroarch/overlays/SPKit/ppsspp_hook.sh"'
)
FALLBACK_CORES = {
    "psp": ["ext-ppsspp"],
    "n64": [
        "ext-mupen64plus-gliden64",
        "ext-mupen64plus-rice",
        "ext-mupen64plus-glide64mk2",
    ],
}

ANCHOR_LINE = "RA_ARGS=$(CONFIGURE_RETROARCH)"
BLOCK_START = "# >>> SPKIT"
BLOCK_END = "# <<< SPKIT"
HOOK_LINE = (
    '[ -r "/opt/muos/share/emulator/retroarch/overlays/SPKit/hook.sh" ]'
    ' && . "/opt/muos/share/emulator/retroarch/overlays/SPKit/hook.sh"'
)

STATUS_NOT_INSTALLED = "not_installed"
STATUS_INSTALLED = "installed"
STATUS_HOOK_MISSING = "hook_missing"
STATUS_FILES_MISSING = "files_missing"


FRAME_SCREEN = (720, 480)


def screen_size(paths: "Paths") -> Optional[Tuple[int, int]]:
    """(width, height) of the console's own screen, also while HDMI is on. None when muOS does not say."""
    base = paths.resolve("/opt/muos/device/config/screen/internal")
    try:
        return int((base / "width").read_text()), int((base / "height").read_text())
    except (OSError, ValueError):
        return None


def screen_problem(paths: "Paths") -> str:
    """Why the frames cannot be used here; "" when the screen is the 3:2 one they are drawn for."""
    size = screen_size(paths)
    if size == FRAME_SCREEN:
        return ""
    return "Los marcos son para pantallas 3:2 (720x480). Esta consola tiene %s." % (
        "%dx%d" % size if size else "una pantalla desconocida")


@dataclass(frozen=True)
class Result:
    ok: bool
    message: str


class Paths:
    """Maps every absolute device path under ``root`` (default ``"/"``)."""

    def __init__(self, root: Union[str, os.PathLike] = "/") -> None:
        self.root: Path = Path(root)

    def resolve(self, device_path: str) -> Path:
        rel = device_path.lstrip("/\\")
        return self.root / rel

    @property
    def lr_general(self) -> Path:
        return self.resolve(DEVICE_LR_GENERAL)

    @property
    def spkit_dir(self) -> Path:
        return self.resolve(DEVICE_SPKIT_DIR)

    @property
    def hook_sh(self) -> Path:
        return self.spkit_dir / "hook.sh"

    @property
    def profiles_tsv(self) -> Path:
        return self.spkit_dir / "profiles.tsv"

    @property
    def backup_dir(self) -> Path:
        return self.spkit_dir / "backup"

    @property
    def lr_general_backup(self) -> Path:
        return self.backup_dir / "lr-general.sh"

    @property
    def ext_ppsspp(self) -> Path:
        return self.resolve(DEVICE_EXT_PPSSPP)

    @property
    def ext_ppsspp_backup(self) -> Path:
        return self.backup_dir / "ext-ppsspp.sh"

    @property
    def ppsspp_hook_sh(self) -> Path:
        return self.spkit_dir / "ppsspp_hook.sh"

    @property
    def ppsspp_ini(self) -> Path:
        return self.resolve(DEVICE_PPSSPP_INI)

    @property
    def ppsspp_overlays_dir(self) -> Path:
        return self.ppsspp_ini.parent.parent / "OVERLAYS"

    @property
    def ppsspp_frame_dir(self) -> Path:
        return self.ppsspp_overlays_dir / "SPKit"

    @property
    def ppsspp_ini_backup(self) -> Path:
        return self.backup_dir / "ppsspp.ini"

    @property
    def catalogue(self) -> Path:
        return self.resolve(DEVICE_CATALOGUE)

    @property
    def ra_config(self) -> Path:
        return self.resolve(DEVICE_RA_CONFIG)

    @property
    def core_dir(self) -> Path:
        return self.resolve(DEVICE_CORE_DIR)

    @property
    def pickles_hdmi_sh(self) -> Path:
        return self.resolve(DEVICE_PICKLES_HDMI)

    @property
    def pickles_launchers(self) -> List[Path]:
        base = self.resolve(DEVICE_SCRIPT_LAUNCH_DIR)
        return [base / name for name in PICKLES_LAUNCHERS]

    @property
    def pickles_core_dir(self) -> Path:
        return self.resolve(DEVICE_PICKLES_CORE_DIR)

    @property
    def pickles_backup_dir(self) -> Path:
        return self.backup_dir / "pickles"

    @property
    def overlay_backup_dir(self) -> Path:
        return self.backup_dir / "overlays"

    @property
    def manifest(self) -> Path:
        return self.spkit_dir / "manifest.json"


def _detect_newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    return "\n"


def _find_block_spans(lines: List[str]) -> List[Tuple[int, int]]:
    """Return inclusive (start_idx, end_idx) spans of all SPKIT blocks."""
    spans: List[Tuple[int, int]] = []
    i = 0
    total = len(lines)
    while i < total:
        if lines[i].strip() == BLOCK_START:
            j = i + 1
            while j < total and lines[j].strip() != BLOCK_END:
                j += 1
            if j < total:
                spans.append((i, j))
                i = j + 1
                continue
        i += 1
    return spans


def _has_block(text: str) -> bool:
    return bool(_find_block_spans(text.splitlines(keepends=True)))


def _remove_block(text: str) -> str:
    lines = text.splitlines(keepends=True)
    spans = _find_block_spans(lines)
    if not spans:
        return text
    out: List[str] = []
    cursor = 0
    for start, end in spans:
        out.extend(lines[cursor:start])
        cursor = end + 1
    out.extend(lines[cursor:])
    return "".join(out)


def _insert_block(
    text: str,
    hook_line: str = HOOK_LINE,
    anchor_prefix: Optional[str] = None,
) -> Optional[str]:
    """Insert the SPKIT block next to the anchor line.

    Default: after the line equal to ``ANCHOR_LINE``. With ``anchor_prefix``:
    right before the first line whose stripped text starts with it.
    Returns ``None`` if the anchor line is not found.
    """
    lines = text.splitlines(keepends=True)
    nl = _detect_newline(text)

    anchor_idx: Optional[int] = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if anchor_prefix is None:
            hit = stripped == ANCHOR_LINE
        else:
            hit = stripped.startswith(anchor_prefix)
        if hit:
            anchor_idx = idx
            break

    if anchor_idx is None:
        return None

    anchor_line = lines[anchor_idx]
    indent = anchor_line[: len(anchor_line) - len(anchor_line.lstrip(" \t"))]
    if not anchor_line.endswith(("\n", "\r")):
        anchor_line = anchor_line + nl

    block = [
        indent + BLOCK_START + nl,
        indent + hook_line + nl,
        indent + BLOCK_END + nl,
    ]
    if anchor_prefix is None:
        new_lines = lines[:anchor_idx] + [anchor_line] + block + lines[anchor_idx + 1 :]
    else:
        new_lines = lines[:anchor_idx] + block + [anchor_line] + lines[anchor_idx + 1 :]
    return "".join(new_lines)


def _strip_pickles_blocks(text: str) -> Optional[str]:
    """Remove every PICKLES-HDMI block. None when a marker has no partner."""
    out: List[str] = []
    inside = False
    for line in text.splitlines(keepends=True):
        mark = line.strip()
        if mark == PICKLES_BLOCK_BEGIN:
            if inside:
                return None
            inside = True
        elif mark == PICKLES_BLOCK_END:
            if not inside:
                return None
            inside = False
            # The block took over the missing newline at the end of the file
            if not line.endswith(("\n", "\r")) and out:
                out[-1] = out[-1].rstrip("\r\n")
        elif not inside:
            out.append(line)
    return None if inside else "".join(out)


def _add_pickles_blocks(clean: str) -> Optional[str]:
    """Wrap the only muxretro call. None when there is not exactly one."""
    lines = clean.splitlines(keepends=True)
    hits = [i for i, x in enumerate(lines) if x.lstrip(" \t").startswith(PICKLES_CALL_PREFIX)]
    if len(hits) != 1 or lines[hits[0]].rstrip("\r\n").endswith("\\"):
        return None
    idx = hits[0]
    call = lines[idx]
    nl = _detect_newline(clean)
    indent = call[: len(call) - len(call.lstrip(" \t"))]
    ended = call.endswith(("\n", "\r"))

    def block(body: Tuple[str, ...]) -> str:
        rows = (PICKLES_BLOCK_BEGIN,) + body + (PICKLES_BLOCK_END,)
        return nl.join(indent + row for row in rows)

    after = block(PICKLES_AFTER) + (nl if ended else "")
    call = call if ended else call + nl
    return "".join(
        lines[:idx] + [block(PICKLES_BEFORE) + nl, call, after] + lines[idx + 1 :]
    )


def _install_pickles_hdmi(paths: Paths, notes: List[str]) -> bool:
    """Put the HDMI fix in the mu-*.sh launchers. An existing one is adopted."""
    src = paths.spkit_dir / "pickles_hdmi.sh"
    if not src.is_file() or not paths.pickles_hdmi_sh.parent.is_dir():
        return False
    todo: List[Tuple[Path, bytes, bytes]] = []
    skipped: List[str] = []
    for target in paths.pickles_launchers:
        if not target.is_file():
            continue
        raw = target.read_bytes()
        clean = _strip_pickles_blocks(raw.decode("utf-8", errors="surrogateescape"))
        patched = None if clean is None else _add_pickles_blocks(clean)
        if patched is None:
            skipped.append(target.name)
            continue
        todo.append((target, raw, patched.encode("utf-8", errors="surrogateescape")))
    if skipped:
        notes.append("Pickles HDMI omitido en " + ", ".join(skipped))
    if not todo:
        return False
    # The script first: a launcher never points to a missing one
    data = src.read_bytes()
    if not paths.pickles_hdmi_sh.is_file() or paths.pickles_hdmi_sh.read_bytes() != data:
        paths.pickles_hdmi_sh.write_bytes(data)
    os.chmod(str(paths.pickles_hdmi_sh), 0o755)
    for target, raw, new in todo:
        if new != raw:
            _write_bytes_preserve_mode(target, new)
    return True


def _restore_pickles_hdmi(paths: Paths) -> None:
    """Take only our blocks and script out; never restores whole launchers."""
    for target in paths.pickles_launchers:
        if not target.is_file():
            continue
        raw = target.read_bytes()
        clean = _strip_pickles_blocks(raw.decode("utf-8", errors="surrogateescape"))
        if clean is None:
            continue
        new = clean.encode("utf-8", errors="surrogateescape")
        if new != raw:
            _write_bytes_preserve_mode(target, new)
    try:
        paths.pickles_hdmi_sh.unlink()
    except FileNotFoundError:
        pass


def _pickles_hdmi_missing(paths: Paths) -> bool:
    if not paths.pickles_hdmi_sh.is_file():
        return True
    for target in paths.pickles_launchers:
        if not target.is_file():
            continue
        text = target.read_bytes().decode("utf-8", errors="surrogateescape")
        clean = _strip_pickles_blocks(text)
        wanted = None if clean is None else _add_pickles_blocks(clean)
        # A launcher we cannot patch is reported at install, not forever
        if wanted is not None and wanted != text:
            return True
    return False


def _file_mode(path: Path) -> Optional[int]:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return None


def _write_bytes_preserve_mode(
    target: Path,
    data: bytes,
    mode: Optional[int] = None,
) -> None:
    if mode is None:
        mode = _file_mode(target)
    target.write_bytes(data)
    if mode is not None:
        try:
            os.chmod(str(target), mode)
        except OSError:
            pass


def _same_modulo_trailing_nl(clean_bytes: bytes, backup_bytes: bytes) -> bool:
    return clean_bytes == backup_bytes or (
        not backup_bytes.endswith((b"\n", b"\r\n"))
        and clean_bytes in (backup_bytes + b"\n", backup_bytes + b"\r\n")
    )


def _update_script_backup(
    backup: Path,
    clean_bytes: bytes,
    mode: Optional[int] = None,
) -> None:
    if backup.is_file():
        if _same_modulo_trailing_nl(clean_bytes, backup.read_bytes()):
            return
    backup.parent.mkdir(parents=True, exist_ok=True)
    _write_bytes_preserve_mode(backup, clean_bytes, mode=mode)


def _is_valid_lr_general(clean_text: str) -> bool:
    """True when lr-general.sh has #!, one RA_ARGS anchor, and a later retroarch call."""
    if not clean_text.startswith("#!"):
        return False
    lines = clean_text.splitlines()
    anchor_indices = [i for i, line in enumerate(lines) if line.strip() == ANCHOR_LINE]
    if len(anchor_indices) != 1:
        return False
    for line in lines[anchor_indices[0] + 1 :]:
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("retroarch "):
            return True
    return False


def _is_valid_ext_ppsspp(clean_text: str) -> bool:
    """True when ext-ppsspp.sh has #! and a single line starting with ./PPSSPP."""
    if not clean_text.startswith("#!"):
        return False
    lines = clean_text.splitlines()
    hits = [
        i
        for i, line in enumerate(lines)
        if line.lstrip().startswith(PPSSPP_ANCHOR_PREFIX)
    ]
    return len(hits) == 1


def _stage_overlay_candidates(paths: Paths) -> List[Path]:
    candidates: List[Path] = []
    seen = set()
    if paths.ext_ppsspp.is_file():
        candidates.append(paths.ext_ppsspp)
        seen.add(paths.ext_ppsspp)
    for dir_path, pattern in (
        (paths.resolve(DEVICE_SCRIPT_VAR_DIR), "*.sh"),
        (paths.resolve(DEVICE_SCRIPT_LAUNCH_DIR), "ext-*.sh"),
    ):
        if not dir_path.is_dir():
            continue
        try:
            entries = sorted(dir_path.glob(pattern))
        except OSError:
            continue
        for p in entries:
            if p.is_file() and p not in seen:
                candidates.append(p)
                seen.add(p)
    return candidates


def stage_overlay_supported(paths: Paths) -> bool:
    """True when ext-ppsspp.sh, script/var/*.sh, or script/launch/ext-*.sh has SETUP_STAGE_OVERLAY."""
    for p in _stage_overlay_candidates(paths):
        try:
            if STAGE_OVERLAY_TOKEN in p.read_bytes():
                return True
        except OSError:
            continue
    return False


def pixeltether_cores(paths: Paths) -> List[str]:
    """Return sorted '<id>_pixeltether' stems for installed PixelTether cores."""
    core_dir = paths.core_dir
    if not core_dir.is_dir():
        return []
    suffix = "_pixeltether_libretro.so"
    found = set()
    try:
        entries = list(core_dir.iterdir())
    except OSError:
        return []
    for entry in entries:
        try:
            if not entry.is_file():
                continue
        except OSError:
            continue
        name = entry.name
        if name.endswith("_pixeltether_stock.so"):
            continue
        if name.endswith(suffix) and len(name) > len(suffix):
            stem = name[: -len("_libretro.so")]
            if not stem.endswith("_pixeltether_stock"):
                found.add(stem)
    return sorted(found)


def cores_without_bezel(paths: Paths) -> List[str]:
    """PixelTether cores that came after the last "Instalar marcos".

    RetroArch gives them their bezel anyway; Pickles needs its settings file.
    """
    pickles = _load_old_manifest(paths).get("pickles")
    if not isinstance(pickles, dict) or not isinstance(pickles.get("placed"), list):
        return []
    done = set(_placed_paths(pickles))
    return [
        c for c in pixeltether_cores(paths)
        if _rel(paths, paths.pickles_core_dir / (c + ".ini")) not in done
    ]


def pixeltether_needs_kit_driver(paths: Paths) -> bool:
    """Vulkan cores of PixelTether are here, without the driver it can bring."""
    cores = pixeltether_cores(paths)
    return any(c in cores for c in PIXELTETHER_VULKAN) and not (
        paths.core_dir / PIXELTETHER_DRIVER
    ).is_file()


def _restore_script(target: Path, backup: Path) -> None:
    """Undo our block in ``target`` (from backup if only our block differs)."""
    if not target.is_file():
        return
    mode = _file_mode(target)
    current_text = target.read_bytes().decode("utf-8")
    stripped_bytes = _remove_block(current_text).encode("utf-8")

    restored_from_backup = False
    if backup.is_file():
        backup_bytes = backup.read_bytes()
        if _same_modulo_trailing_nl(stripped_bytes, backup_bytes):
            _write_bytes_preserve_mode(target, backup_bytes, mode=mode)
            restored_from_backup = True

    if not restored_from_backup and _has_block(current_text):
        _write_bytes_preserve_mode(target, stripped_bytes, mode=mode)


def _ppsspp_display_key(line: str) -> Optional[str]:
    stripped = line.lstrip(" \t")
    for key in PPSSPP_DISPLAY_KEYS:
        if stripped.startswith(key):
            if stripped[len(key):].lstrip(" \t").startswith("="):
                return key
    return None


def _restore_ppsspp_ini(paths: Paths) -> None:
    """Put back only the four display keys from backup into current ppsspp.ini."""
    if not paths.ppsspp_ini_backup.is_file() or not paths.ppsspp_ini.is_file():
        return
    bk_text = paths.ppsspp_ini_backup.read_bytes().decode(
        "utf-8", errors="surrogateescape"
    )
    by_sec: Dict[Tuple[str, str], str] = {}
    by_key: Dict[str, str] = {}
    sec = ""
    for line in bk_text.splitlines(keepends=True):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s
            continue
        key = _ppsspp_display_key(line)
        if key is not None:
            body = line.rstrip("\r\n")
            by_sec.setdefault((sec, key), body)
            by_key.setdefault(key, body)

    cur_bytes = paths.ppsspp_ini.read_bytes()
    cur_text = cur_bytes.decode("utf-8", errors="surrogateescape")
    out: List[str] = []
    sec = ""
    for line in cur_text.splitlines(keepends=True):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            sec = s
            out.append(line)
            continue
        key = _ppsspp_display_key(line)
        if key is not None:
            orig_body = by_sec.get((sec, key))
            if orig_body is None:
                orig_body = by_key.get(key)
            if orig_body is not None:
                eol = line[len(line.rstrip("\r\n")):]
                out.append(orig_body + eol)
                continue
        out.append(line)

    new_bytes = "".join(out).encode("utf-8", errors="surrogateescape")
    if new_bytes != cur_bytes:
        _write_bytes_preserve_mode(paths.ppsspp_ini, new_bytes)


def _read_ini(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def _write_ini(path: Path, text: str) -> None:
    data = text.encode("utf-8", errors="surrogateescape")
    if data != path.read_bytes():
        _write_bytes_preserve_mode(path, data)


def _ini_section(lines: List[str], section: str) -> Optional[Tuple[int, int]]:
    """(header index, end index) of ``section``, or None. Tolerates a BOM."""
    start = None
    for i, line in enumerate(lines):
        s = line.lstrip("\ufeff").strip()
        if s.startswith("[") and s.endswith("]"):
            if start is not None:
                return start, i
            if s == section:
                start = i
    return None if start is None else (start, len(lines))


def _ini_section_values(text: str, section: str) -> Optional[Dict[str, str]]:
    lines = text.splitlines(keepends=True)
    span = _ini_section(lines, section)
    if span is None:
        return None
    values: Dict[str, str] = {}
    for line in lines[span[0] + 1 : span[1]]:
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip()
    return values


def _set_ini_section(
    text: str, section: str, updates: Dict[str, Optional[str]]
) -> str:
    """Set keys of an existing section (None removes the key), nothing else."""
    nl = _detect_newline(text)
    lines = text.splitlines(keepends=True)
    span = _ini_section(lines, section)
    if span is None:
        return text
    start, end = span
    pending = dict(updates)
    body: List[str] = []
    for line in lines[start + 1 : end]:
        key, sep, _value = line.partition("=")
        key = key.strip()
        if sep and key in updates:
            value = pending.pop(key, None)
            if value is not None:
                eol = line[len(line.rstrip("\r\n")):] or nl
                body.append("%s = %s%s" % (key, value, eol))
            continue
        body.append(line)
    pos = len(body)
    while pos and not body[pos - 1].strip():
        pos -= 1
    added = ["%s = %s%s" % (k, v, nl) for k, v in pending.items() if v is not None]
    head = lines[: start + 1] + body[:pos]
    if added and not head[-1].endswith(("\n", "\r")):
        head[-1] += nl
    return "".join(head + added + body[pos:] + lines[end:])


def _install_ppsspp_frame(paths: Paths, info: dict, notes: List[str]) -> None:
    """PPSSPP 2.0+ native frame for muOS's own PPSSPP (not Vulkan Kit's copy)."""
    image = paths.spkit_dir / PROFILES["psp"].style / "lcd.png"
    ini = paths.ppsspp_ini
    if not image.is_file():
        notes.append("Payload sin bezel de PSP: PPSSPP omitido")
        return
    if not ini.is_file():
        # muOS makes the same copy at boot when the file is missing
        template = paths.resolve(DEVICE_PPSSPP_INI_TEMPLATE)
        if not template.is_file():
            notes.append(PPSSPP_INI_MISSING_NOTE)
            return
        ini.parent.mkdir(parents=True, exist_ok=True)
        ini.write_bytes(template.read_bytes())

    text = _read_ini(ini)
    current = _ini_section_values(text, PPSSPP_SECTION)
    record = info.get("ppsspp_native")
    if not isinstance(record, dict):
        graphics = _ini_section_values(text, "[Graphics]") or {}
        source = graphics if current is None else current
        before = {k: source.get(k) for k, _v in PPSSPP_FRAME_KEYS}
        if (before["Overlay"] or "").startswith("SPKit/"):
            before["Overlay"] = ""
        if before["DisplayOffsetY"] == PPSSPP_OLD_OFFSET_Y:
            before["DisplayOffsetY"] = "0.500000"
        record = {
            "before": before,
            "created_overlays_dir": not paths.ppsspp_overlays_dir.exists(),
        }

    frame = paths.ppsspp_frame_dir
    frame.mkdir(parents=True, exist_ok=True)
    (frame / "psp.png").write_bytes(image.read_bytes())
    (frame / "overlay.ini").write_bytes(PPSSPP_FRAME_INI.encode("ascii"))

    if current is None:
        nl = _detect_newline(text)
        graphics = _ini_section_values(text, "[Graphics]") or {}
        added = nl + PPSSPP_SECTION + nl
        for key, value in graphics.items():
            if key in PPSSPP_LEGACY_KEYS:
                added += "%s = %s%s" % (key, value, nl)
        for key, value in PPSSPP_FRAME_KEYS:
            added += "%s = %s%s" % (key, value, nl)
        if text and not text.endswith(("\n", "\r")):
            added = nl + added
        record["added"] = added
        text += added
    else:
        text = _set_ini_section(text, PPSSPP_SECTION, dict(PPSSPP_FRAME_KEYS))
    _write_ini(ini, text)
    try:
        (frame / ".hdmi").unlink()
    except FileNotFoundError:
        pass
    info["ppsspp_native"] = record


def _restore_ppsspp_frame(paths: Paths, record: object) -> None:
    """Put the previous display values back and delete only OVERLAYS/SPKit."""
    if isinstance(record, dict) and paths.ppsspp_ini.is_file():
        text = _read_ini(paths.ppsspp_ini)
        added = record.get("added")
        before = record.get("before")
        # On HDMI the hook leaves "Overlay = " empty
        off = None
        if isinstance(added, str):
            off = added.replace("Overlay = " + PPSSPP_FRAME_ID, "Overlay = ")
        if isinstance(added, str) and text.endswith(added):
            text = text[: -len(added)]
        elif off is not None and text.endswith(off):
            text = text[: -len(off)]
        elif isinstance(before, dict):
            text = _set_ini_section(text, PPSSPP_SECTION, before)
        _write_ini(paths.ppsspp_ini, text)
    if paths.ppsspp_frame_dir.is_dir():
        shutil.rmtree(str(paths.ppsspp_frame_dir))
        if isinstance(record, dict) and record.get("created_overlays_dir"):
            try:
                paths.ppsspp_overlays_dir.rmdir()
            except OSError:
                pass


def _collect_ext_ids(value: object, out: List[str]) -> None:
    if isinstance(value, str):
        if value.startswith("ext-") and value not in out:
            out.append(value)
    elif isinstance(value, dict):
        for item in value.values():
            _collect_ext_ids(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_ext_ids(item, out)


def discover_standalone(
    paths: Paths,
    tried: Optional[List[str]] = None,
    has_manifests: Optional[List[bool]] = None,
) -> List[Tuple[str, str, str]]:
    """Return sorted (catalogue_system, core_id, style) for PSP/N64 standalones."""
    raw_entries: Dict[str, dict] = {}
    tried_paths: List[str] = []
    systems = load_systems(
        root=paths.root,
        tried=tried_paths,
        raw_entries=raw_entries,
    )
    if tried is not None:
        tried.extend(tried_paths)
    if has_manifests is not None:
        has_manifests.append(bool(systems or raw_entries))

    found: dict = {}  # style -> (set of system dirs, list of core ids)
    all_systems: List[str] = list(systems.keys())
    for name in raw_entries:
        if name not in systems:
            all_systems.append(name)

    for system in all_systems:
        entry = raw_entries.get(system)
        key = profile_for(system, "", "").key
        if key not in FALLBACK_CORES:
            continue
        sys_dirs, cores = found.setdefault(key, (set(), []))
        candidates = (
            (system, entry.get("catalogue"))
            if isinstance(entry, dict)
            else (system,)
        )
        for name in candidates:
            if isinstance(name, str):
                name = name.strip()
                if (
                    name
                    and name not in (".", "..")
                    and "/" not in name
                    and "\\" not in name
                ):
                    sys_dirs.add(name)
        if isinstance(entry, dict):
            _collect_ext_ids(entry, cores)

    result: List[Tuple[str, str, str]] = []
    for key, (sys_dirs, cores) in found.items():
        ids: List[str] = []
        for core in cores + FALLBACK_CORES[key]:
            if core.endswith("-full") or core in ids:
                continue
            ids.append(core)
        style = PROFILES[key].style
        for system in sorted(sys_dirs):
            for core in ids:
                result.append((system, core, style))
    return sorted(result)


def _copy_payload(payload_root: Path, dest_dir: Path) -> List[str]:
    """Copy payload files into dest_dir while preserving backup/."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    installed_files: List[str] = []

    for dirpath, dirnames, filenames in os.walk(str(payload_root)):
        rel_dir = os.path.relpath(dirpath, str(payload_root))
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d != "backup"]
            target_dir = dest_dir
        else:
            target_dir = dest_dir / rel_dir
            target_dir.mkdir(parents=True, exist_ok=True)

        for filename in sorted(filenames):
            if rel_dir == "." and filename == "manifest.json":
                continue
            src = Path(dirpath) / filename
            dst = target_dir / filename
            shutil.copy2(str(src), str(dst))
            rel_file = (
                filename
                if rel_dir == "."
                else (rel_dir.replace("\\", "/") + "/" + filename)
            )
            installed_files.append(rel_file)

    return sorted(installed_files)


def _placed_paths(section: object) -> List[str]:
    """Paths written by the last install (older entries may be gone for good)."""
    placed = section.get("placed") if isinstance(section, dict) else None
    return [x for x in placed if isinstance(x, str)] if isinstance(placed, list) else []


def _is_retired_core_ini(paths: Paths, ini: Path) -> bool:
    """Pickles settings of a PixelTether core that PixelTether took out."""
    return (
        ini.parent == paths.pickles_core_dir
        and ini.stem.endswith("_pixeltether")
        and not (paths.core_dir / (ini.stem + "_libretro.so")).is_file()
    )


def status(paths: Paths) -> str:
    """Return 'not_installed', 'installed', 'hook_missing' or 'files_missing'.

    'files_missing': bezels or Pickles settings are not on the storage in use
    now, e.g. after changing or removing the second card.
    """
    if not (paths.manifest.is_file() and paths.hook_sh.is_file()):
        return STATUS_NOT_INSTALLED

    if not paths.lr_general.is_file():
        return STATUS_HOOK_MISSING

    try:
        content = paths.lr_general.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return STATUS_HOOK_MISSING

    if not _has_block(content):
        return STATUS_HOOK_MISSING

    manifest = _load_old_manifest(paths)
    if manifest.get("ppsspp_target") and paths.ext_ppsspp.is_file():
        ext = paths.ext_ppsspp.read_bytes().decode("utf-8", errors="replace")
        if not _has_block(ext):
            return STATUS_HOOK_MISSING
    # No entry: installed by a version without the fix, or launchers absent
    if manifest.get("pickles_hdmi", True) and _pickles_hdmi_missing(paths):
        if any(p.is_file() for p in paths.pickles_launchers):
            return STATUS_HOOK_MISSING

    for section in ("overlays", "pickles"):
        for dev_path in _placed_paths(manifest.get(section)):
            target = paths.resolve(dev_path)
            if not target.is_file() and not _is_retired_core_ini(paths, target):
                return STATUS_FILES_MISSING
    return STATUS_INSTALLED


def _rel(paths: Paths, p: Path) -> str:
    return "/" + p.relative_to(paths.root).as_posix()


def _load_old_manifest(paths: Paths) -> dict:
    try:
        data = json.loads(paths.manifest.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, UnicodeDecodeError, ValueError):
        return {}


def _install_script_block(
    target: Path,
    backup: Path,
    hook_line: str,
    anchor_prefix: str,
) -> bool:
    """Insert block and update backup when clean script changed. Returns False if invalid."""
    mode = _file_mode(target)
    orig_bytes = target.read_bytes()
    orig_text = orig_bytes.decode("utf-8")
    clean_text = _remove_block(orig_text)
    if anchor_prefix == PPSSPP_ANCHOR_PREFIX and not _is_valid_ext_ppsspp(clean_text):
        return False
    patched = _insert_block(clean_text, hook_line, anchor_prefix)
    if patched is None:
        return False
    clean_bytes = clean_text.encode("utf-8") if _has_block(orig_text) else orig_bytes
    _update_script_backup(backup, clean_bytes, mode=mode)
    _write_bytes_preserve_mode(target, patched.encode("utf-8"), mode=mode)
    return True


def _place_file(
    paths: Paths,
    dest: Path,
    data: bytes,
    created: List[str],
    created_dirs: List[str],
    backed_up: List[dict],
    known: set,
    hashes: Dict[str, str],
    placed: List[str],
) -> None:
    """Write ``data`` to ``dest``, recording dirs/backups in the manifest lists.

    ``hashes`` holds what we wrote last time. A different image in a path we
    created comes from another card: it is backed up like any other.
    """
    dest_dir = dest.parent
    missing: List[Path] = []
    d = dest_dir
    while not d.exists() and d != d.parent:
        missing.append(d)
        d = d.parent
    for d in reversed(missing):
        d.mkdir()
        rel = _rel(paths, d)
        if rel not in created_dirs:
            created_dirs.append(rel)

    dev_path = _rel(paths, dest)
    digest = hashlib.sha256(data).hexdigest()
    if dev_path in created and dev_path in hashes and dest.is_file():
        now = hashlib.sha256(dest.read_bytes()).hexdigest()
        if now not in (digest, hashes[dev_path]):
            created.remove(dev_path)
            known.discard(dev_path)
    hashes[dev_path] = digest
    if dev_path not in placed:
        placed.append(dev_path)
    if dev_path not in known:
        if dest.exists():
            bk = paths.overlay_backup_dir / ("%d.png" % len(backed_up))
            bk.parent.mkdir(parents=True, exist_ok=True)
            bk.write_bytes(dest.read_bytes())
            backed_up.append({"path": dev_path, "backup": _rel(paths, bk)})
        else:
            created.append(dev_path)
        known.add(dev_path)
    dest.write_bytes(data)


def _png_fully_transparent(data: bytes) -> bool:
    """True only for an 8-bit RGBA/GA PNG whose alpha is zero everywhere.

    Any other (or unparsable) input returns False. Stdlib only.
    """
    try:
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            return False
        pos = 8
        width = height = depth = ctype = interlace = None
        idat = []
        while pos + 8 <= len(data):
            length, kind = struct.unpack(">I4s", data[pos:pos + 8])
            body = data[pos + 8:pos + 8 + length]
            pos += 12 + length
            if kind == b"IHDR":
                width, height, depth, ctype, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
            elif kind == b"IDAT":
                idat.append(body)
            elif kind == b"IEND":
                break
        if depth != 8 or interlace != 0 or ctype not in (4, 6) or not idat:
            return False
        bpp = 4 if ctype == 6 else 2
        raw = zlib.decompress(b"".join(idat))
        stride = width * bpp
        if len(raw) != (stride + 1) * height:
            return False
        if raw.count(0) == len(raw):
            return True
        prev = bytearray(stride)
        for y in range(height):
            off = y * (stride + 1)
            ft = raw[off]
            row = bytearray(raw[off + 1:off + 1 + stride])
            if ft == 0:
                pass
            elif ft == 1:
                for i in range(bpp, stride):
                    row[i] = (row[i] + row[i - bpp]) & 255
            elif ft == 2:
                for i in range(stride):
                    row[i] = (row[i] + prev[i]) & 255
            elif ft == 3:
                for i in range(stride):
                    left = row[i - bpp] if i >= bpp else 0
                    row[i] = (row[i] + ((left + prev[i]) >> 1)) & 255
            elif ft == 4:
                for i in range(stride):
                    a = row[i - bpp] if i >= bpp else 0
                    b = prev[i]
                    c = prev[i - bpp] if i >= bpp else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                    row[i] = (row[i] + pr) & 255
            else:
                return False
            if any(row[bpp - 1::bpp]):
                return False
            prev = row
        return True
    except (struct.error, zlib.error, ValueError, IndexError):
        return False


def _libretro_core_names(entry: object) -> List[str]:
    """Core names (``.so`` stem minus ``_libretro``) from a core.json entry.

    Real 2606 shape: ``{"libretro": {<id>: {"core": "x_libretro.so"}}}``.
    Pickles and RetroArch share the libretro group; the runtime is chosen per
    assignment (``mu-`` prefix), so every libretro core gets the setting.
    """
    names: List[str] = []
    if not isinstance(entry, dict):
        return names
    group = entry.get("libretro")
    items: List[Tuple[str, object]] = []
    if isinstance(group, dict):
        items = list(group.items())
    elif isinstance(group, list):
        items = [(x, x) for x in group if isinstance(x, str)]
    for key, value in items:
        core = value.get("core") if isinstance(value, dict) else value
        if not isinstance(core, str) or not core.strip():
            core = key
        base = core.strip().replace("\\", "/").rsplit("/", 1)[-1]
        if base.startswith("ext-"):
            continue
        idx = base.find("_libretro.so")
        if idx >= 0:
            base = base[:idx]
        elif base.endswith(".so"):
            base = base[:-3]
        if base and base not in (".", "..") and base not in names:
            names.append(base)
    return names


def _merge_ini(text: str, updates: Tuple[Tuple[str, str], ...]) -> str:
    """Set keys inside ``[settings]``, keeping every other line untouched."""
    nl = _detect_newline(text)
    lines = text.splitlines(keepends=True)
    start = None
    for i, line in enumerate(lines):
        if line.strip() == "[settings]":
            start = i
            break
    if start is None:
        out = text
        if out and not out.endswith(("\n", "\r")):
            out += nl
        if out.strip():
            out += nl
        out += "[settings]" + nl
        for k, v in updates:
            out += "%s=%s%s" % (k, v, nl)
        return out
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].lstrip().startswith("["):
            end = i
            break
    pending = []
    for k, v in updates:
        for i in range(start + 1, end):
            stripped = lines[i].strip()
            if stripped.startswith(k) and stripped[len(k):].lstrip().startswith("="):
                eol = lines[i][len(lines[i].rstrip("\r\n")):] or nl
                lines[i] = "%s=%s%s" % (k, v, eol)
                break
        else:
            pending.append((k, v))
    if pending:
        last = start
        for i in range(start + 1, end):
            if lines[i].strip():
                last = i
        if not lines[last].endswith(("\n", "\r")):
            lines[last] += nl
        lines[last + 1:last + 1] = ["%s=%s%s" % (k, v, nl) for k, v in pending]
    return "".join(lines)


def _ini_values(text: str, keys: Tuple[str, ...]) -> Dict[str, Optional[str]]:
    """Current value of ``keys`` inside ``[settings]`` (None when absent)."""
    result: Dict[str, Optional[str]] = {k: None for k in keys}
    in_settings = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_settings = stripped == "[settings]"
        elif in_settings and "=" in stripped:
            k, _sep, v = stripped.partition("=")
            if k.strip() in result:
                result[k.strip()] = v.strip()
    return result


def _install_pickles(
    paths: Paths,
    created: List[str],
    created_dirs: List[str],
    backed_up: List[dict],
    known: set,
    hashes: Dict[str, str],
    placed: List[str],
    info: dict,
) -> List[str]:
    """Pickles (muxretro) catalogue bezels + per-core overlay settings."""
    notes: List[str] = []
    raw_entries: Dict[str, dict] = {}
    systems = load_systems(root=paths.root, raw_entries=raw_entries)
    names = list(systems.keys()) + [n for n in raw_entries if n not in systems]

    done = set()
    transparent: Dict[str, bool] = {}
    for system in sorted(names):
        entry = raw_entries.get(system)
        catalogue = system
        if isinstance(entry, dict) and isinstance(entry.get("catalogue"), str):
            catalogue = entry["catalogue"].strip() or system
        if catalogue in (".", "..") or "/" in catalogue or "\\" in catalogue:
            continue
        style = profile_for(system, "", "").style
        if (catalogue, style) in done:
            continue
        done.add((catalogue, style))
        lcd = paths.spkit_dir / style / "lcd.png"
        hdmi = paths.spkit_dir / style / "hdmi.png"
        hdmi576 = paths.spkit_dir / style / "hdmi576.png"
        base = paths.catalogue / catalogue / "overlay" / "base"
        if lcd.is_file():
            data = lcd.read_bytes()
            if style not in transparent:
                transparent[style] = _png_fully_transparent(data)
            if not transparent[style]:
                _place_file(paths, base / OVERLAY_DIM / "default.png", data,
                            created, created_dirs, backed_up, known, hashes, placed)
        if hdmi.is_file():
            _place_file(paths, base / HDMI_DIM / "default.png", hdmi.read_bytes(),
                        created, created_dirs, backed_up, known, hashes, placed)
        if hdmi576.is_file():
            _place_file(paths, base / HDMI576_DIM / "default.png", hdmi576.read_bytes(),
                        created, created_dirs, backed_up, known, hashes, placed)

    pt_cores = pixeltether_cores(paths)

    core_names: List[str] = []
    for entry in raw_entries.values():
        for name in _libretro_core_names(entry):
            if name not in core_names:
                core_names.append(name)
    for name in pt_cores:
        if name not in core_names:
            core_names.append(name)
    if not core_names:
        notes.append("sin nucleos libretro: ajustes de Pickles omitidos")

    old = _load_old_manifest(paths).get("pickles")
    old = old if isinstance(old, dict) else {}
    p_created = [x for x in old.get("created", []) if isinstance(x, str)]
    p_dirs = [x for x in old.get("created_dirs", []) if isinstance(x, str)]
    p_backed = [
        x for x in old.get("backed_up", [])
        if isinstance(x, dict) and "path" in x and "backup" in x
    ]
    originals = old.get("originals") if isinstance(old.get("originals"), dict) else {}
    known_p = set(p_created) | {x["path"] for x in p_backed}
    keys = tuple(k for k, _v in PICKLES_SETTINGS)

    for name in sorted(core_names):
        ini = paths.pickles_core_dir / (name + ".ini")
        dev = _rel(paths, ini)
        missing: List[Path] = []
        d = ini.parent
        while not d.exists() and d != d.parent:
            missing.append(d)
            d = d.parent
        for d in reversed(missing):
            d.mkdir()
            rel = _rel(paths, d)
            if rel not in p_dirs:
                p_dirs.append(rel)
        raw = b""
        text = ""
        existed = ini.is_file()
        if existed:
            raw = ini.read_bytes()
            text = raw.decode("utf-8", errors="replace")
            values = _ini_values(text, keys)
            if dev in p_created and not any(v is not None for v in values.values()):
                # None of our keys: the file of another card, not the one we made
                p_created.remove(dev)
                known_p.discard(dev)
            if dev not in known_p:
                bk = paths.pickles_backup_dir / ("%d.ini" % len(p_backed))
                bk.parent.mkdir(parents=True, exist_ok=True)
                bk.write_bytes(raw)
                p_backed.append({"path": dev, "backup": _rel(paths, bk)})
                originals[dev] = values
                known_p.add(dev)
        elif dev not in known_p:
            p_created.append(dev)
            originals[dev] = {k: None for k in keys}
            known_p.add(dev)
        new_bytes = _merge_ini(text, PICKLES_SETTINGS).encode("utf-8")
        if not existed or new_bytes != raw:
            _write_bytes_preserve_mode(ini, new_bytes)

    info["pickles"] = {
        "created": sorted(p_created),
        "created_dirs": p_dirs,
        "backed_up": p_backed,
        "placed": sorted(
            _rel(paths, paths.pickles_core_dir / (name + ".ini")) for name in core_names
        ),
        "originals": originals,
    }
    return notes


def _install_standalone(paths: Paths, old: dict) -> Tuple[dict, List[str]]:
    """Install PPSSPP hook block, ini backup, stage overlays, and Pickles."""
    notes: List[str] = []
    info: dict = {}

    old_ov = old.get("overlays") if isinstance(old.get("overlays"), dict) else {}
    created: List[str] = [x for x in old_ov.get("created", []) if isinstance(x, str)]
    created_dirs: List[str] = [
        x for x in old_ov.get("created_dirs", []) if isinstance(x, str)
    ]
    backed_up: List[dict] = [
        x for x in old_ov.get("backed_up", [])
        if isinstance(x, dict) and "path" in x and "backup" in x
    ]
    known = set(created) | {x["path"] for x in backed_up}
    hashes: Dict[str, str] = {
        k: v
        for k, v in (old_ov.get("sha256") or {}).items()
        if isinstance(k, str) and isinstance(v, str)
    }
    placed: List[str] = []

    native = old.get("ppsspp_native")
    if isinstance(native, dict):
        info["ppsspp_native"] = native
    # PPSSPP launcher block
    ext_ok = False
    if not paths.ext_ppsspp.is_file():
        notes.append("ext-ppsspp.sh no encontrado: PPSSPP omitido")
    elif not paths.ppsspp_hook_sh.is_file():
        notes.append("Payload sin ppsspp_hook.sh: PPSSPP omitido")
    else:
        try:
            had_block = _has_block(paths.ext_ppsspp.read_bytes().decode("utf-8"))
            ext_ok = _install_script_block(
                paths.ext_ppsspp,
                paths.ext_ppsspp_backup,
                PPSSPP_HOOK_LINE,
                PPSSPP_ANCHOR_PREFIX,
            )
        except (OSError, UnicodeDecodeError) as exc:
            notes.append("ext-ppsspp.sh ilegible (%s): PPSSPP omitido" % exc)
        else:
            if ext_ok:
                info["ppsspp_target"] = DEVICE_EXT_PPSSPP
                info["ppsspp_backup"] = DEVICE_SPKIT_DIR + "/backup/ext-ppsspp.sh"
            else:
                notes.append("ext-ppsspp.sh no es el esperado: PPSSPP omitido")

    native_frame = (
        paths.ext_ppsspp.is_file()
        and not stage_overlay_supported(paths)
        and (
            ext_ok
            or any(p != paths.ext_ppsspp for p in _stage_overlay_candidates(paths))
        )
    )
    if native_frame:
        if ext_ok:
            if not isinstance(native, dict) and paths.ppsspp_ini_backup.is_file():
                # An older SP Kit moved the picture: undo that first
                if had_block:
                    _restore_ppsspp_ini(paths)
                paths.ppsspp_ini_backup.unlink()
            _install_ppsspp_frame(paths, info, notes)

    else:
        # ppsspp.ini backup (once)
        if paths.ppsspp_ini.is_file() and not paths.ppsspp_ini_backup.exists():
            paths.backup_dir.mkdir(parents=True, exist_ok=True)
            paths.ppsspp_ini_backup.write_bytes(paths.ppsspp_ini.read_bytes())
        if paths.ppsspp_ini_backup.exists():
            info["ini"] = DEVICE_PPSSPP_INI
            info["ini_backup"] = DEVICE_SPKIT_DIR + "/backup/ppsspp.ini"

        # Stage overlay images
        tried_manifests: List[str] = []
        has_manifests: List[bool] = []
        targets = discover_standalone(
            paths,
            tried=tried_manifests,
            has_manifests=has_manifests,
        )
        if not targets:
            if has_manifests and not has_manifests[0]:
                notes.append(
                    "sin manifiestos en (%s): overlays omitidos"
                    % ", ".join(tried_manifests)
                )
            else:
                notes.append("sin sistemas PSP/N64 en manifiestos: overlays omitidos")
        for system, core, style in targets:
            src = paths.spkit_dir / style / "lcd.png"
            if not src.is_file():
                continue
            dest = (
                paths.catalogue
                / system
                / "overlay"
                / "base"
                / OVERLAY_DIM
                / (core + ".png")
            )
            _place_file(
                paths, dest, src.read_bytes(),
                created, created_dirs, backed_up, known, hashes, placed,
            )

    try:
        notes.extend(_install_pickles(
            paths, created, created_dirs, backed_up, known, hashes, placed, info
        ))
    except (OSError, UnicodeDecodeError) as exc:
        notes.append("Pickles omitido (%s)" % exc)

    try:
        info["pickles_hdmi"] = _install_pickles_hdmi(paths, notes)
    except OSError as exc:
        info["pickles_hdmi"] = True  # keeps the status asking for a repair
        notes.append("Pickles HDMI omitido (%s)" % exc)

    info["overlays"] = {
        "created": sorted(created),
        "created_dirs": created_dirs,
        "backed_up": backed_up,
        "placed": sorted(placed),
        "sha256": hashes,
    }
    return info, notes


def _restore_standalone(paths: Paths) -> None:
    old = _load_old_manifest(paths)

    try:
        _restore_script(paths.ext_ppsspp, paths.ext_ppsspp_backup)
    except (OSError, UnicodeDecodeError):
        raise

    _restore_ppsspp_ini(paths)
    _restore_ppsspp_frame(paths, old.get("ppsspp_native"))

    for section in ("pickles", "overlays"):
        _restore_section(paths, old.get(section))


def _restore_section(paths: Paths, ov: object) -> None:
    if not isinstance(ov, dict):
        return
    for item in ov.get("backed_up", []):
        if isinstance(item, dict) and "path" in item and "backup" in item:
            bk = paths.resolve(item["backup"])
            target = paths.resolve(item["path"])
            # No folder: that card is not in the console now
            if bk.is_file() and target.parent.is_dir():
                target.write_bytes(bk.read_bytes())
    for rel in ov.get("created", []):
        if isinstance(rel, str):
            try:
                paths.resolve(rel).unlink()
            except FileNotFoundError:
                pass
    for rel in reversed([x for x in ov.get("created_dirs", []) if isinstance(x, str)]):
        try:
            paths.resolve(rel).rmdir()
        except OSError:
            pass


def install(
    paths: Paths,
    payload_dir: Union[str, os.PathLike],
) -> Result:
    """Install overlay payload, back up launchers once, and insert hook blocks."""
    problem = screen_problem(paths)
    if problem:
        return Result(ok=False, message=problem)
    payload_root = Path(payload_dir)
    if not payload_root.is_dir():
        return Result(ok=False, message="Payload directory not found: %s" % payload_root)
    if not (payload_root / "hook.sh").is_file():
        return Result(ok=False, message="Payload is missing hook.sh")

    if not paths.lr_general.is_file():
        return Result(
            ok=False,
            message="Launcher script not found: %s" % paths.lr_general,
        )

    try:
        orig_bytes = paths.lr_general.read_bytes()
        orig_text = orig_bytes.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return Result(ok=False, message="Failed to read lr-general.sh: %s" % exc)

    clean_text = _remove_block(orig_text)
    if not _is_valid_lr_general(clean_text):
        return Result(ok=False, message=LR_GENERAL_UNEXPECTED_MSG)
    patched_text = _insert_block(clean_text)
    if patched_text is None:
        return Result(ok=False, message=LR_GENERAL_UNEXPECTED_MSG)

    notes: List[str] = []
    try:
        lr_mode = _file_mode(paths.lr_general)
        old_manifest = _load_old_manifest(paths)
        installed_files = _copy_payload(payload_root, paths.spkit_dir)
        if "profiles.tsv" not in installed_files:
            write_tsv(paths.profiles_tsv)
            installed_files.append("profiles.tsv")
            installed_files.sort()

        clean_bytes = (
            clean_text.encode("utf-8") if _has_block(orig_text) else orig_bytes
        )
        _update_script_backup(paths.lr_general_backup, clean_bytes, mode=lr_mode)

        _write_bytes_preserve_mode(
            paths.lr_general, patched_text.encode("utf-8"), mode=lr_mode
        )

        extra, notes = _install_standalone(paths, old_manifest)

        manifest_data = {
            "version": 2,
            "spkit_dir": DEVICE_SPKIT_DIR,
            "hook_target": DEVICE_LR_GENERAL,
            "backup": DEVICE_SPKIT_DIR + "/backup/lr-general.sh",
            "files": installed_files,
        }
        manifest_data.update(extra)
        manifest_json = json.dumps(manifest_data, indent=2, sort_keys=True) + "\n"
        paths.manifest.write_bytes(manifest_json.encode("utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        return Result(ok=False, message="Install failed: %s" % exc)

    msg = "SP Kit patch installed"
    if notes:
        msg += " (" + "; ".join(notes) + ")"
    return Result(ok=True, message=msg)


def forget_cores(paths: Paths, stems: List[str], ra_names: List[str]) -> None:
    """Take back the frame settings of cores that were uninstalled."""
    manifest = _load_old_manifest(paths)
    section = manifest.get("pickles")
    if isinstance(section, dict):
        for stem in stems:
            ini = paths.pickles_core_dir / (stem + ".ini")
            dev = _rel(paths, ini)
            backed = [x for x in section.get("backed_up", []) if isinstance(x, dict) and x.get("path") == dev]
            if dev not in section.get("created", []) and not backed:
                continue
            _restore_section(paths, {"created": [dev] if not backed else [], "backed_up": backed})
            for key in ("created", "placed"):
                section[key] = [x for x in section.get(key, []) if x != dev]
            section["backed_up"] = [x for x in section.get("backed_up", []) if x not in backed]
            if isinstance(section.get("originals"), dict):
                section["originals"].pop(dev, None)
        text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        paths.manifest.write_bytes(text.encode("utf-8"))
    for name in ra_names:
        folder = paths.ra_config / name
        for cfg in sorted(folder.glob("*.cfg")) if folder.is_dir() else []:
            if not cfg.is_symlink() and cfg.is_file() and _is_spkit_managed_cfg(cfg):
                cfg.unlink()
        try:
            folder.rmdir()
        except OSError:
            pass


def _is_spkit_managed_cfg(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            first = fh.readline()
    except OSError:
        return False
    return first.rstrip(b"\r\n") == _MANAGED_MARKER_BYTES


def _restore_ra_overrides(paths: Paths) -> None:
    """Delete SPKIT-managed *.cfg files under RA config dir and dirs emptied."""
    ra_cfg = paths.ra_config
    if not ra_cfg.is_dir():
        return

    touched_dirs = set()
    for dirpath, _dirnames, filenames in os.walk(str(ra_cfg), topdown=False):
        cur_dir = Path(dirpath)
        removed_here = False
        for filename in filenames:
            if not filename.endswith(".cfg"):
                continue
            cfg_path = cur_dir / filename
            if (
                not cfg_path.is_symlink()
                and cfg_path.is_file()
                and _is_spkit_managed_cfg(cfg_path)
            ):
                cfg_path.unlink()
                removed_here = True
        if removed_here:
            touched_dirs.add(cur_dir)

    for d in sorted(touched_dirs, key=lambda p: len(p.parts), reverse=True):
        cur = d
        while cur != ra_cfg and ra_cfg in cur.parents:
            try:
                cur.rmdir()
            except OSError:
                break
            cur = cur.parent


def restore(paths: Paths) -> Result:
    """Restore launchers, ini, overlays, RA overrides and remove SPKit directory."""
    try:
        _restore_script(paths.lr_general, paths.lr_general_backup)
        _restore_pickles_hdmi(paths)
        _restore_standalone(paths)
        _restore_ra_overrides(paths)

        if paths.spkit_dir.exists():
            shutil.rmtree(str(paths.spkit_dir))
    except (OSError, UnicodeDecodeError) as exc:
        return Result(ok=False, message="Restore failed: %s" % exc)

    return Result(ok=True, message="SP Kit patch restored")
