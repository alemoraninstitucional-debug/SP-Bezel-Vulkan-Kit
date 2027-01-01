"""ROM folder creator (fixed CFW tree) and muOS core assignment helper.

Compatible with Python 3.8+ using stdlib only (runs on RG34XXSP device).
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

from spkit.profiles import profile_for
from spkit.romtree import CFW_FOLDERS, VERTICAL_FOLDERS

DEFAULT_USER_CORE_JSON = "/run/muos/storage/info/manifest/core.json"
DEFAULT_BUNDLED_CORE_JSON = "/opt/muos/share/info/manifest/core.json"
DEFAULT_USER_CORE_DIR = "/run/muos/storage/info/manifest/core"
DEFAULT_BUNDLED_CORE_DIR = "/opt/muos/share/info/manifest/core"
DEFAULT_USER_ASSIGN_JSON = "/run/muos/storage/info/manifest/assign.json"
DEFAULT_BUNDLED_ASSIGN_JSON = "/opt/muos/share/info/manifest/assign.json"

DEFAULT_MANIFEST_DIRS = (
    DEFAULT_BUNDLED_CORE_DIR,
    DEFAULT_USER_CORE_DIR,
)
DEFAULT_ROM_MOUNT_FILE = "/opt/muos/device/config/storage/rom/mount"
# muOS before 2612 kept the device values here
LEGACY_ROM_MOUNT_FILE = "/run/muos/device/storage/rom/mount"
DEFAULT_SD2 = "/mnt/sdcard"
DEFAULT_SD1 = "/mnt/mmc"


@dataclass(frozen=True)
class AssignResult:
    """Outcome of auto-assigning ROM folders into muOS's assign.json."""

    assign_path: Optional[Path]
    backup_path: Optional[Path]
    assigned: Dict[str, str]
    already_assigned: List[str]
    ambiguous: Dict[str, List[str]]
    unmatched: List[str]
    needs_manual: List[str]
    error: Optional[str] = None


def _clean_folder_name(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    name = value.strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        return None
    return name


def _is_system_root(root: Union[str, os.PathLike]) -> bool:
    return os.fspath(root) in ("/", "\\")


def _resolve_path(
    root: Union[str, os.PathLike],
    raw: Union[str, os.PathLike],
) -> Path:
    p = Path(raw)
    if _is_system_root(root):
        return p
    root_path = Path(root)
    try:
        p.relative_to(root_path)
        return p
    except ValueError:
        pass
    return root_path / os.fspath(raw).lstrip("/\\")


def _format_tried(root: Union[str, os.PathLike], path: Path, raw: Optional[str] = None) -> str:
    if raw is not None and _is_system_root(root):
        return raw
    return os.fspath(path)


def _mount_from_path(path: Union[str, os.PathLike]) -> Path:
    p = Path(path)
    if p.name.lower() == "roms":
        return p.parent
    return p


def rom_mount_candidates(
    rom_mount_file: Union[str, os.PathLike] = DEFAULT_ROM_MOUNT_FILE,
) -> List[Union[str, os.PathLike]]:
    """Files to read the ROM mount from; the default path falls back to the old one."""
    if os.fspath(rom_mount_file) == DEFAULT_ROM_MOUNT_FILE:
        return [DEFAULT_ROM_MOUNT_FILE, LEGACY_ROM_MOUNT_FILE]
    return [rom_mount_file]


def _detect_rom_mount(
    root: Union[str, os.PathLike] = "/",
    rom_mount: Optional[Union[str, os.PathLike]] = None,
    rom_mount_file: Union[str, os.PathLike] = DEFAULT_ROM_MOUNT_FILE,
    sd2: Union[str, os.PathLike] = DEFAULT_SD2,
    sd1: Union[str, os.PathLike] = DEFAULT_SD1,
) -> Path:
    if rom_mount is not None:
        return _mount_from_path(_resolve_path(root, rom_mount))

    mount_text = ""
    for candidate in rom_mount_candidates(rom_mount_file):
        try:
            mount_text = _resolve_path(root, candidate).read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if mount_text:
            break

    if mount_text:
        cleaned = mount_text.rstrip("/\\")
        if cleaned:
            return _mount_from_path(_resolve_path(root, cleaned))

    sd2_path = _resolve_path(root, sd2)
    if (sd2_path / "ROMS").is_dir():
        return sd2_path
    return _resolve_path(root, sd1)


def _read_json_dict(json_file: Path) -> Optional[dict]:
    if not json_file.is_file():
        return None
    try:
        raw_text = json_file.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _parse_core_file(json_file: Path) -> Tuple[Dict[str, List[str]], Dict[str, dict]]:
    systems: Dict[str, List[str]] = {}
    entries: Dict[str, dict] = {}
    data = _read_json_dict(json_file)
    if data is None:
        return systems, entries
    if isinstance(data.get("friendly"), list) or isinstance(data.get("catalogue"), str):
        # muOS 2612+: the file is one system, named after its system key
        data = {json_file.stem: data}

    for system_name, entry in data.items():
        if not isinstance(system_name, str) or not isinstance(entry, dict):
            continue
        entries[system_name] = entry
        friendly_raw = entry.get("friendly")
        if not isinstance(friendly_raw, list):
            continue

        friendly: List[str] = []
        seen = set()
        for item in friendly_raw:
            cleaned = _clean_folder_name(item)
            if cleaned is not None and cleaned not in seen:
                seen.add(cleaned)
                friendly.append(cleaned)

        if friendly:
            systems[system_name] = friendly

    return systems, entries


def _parse_core_dir(dir_path: Path) -> Tuple[Dict[str, List[str]], Dict[str, dict]]:
    systems: Dict[str, List[str]] = {}
    entries: Dict[str, dict] = {}
    if not dir_path.is_dir():
        return systems, entries
    try:
        # muOS 2612+ keeps one file per system in namespace folders (core/Sony/x.json)
        json_files = sorted(dir_path.glob("*.json")) + sorted(dir_path.glob("*/*.json"))
    except OSError:
        return systems, entries

    for json_file in json_files:
        file_systems, file_entries = _parse_core_file(json_file)
        systems.update(file_systems)
        entries.update(file_entries)

    return systems, entries


def _parse_assign_file(json_file: Path) -> Dict[str, List[str]]:
    """Invert an assign.json mapping ({folder: system}) into {system: [folders]}."""
    data = _read_json_dict(json_file)
    if data is None:
        return {}

    systems: Dict[str, List[str]] = {}
    for folder_raw, system_raw in data.items():
        if not isinstance(folder_raw, str) or not isinstance(system_raw, str):
            continue
        folder = _clean_folder_name(folder_raw)
        system = system_raw.strip()
        if folder is None or not system or system in (".", ".."):
            continue
        bucket = systems.setdefault(system, [])
        if folder not in bucket:
            bucket.append(folder)

    return systems


def _mount_roots(
    *,
    root: Union[str, os.PathLike],
    rom_mount: Optional[Union[str, os.PathLike]],
    rom_mount_file: Union[str, os.PathLike],
    sd2: Union[str, os.PathLike],
    sd1: Union[str, os.PathLike],
) -> List[Path]:
    detected_mount = _detect_rom_mount(
        root=root,
        rom_mount=rom_mount,
        rom_mount_file=rom_mount_file,
        sd2=sd2,
        sd1=sd1,
    )
    roots: List[Path] = [detected_mount]
    sd1_path = _resolve_path(root, sd1)
    if sd1_path not in roots:
        roots.append(sd1_path)
    return roots


def _assign_candidates(
    *,
    root: Union[str, os.PathLike],
    mount_roots: Sequence[Path],
) -> List[Tuple[Path, Optional[str]]]:
    candidates: List[Tuple[Path, Optional[str]]] = [
        (_resolve_path(root, DEFAULT_USER_ASSIGN_JSON), DEFAULT_USER_ASSIGN_JSON),
        (_resolve_path(root, DEFAULT_BUNDLED_ASSIGN_JSON), DEFAULT_BUNDLED_ASSIGN_JSON),
    ]
    for mount in mount_roots:
        candidates.append(
            (mount / "MUOS" / "info" / "manifest" / "assign.json", None)
        )
    return candidates


def _load_default_systems(
    *,
    root: Union[str, os.PathLike],
    rom_mount: Optional[Union[str, os.PathLike]],
    rom_mount_file: Union[str, os.PathLike],
    sd2: Union[str, os.PathLike],
    sd1: Union[str, os.PathLike],
    tried_out: List[str],
    entries_out: Optional[Dict[str, dict]],
) -> Dict[str, List[str]]:
    mount_roots = _mount_roots(
        root=root,
        rom_mount=rom_mount,
        rom_mount_file=rom_mount_file,
        sd2=sd2,
        sd1=sd1,
    )

    # 1. User core.json (muOS 2606+), then bundled core.json
    for raw_core in (DEFAULT_USER_CORE_JSON, DEFAULT_BUNDLED_CORE_JSON):
        core_path = _resolve_path(root, raw_core)
        tried_out.append(_format_tried(root, core_path, raw_core))
        systems, entries = _parse_core_file(core_path)
        if systems:
            if entries_out is not None:
                entries_out.update(entries)
            return systems

    # 2. Legacy core/ directories (bundled first, user overrides bundled)
    user_dir = _resolve_path(root, DEFAULT_USER_CORE_DIR)
    bundled_dir = _resolve_path(root, DEFAULT_BUNDLED_CORE_DIR)
    tried_out.append(_format_tried(root, user_dir, DEFAULT_USER_CORE_DIR))
    tried_out.append(_format_tried(root, bundled_dir, DEFAULT_BUNDLED_CORE_DIR))
    dir_systems: Dict[str, List[str]] = {}
    dir_entries: Dict[str, dict] = {}
    for d in (bundled_dir, user_dir):
        s, e = _parse_core_dir(d)
        dir_systems.update(s)
        dir_entries.update(e)
    if dir_systems:
        if entries_out is not None:
            entries_out.update(dir_entries)
        return dir_systems

    # 3. <rom mount>/MUOS/info/manifest/core.json (and SD1 if distinct)
    for mount in mount_roots:
        mount_core = mount / "MUOS" / "info" / "manifest" / "core.json"
        tried_out.append(_format_tried(root, mount_core))
        systems, entries = _parse_core_file(mount_core)
        if systems:
            if entries_out is not None:
                entries_out.update(entries)
            return systems

    # 4. Fallback: invert assign.json at the same locations
    assign_candidates = _assign_candidates(root=root, mount_roots=mount_roots)

    for assign_path, raw_assign in assign_candidates:
        tried_out.append(_format_tried(root, assign_path, raw_assign))
        systems = _parse_assign_file(assign_path)
        if systems:
            return systems

    return {}


def load_systems(
    manifest_dirs: Optional[Sequence[Union[str, os.PathLike]]] = None,
    *,
    root: Union[str, os.PathLike] = "/",
    rom_mount: Optional[Union[str, os.PathLike]] = None,
    rom_mount_file: Union[str, os.PathLike] = DEFAULT_ROM_MOUNT_FILE,
    sd2: Union[str, os.PathLike] = DEFAULT_SD2,
    sd1: Union[str, os.PathLike] = DEFAULT_SD1,
    tried: Optional[List[str]] = None,
    raw_entries: Optional[Dict[str, dict]] = None,
) -> Dict[str, List[str]]:
    """Load system -> friendly folder names from muOS manifests.

    Accepts files (``core.json`` or ``assign.json``) and directories (legacy
    ``core/*.json``). When ``manifest_dirs`` is ``None``, searches the muOS
    default locations in order:
      1. ``/run/muos/storage/info/manifest/core.json`` (user)
      2. ``/opt/muos/share/info/manifest/core.json`` (bundled)
      3. legacy ``core/`` directories (user overriding bundled)
      4. ``<rom mount>/MUOS/info/manifest/core.json``
      5. ``assign.json`` at the same locations (inverted: system -> folders)

    When explicit ``manifest_dirs`` are passed, core sources are merged in order
    (later overrides earlier); if none yield core entries, any ``assign.json``
    files in the list are inverted as fallback. If ``tried`` is provided, every
    path checked is appended to it.
    """
    tried_paths: List[str] = []
    if manifest_dirs is None:
        systems = _load_default_systems(
            root=root,
            rom_mount=rom_mount,
            rom_mount_file=rom_mount_file,
            sd2=sd2,
            sd1=sd1,
            tried_out=tried_paths,
            entries_out=raw_entries,
        )
        if tried is not None:
            tried.extend(tried_paths)
        return systems

    systems: Dict[str, List[str]] = {}
    entries: Dict[str, dict] = {}
    resolved_paths: List[Path] = []
    for raw_source in manifest_dirs:
        tried_paths.append(os.fspath(raw_source))
        source_path = Path(raw_source)
        resolved_paths.append(source_path)
        if source_path.is_dir():
            s, e = _parse_core_dir(source_path)
        elif source_path.is_file():
            s, e = _parse_core_file(source_path)
        else:
            continue
        systems.update(s)
        entries.update(e)

    if systems:
        if raw_entries is not None:
            raw_entries.update(entries)
        if tried is not None:
            tried.extend(tried_paths)
        return systems

    # Fallback: invert assign.json files in the explicit path list
    for source_path in resolved_paths:
        if source_path.is_file():
            systems.update(_parse_assign_file(source_path))

    if tried is not None:
        tried.extend(tried_paths)
    return systems


def pick_roms_root(
    sd2: Union[str, os.PathLike] = DEFAULT_SD2,
    sd1: Union[str, os.PathLike] = DEFAULT_SD1,
) -> str:
    """Return SD2's ROMS path if SD2 is mounted with a ROMS dir, else SD1's."""
    sd2_roms = os.path.join(os.fspath(sd2), "ROMS")
    if os.path.isdir(sd2_roms):
        return sd2_roms
    return os.path.join(os.fspath(sd1), "ROMS")


def _has_subdir_ci(parent: str, target_lower: str) -> bool:
    try:
        with os.scandir(parent) as entries:
            for entry in entries:
                if entry.is_dir() and entry.name.lower() == target_lower:
                    return True
    except OSError:
        return False
    return False


def _scan_existing_dirs(roms_root: str) -> Dict[str, str]:
    existing: Dict[str, str] = {}
    try:
        with os.scandir(roms_root) as entries:
            for entry in entries:
                if entry.is_dir():
                    existing[entry.name.lower()] = entry.name
    except OSError:
        return {}
    return existing


def create_rom_folders(
    roms_root: Union[str, os.PathLike],
    folders: Optional[Sequence[Tuple[str, str]]] = None,
) -> List[str]:
    """Create missing CFW ROM folders under roms_root.

    Uses ``CFW_FOLDERS`` by default. Skips creating any folder when an existing
    directory matches its name case-insensitively (never deletes or renames).
    Ensures a ``Vertical`` subfolder exists inside arcade, fbneo, mame, wswan,
    wswanc, and lynx folders.

    Returns the list of newly created relative folder paths.
    """
    root = os.fspath(roms_root)
    os.makedirs(root, exist_ok=True)

    existing_dirs = _scan_existing_dirs(root)
    folder_list = CFW_FOLDERS if folders is None else folders

    created: List[str] = []
    for folder_name, _profile_key in folder_list:
        cleaned = _clean_folder_name(folder_name)
        if cleaned is None:
            continue

        key = cleaned.lower()
        if key in existing_dirs:
            target_folder = existing_dirs[key]
        else:
            os.makedirs(os.path.join(root, cleaned), exist_ok=True)
            existing_dirs[key] = cleaned
            created.append(cleaned)
            target_folder = cleaned

        if key in VERTICAL_FOLDERS:
            target_path = os.path.join(root, target_folder)
            if not _has_subdir_ci(target_path, "vertical"):
                os.makedirs(os.path.join(target_path, "Vertical"), exist_ok=True)
                created.append(target_folder + "/Vertical")

    return created


def find_assign_json(
    *,
    root: Union[str, os.PathLike] = "/",
    rom_mount: Optional[Union[str, os.PathLike]] = None,
    rom_mount_file: Union[str, os.PathLike] = DEFAULT_ROM_MOUNT_FILE,
    sd2: Union[str, os.PathLike] = DEFAULT_SD2,
    sd1: Union[str, os.PathLike] = DEFAULT_SD1,
    tried: Optional[List[str]] = None,
) -> Optional[Path]:
    """Locate muOS's assign.json using the same fallback roots as load_systems.

    Prefers the first existing assign.json file; if none exist yet, falls back
    to the first candidate whose manifest directory already exists.
    """
    mount_roots = _mount_roots(
        root=root,
        rom_mount=rom_mount,
        rom_mount_file=rom_mount_file,
        sd2=sd2,
        sd1=sd1,
    )
    candidates = _assign_candidates(root=root, mount_roots=mount_roots)
    if tried is not None:
        for assign_path, raw_assign in candidates:
            tried.append(_format_tried(root, assign_path, raw_assign))

    for assign_path, _raw in candidates:
        if assign_path.is_file():
            return assign_path

    for assign_path, _raw in candidates:
        if assign_path.parent.is_dir():
            return assign_path

    return None


def auto_assign_cores(
    roms_root: Union[str, os.PathLike],
    systems: Mapping[str, Sequence[str]],
    *,
    assign_path: Optional[Union[str, os.PathLike]] = None,
    backup_dir: Optional[Union[str, os.PathLike]] = None,
    folders: Optional[Sequence[Tuple[str, str]]] = None,
    root: Union[str, os.PathLike] = "/",
    rom_mount: Optional[Union[str, os.PathLike]] = None,
    rom_mount_file: Union[str, os.PathLike] = DEFAULT_ROM_MOUNT_FILE,
    sd2: Union[str, os.PathLike] = DEFAULT_SD2,
    sd1: Union[str, os.PathLike] = DEFAULT_SD1,
) -> AssignResult:
    """Auto-assign ROM folders missing from assign.json using unique profile matches.

    For every created or existing folder in ``folders`` (default ``CFW_FOLDERS``)
    whose actual on-disk name is not already a key in muOS's ``assign.json``,
    adds ``folder -> system`` when exactly one muOS system from ``systems``
    maps to the same non-generic profile key via ``profile_for(system, "", "")``.

    Backs up ``assign.json`` once into ``backup_dir`` before the first write.
    Ambiguous (2+ matching systems) or unmatched folders are skipped and reported.
    """
    folder_list = CFW_FOLDERS if folders is None else folders
    existing_dirs = _scan_existing_dirs(os.fspath(roms_root))

    if assign_path is not None:
        assign_file: Optional[Path] = Path(assign_path)
    else:
        assign_file = find_assign_json(
            root=root,
            rom_mount=rom_mount,
            rom_mount_file=rom_mount_file,
            sd2=sd2,
            sd1=sd1,
        )

    assign_data: Dict[str, object] = {}
    orig_bytes: Optional[bytes] = None
    existed = False
    if assign_file is not None and assign_file.is_file():
        existed = True
        try:
            orig_bytes = assign_file.read_bytes()
            parsed = json.loads(orig_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            return AssignResult(
                assign_path=assign_file,
                backup_path=None,
                assigned={},
                already_assigned=[],
                ambiguous={},
                unmatched=[],
                needs_manual=[],
                error="No se pudo leer assign.json: %s" % exc,
            )
        if not isinstance(parsed, dict):
            return AssignResult(
                assign_path=assign_file,
                backup_path=None,
                assigned={},
                already_assigned=[],
                ambiguous={},
                unmatched=[],
                needs_manual=[],
                error="assign.json no contiene un objeto JSON",
            )
        assign_data = dict(parsed)

    # Index muOS systems by non-generic profile key
    profile_to_systems: Dict[str, List[str]] = {}
    for system_name in systems.keys():
        if not isinstance(system_name, str) or not system_name.strip():
            continue
        prof_key = profile_for(system_name, "", "").key
        if prof_key == "generic":
            continue
        bucket = profile_to_systems.setdefault(prof_key, [])
        if system_name not in bucket:
            bucket.append(system_name)

    assigned: Dict[str, str] = {}
    already_assigned: List[str] = []
    ambiguous: Dict[str, List[str]] = {}
    unmatched: List[str] = []
    needs_manual: List[str] = []

    for folder_name, profile_key in folder_list:
        cleaned = _clean_folder_name(folder_name)
        if cleaned is None:
            continue
        actual_folder = existing_dirs.get(cleaned.lower())
        if actual_folder is None:
            continue

        if actual_folder in assign_data:
            already_assigned.append(actual_folder)
            continue

        if profile_key == "generic":
            matches: List[str] = []
        else:
            matches = profile_to_systems.get(profile_key, [])

        if len(matches) == 1 and assign_file is not None:
            system_name = matches[0]
            assign_data[actual_folder] = system_name
            assigned[actual_folder] = system_name
        elif len(matches) > 1:
            ambiguous[actual_folder] = sorted(matches)
            needs_manual.append(actual_folder)
        else:
            unmatched.append(actual_folder)
            needs_manual.append(actual_folder)

    written_backup: Optional[Path] = None
    if assigned and assign_file is not None:
        try:
            if backup_dir is not None and existed and orig_bytes is not None:
                bk_file = Path(backup_dir) / "assign.json.bak"
                if not bk_file.exists():
                    bk_file.parent.mkdir(parents=True, exist_ok=True)
                    bk_file.write_bytes(orig_bytes)
                written_backup = bk_file

            assign_file.parent.mkdir(parents=True, exist_ok=True)
            serialized = (
                json.dumps(assign_data, indent=2, sort_keys=True, ensure_ascii=False)
                + "\n"
            )
            assign_file.write_bytes(serialized.encode("utf-8"))
        except OSError as exc:
            return AssignResult(
                assign_path=assign_file,
                backup_path=written_backup,
                assigned={},
                already_assigned=already_assigned,
                ambiguous=ambiguous,
                unmatched=unmatched,
                needs_manual=needs_manual,
                error="No se pudo escribir assign.json: %s" % exc,
            )

    return AssignResult(
        assign_path=assign_file,
        backup_path=written_backup,
        assigned=assigned,
        already_assigned=already_assigned,
        ambiguous=ambiguous,
        unmatched=unmatched,
        needs_manual=needs_manual,
        error=None,
    )
