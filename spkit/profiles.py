"""System profiles, matching logic, and viewport math for muOS SP Kit.

Compatible with Python 3.8+ using stdlib only (runs on RG34XXSP device).
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple, Union
import unicodedata

VALID_LAYOUTS = ("side", "top", "none")

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class Profile:
    key: str
    aspect: Tuple[int, int]
    layout: str
    style: str
    keywords: Tuple[str, ...] = ()
    cores: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.layout not in VALID_LAYOUTS:
            raise ValueError("Invalid layout: %r" % (self.layout,))
        if len(self.aspect) != 2 or self.aspect[0] <= 0 or self.aspect[1] <= 0:
            raise ValueError("Invalid aspect: %r" % (self.aspect,))


def _normalize(text: str) -> str:
    """Fold accents, lowercase, and collapse non-alphanumeric runs to spaces."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    return _NON_ALNUM_RE.sub(" ", ascii_text.lower()).strip()


# Ordered from more specific to less specific; generic is always last.
_PROFILE_LIST: Tuple[Profile, ...] = (
    # Nintendo home consoles
    Profile(
        key="fds",
        aspect=(4, 3),
        layout="side",
        style="famicom",
        keywords=("famicom disk system", "fds"),
        cores=(),
    ),
    Profile(
        key="sfc",
        aspect=(4, 3),
        layout="side",
        style="sfc",
        keywords=("super famicom", "superfamicom", "sfc"),
        cores=(),
    ),
    Profile(
        key="famicom",
        aspect=(4, 3),
        layout="side",
        style="famicom",
        keywords=("famicom", "fc"),
        cores=(),
    ),
    Profile(
        key="snes",
        aspect=(4, 3),
        layout="side",
        style="snes",
        keywords=(
            "super nintendo entertainment system",
            "super nintendo",
            "supernintendo",
            "snes",
        ),
        cores=(
            "snes_pixeltether",
            "snes9x",
            "bsnes",
            "mesen-s",
            "mednafen_snes",
            "beetle_snes",
            "supafaust",
            "chimerasnes",
        ),
    ),
    Profile(
        key="nes",
        aspect=(4, 3),
        layout="side",
        style="nes",
        keywords=("nintendo entertainment system", "nes"),
        cores=("nes_pixeltether", "fceumm", "nestopia", "quicknes", "mesen"),
    ),
    Profile(
        key="n64",
        aspect=(4, 3),
        layout="side",
        style="n64",
        keywords=("nintendo 64", "nintendo64", "n64"),
        cores=(
            "n64vk_pixeltether",
            "n64gl_pixeltether",
            "n64_pixeltether",
            "mupen64plus_next",
            "mupen64plus_pirry",
            "mupen64plus",
            "parallel_n64",
        ),
    ),
    # Nintendo handhelds
    Profile(
        key="gba",
        aspect=(3, 2),
        layout="none",
        style="gba",
        keywords=("game boy advance", "gameboy advance", "gameboyadvance", "gba"),
        cores=("mgba", "gpsp", "vbam", "vba_next", "mednafen_gba", "beetle_gba"),
    ),
    Profile(
        key="gbc",
        aspect=(10, 9),
        layout="side",
        style="gbc",
        keywords=("game boy color", "gameboy color", "gameboycolor", "gbc"),
        cores=(),
    ),
    Profile(
        key="gb",
        aspect=(10, 9),
        layout="side",
        style="gb",
        keywords=("game boy", "gameboy", "gb"),
        cores=("gambatte", "sameboy", "gearboy", "tgbdual"),
    ),
    Profile(
        key="vb",
        aspect=(384, 224),
        layout="side",
        style="vb",
        keywords=("virtual boy", "virtualboy", "vb"),
        cores=("mednafen_vb", "beetle_vb"),
    ),
    Profile(
        key="pokemini",
        aspect=(3, 2),
        layout="side",
        style="pokemini",
        keywords=("pokemon mini", "pokemonmini", "pokemini", "poke mini"),
        cores=("pokemini",),
    ),
    # Sega
    Profile(
        key="sms",
        aspect=(4, 3),
        layout="side",
        style="sms",
        keywords=("sega master system", "master system", "mastersystem", "sms"),
        cores=("gearsystem", "smsplus"),
    ),
    Profile(
        key="gg",
        aspect=(10, 9),
        layout="side",
        style="gg",
        keywords=("sega game gear", "game gear", "gamegear", "gg", "sgg"),
        cores=(),
    ),
    Profile(
        key="megacd",
        aspect=(4, 3),
        layout="side",
        style="megacd",
        keywords=(
            "sega mega cd",
            "mega cd",
            "megacd",
            "sega cd",
            "segacd",
            "mcd",
            "scd",
        ),
        cores=(),
    ),
    Profile(
        key="32x",
        aspect=(4, 3),
        layout="side",
        style="32x",
        keywords=("sega 32x", "sega32x", "mega 32x", "32x"),
        cores=(),
    ),
    Profile(
        key="md",
        aspect=(4, 3),
        layout="side",
        style="md",
        keywords=(
            "sega mega drive",
            "mega drive",
            "megadrive",
            "sega genesis",
            "genesis",
            "md",
        ),
        cores=("genesis_plus_gx", "picodrive", "blastem"),
    ),
    Profile(
        key="saturn",
        aspect=(4, 3),
        layout="side",
        style="saturn",
        keywords=("sega saturn", "saturn"),
        cores=(
            "yabasanshiro",
            "yabause",
            "kronos",
            "mednafen_saturn",
            "beetle_saturn",
        ),
    ),
    Profile(
        key="dc",
        aspect=(4, 3),
        layout="side",
        style="dc",
        keywords=("sega dreamcast", "dreamcast", "dc"),
        cores=("flycast", "reicast"),
    ),
    Profile(
        key="sg1000",
        aspect=(4, 3),
        layout="side",
        style="sg1000",
        keywords=("sega sg 1000", "sg 1000", "sg1000"),
        cores=(),
    ),
    # NEC
    Profile(
        key="pcecd",
        aspect=(4, 3),
        layout="side",
        style="pcecd",
        keywords=(
            "pc engine cd",
            "pcengine cd",
            "pcenginecd",
            "pce cd",
            "pcecd",
            "turbografx cd",
            "turbografxcd",
            "tg cd",
            "tgcd",
        ),
        cores=(),
    ),
    Profile(
        key="sgfx",
        aspect=(4, 3),
        layout="side",
        style="sgfx",
        keywords=("pc engine supergrafx", "supergrafx", "super grafx", "sgfx"),
        cores=("mednafen_supergrafx", "beetle_supergrafx"),
    ),
    Profile(
        key="pce",
        aspect=(4, 3),
        layout="side",
        style="pce",
        keywords=(
            "pc engine",
            "pcengine",
            "pce",
            "turbografx 16",
            "turbografx16",
            "turbografx",
            "tg 16",
            "tg16",
        ),
        cores=("mednafen_pce", "beetle_pce"),
    ),
    Profile(
        key="pcfx",
        aspect=(4, 3),
        layout="side",
        style="pcfx",
        keywords=("pc fx", "pcfx"),
        cores=("mednafen_pcfx", "beetle_pcfx"),
    ),
    # SNK
    Profile(
        key="ngpc",
        aspect=(20, 19),
        layout="side",
        style="ngpc",
        keywords=("neo geo pocket color", "neogeo pocket color", "ngpc"),
        cores=(),
    ),
    Profile(
        key="ngp",
        aspect=(20, 19),
        layout="side",
        style="ngp",
        keywords=("neo geo pocket", "neogeo pocket", "ngp"),
        cores=("mednafen_ngp", "beetle_ngp", "race"),
    ),
    Profile(
        key="ngcd",
        aspect=(4, 3),
        layout="side",
        style="ngcd",
        keywords=("neo geo cd", "neogeo cd", "neogeocd", "ngcd", "neocd"),
        cores=("neocd",),
    ),
    Profile(
        key="neogeo",
        aspect=(4, 3),
        layout="side",
        style="neogeo",
        keywords=("neo geo", "neogeo"),
        cores=("neogeo_pixeltether",),
    ),
    # Bandai & Atari handhelds
    Profile(
        key="wsc",
        aspect=(14, 9),
        layout="side",
        style="wsc",
        keywords=("wonderswan color", "wonderswancolor", "wsc"),
        cores=(),
    ),
    Profile(
        key="ws",
        aspect=(14, 9),
        layout="side",
        style="ws",
        keywords=("wonderswan", "ws"),
        cores=("mednafen_wswan", "beetle_wswan"),
    ),
    Profile(
        key="lynx",
        aspect=(160, 102),
        layout="side",
        style="lynx",
        keywords=("atari lynx", "lynx"),
        cores=("handy", "mednafen_lynx", "beetle_lynx"),
    ),
    # Atari consoles & computer
    Profile(
        key="a2600",
        aspect=(4, 3),
        layout="side",
        style="a2600",
        keywords=("atari 2600", "atari2600", "2600", "a2600"),
        cores=("stella",),
    ),
    Profile(
        key="a5200",
        aspect=(4, 3),
        layout="side",
        style="a5200",
        keywords=("atari 5200", "atari5200", "5200", "a5200"),
        cores=("a5200", "atari800"),
    ),
    Profile(
        key="a7800",
        aspect=(4, 3),
        layout="side",
        style="a7800",
        keywords=("atari 7800", "atari7800", "7800", "a7800"),
        cores=("prosystem",),
    ),
    Profile(
        key="jaguar",
        aspect=(4, 3),
        layout="side",
        style="jaguar",
        keywords=("atari jaguar", "atarijaguar", "jaguar"),
        cores=("virtualjaguar",),
    ),
    Profile(
        key="atarist",
        aspect=(4, 3),
        layout="side",
        style="atarist",
        keywords=("atari st", "atarist"),
        cores=("hatari",),
    ),
    # Classic consoles
    Profile(
        key="coleco",
        aspect=(4, 3),
        layout="side",
        style="coleco",
        keywords=("colecovision", "coleco vision", "coleco"),
        cores=("gearcoleco",),
    ),
    Profile(
        key="intv",
        aspect=(4, 3),
        layout="side",
        style="intv",
        keywords=("intellivision", "intv"),
        cores=("freeintv",),
    ),
    Profile(
        key="odyssey2",
        aspect=(4, 3),
        layout="side",
        style="odyssey2",
        keywords=(
            "magnavox odyssey 2",
            "magnavox odyssey2",
            "odyssey 2",
            "odyssey2",
            "videopac",
        ),
        cores=("o2em",),
    ),
    # Home computers
    Profile(
        key="msx",
        aspect=(4, 3),
        layout="side",
        style="msx",
        keywords=("msx", "msx2", "msx 2"),
        cores=("bluemsx", "fmsx"),
    ),
    Profile(
        key="c64",
        aspect=(4, 3),
        layout="side",
        style="c64",
        keywords=("commodore 64", "commodore64", "c64"),
        cores=("vice_x64", "frodo"),
    ),
    Profile(
        key="amiga",
        aspect=(4, 3),
        layout="side",
        style="amiga",
        keywords=("commodore amiga", "amiga 500", "amiga 1200", "amiga cd32", "amiga"),
        cores=("puae", "uae4arm"),
    ),
    Profile(
        key="zx",
        aspect=(4, 3),
        layout="side",
        style="zx",
        keywords=("sinclair zx spectrum", "zx spectrum", "zxspectrum", "spectrum", "zxs"),
        cores=("fuse",),
    ),
    Profile(
        key="cpc",
        aspect=(4, 3),
        layout="side",
        style="cpc",
        keywords=("amstrad cpc", "amstradcpc", "cpc", "amstrad"),
        cores=("cap32", "crocods"),
    ),
    # Sony & 3DO
    Profile(
        key="psp",
        aspect=(16, 9),
        layout="top",
        style="psp",
        keywords=("playstation portable", "psp"),
        cores=("ppsspp",),
    ),
    Profile(
        key="psx",
        aspect=(4, 3),
        layout="side",
        style="psx",
        keywords=(
            "playstation",
            "play station",
            "psx",
            "ps1",
            "psone",
        ),
        cores=(
            "psxvk_pixeltether",
            "psxgl_pixeltether",
            "psx_pixeltether",
            "pcsx_rearmed",
            "mednafen_psx",
            "beetle_psx",
            "swanstation",
            "duckstation",
        ),
    ),
    Profile(
        key="3do",
        aspect=(4, 3),
        layout="side",
        style="3do",
        keywords=("3do interactive multiplayer", "panasonic 3do", "3do"),
        cores=("opera", "4do"),
    ),
    # Arcade, PC, Fantasy
    Profile(
        key="arcade",
        aspect=(4, 3),
        layout="side",
        style="arcade",
        keywords=(
            "capcom play system",
            "finalburn neo",
            "finalburn",
            "fbneo",
            "fba",
            "mame",
            "arcade",
            "cps1",
            "cps2",
            "cps3",
            "cps 1",
            "cps 2",
            "cps 3",
            "cps",
            "naomi",
            "atomiswave",
        ),
        cores=(
            "fbneo",
            "fbalpha",
            "mame2003_plus",
            "mame2003",
            "mame2000",
            "mame2010",
            "mame",
        ),
    ),
    Profile(
        key="dos",
        aspect=(4, 3),
        layout="side",
        style="dos",
        keywords=("ms dos", "msdos", "pc dos", "dos"),
        cores=("dosbox_pure", "dosbox_svn", "dosbox"),
    ),
    Profile(
        key="scummvm",
        aspect=(4, 3),
        layout="side",
        style="scummvm",
        keywords=("scummvm", "scumm"),
        cores=("scummvm",),
    ),
    Profile(
        key="pico8",
        aspect=(1, 1),
        layout="side",
        style="pico8",
        keywords=("pico 8", "pico8"),
        cores=("fake08", "retro8"),
    ),
    # Vertical (TATE + Vectrex)
    Profile(
        key="vertical",
        aspect=(3, 4),
        layout="side",
        style="vertical",
        keywords=("gce vectrex", "vectrex", "vertical", "tate"),
        cores=("vecx",),
    ),
    # Fallback
    Profile(
        key="generic",
        aspect=(4, 3),
        layout="side",
        style="generic",
        # not a PS1: keeps "playstation" from matching it
        keywords=("playstation 2", "play station 2", "ps2"),
        cores=(),
    ),
)

PROFILES: Dict[str, Profile] = {p.key: p for p in _PROFILE_LIST}

# Precomputed sorted lookup tables (longest/most specific first).
_KEYWORD_INDEX: List[Tuple[str, Profile]] = sorted(
    (
        (_normalize(kw), profile)
        for profile in _PROFILE_LIST
        for kw in profile.keywords
        if _normalize(kw)
    ),
    key=lambda item: len(item[0]),
    reverse=True,
)

_CORE_INDEX: List[Tuple[str, Profile]] = sorted(
    (
        (core.lower(), profile)
        for profile in _PROFILE_LIST
        for core in profile.cores
        if core
    ),
    key=lambda item: len(item[0]),
    reverse=True,
)


def _match_keywords(text: str) -> Optional[Profile]:
    norm = _normalize(text)
    if not norm:
        return None
    padded = " " + norm + " "
    for kw, profile in _KEYWORD_INDEX:
        if (" " + kw + " ") in padded:
            return profile
    return None


def _dir_segments(rom_path: str) -> List[str]:
    if not rom_path:
        return []
    parts = rom_path.replace("\\", "/").split("/")
    return [seg for seg in parts[:-1] if seg]


def _folder_candidates(dir_segs: List[str]) -> List[str]:
    if not dir_segs:
        return []
    candidates: List[str] = []
    roms_idx = -1
    for i, seg in enumerate(dir_segs):
        if seg.lower() == "roms":
            roms_idx = i
    if roms_idx != -1 and roms_idx + 1 < len(dir_segs):
        candidates.append(dir_segs[roms_idx + 1])
    last = dir_segs[-1]
    if last not in candidates:
        candidates.append(last)
    return candidates


def _match_core(core_file: str) -> Optional[Profile]:
    if not core_file:
        return None
    base = core_file.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if not base:
        return None
    for prefix, profile in _CORE_INDEX:
        if base.startswith(prefix):
            return profile
    return None


def profile_for(system_name: str, rom_path: str, core_file: str) -> Profile:
    """Resolve the display profile for a launched game.

    Priority:
    1. /Vertical/ or /TATE/ directory component in rom_path -> vertical.
    2. Longest whole-token keyword match on system_name.
    3. Longest whole-token keyword match on ROM folder name.
    4. Longest core filename prefix match on core_file.
    5. Fallback to generic (4:3).
    """
    dir_segs = _dir_segments(rom_path)
    for seg in dir_segs:
        if seg.lower() in ("vertical", "tate"):
            return PROFILES["vertical"]

    matched = _match_keywords(system_name)
    if matched is not None:
        return matched

    for folder in _folder_candidates(dir_segs):
        matched = _match_keywords(folder)
        if matched is not None:
            return matched

    matched = _match_core(core_file)
    if matched is not None:
        return matched

    return PROFILES["generic"]


def viewport(profile: Profile, out_w: int, out_h: int) -> Tuple[int, int, int, int]:
    """Compute (x, y, w, h) viewport for profile on an out_w x out_h display.

    - top: full width, h = round(W / a) at y = 0 when h < H; else side.
    - side / none: full height, w = round(H * a) centered horizontally;
      if w > W, fit full width and center vertically so viewport stays in bounds.
    """
    aw, ah = profile.aspect
    if profile.layout == "top":
        h = round(out_w * ah / aw)
        if h < out_h:
            return (0, 0, out_w, h)

    w = round(out_h * aw / ah)
    if w > out_w:
        h = round(out_w * ah / aw)
        y = (out_h - h) // 2
        return (0, y, out_w, h)
    x = (out_w - w) // 2
    return (x, 0, w, out_h)


def write_tsv(path: Union[str, os.PathLike]) -> None:
    """Write profiles TSV for the on-device launch hook (LF line endings)."""
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    lines: List[str] = []
    for p in _PROFILE_LIST:
        row = "\t".join(
            (
                p.key,
                str(p.aspect[0]),
                str(p.aspect[1]),
                p.layout,
                p.style,
                ",".join(p.keywords),
                ",".join(p.cores),
            )
        )
        lines.append(row)
    content = "\n".join(lines) + "\n"
    with target.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
