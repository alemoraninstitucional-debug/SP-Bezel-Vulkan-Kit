"""Procedural hardware-evocative overlay generator for muOS SP Kit (PC-only).

Consumes ``spkit.profiles.PROFILES`` and ``spkit.profiles.viewport`` and renders
RGBA overlay PNGs + RetroArch ``.cfg`` files for both the RG34XXSP 720x480 panel
(``lcd``) and 1280x720 HDMI output (``hdmi``), plus preview contact sheets.

Renders authentic procedural hardware frames, screen lenses, console bezels,
system wordmarks, and brand emblems for private use.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
from pathlib import Path
import random
import sys
from typing import Dict, List, Optional, Sequence, Tuple, Union

# Allow running directly as ``python tools/make_overlays.py build`` from repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from spkit.profiles import PROFILES, Profile, viewport

RGB = Tuple[int, int, int]
RGBA = Tuple[int, int, int, int]

CANVASES: Dict[str, Tuple[int, int]] = {
    "lcd": (720, 480),
    "hdmi": (1280, 720),
}
# Pickles over HDMI at 576p. RetroArch keeps using hdmi.png, so no .cfg.
PICKLES_576 = ("hdmi576", (720, 576))


def pickles_viewport(profile: Profile, out_w: int, out_h: int) -> Tuple[int, int, int, int]:
    """Pickles always centers the picture, also for "top" systems (PSP)."""
    if profile.layout == "top":
        profile = replace(profile, layout="side")
    return viewport(profile, out_w, out_h)


@dataclass(frozen=True)
class StyleSpec:
    shell: RGB
    shell_dark: RGB
    bezel: RGB
    accent: RGB
    accent2: Optional[RGB] = None
    controls: str = "dpad_ab"
    dpad_style: str = "cross"
    dpad_color: RGB = (38, 40, 46)
    buttons: Tuple[RGB, ...] = ()
    button_rim: Optional[RGB] = None
    button_dots: Tuple[RGB, ...] = ()
    grille: str = "none"
    surface: str = "matte"
    led: Optional[RGB] = None
    led2: Optional[RGB] = None
    stripes: Tuple[RGB, ...] = ()
    stripe_mode: str = "none"
    key_palette: Tuple[RGB, ...] = ()
    extra: str = "none"


# Data-driven hardware style definitions for every distinct style in PROFILES.
STYLES: Dict[str, StyleSpec] = {
    # --- Nintendo home consoles ---
    "nes": StyleSpec(
        shell=(206, 205, 200),
        shell_dark=(86, 88, 94),
        bezel=(24, 25, 29),
        accent=(208, 34, 38),
        accent2=(30, 31, 35),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(30, 31, 35),
        buttons=((208, 34, 38), (208, 34, 38)),
        button_rim=(212, 211, 206),
        grille="vents",
        surface="matte",
        led=(236, 44, 38),
        extra="nes_black_bar",
    ),
    "famicom": StyleSpec(
        shell=(232, 226, 210),
        shell_dark=(124, 26, 42),
        bezel=(42, 18, 24),
        accent=(198, 158, 72),
        accent2=(124, 26, 42),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(28, 26, 28),
        buttons=((34, 30, 32), (34, 30, 32)),
        button_rim=(204, 166, 80),
        grille="vents",
        surface="matte",
        led=(230, 48, 36),
        stripes=((124, 26, 42), (198, 158, 72)),
        stripe_mode="vertical_bar",
        extra="famicom_gold",
    ),
    "snes": StyleSpec(
        shell=(196, 198, 204),
        shell_dark=(128, 131, 140),
        bezel=(42, 44, 52),
        accent=(96, 88, 152),
        accent2=(146, 148, 156),
        controls="dpad_abxy",
        dpad_style="cross",
        dpad_color=(64, 67, 74),
        # Top(X)=Blue, Left(Y)=Green, Right(A)=Red, Bottom(B)=Yellow
        buttons=((34, 96, 198), (36, 150, 76), (210, 44, 44), (228, 182, 26)),
        button_rim=(156, 158, 166),
        grille="none",
        surface="matte",
        led=(230, 46, 42),
        extra="snes_pills",
    ),
    "sfc": StyleSpec(
        shell=(212, 210, 205),
        shell_dark=(136, 138, 144),
        bezel=(46, 48, 54),
        accent=(212, 46, 46),
        accent2=(34, 102, 200),
        controls="dpad_abxy",
        dpad_style="cross",
        dpad_color=(68, 70, 76),
        buttons=((34, 96, 198), (36, 150, 76), (210, 44, 44), (228, 182, 26)),
        button_rim=(168, 168, 172),
        grille="none",
        surface="matte",
        led=(230, 46, 42),
        stripes=((210, 44, 44), (228, 182, 26), (36, 150, 76), (34, 96, 198)),
        stripe_mode="rainbow_strip",
        extra="snes_pills",
    ),
    "n64": StyleSpec(
        shell=(58, 60, 68),
        shell_dark=(38, 40, 46),
        bezel=(22, 23, 28),
        accent=(34, 108, 216),
        accent2=(234, 192, 28),
        controls="n64_pad",
        dpad_style="cross",
        dpad_color=(78, 82, 92),
        # A=Blue, B=Green, C=Yellow, Start=Red
        buttons=((34, 108, 216), (38, 164, 84), (234, 192, 28), (216, 42, 42)),
        button_rim=(44, 46, 54),
        grille="vents",
        surface="matte",
        led=(236, 46, 42),
        extra="n64_cbtns",
    ),
    # --- Nintendo handhelds ---
    "gb": StyleSpec(
        shell=(201, 197, 188),
        shell_dark=(158, 154, 145),
        bezel=(91, 94, 115),
        accent=(142, 32, 84),
        accent2=(41, 52, 114),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(30, 31, 36),
        buttons=((154, 32, 88), (154, 32, 88)),
        button_rim=(178, 174, 165),
        grille="slots",
        surface="matte",
        led=(238, 36, 30),
        stripes=((142, 32, 84), (41, 52, 114)),
        stripe_mode="lens_dual",
        extra="gb_capsule",
    ),
    "gbc": StyleSpec(
        shell=(24, 140, 148),
        shell_dark=(16, 102, 110),
        bezel=(35, 38, 45),
        accent=(188, 46, 98),
        accent2=(232, 192, 38),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(38, 41, 48),
        buttons=((42, 45, 52), (42, 45, 52)),
        button_rim=(18, 112, 120),
        grille="dots",
        surface="matte",
        led=(242, 38, 32),
        extra="gb_capsule",
    ),
    "gba": StyleSpec(
        shell=(79, 69, 158),
        shell_dark=(56, 48, 122),
        bezel=(22, 24, 30),
        accent=(176, 180, 192),
        accent2=(116, 106, 190),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(168, 172, 184),
        buttons=((168, 172, 184), (168, 172, 184)),
        button_rim=(62, 54, 128),
        grille="dots",
        surface="matte",
        led=(56, 218, 92),
        extra="gb_capsule",
    ),
    "vb": StyleSpec(
        shell=(200, 29, 37),
        shell_dark=(130, 18, 24),
        bezel=(20, 19, 23),
        accent=(240, 36, 36),
        accent2=(38, 38, 44),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(36, 36, 42),
        buttons=((46, 46, 52), (46, 46, 52)),
        button_rim=(28, 26, 30),
        grille="vents",
        surface="matte",
        led=(255, 34, 34),
        extra="vb_visor",
    ),
    "pokemini": StyleSpec(
        shell=(59, 147, 216),
        shell_dark=(38, 108, 172),
        bezel=(28, 32, 41),
        accent=(242, 200, 42),
        accent2=(230, 82, 92),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(242, 200, 42),
        buttons=((242, 200, 42), (242, 200, 42)),
        button_rim=(48, 120, 184),
        grille="dots",
        surface="glossy",
        led=(62, 218, 96),
    ),
    # --- Sega consoles & handhelds ---
    "sg1000": StyleSpec(
        shell=(214, 205, 186),
        shell_dark=(48, 42, 38),
        bezel=(32, 28, 26),
        accent=(202, 42, 36),
        accent2=(72, 64, 58),
        controls="dpad_ab",
        dpad_style="disc",
        dpad_color=(42, 38, 36),
        buttons=((202, 42, 36), (202, 42, 36)),
        button_rim=(62, 56, 52),
        grille="vents",
        surface="matte",
        led=(236, 50, 38),
        stripes=((202, 42, 36), (48, 42, 38)),
        stripe_mode="horiz_band",
    ),
    "sms": StyleSpec(
        shell=(32, 34, 40),
        shell_dark=(22, 23, 28),
        bezel=(18, 19, 23),
        accent=(206, 32, 40),
        accent2=(156, 160, 168),
        controls="dpad_ab",
        dpad_style="disc",
        dpad_color=(54, 56, 64),
        buttons=((58, 60, 68), (58, 60, 68)),
        button_rim=(160, 164, 174),
        grille="none",
        surface="grid",
        led=(236, 44, 44),
        stripes=((206, 32, 40), (168, 172, 180)),
        stripe_mode="vertical_bar",
    ),
    "gg": StyleSpec(
        shell=(30, 32, 38),
        shell_dark=(20, 22, 26),
        bezel=(15, 17, 21),
        accent=(42, 122, 206),
        accent2=(212, 44, 44),
        controls="dpad_ab",
        dpad_style="disc",
        dpad_color=(32, 34, 40),
        buttons=((58, 62, 70), (58, 62, 70)),
        button_rim=(30, 32, 38),
        grille="slots",
        surface="matte",
        led=(238, 42, 36),
        stripes=((212, 44, 44), (38, 158, 78), (38, 108, 204)),
        stripe_mode="rgb_pips",
    ),
    "md": StyleSpec(
        shell=(30, 31, 36),
        shell_dark=(20, 21, 25),
        bezel=(16, 17, 21),
        accent=(198, 32, 42),
        accent2=(142, 146, 156),
        controls="dpad_3btn",
        dpad_style="disc",
        dpad_color=(48, 50, 58),
        buttons=((56, 58, 66), (56, 58, 66), (56, 58, 66)),
        button_rim=(126, 130, 140),
        grille="none",
        surface="glossy",
        led=(236, 40, 42),
        stripes=((198, 32, 42), (148, 152, 162)),
        stripe_mode="horiz_band",
        extra="md_pod",
    ),
    "megacd": StyleSpec(
        shell=(32, 35, 44),
        shell_dark=(22, 24, 31),
        bezel=(16, 18, 24),
        accent=(40, 102, 194),
        accent2=(164, 170, 182),
        controls="dpad_3btn",
        dpad_style="disc",
        dpad_color=(52, 55, 64),
        buttons=((58, 62, 72), (58, 62, 72), (58, 62, 72)),
        button_rim=(126, 134, 150),
        grille="none",
        surface="glossy",
        led=(48, 212, 96),
        led2=(236, 52, 44),
        stripes=((40, 102, 194), (170, 176, 188)),
        stripe_mode="vertical_bar",
        extra="md_pod",
    ),
    "32x": StyleSpec(
        shell=(38, 40, 46),
        shell_dark=(24, 26, 31),
        bezel=(18, 19, 24),
        accent=(222, 166, 30),
        accent2=(204, 34, 42),
        controls="dpad_6btn",
        dpad_style="disc",
        dpad_color=(54, 56, 64),
        buttons=((60, 62, 70),) * 6,
        button_rim=(120, 124, 134),
        grille="vents",
        surface="ribbed",
        led=(238, 46, 40),
        stripes=((222, 166, 30), (204, 34, 42)),
        stripe_mode="horiz_band",
    ),
    "saturn": StyleSpec(
        shell=(38, 42, 54),
        shell_dark=(25, 28, 38),
        bezel=(18, 20, 28),
        accent=(46, 104, 204),
        accent2=(120, 132, 154),
        controls="dpad_6btn",
        dpad_style="disc",
        dpad_color=(60, 64, 78),
        buttons=((66, 70, 84), (66, 70, 84), (66, 70, 84), (56, 60, 74), (56, 60, 74), (56, 60, 74)),
        button_rim=(46, 104, 204),
        grille="vents",
        surface="matte",
        led=(56, 212, 92),
        stripes=((46, 104, 204), (96, 110, 136)),
        stripe_mode="horiz_band",
    ),
    "dc": StyleSpec(
        shell=(226, 228, 232),
        shell_dark=(182, 186, 194),
        bezel=(48, 52, 60),
        accent=(234, 92, 32),
        accent2=(142, 150, 166),
        controls="dpad_abxy",
        dpad_style="cross",
        dpad_color=(162, 166, 174),
        # Top(Y)=Green, Left(X)=Yellow, Right(B)=Blue, Bottom(A)=Red
        buttons=((42, 160, 84), (232, 186, 28), (36, 106, 206), (214, 46, 46)),
        button_rim=(196, 200, 208),
        grille="none",
        surface="matte",
        led=(240, 96, 34),
        extra="dc_vmu",
    ),
    # --- NEC consoles ---
    "pce": StyleSpec(
        shell=(232, 230, 222),
        shell_dark=(186, 184, 176),
        bezel=(42, 43, 48),
        accent=(214, 58, 36),
        accent2=(72, 74, 80),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(42, 44, 50),
        buttons=((214, 58, 36), (214, 58, 36)),
        button_rim=(198, 196, 188),
        grille="none",
        surface="matte",
        led=(236, 62, 38),
        extra="pce_turbo",
    ),
    "pcecd": StyleSpec(
        shell=(42, 44, 52),
        shell_dark=(28, 30, 36),
        bezel=(18, 20, 25),
        accent=(34, 164, 168),
        accent2=(216, 74, 38),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(60, 64, 74),
        buttons=((216, 74, 38), (216, 74, 38)),
        button_rim=(34, 164, 168),
        grille="none",
        surface="matte",
        led=(54, 214, 104),
        stripes=((34, 164, 168), (216, 74, 38)),
        stripe_mode="vertical_bar",
        extra="pce_turbo",
    ),
    "sgfx": StyleSpec(
        shell=(36, 38, 44),
        shell_dark=(22, 24, 29),
        bezel=(18, 19, 24),
        accent=(224, 62, 36),
        accent2=(146, 150, 160),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(56, 58, 66),
        buttons=((224, 62, 36), (224, 62, 36)),
        button_rim=(120, 124, 134),
        grille="vents",
        surface="ribbed",
        led=(240, 68, 38),
        extra="pce_turbo",
    ),
    "pcfx": StyleSpec(
        shell=(218, 214, 204),
        shell_dark=(76, 80, 92),
        bezel=(36, 38, 46),
        accent=(202, 42, 48),
        accent2=(42, 98, 186),
        controls="dpad_6btn",
        dpad_style="cross",
        dpad_color=(68, 72, 82),
        buttons=((88, 92, 102),) * 6,
        button_rim=(168, 166, 158),
        grille="vents",
        surface="matte",
        led=(56, 210, 96),
        stripes=((202, 42, 48), (42, 98, 186)),
        stripe_mode="horiz_band",
    ),
    # --- SNK consoles & handhelds ---
    "neogeo": StyleSpec(
        shell=(24, 25, 30),
        shell_dark=(15, 16, 20),
        bezel=(14, 15, 18),
        accent=(212, 174, 58),
        accent2=(186, 40, 42),
        controls="stick_4btn",
        dpad_style="stick_ball",
        dpad_color=(42, 44, 52),
        # Neo Geo 4-color arc: Red, Yellow, Green, Blue
        buttons=((216, 42, 42), (232, 186, 28), (38, 162, 74), (36, 106, 208)),
        button_rim=(212, 174, 58),
        grille="none",
        surface="glossy",
        led=(238, 44, 40),
        stripes=((212, 174, 58), (156, 126, 42)),
        stripe_mode="vertical_bar",
    ),
    "ngcd": StyleSpec(
        shell=(34, 36, 42),
        shell_dark=(22, 24, 29),
        bezel=(16, 18, 22),
        accent=(172, 178, 190),
        accent2=(204, 164, 54),
        controls="stick_4btn",
        dpad_style="stick_oct",
        dpad_color=(52, 55, 64),
        buttons=((216, 42, 42), (232, 186, 28), (38, 162, 74), (36, 106, 208)),
        button_rim=(156, 162, 174),
        grille="none",
        surface="matte",
        led=(58, 214, 96),
        stripes=((172, 178, 190), (204, 164, 54)),
        stripe_mode="horiz_band",
    ),
    "ngp": StyleSpec(
        shell=(194, 199, 208),
        shell_dark=(142, 146, 156),
        bezel=(36, 39, 46),
        accent=(62, 66, 76),
        accent2=(206, 44, 48),
        controls="dpad_ab",
        dpad_style="stick_oct",
        dpad_color=(52, 55, 62),
        buttons=((58, 62, 70), (58, 62, 70)),
        button_rim=(158, 162, 172),
        grille="dots",
        surface="matte",
        led=(240, 42, 38),
    ),
    "ngpc": StyleSpec(
        shell=(36, 79, 148),
        shell_dark=(24, 54, 104),
        bezel=(22, 25, 32),
        accent=(196, 204, 216),
        accent2=(214, 48, 52),
        controls="dpad_ab",
        dpad_style="stick_oct",
        dpad_color=(36, 38, 46),
        buttons=((46, 50, 58), (46, 50, 58)),
        button_rim=(176, 184, 198),
        button_dots=((212, 48, 52), (42, 118, 216)),
        grille="dots",
        surface="glossy",
        led=(242, 40, 36),
    ),
    # --- Bandai & Atari handhelds ---
    "ws": StyleSpec(
        shell=(208, 213, 220),
        shell_dark=(152, 158, 168),
        bezel=(56, 60, 68),
        accent=(76, 108, 146),
        accent2=(116, 124, 134),
        controls="dpad_ab",
        dpad_style="ws_4btn",
        dpad_color=(126, 134, 144),
        buttons=((126, 134, 144), (126, 134, 144)),
        button_rim=(158, 164, 174),
        grille="dots",
        surface="matte",
        led=(64, 214, 102),
    ),
    "wsc": StyleSpec(
        shell=(184, 205, 226),
        shell_dark=(126, 150, 178),
        bezel=(44, 50, 60),
        accent=(86, 174, 224),
        accent2=(212, 220, 232),
        controls="dpad_ab",
        dpad_style="ws_4btn",
        dpad_color=(72, 92, 120),
        buttons=((78, 98, 128), (78, 98, 128)),
        button_rim=(116, 144, 178),
        grille="dots",
        surface="glossy",
        led=(64, 224, 116),
    ),
    "lynx": StyleSpec(
        shell=(58, 61, 68),
        shell_dark=(38, 40, 46),
        bezel=(20, 22, 26),
        accent=(218, 112, 28),
        accent2=(142, 146, 156),
        controls="dpad_ab",
        dpad_style="disc",
        dpad_color=(40, 42, 48),
        buttons=((74, 78, 86), (74, 78, 86)),
        button_rim=(218, 112, 28),
        grille="slots",
        surface="matte",
        led=(238, 136, 34),
        extra="lynx_double",
    ),
    # --- Atari consoles & computer ---
    "a2600": StyleSpec(
        shell=(118, 72, 38),
        shell_dark=(28, 28, 32),
        bezel=(22, 22, 26),
        accent=(216, 76, 30),
        accent2=(194, 198, 206),
        controls="stick_fire",
        dpad_style="stick_ball",
        dpad_color=(36, 36, 40),
        buttons=((216, 52, 32),),
        button_rim=(188, 192, 200),
        grille="vents",
        surface="woodgrain",
        led=(236, 86, 34),
        stripes=((216, 76, 30), (194, 198, 206)),
        stripe_mode="horiz_band",
        extra="a2600_switches",
    ),
    "a5200": StyleSpec(
        shell=(30, 31, 36),
        shell_dark=(20, 21, 26),
        bezel=(18, 19, 23),
        accent=(178, 184, 194),
        accent2=(206, 58, 36),
        controls="stick_keypad",
        dpad_style="stick_ball",
        dpad_color=(48, 50, 58),
        buttons=((206, 58, 36), (174, 180, 190)),
        button_rim=(178, 184, 194),
        grille="vents",
        surface="matte",
        led=(236, 66, 40),
        stripes=((178, 184, 194), (206, 58, 36)),
        stripe_mode="metallic_band",
    ),
    "a7800": StyleSpec(
        shell=(30, 32, 38),
        shell_dark=(20, 21, 26),
        bezel=(18, 19, 23),
        accent=(186, 192, 202),
        accent2=(212, 46, 42),
        controls="stick_fire",
        dpad_style="stick_ball",
        dpad_color=(48, 50, 58),
        buttons=((212, 46, 42), (212, 46, 42)),
        button_rim=(186, 192, 202),
        grille="vents",
        surface="ribbed",
        led=(236, 48, 42),
        stripes=((216, 46, 42), (232, 134, 28), (236, 202, 34), (42, 168, 76), (38, 118, 212)),
        stripe_mode="rainbow_strip",
    ),
    "jaguar": StyleSpec(
        shell=(46, 48, 56),
        shell_dark=(30, 32, 38),
        bezel=(20, 21, 26),
        accent=(204, 30, 44),
        accent2=(126, 130, 142),
        controls="stick_keypad",
        dpad_style="disc",
        dpad_color=(36, 38, 44),
        buttons=((204, 30, 44), (68, 72, 82), (68, 72, 82)),
        button_rim=(204, 30, 44),
        grille="none",
        surface="matte",
        led=(240, 38, 44),
        stripes=((204, 30, 44), (96, 100, 112)),
        stripe_mode="vertical_bar",
    ),
    "atarist": StyleSpec(
        shell=(196, 198, 192),
        shell_dark=(122, 126, 132),
        bezel=(54, 56, 62),
        accent=(116, 120, 128),
        accent2=(52, 186, 92),
        controls="keyboard",
        dpad_style="none",
        grille="vents",
        surface="matte",
        led=(56, 208, 92),
        key_palette=((212, 214, 208), (138, 142, 148), (112, 116, 124), (168, 172, 176)),
        extra="floppy_slot",
    ),
    # --- Classic consoles ---
    "coleco": StyleSpec(
        shell=(32, 33, 38),
        shell_dark=(20, 21, 26),
        bezel=(18, 19, 23),
        accent=(226, 124, 32),
        accent2=(180, 186, 194),
        controls="stick_keypad",
        dpad_style="stick_ball",
        dpad_color=(52, 54, 62),
        buttons=((58, 148, 208), (214, 52, 42)),
        button_rim=(176, 182, 190),
        grille="none",
        surface="matte",
        stripes=((208, 48, 40), (226, 124, 32), (234, 188, 38)),
        stripe_mode="rainbow_strip",
    ),
    "intv": StyleSpec(
        shell=(112, 68, 38),
        shell_dark=(56, 36, 24),
        bezel=(32, 22, 16),
        accent=(192, 160, 84),
        accent2=(72, 48, 30),
        controls="stick_keypad",
        dpad_style="disc",
        dpad_color=(192, 160, 84),
        buttons=((192, 160, 84), (72, 52, 36)),
        button_rim=(192, 160, 84),
        grille="vents",
        surface="woodgrain",
        stripes=((192, 160, 84), (56, 36, 24)),
        stripe_mode="metallic_band",
    ),
    "odyssey2": StyleSpec(
        shell=(156, 162, 170),
        shell_dark=(38, 40, 46),
        bezel=(26, 28, 34),
        accent=(188, 48, 42),
        accent2=(204, 210, 218),
        controls="keyboard",
        dpad_style="none",
        grille="none",
        surface="brushed",
        led=(236, 52, 44),
        key_palette=((176, 182, 190), (54, 58, 66), (188, 48, 42), (124, 130, 140)),
        stripes=((188, 48, 42), (42, 44, 52)),
        stripe_mode="horiz_band",
    ),
    # --- Home computers ---
    "msx": StyleSpec(
        shell=(36, 38, 44),
        shell_dark=(24, 26, 31),
        bezel=(20, 22, 26),
        accent=(206, 42, 42),
        accent2=(142, 146, 156),
        controls="keyboard",
        dpad_style="none",
        grille="vents",
        surface="matte",
        led=(236, 48, 42),
        led2=(56, 212, 92),
        key_palette=((58, 62, 70), (146, 150, 158), (206, 42, 42), (96, 100, 110)),
        stripes=((206, 42, 42), (142, 146, 156)),
        stripe_mode="horiz_band",
    ),
    "c64": StyleSpec(
        shell=(172, 160, 140),
        shell_dark=(122, 112, 96),
        bezel=(54, 46, 40),
        accent=(212, 54, 42),
        accent2=(116, 108, 96),
        controls="keyboard",
        dpad_style="none",
        grille="vents",
        surface="matte",
        led=(238, 42, 38),
        key_palette=((64, 50, 42), (126, 118, 108), (144, 134, 122), (82, 66, 56)),
        stripes=((212, 46, 42), (228, 126, 32), (234, 194, 34), (42, 164, 78), (38, 114, 206)),
        stripe_mode="rainbow_strip",
    ),
    "amiga": StyleSpec(
        shell=(216, 210, 194),
        shell_dark=(162, 156, 144),
        bezel=(56, 54, 50),
        accent=(212, 44, 44),
        accent2=(48, 184, 88),
        controls="keyboard",
        dpad_style="none",
        grille="vents",
        surface="matte",
        led=(236, 48, 42),
        led2=(52, 212, 94),
        key_palette=((228, 222, 208), (154, 150, 142), (176, 172, 162), (130, 128, 122)),
        extra="floppy_slot",
    ),
    "zx": StyleSpec(
        shell=(26, 27, 31),
        shell_dark=(18, 19, 23),
        bezel=(16, 17, 21),
        accent=(216, 40, 40),
        accent2=(34, 166, 216),
        controls="keyboard",
        dpad_style="none",
        grille="none",
        surface="matte",
        key_palette=((92, 100, 112), (72, 80, 92), (112, 120, 132), (62, 68, 78)),
        stripes=((216, 40, 40), (232, 192, 30), (40, 164, 74), (34, 166, 216)),
        stripe_mode="corner_diag",
    ),
    "cpc": StyleSpec(
        shell=(34, 36, 42),
        shell_dark=(22, 24, 29),
        bezel=(18, 20, 24),
        accent=(38, 150, 206),
        accent2=(42, 164, 86),
        controls="keyboard",
        dpad_style="none",
        grille="none",
        surface="matte",
        led=(236, 46, 42),
        key_palette=((64, 68, 76), (38, 150, 206), (42, 164, 86), (212, 46, 46)),
        extra="cassette_rib",
    ),
    # --- Sony & 3DO ---
    "psx": StyleSpec(
        shell=(182, 185, 190),
        shell_dark=(138, 142, 150),
        bezel=(44, 46, 54),
        accent=(56, 196, 148),
        accent2=(106, 138, 226),
        controls="dpad_4face",
        dpad_style="segmented",
        dpad_color=(72, 76, 84),
        buttons=((62, 66, 74),) * 4,
        button_rim=(150, 154, 162),
        # Subtle pastel geometric color-coded center pips (top, left, right, bottom)
        button_dots=((54, 198, 154), (196, 116, 202), (226, 92, 122), (108, 142, 232)),
        grille="vents",
        surface="matte",
        led=(54, 212, 92),
        extra="psx_lid",
    ),
    "psp": StyleSpec(
        shell=(14, 15, 20),
        shell_dark=(8, 9, 12),
        bezel=(12, 13, 17),
        accent=(186, 194, 208),
        accent2=(52, 212, 96),
        controls="psp_bar",
        dpad_style="none",
        grille="dots",
        surface="glossy",
        led=(52, 216, 96),
        led2=(236, 146, 36),
    ),
    "3do": StyleSpec(
        shell=(28, 30, 36),
        shell_dark=(18, 20, 24),
        bezel=(16, 17, 22),
        accent=(142, 148, 160),
        accent2=(212, 48, 48),
        controls="dpad_3btn",
        dpad_style="cross",
        dpad_color=(52, 55, 64),
        buttons=((62, 66, 76), (62, 66, 76), (62, 66, 76)),
        button_rim=(148, 154, 166),
        grille="vents",
        surface="ribbed",
        led=(54, 212, 96),
        stripes=((212, 48, 48), (232, 190, 32), (38, 114, 212)),
        stripe_mode="rgb_pips",
    ),
    # --- Arcade, PC, Fantasy, Vertical, Generic ---
    "arcade": StyleSpec(
        shell=(24, 26, 36),
        shell_dark=(16, 17, 24),
        bezel=(14, 15, 20),
        accent=(34, 178, 222),
        accent2=(224, 44, 52),
        controls="cabinet",
        dpad_style="stick_ball",
        dpad_color=(224, 44, 52),
        buttons=((224, 44, 52), (238, 186, 32), (34, 176, 220), (224, 44, 52), (238, 186, 32), (34, 176, 220)),
        button_rim=(42, 46, 60),
        grille="none",
        surface="matte",
        led=(240, 172, 34),
        stripes=((224, 44, 52), (240, 152, 30), (242, 206, 40), (34, 178, 222)),
        stripe_mode="arcade_cab",
    ),
    "vertical": StyleSpec(
        shell=(22, 24, 34),
        shell_dark=(14, 16, 24),
        bezel=(14, 15, 20),
        accent=(220, 40, 52),
        accent2=(242, 164, 32),
        controls="cabinet",
        dpad_style="stick_ball",
        dpad_color=(224, 42, 50),
        buttons=((224, 42, 50), (242, 164, 32), (38, 178, 222), (224, 42, 50), (242, 164, 32), (38, 178, 222)),
        button_rim=(38, 42, 56),
        grille="none",
        surface="matte",
        led=(244, 166, 34),
        stripes=((224, 46, 42), (240, 134, 28), (242, 198, 38), (36, 172, 218)),
        stripe_mode="arcade_cab",
    ),
    "dos": StyleSpec(
        shell=(206, 200, 182),
        shell_dark=(164, 158, 142),
        bezel=(42, 44, 48),
        accent=(52, 196, 92),
        accent2=(228, 154, 34),
        controls="keyboard",
        dpad_style="none",
        grille="vents",
        surface="matte",
        led=(54, 210, 92),
        led2=(234, 158, 34),
        key_palette=((220, 214, 198), (154, 150, 138), (176, 172, 160), (132, 128, 118)),
        extra="floppy_slot",
    ),
    "scummvm": StyleSpec(
        shell=(186, 182, 172),
        shell_dark=(138, 134, 126),
        bezel=(38, 40, 46),
        accent=(66, 134, 194),
        accent2=(220, 154, 44),
        controls="keyboard",
        dpad_style="none",
        grille="dots",
        surface="matte",
        led=(56, 212, 98),
        key_palette=((204, 200, 190), (136, 134, 126), (72, 132, 186), (160, 156, 148)),
    ),
    "pico8": StyleSpec(
        shell=(29, 43, 83),
        shell_dark=(18, 28, 58),
        bezel=(18, 22, 36),
        accent=(255, 0, 77),
        accent2=(41, 173, 255),
        controls="dpad_ab",
        dpad_style="cross",
        dpad_color=(214, 210, 198),
        buttons=((255, 0, 77), (41, 173, 255)),
        button_rim=(20, 30, 62),
        grille="dots",
        surface="matte",
        led=(0, 228, 54),
        stripes=((255, 0, 77), (255, 163, 0), (255, 236, 39), (0, 228, 54), (41, 173, 255), (255, 119, 168)),
        stripe_mode="rainbow_strip",
    ),
    "generic": StyleSpec(
        shell=(44, 47, 56),
        shell_dark=(30, 32, 39),
        bezel=(20, 22, 28),
        accent=(120, 128, 146),
        accent2=(86, 92, 108),
        controls="dpad_abxy",
        dpad_style="cross",
        dpad_color=(64, 68, 78),
        buttons=((74, 78, 90), (74, 78, 90), (74, 78, 90), (74, 78, 90)),
        button_rim=(34, 36, 44),
        grille="dots",
        surface="matte",
        led=(74, 192, 122),
    ),
}


# --- Color & cached texture helpers ---

def _clamp(v: float) -> int:
    return max(0, min(255, int(round(v))))


def _shift(color: RGB, delta: int) -> RGB:
    return (_clamp(color[0] + delta), _clamp(color[1] + delta), _clamp(color[2] + delta))


def _mix(c1: RGB, c2: RGB, t: float) -> RGB:
    return (
        _clamp(c1[0] * (1.0 - t) + c2[0] * t),
        _clamp(c1[1] * (1.0 - t) + c2[1] * t),
        _clamp(c1[2] * (1.0 - t) + c2[2] * t),
    )


def _rgba(color: RGB, alpha: int = 255) -> RGBA:
    return (color[0], color[1], color[2], alpha)


_TEXTURE_CACHE: Dict[str, Image.Image] = {}


def _get_noise_tile(kind: str) -> Image.Image:
    """Return a deterministic cached grayscale texture tile (values centered at 128)."""
    cached = _TEXTURE_CACHE.get(kind)
    if cached is not None:
        return cached

    rng = random.Random(1337 if kind == "matte" else (2048 if kind == "wood" else 4096))
    if kind == "matte":
        tw, th = 64, 64
        data = bytes(rng.randint(114, 142) for _ in range(tw * th))
        tile = Image.frombytes("L", (tw, th), data)
    elif kind == "wood":
        tw, th = 64, 128
        vals = bytearray(tw * th)
        col_offsets = [rng.uniform(0.0, math.tau) for _ in range(tw)]
        col_bias = [rng.uniform(-18.0, 18.0) for _ in range(tw)]
        for y in range(th):
            wy = y / th * math.tau
            for x in range(tw):
                wave = (
                    math.sin(x * 0.55 + math.sin(wy) * 1.4 + col_offsets[x] * 0.25) * 18.0
                    + math.sin(x * 1.35 + wy * 2.0) * 7.0
                    + col_bias[x] * 0.65
                    + rng.uniform(-4.0, 4.0)
                )
                vals[y * tw + x] = _clamp(128.0 + wave)
        tile = Image.frombytes("L", (tw, th), bytes(vals))
    else:  # brushed
        tw, th = 64, 64
        vals = bytearray(tw * th)
        for y in range(th):
            row_base = rng.randint(116, 140)
            for x in range(tw):
                vals[y * tw + x] = _clamp(row_base + rng.randint(-4, 4))
        tile = Image.frombytes("L", (tw, th), bytes(vals))

    _TEXTURE_CACHE[kind] = tile
    return tile


def _tile_image(tile: Image.Image, size: Tuple[int, int]) -> Image.Image:
    w, h = size
    tw, th = tile.size
    out = Image.new(tile.mode, (w, h))
    for y in range(0, h, th):
        for x in range(0, w, tw):
            out.paste(tile, (x, y))
    return out


def _build_shell_canvas(size: Tuple[int, int], spec: StyleSpec) -> Image.Image:
    """Create a full-canvas RGB molded plastic/wood/metal background."""
    w, h = size
    # 1. Vertical lighting gradient (overhead soft room light -> subtle plastic dome).
    top_col = _shift(spec.shell, 16 if spec.surface == "glossy" else 11)
    mid_col = spec.shell
    bot_col = _shift(spec.shell, -18 if spec.surface == "glossy" else -13)

    strip = Image.new("RGB", (1, 5))
    strip.putpixel((0, 0), top_col)
    strip.putpixel((0, 1), _mix(top_col, mid_col, 0.55))
    strip.putpixel((0, 2), mid_col)
    strip.putpixel((0, 3), _mix(mid_col, bot_col, 0.5))
    strip.putpixel((0, 4), bot_col)
    base = strip.resize((w, h), Image.Resampling.BILINEAR)

    # 2. Subtle horizontal contour shading (darker near outer edges).
    hstrip = Image.new("RGB", (7, 1))
    hstrip.putpixel((0, 0), (114, 114, 114))
    hstrip.putpixel((1, 0), (132, 132, 132))
    hstrip.putpixel((2, 0), (128, 128, 128))
    hstrip.putpixel((3, 0), (128, 128, 128))
    hstrip.putpixel((4, 0), (128, 128, 128))
    hstrip.putpixel((5, 0), (132, 132, 132))
    hstrip.putpixel((6, 0), (114, 114, 114))
    hshade = hstrip.resize((w, h), Image.Resampling.BILINEAR)
    base = ImageChops.soft_light(base, hshade)

    # 3. Surface texture overlay.
    if spec.surface == "woodgrain":
        tex = _tile_image(_get_noise_tile("wood"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)
        base = ImageChops.soft_light(base, tex)
    elif spec.surface == "brushed":
        tex = _tile_image(_get_noise_tile("brushed"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)
    elif spec.surface == "glossy":
        sheen = Image.new("RGB", (1, 8))
        sheen_vals = (138, 152, 144, 128, 124, 122, 126, 120)
        for idx, sv in enumerate(sheen_vals):
            sheen.putpixel((0, idx), (sv, sv, sv))
        base = ImageChops.soft_light(base, sheen.resize((w, h), Image.Resampling.BILINEAR))
    else:
        tex = _tile_image(_get_noise_tile("matte"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)

    draw = ImageDraw.Draw(base, "RGBA")

    # 4. Special full-shell patterns (grid for Master System).
    if spec.surface == "grid":
        step = 14 if w <= 720 else 22
        grid_col = _rgba(_shift(spec.shell, 16), 140)
        for gx in range(step // 2, w, step):
            draw.line([(gx, 0), (gx, h)], fill=grid_col, width=1)
        for gy in range(step // 2, h, step):
            draw.line([(0, gy), (w, gy)], fill=grid_col, width=1)

    # 5. Subtle molded outer shell rim bevel.
    hi = _rgba(_shift(spec.shell, 26), 190)
    lo = _rgba(_shift(spec.shell, -32), 210)
    draw.line([(0, 0), (w - 1, 0)], fill=hi, width=1)
    draw.line([(0, 0), (0, h - 1)], fill=hi, width=1)
    draw.line([(0, h - 1), (w - 1, h - 1)], fill=lo, width=1)
    draw.line([(w - 1, 0), (w - 1, h - 1)], fill=lo, width=1)
    return base


# --- 2x Supersampled Hardware Primitives ---

def _draw_rounded_rect(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    radius: float,
    fill: Optional[RGBA] = None,
    outline: Optional[RGBA] = None,
    width: int = 1,
) -> None:
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0:
        return
    r = max(0.0, min(radius, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill, outline=outline, width=width)


def _draw_recessed_dish(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    shell: RGB,
) -> None:
    """Draw a molded circular indentation in plastic."""
    if r <= 2:
        return
    # Bottom-right subtle outer lip highlight.
    draw.ellipse([cx - r + 1.5, cy - r + 1.5, cx + r + 1.5, cy + r + 1.5], fill=_rgba(_shift(shell, 18), 160))
    # Top-left inner recessed shadow.
    draw.ellipse([cx - r - 1.5, cy - r - 1.5, cx + r - 1.5, cy + r - 1.5], fill=_rgba(_shift(shell, -26), 185))
    # Dish floor.
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(_shift(shell, -14), 240))
    draw.ellipse(
        [cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2],
        outline=_rgba(_shift(shell, -24), 120),
        width=2,
    )


def _draw_shaded_button(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: RGB,
    rim: Optional[RGB] = None,
    concave: bool = False,
    dot_color: Optional[RGB] = None,
) -> None:
    """Draw a glossy/tactile 3D round hardware button (at 2x coords)."""
    if r <= 1.5:
        return
    # Socket rim.
    if rim is not None:
        rr = r + max(2.2, r * 0.24)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=_rgba(_shift(rim, -22), 230))
        draw.ellipse(
            [cx - rr, cy - rr, cx + rr, cy + rr],
            outline=_rgba(_shift(rim, 18), 150),
            width=max(1, int(r * 0.12)),
        )

    # Cast drop shadow.
    sh = max(1.8, r * 0.18)
    draw.ellipse([cx - r + sh, cy - r + sh * 1.2, cx + r + sh, cy + r + sh * 1.2], fill=(0, 0, 0, 125))

    # Outer button body (darker base).
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(_shift(color, -26), 255))
    # Mid dome shifted slightly up-left for overhead light.
    ir = r * 0.88
    draw.ellipse([cx - ir - r * 0.04, cy - ir - r * 0.06, cx + ir - r * 0.04, cy + ir - r * 0.06], fill=_rgba(color, 255))

    if concave:
        # Concave thumb dimple (darker upper-left inside, lighter lower-right rim).
        cr = r * 0.62
        draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=_rgba(_shift(color, -14), 220))
        draw.ellipse(
            [cx - cr + r * 0.10, cy - cr + r * 0.12, cx + cr + r * 0.06, cy + cr + r * 0.08],
            fill=_rgba(_shift(color, 14), 160),
        )
    else:
        # Convex dome highlight.
        hr = r * 0.56
        draw.ellipse(
            [cx - hr - r * 0.12, cy - hr - r * 0.18, cx + hr - r * 0.12, cy + hr - r * 0.18],
            fill=_rgba(_shift(color, 28), 175),
        )

    # Crisp specular glint arc near top-left.
    if r >= 5.0:
        gr = r * 0.30
        gx = cx - r * 0.28
        gy = cy - r * 0.30
        draw.ellipse([gx - gr, gy - gr * 0.65, gx + gr, gy + gr * 0.65], fill=(255, 255, 255, 115))

    # Optional PlayStation / NGPC color-coded geometric center ring (no trademark icons).
    if dot_color is not None and r >= 4.0:
        dr = max(2.2, r * 0.42)
        draw.ellipse(
            [cx - dr, cy - dr, cx + dr, cy + dr],
            outline=_rgba(dot_color, 235),
            width=max(2, int(r * 0.20)),
        )
        ir2 = dr * 0.42
        draw.ellipse([cx - ir2, cy - ir2, cx + ir2, cy + ir2], fill=_rgba(dot_color, 210))


def _draw_pill(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    pw: float,
    ph: float,
    color: RGB,
    shell: RGB,
    angle_deg: float = 0.0,
) -> None:
    """Draw a recessed rubber/plastic pill button (Start/Select/Home/PSP bar)."""
    if pw <= 2 or ph <= 2:
        return
    if abs(angle_deg) < 0.5:
        pad = max(2.0, ph * 0.22)
        _draw_rounded_rect(
            draw,
            (cx - pw / 2 - pad, cy - ph / 2 - pad, cx + pw / 2 + pad, cy + ph / 2 + pad),
            radius=(ph + pad * 2) / 2,
            fill=_rgba(_shift(shell, -24), 205),
        )
        _draw_rounded_rect(
            draw,
            (cx - pw / 2, cy - ph / 2 + 1.5, cx + pw / 2, cy + ph / 2 + 1.5),
            radius=ph / 2,
            fill=(0, 0, 0, 120),
        )
        _draw_rounded_rect(
            draw,
            (cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2),
            radius=ph / 2,
            fill=_rgba(color, 255),
        )
        _draw_rounded_rect(
            draw,
            (cx - pw * 0.36, cy - ph * 0.36, cx + pw * 0.36, cy - ph * 0.04),
            radius=max(1.0, ph * 0.16),
            fill=_rgba(_shift(color, 34), 150),
        )
        return

    # Angled pill using thick rounded line segments.
    rad = math.radians(angle_deg)
    half = max(1.0, (pw - ph) / 2.0)
    dx = math.cos(rad) * half
    dy = math.sin(rad) * half
    x0, y0 = cx - dx, cy - dy
    x1, y1 = cx + dx, cy + dy
    r_out = ph / 2.0 + max(1.8, ph * 0.2)
    r_in = ph / 2.0

    def _capsule(ax: float, ay: float, bx: float, by: float, radius: float, fill: RGBA) -> None:
        w_line = max(1, int(round(radius * 2)))
        draw.line([(ax, ay), (bx, by)], fill=fill, width=w_line)
        draw.ellipse([ax - radius, ay - radius, ax + radius, ay + radius], fill=fill)
        draw.ellipse([bx - radius, by - radius, bx + radius, by + radius], fill=fill)

    _capsule(x0, y0, x1, y1, r_out, _rgba(_shift(shell, -24), 195))
    _capsule(x0 + 1.2, y0 + 1.6, x1 + 1.2, y1 + 1.6, r_in, (0, 0, 0, 115))
    _capsule(x0, y0, x1, y1, r_in, _rgba(color, 255))
    _capsule(x0, y0 - r_in * 0.22, x1, y1 - r_in * 0.22, max(1.0, r_in * 0.45), _rgba(_shift(color, 30), 135))


def _draw_dpad_cross(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    """Classic Nintendo/NEC cross D-pad with recessed dish, bevels, and thumb dimple."""
    _draw_recessed_dish(draw, cx, cy, size * 0.62, shell)
    half = size * 0.50
    arm = size * 0.165
    rad = max(2.0, arm * 0.28)
    sh = max(2.0, size * 0.04)

    # Drop shadow.
    _draw_rounded_rect(draw, (cx - half + sh, cy - arm + sh, cx + half + sh, cy + arm + sh), rad, fill=(0, 0, 0, 130))
    _draw_rounded_rect(draw, (cx - arm + sh, cy - half + sh, cx + arm + sh, cy + half + sh), rad, fill=(0, 0, 0, 130))

    # Base dark bevel.
    dark = _rgba(_shift(color, -20), 255)
    mid = _rgba(color, 255)
    hi = _rgba(_shift(color, 26), 190)
    _draw_rounded_rect(draw, (cx - half, cy - arm, cx + half, cy + arm), rad, fill=dark)
    _draw_rounded_rect(draw, (cx - arm, cy - half, cx + arm, cy + half), rad, fill=dark)

    # Raised top surface.
    ins = max(1.5, size * 0.03)
    _draw_rounded_rect(draw, (cx - half + ins, cy - arm + ins, cx + half - ins, cy + arm - ins), rad * 0.8, fill=mid)
    _draw_rounded_rect(draw, (cx - arm + ins, cy - half + ins, cx + arm - ins, cy + half - ins), rad * 0.8, fill=mid)

    # Subtle top-left bevel highlight lines.
    draw.line([(cx - half + rad, cy - arm + ins), (cx + half - rad, cy - arm + ins)], fill=hi, width=max(1, int(size * 0.025)))
    draw.line([(cx - arm + ins, cy - half + rad), (cx - arm + ins, cy + half - rad)], fill=hi, width=max(1, int(size * 0.025)))

    # Central concave thumb pivot.
    pr = arm * 0.68
    draw.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=_rgba(_shift(color, -18), 235))
    draw.ellipse([cx - pr * 0.72 + 1.5, cy - pr * 0.72 + 1.5, cx + pr * 0.72 + 1.5, cy + pr * 0.72 + 1.5], fill=_rgba(_shift(color, 12), 140))

    # Subtle directional tactile ridges on arms when big enough.
    if size >= 46:
        ridge = _rgba(_shift(color, -28), 185)
        offset = half * 0.68
        rl = arm * 0.44
        w_r = max(2, int(size * 0.03))
        draw.line([(cx - offset, cy - rl), (cx - offset, cy + rl)], fill=ridge, width=w_r)
        draw.line([(cx + offset, cy - rl), (cx + offset, cy + rl)], fill=ridge, width=w_r)
        draw.line([(cx - rl, cy - offset), (cx + rl, cy - offset)], fill=ridge, width=w_r)
        draw.line([(cx - rl, cy + offset), (cx + rl, cy + offset)], fill=ridge, width=w_r)


def _draw_dpad_disc(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    """Sega Mega Drive / Saturn / GG / Lynx / Intellivision circular floating disc D-pad."""
    r = size * 0.52
    _draw_recessed_dish(draw, cx, cy, r * 1.16, shell)
    sh = max(2.0, size * 0.04)
    draw.ellipse([cx - r + sh, cy - r + sh, cx + r + sh, cy + r + sh], fill=(0, 0, 0, 130))
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(_shift(color, -18), 255))
    ir = r * 0.90
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], fill=_rgba(color, 255))
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], outline=_rgba(_shift(color, 24), 160), width=max(1, int(size * 0.03)))

    # Raised floating cross rib across the disc.
    arm = r * 0.28
    span = r * 0.84
    _draw_rounded_rect(draw, (cx - span, cy - arm, cx + span, cy + arm), arm * 0.4, fill=_rgba(_shift(color, 16), 220))
    _draw_rounded_rect(draw, (cx - arm, cy - span, cx + arm, cy + span), arm * 0.4, fill=_rgba(_shift(color, 16), 220))
    pr = r * 0.28
    draw.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=_rgba(_shift(color, -22), 235))


def _draw_dpad_segmented(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    """PlayStation 4-piece segmented directional pad."""
    _draw_recessed_dish(draw, cx, cy, size * 0.62, shell)
    half = size * 0.50
    arm = size * 0.165
    gap = size * 0.105
    hi = _rgba(_shift(color, 24), 190)
    fill = _rgba(color, 255)
    dark = _rgba(_shift(color, -20), 255)

    # 4 arrow-tipped segments pointing inward (up, down, left, right).
    polys = [
        # Up
        [(cx - arm, cy - half), (cx + arm, cy - half), (cx + arm, cy - gap - arm * 0.7), (cx, cy - gap), (cx - arm, cy - gap - arm * 0.7)],
        # Down
        [(cx - arm, cy + half), (cx + arm, cy + half), (cx + arm, cy + gap + arm * 0.7), (cx, cy + gap), (cx - arm, cy + gap + arm * 0.7)],
        # Left
        [(cx - half, cy - arm), (cx - gap - arm * 0.7, cy - arm), (cx - gap, cy), (cx - gap - arm * 0.7, cy + arm), (cx - half, cy + arm)],
        # Right
        [(cx + half, cy - arm), (cx + gap + arm * 0.7, cy - arm), (cx + gap, cy), (cx + gap + arm * 0.7, cy + arm), (cx + half, cy + arm)],
    ]
    sh = max(1.8, size * 0.035)
    for poly in polys:
        spoly = [(px + sh, py + sh) for px, py in poly]
        draw.polygon(spoly, fill=(0, 0, 0, 120))
        draw.polygon(poly, fill=fill, outline=dark)
        draw.line([poly[0], poly[1]], fill=hi, width=max(1, int(size * 0.025)))


def _draw_dpad_ws(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    """WonderSwan 4 separate square-rounded X-pad directional buttons."""
    _draw_recessed_dish(draw, cx, cy, size * 0.62, shell)
    off = size * 0.30
    btn_s = size * 0.26
    for dx, dy in ((0, -off), (0, off), (-off, 0), (off, 0)):
        bx, by = cx + dx, cy + dy
        _draw_rounded_rect(
            draw,
            (bx - btn_s / 2 + 1.5, by - btn_s / 2 + 1.5, bx + btn_s / 2 + 1.5, by + btn_s / 2 + 1.5),
            btn_s * 0.28,
            fill=(0, 0, 0, 115),
        )
        _draw_rounded_rect(
            draw,
            (bx - btn_s / 2, by - btn_s / 2, bx + btn_s / 2, by + btn_s / 2),
            btn_s * 0.28,
            fill=_rgba(color, 255),
            outline=_rgba(_shift(color, 26), 170),
            width=max(1, int(size * 0.025)),
        )


def _draw_stick_oct(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    """Octagonal microswitch thumbstick (NGP/NGPC/N64/NGCD)."""
    r_gate = size * 0.56
    pts = [
        (cx + r_gate * math.cos(math.pi / 8 + i * math.pi / 4), cy + r_gate * math.sin(math.pi / 8 + i * math.pi / 4))
        for i in range(8)
    ]
    draw.polygon(pts, fill=_rgba(_shift(shell, -28), 235), outline=_rgba(_shift(shell, 20), 160))

    r_cap = size * 0.38
    _draw_shaded_button(draw, cx, cy, r_cap, color, concave=True)
    # Concentric grip rings on thumb cap.
    for frac in (0.72, 0.45):
        rr = r_cap * frac
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=_rgba(_shift(color, 24), 130), width=max(1, int(size * 0.025)))


def _draw_stick_ball(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    ball_color: RGB,
    shell: RGB,
) -> None:
    """Arcade / Neo Geo / Atari dust washer + glossy 3D ball-top joystick."""
    r_base = size * 0.56
    _draw_recessed_dish(draw, cx, cy, r_base * 1.12, shell)
    # Matte black dust washer.
    draw.ellipse([cx - r_base, cy - r_base, cx + r_base, cy + r_base], fill=(20, 21, 26, 250))
    draw.ellipse([cx - r_base, cy - r_base, cx + r_base, cy + r_base], outline=(78, 82, 92, 160), width=max(2, int(size * 0.03)))
    # Shaft hole shadow.
    r_hole = r_base * 0.34
    draw.ellipse([cx - r_hole, cy - r_hole, cx + r_hole, cy + r_hole], fill=(8, 8, 10, 255))
    # Cast shadow of ball-top.
    r_ball = size * 0.38
    draw.ellipse([cx - r_ball + size * 0.08, cy - r_ball + size * 0.12, cx + r_ball + size * 0.08, cy + r_ball + size * 0.12], fill=(0, 0, 0, 145))
    # Glossy ball-top.
    _draw_shaded_button(draw, cx, cy - size * 0.03, r_ball, ball_color, concave=False)


def _draw_dpad(
    draw: ImageDraw.ImageDraw,
    style: str,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
    shell: RGB,
) -> None:
    if style == "cross":
        _draw_dpad_cross(draw, cx, cy, size, color, shell)
    elif style == "disc":
        _draw_dpad_disc(draw, cx, cy, size, color, shell)
    elif style == "segmented":
        _draw_dpad_segmented(draw, cx, cy, size, color, shell)
    elif style == "ws_4btn":
        _draw_dpad_ws(draw, cx, cy, size, color, shell)
    elif style == "stick_oct":
        _draw_stick_oct(draw, cx, cy, size, color, shell)
    elif style == "stick_ball":
        _draw_stick_ball(draw, cx, cy, size, color, shell)


def _draw_speaker_grille(
    draw: ImageDraw.ImageDraw,
    kind: str,
    cx: float,
    cy: float,
    width: float,
    height: float,
    shell: RGB,
) -> None:
    """Draw angled speaker slots (GB/GG/Lynx), dot matrix (GBC/GBA/NGP/PSP), or vents."""
    if kind == "none" or width < 10 or height < 8:
        return

    dark = _rgba(_shift(shell, -58), 235)
    hi = _rgba(_shift(shell, 22), 140)

    if kind == "slots":
        # 5 parallel angled recessed slots (classic Game Boy DMG / Game Gear).
        count = 5 if width >= 46 else 4
        span_x = width * 0.78
        slot_h = min(height * 0.64, width * 0.65)
        lw = max(3, int(width * 0.065))
        tilt = slot_h * 0.42
        for i in range(count):
            t = (i / max(1, count - 1)) - 0.5
            sx = cx + t * span_x
            x0, y0 = sx - tilt * 0.5, cy + slot_h * 0.5
            x1, y1 = sx + tilt * 0.5, cy - slot_h * 0.5
            draw.line([(x0 + 1.5, y0 + 1.5), (x1 + 1.5, y1 + 1.5)], fill=hi, width=lw)
            draw.line([(x0, y0), (x1, y1)], fill=dark, width=lw)
            rr = lw / 2.0
            draw.ellipse([x0 - rr, y0 - rr, x0 + rr, y0 + rr], fill=dark)
            draw.ellipse([x1 - rr, y1 - rr, x1 + rr, y1 + rr], fill=dark)

    elif kind == "dots":
        cols = 5 if width >= 54 else (4 if width >= 34 else 3)
        rows = 4 if height >= 42 else 3
        dx = width * 0.72 / max(1, cols - 1)
        dy = height * 0.72 / max(1, rows - 1)
        r = max(1.8, min(dx, dy) * 0.26)
        x_start = cx - dx * (cols - 1) / 2.0
        y_start = cy - dy * (rows - 1) / 2.0
        for row in range(rows):
            for col in range(cols):
                # Softly omit extreme corners for an organic handheld speaker circle feel.
                if cols >= 4 and rows >= 4 and (row in (0, rows - 1) and col in (0, cols - 1)):
                    continue
                px = x_start + col * dx
                py = y_start + row * dy
                draw.ellipse([px - r + 1.2, py - r + 1.2, px + r + 1.2, py + r + 1.2], fill=hi)
                draw.ellipse([px - r, py - r, px + r, py + r], fill=dark)

    elif kind == "vents":
        count = 5 if height >= 48 else 3
        dy = height / max(1, count)
        sw = width * 0.78
        sh = max(2.2, dy * 0.34)
        for i in range(count):
            vy = cy - height / 2.0 + (i + 0.5) * dy
            _draw_rounded_rect(draw, (cx - sw / 2, vy - sh / 2 + 1.5, cx + sw / 2, vy + sh / 2 + 1.5), sh / 2, fill=hi)
            _draw_rounded_rect(draw, (cx - sw / 2, vy - sh / 2, cx + sw / 2, vy + sh / 2), sh / 2, fill=dark)


def _draw_led(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: RGB,
) -> None:
    """Draw a recessed glowing hardware LED indicator with subtle halo."""
    if r <= 1.0:
        return
    # Soft outer halo rings.
    draw.ellipse([cx - r * 2.4, cy - r * 2.4, cx + r * 2.4, cy + r * 2.4], fill=_rgba(color, 36))
    draw.ellipse([cx - r * 1.65, cy - r * 1.65, cx + r * 1.65, cy + r * 1.65], fill=_rgba(color, 72))
    # Recessed bezel socket.
    draw.ellipse([cx - r * 1.18, cy - r * 1.18, cx + r * 1.18, cy + r * 1.18], fill=(14, 15, 18, 235))
    # Bright core.
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(color, 255))
    # Hot white center pinpoint.
    hr = r * 0.42
    draw.ellipse([cx - hr - r * 0.16, cy - hr - r * 0.16, cx + hr - r * 0.16, cy + hr - r * 0.16], fill=(255, 252, 245, 220))


def _draw_keypad(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    kw: float,
    kh: float,
    shell: RGB,
    accent: RGB,
    rim: Optional[RGB],
) -> None:
    """Draw a classic 3x4 tactile console numeric keypad (no numbers/text)."""
    pad = max(3.0, kw * 0.08)
    _draw_rounded_rect(
        draw,
        (cx - kw / 2 - pad, cy - kh / 2 - pad, cx + kw / 2 + pad, cy + kh / 2 + pad),
        radius=max(3.0, kw * 0.08),
        fill=_rgba(_shift(shell, -24), 240),
        outline=_rgba(rim or accent, 175),
        width=max(2, int(kw * 0.04)),
    )
    cols, rows = 3, 4
    gap = max(2.0, kw * 0.07)
    cell_w = (kw - gap * (cols + 1)) / cols
    cell_h = (kh - gap * (rows + 1)) / rows
    if cell_w <= 2 or cell_h <= 2:
        return
    x0 = cx - kw / 2 + gap
    y0 = cy - kh / 2 + gap
    key_col = _shift(shell, 18) if sum(shell) < 240 else _shift(shell, -28)
    for r in range(rows):
        for c in range(cols):
            kx = x0 + c * (cell_w + gap)
            ky = y0 + r * (cell_h + gap)
            col = accent if (r == rows - 1 and c in (0, cols - 1)) else key_col
            _draw_rounded_rect(draw, (kx + 1, ky + 1.5, kx + cell_w + 1, ky + cell_h + 1.5), 2.5, fill=(0, 0, 0, 120))
            _draw_rounded_rect(
                draw,
                (kx, ky, kx + cell_w, ky + cell_h),
                2.5,
                fill=_rgba(col, 245),
                outline=_rgba(_shift(col, 26), 150),
                width=1,
            )


def _draw_keyboard_panel(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    spec: StyleSpec,
    side: str,
) -> None:
    """Draw a sculpted computer keyboard strip in the side margin."""
    pw = x1 - x0
    ph = y1 - y0
    if pw < 18 or ph < 40:
        return

    # Recessed dark keyboard well.
    well_col = _shift(spec.shell, -36)
    _draw_rounded_rect(
        draw,
        (x0, y0, x1, y1),
        radius=max(4.0, pw * 0.08),
        fill=_rgba(well_col, 235),
        outline=_rgba(_shift(spec.shell, 20), 150),
        width=2,
    )

    palette = spec.key_palette or ((88, 92, 100), (132, 136, 144), spec.accent, spec.shell_dark)
    base_k = palette[0]
    mod_k = palette[1] if len(palette) > 1 else base_k
    acc1 = palette[2] if len(palette) > 2 else mod_k
    acc2 = palette[3] if len(palette) > 3 else mod_k

    pad = max(4.0, pw * 0.09)
    ix0, iy0, ix1, iy1 = x0 + pad, y0 + pad, x1 - pad, y1 - pad
    iw, ih = ix1 - ix0, iy1 - iy0

    cols = 4 if iw >= 110 else (3 if iw >= 64 else 2)
    rows = 8 if ih >= 260 else 6
    gap = max(2.5, min(iw, ih) * 0.055)
    kw = (iw - gap * (cols - 1)) / cols
    kh = (ih - gap * (rows - 1)) / rows
    if kw <= 3 or kh <= 3:
        return

    for r in range(rows):
        for c in range(cols):
            # Bottom row: merge into a wide spacebar/return cap.
            if r == rows - 1 and c > 0:
                continue
            cur_w = iw if r == rows - 1 else kw
            kx = ix0 + c * (kw + gap)
            ky = iy0 + r * (kh + gap)

            # Hardware-authentic key color rhythm.
            if r == 0:
                col = acc1 if (side == "right" and c == cols - 1) else mod_k
            elif r == rows - 1:
                col = mod_k if side == "left" else acc1
            elif side == "right" and c == cols - 1 and r in (1, 2):
                col = acc2
            elif side == "left" and c == 0 and r in (1, rows - 2):
                col = mod_k
            else:
                col = base_k

            # Keycap shadow + beveled cap top.
            _draw_rounded_rect(draw, (kx + 1.5, ky + 2.0, kx + cur_w + 1.5, ky + kh + 2.0), 3.0, fill=(0, 0, 0, 125))
            _draw_rounded_rect(draw, (kx, ky, kx + cur_w, ky + kh), 3.0, fill=_rgba(_shift(col, -18), 255))
            inset = max(1.5, min(cur_w, kh) * 0.14)
            _draw_rounded_rect(
                draw,
                (kx + inset, ky + inset * 0.7, kx + cur_w - inset, ky + kh - inset * 1.3),
                2.0,
                fill=_rgba(_shift(col, 12), 255),
            )


def _draw_hardware_accents(
    draw: ImageDraw.ImageDraw,
    spec: StyleSpec,
    x0: float,
    x1: float,
    h2: float,
    side: str,
    full_w: float,
    bz2: float,
) -> None:
    """Draw signature console hardware details (stripes, plates, switches, pods, vents)."""
    uw = x1 - x0
    cx = (x0 + x1) / 2.0

    # 1. Decorative stripes/bands.
    if spec.stripe_mode == "vertical_bar" and spec.stripes:
        bw = max(4.0, min(14.0, uw * 0.12))
        bx = (x0 + bw * 0.7) if side == "left" else (x1 - bw * 1.7)
        for idx, col in enumerate(spec.stripes[:2]):
            ox = bx + idx * (bw * 0.85) * (1 if side == "left" else -1)
            draw.rectangle([ox, h2 * 0.05, ox + bw * 0.65, h2 * 0.95], fill=_rgba(col, 225))

    elif spec.stripe_mode == "horiz_band" and spec.stripes:
        band_y = h2 * 0.19
        bh = max(4.0, h2 * 0.014)
        for idx, col in enumerate(spec.stripes[:2]):
            by = band_y + idx * (bh + 3.0)
            draw.rectangle([x0, by, x1, by + bh], fill=_rgba(col, 235))
        # Subtle lower matching accent line.
        draw.rectangle([x0, h2 * 0.85, x1, h2 * 0.85 + bh * 0.8], fill=_rgba(spec.stripes[0], 195))

    elif spec.stripe_mode == "metallic_band" and spec.stripes:
        # Wide brushed-silver/gold decorative console bar (Atari 5200, Intellivision).
        by0 = h2 * 0.13
        by1 = h2 * 0.24
        draw.rectangle([x0, by0, x1, by1], fill=_rgba(spec.stripes[0], 230))
        draw.line([(x0, by0), (x1, by0)], fill=_rgba(_shift(spec.stripes[0], 34), 220), width=2)
        draw.line([(x0, by1), (x1, by1)], fill=_rgba(_shift(spec.stripes[0], -36), 220), width=2)
        if len(spec.stripes) > 1:
            draw.rectangle([x0, by1 + 4, x1, by1 + 9], fill=_rgba(spec.stripes[1], 235))

    elif spec.stripe_mode == "rainbow_strip" and spec.stripes:
        by = h2 * (0.245 if spec.controls == "keyboard" else 0.15)
        bh = max(3.5, h2 * 0.0085)
        for idx, col in enumerate(spec.stripes):
            sy = by + idx * (bh + 1.5)
            draw.rectangle([x0 + 2, sy, x1 - 2, sy + bh], fill=_rgba(col, 238))

    elif spec.stripe_mode == "corner_diag" and spec.stripes:
        # Iconic ZX Spectrum 4 bold diagonal stripes across the lower corner.
        sw = max(7.0, min(22.0, uw * 0.22))
        base_y = h2 * 0.94
        for idx, col in enumerate(spec.stripes):
            if side == "right":
                off = idx * (sw * 1.05)
                pts = [
                    (x0 + off, base_y + sw * 2.4),
                    (x0 + off + sw * 0.9, base_y + sw * 2.4),
                    (x1 + sw, base_y - uw * 1.1 + off),
                    (x1 + sw, base_y - uw * 1.1 + off - sw * 0.9),
                ]
            else:
                off = idx * (sw * 1.05)
                pts = [
                    (x0 - sw, h2 * 0.16 + off),
                    (x0 - sw, h2 * 0.16 + off + sw * 0.9),
                    (x1 - off, h2 * 0.02),
                    (x1 - off - sw * 0.9, h2 * 0.02),
                ]
            draw.polygon(pts, fill=_rgba(col, 238))

    elif spec.stripe_mode == "rgb_pips" and spec.stripes:
        # Iconic Game Gear / 3DO 3-color micro-pill motif near bottom bezel corner.
        pr = max(3.0, min(9.0, uw * 0.085))
        py = h2 * 0.88
        for idx, col in enumerate(spec.stripes[:3]):
            px = cx + (idx - 1) * (pr * 2.5)
            _draw_rounded_rect(draw, (px - pr, py - pr * 0.65, px + pr, py + pr * 0.65), pr * 0.55, fill=_rgba(col, 235))

    elif spec.stripe_mode == "arcade_cab" and spec.stripes:
        # Arcade cabinet T-molding outer rail + dynamic diagonal marquee-inspired side art!
        tm_w = max(8.0, min(20.0, full_w * 0.08))
        if side == "left":
            draw.rectangle([0, 0, tm_w, h2], fill=_rgba(spec.accent, 255))
            draw.line([(tm_w * 0.35, 0), (tm_w * 0.35, h2)], fill=_rgba(_shift(spec.accent, 45), 180), width=max(2, int(tm_w * 0.2)))
            draw.line([(tm_w, 0), (tm_w, h2)], fill=(0, 0, 0, 180), width=3)
        else:
            draw.rectangle([full_w - tm_w, 0, full_w, h2], fill=_rgba(spec.accent, 255))
            draw.line([(full_w - tm_w * 0.35, 0), (full_w - tm_w * 0.35, h2)], fill=_rgba(_shift(spec.accent, 45), 180), width=max(2, int(tm_w * 0.2)))
            draw.line([(full_w - tm_w, 0), (full_w - tm_w, h2)], fill=(0, 0, 0, 180), width=3)

        # Sweeping geometric marquee chevrons in upper half of cabinet side art.
        art_x0 = (tm_w + 4) if side == "left" else (bz2 + 6)
        art_x1 = (full_w - bz2 - 6) if side == "left" else (full_w - tm_w - 4)
        aw = art_x1 - art_x0
        if aw >= 22:
            band_h = max(14.0, min(42.0, h2 * 0.042))
            slant = min(aw * 0.65, h2 * 0.09)
            top_y = h2 * 0.07
            for idx, col in enumerate(spec.stripes):
                sy = top_y + idx * (band_h + max(4.0, band_h * 0.22))
                if side == "left":
                    poly = [
                        (art_x0, sy + slant),
                        (art_x1, sy),
                        (art_x1, sy + band_h),
                        (art_x0, sy + slant + band_h),
                    ]
                else:
                    poly = [
                        (art_x0, sy),
                        (art_x1, sy + slant),
                        (art_x1, sy + slant + band_h),
                        (art_x0, sy + band_h),
                    ]
                draw.polygon(poly, fill=_rgba(col, 232))
                # Subtle bright edge highlight on each stripe.
                draw.line([poly[0], poly[1]], fill=_rgba(_shift(col, 36), 170), width=2)

            # Dark arcade control-panel deck recess in lower zone.
            deck_y0 = h2 * 0.50
            deck_y1 = h2 * 0.93
            _draw_rounded_rect(
                draw,
                (art_x0, deck_y0, art_x1, deck_y1),
                radius=max(6.0, aw * 0.08),
                fill=(18, 20, 28, 235),
                outline=_rgba(_shift(spec.accent, -20), 175),
                width=max(2, int(aw * 0.025)),
            )

    # 2. Extra hardware signature touches.
    if spec.extra == "nes_black_bar":
        # Iconic NES matte-black horizontal controller faceplate recess + grey top/bottom split.
        draw.rectangle([x0, h2 * 0.30, x1, h2 * 0.72], fill=(28, 29, 34, 240))
        draw.rectangle([x0, h2 * 0.30, x1, h2 * 0.30 + 3], fill=(82, 84, 90, 220))
        draw.rectangle([x0, h2 * 0.72 - 3, x1, h2 * 0.72], fill=(82, 84, 90, 220))
        # Subtle dark grey side trim band near top.
        draw.rectangle([x0, h2 * 0.06, x1, h2 * 0.14], fill=_rgba(spec.shell_dark, 220))

    elif spec.extra == "famicom_gold":
        # Iconic Famicom metallic gold controller plate inset inside maroon frame.
        _draw_rounded_rect(
            draw,
            (x0 + 3, h2 * 0.31, x1 - 3, h2 * 0.73),
            radius=max(5.0, uw * 0.12),
            fill=_rgba(spec.shell_dark, 240),
        )
        _draw_rounded_rect(
            draw,
            (x0 + 7, h2 * 0.33, x1 - 7, h2 * 0.71),
            radius=max(4.0, uw * 0.09),
            fill=_rgba(spec.accent, 235),
            outline=_rgba(_shift(spec.accent, 32), 200),
            width=2,
        )

    elif spec.extra == "psx_lid":
        # Classic PlayStation circular CD-lid recessed groove arc + round Power/Open buttons.
        arc_r = uw * 0.95
        arc_cy = h2 * 0.22
        arc_cx = (x1 + arc_r * 0.25) if side == "left" else (x0 - arc_r * 0.25)
        draw.ellipse(
            [arc_cx - arc_r, arc_cy - arc_r, arc_cx + arc_r, arc_cy + arc_r],
            outline=_rgba(_shift(spec.shell, -32), 180),
            width=max(2, int(uw * 0.03)),
        )
        # Signature round dark-grey Power (left) / Open (right) console button at upper corner.
        br = max(5.0, min(18.0, uw * 0.18))
        _draw_shaded_button(draw, cx, h2 * 0.15, br, (132, 136, 144), rim=spec.shell_dark, concave=True)

    elif spec.extra == "dc_vmu" and side == "right":
        # Dreamcast subtle recessed VMU window silhouette above buttons.
        vw_box = min(uw * 0.68, h2 * 0.11)
        vh_box = vw_box * 0.76
        _draw_rounded_rect(
            draw,
            (cx - vw_box / 2, h2 * 0.14, cx + vw_box / 2, h2 * 0.14 + vh_box),
            radius=max(3.0, vw_box * 0.12),
            fill=(116, 134, 126, 220),
            outline=_rgba(spec.shell_dark, 230),
            width=max(2, int(vw_box * 0.07)),
        )

    elif spec.extra == "a2600_switches":
        # Iconic Atari 2600 black ribbed top band + metallic silver chrome toggle switches!
        draw.rectangle([x0, h2 * 0.04, x1, h2 * 0.17], fill=(24, 24, 28, 245))
        for ry in range(int(h2 * 0.05), int(h2 * 0.16), max(4, int(h2 * 0.012))):
            draw.line([(x0 + 2, ry), (x1 - 2, ry)], fill=(48, 48, 54, 190), width=2)
        # Chrome toggle levers.
        sw_count = 3 if uw >= 75 else 2
        sw_w = max(5.0, min(12.0, uw * 0.11))
        sw_h = max(12.0, min(28.0, h2 * 0.035))
        sy = h2 * 0.27
        for i in range(sw_count):
            t = (i / max(1, sw_count - 1)) - 0.5
            sx = cx + t * (uw * 0.56)
            _draw_rounded_rect(draw, (sx - sw_w / 2 - 2, sy - sw_h / 2 - 2, sx + sw_w / 2 + 2, sy + sw_h / 2 + 2), 3, fill=(18, 18, 22, 235))
            _draw_rounded_rect(draw, (sx - sw_w / 2, sy - sw_h / 2, sx + sw_w / 2, sy + sw_h / 2), 3, fill=(204, 208, 216, 255))
            draw.line([(sx - sw_w * 0.2, sy - sw_h * 0.35), (sx - sw_w * 0.2, sy + sw_h * 0.35)], fill=(248, 250, 255, 220), width=2)

    elif spec.extra == "floppy_slot" and side == "right":
        # 3.5" floppy drive bay slot + eject button silhouette (Amiga / Atari ST / DOS).
        fw = min(uw * 0.78, h2 * 0.16)
        fh = max(6.0, fw * 0.13)
        fy = h2 * 0.18
        _draw_rounded_rect(draw, (cx - fw / 2, fy - fh / 2, cx + fw / 2, fy + fh / 2), 2.5, fill=(36, 38, 42, 240))
        _draw_rounded_rect(draw, (cx - fw * 0.22, fy - fh * 1.15, cx + fw * 0.22, fy + fh * 1.15), 2.5, fill=(44, 46, 52, 225))
        # Tiny square eject button below right.
        eb = max(5.0, fh * 1.1)
        _draw_rounded_rect(draw, (cx + fw * 0.22, fy + fh * 1.3, cx + fw * 0.22 + eb * 1.4, fy + fh * 1.3 + eb), 2.0, fill=_rgba(_shift(spec.shell, -24), 235))

    elif spec.extra == "cassette_rib" and side == "right":
        # Amstrad CPC integrated cassette deck window silhouette + transport keys.
        cw = min(uw * 0.78, h2 * 0.15)
        ch = max(18.0, cw * 0.42)
        cy = h2 * 0.17
        _draw_rounded_rect(draw, (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2), 4.0, fill=(16, 18, 22, 245), outline=(88, 92, 102, 180), width=2)
        # Twin tape spool circles inside window.
        sr = ch * 0.26
        for dx in (-cw * 0.22, cw * 0.22):
            draw.ellipse([cx + dx - sr, cy - sr, cx + dx + sr, cy + sr], outline=(112, 118, 130, 180), width=2)


def _draw_side_bezel(
    draw: ImageDraw.ImageDraw,
    spec: StyleSpec,
    w2: float,
    h2: float,
    bz2: float,
    side: str,
) -> Tuple[float, float]:
    """Draw the dark glass screen bezel lip strictly in the inner margin zone."""
    bx0, bx1 = (w2 - bz2, w2) if side == "left" else (0.0, bz2)

    # Smooth subtle dark glass body with delicate top-down light falloff.
    draw.rectangle([bx0, 0, bx1, h2], fill=_rgba(spec.bezel, 255))
    draw.rectangle([bx0, 0, bx1, h2 * 0.35], fill=_rgba(_shift(spec.bezel, 14), 55))
    draw.rectangle([bx0, h2 * 0.72, bx1, h2], fill=_rgba(_shift(spec.bezel, -14), 70))

    # Crisp glass outer chamfer sheen (thin highlight just inside the glass lip).
    chamfer_x = (bx0 + 3.0) if side == "left" else (bx1 - 3.0)
    draw.line([(chamfer_x, 0), (chamfer_x, h2)], fill=_rgba(_shift(spec.bezel, 28), 115), width=2)

    # Outer plastic recess seam (where dark glass meets molded shell).
    seam_x = bx0 if side == "left" else bx1
    draw.line([(seam_x, 0), (seam_x, h2)], fill=_rgba(_shift(spec.shell, -48), 235), width=3)
    hi_x = seam_x - 3 if side == "left" else seam_x + 3
    draw.line([(hi_x, 0), (hi_x, h2)], fill=_rgba(_shift(spec.shell, 24), 165), width=2)

    # Inner screen-recess shadow step (right against viewport edge).
    in_w = max(3.0, min(6.0, bz2 * 0.22))
    if side == "left":
        draw.rectangle([w2 - in_w, 0, w2, h2], fill=_rgba(_shift(spec.bezel, -26), 255))
        draw.line([(w2 - in_w, 0), (w2 - in_w, h2)], fill=_rgba(_shift(spec.bezel, 18), 110), width=2)
    else:
        draw.rectangle([0, 0, in_w, h2], fill=_rgba(_shift(spec.bezel, -26), 255))
        draw.line([(in_w, 0), (in_w, h2)], fill=_rgba(_shift(spec.bezel, 18), 110), width=2)

    # GB DMG iconic dual berry + navy lens pinstripes on the bezel surround.
    if spec.stripe_mode == "lens_dual" and len(spec.stripes) >= 2:
        ls_w = max(3.0, bz2 * 0.68)
        lx0 = bx0 + (bz2 - ls_w) * 0.5
        for top_frac in (0.04, 0.93):
            y_a = h2 * top_frac
            draw.rectangle([lx0, y_a, lx0 + ls_w, y_a + max(3.0, h2 * 0.006)], fill=_rgba(spec.stripes[0], 235))
            draw.rectangle([lx0, y_a + max(6.0, h2 * 0.011), lx0 + ls_w, y_a + max(9.0, h2 * 0.017)], fill=_rgba(spec.stripes[1], 235))

    return bx0, bx1


# --- Side Margin Renderer (2x supersampled with true alpha-compositing) ---

def _render_side_margin(
    base_rgb: Image.Image,
    spec: StyleSpec,
    sw: int,
    h: int,
    bz: int,
    side: str,
    offset_x: int,
) -> Image.Image:
    """Render all hardware details for a left or right margin at 2x AA and downsample."""
    crop = base_rgb.crop((offset_x, 0, offset_x + sw, h))
    layer2 = crop.resize((sw * 2, h * 2), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(layer2, "RGBA")

    w2, h2 = float(sw * 2), float(h * 2)
    bz2 = float(bz * 2)
    edge2 = 4.0

    # Usable shell panel coordinates (in 2x space).
    if side == "left":
        x0, x1 = edge2 + 2.0, w2 - bz2 - 6.0
    else:
        x0, x1 = bz2 + 6.0, w2 - edge2 - 2.0
    uw = x1 - x0
    cx = (x0 + x1) / 2.0

    # Ultra-narrow strip (e.g. Virtual Boy HDMI 23px): sleek visor rail + bezel + LED.
    if uw < 40.0:
        if spec.accent:
            draw.rectangle([cx - 3, h2 * 0.14, cx + 3, h2 * 0.86], fill=_rgba(spec.accent, 210))
        bx0, bx1 = _draw_side_bezel(draw, spec, w2, h2, bz2, side)
        if spec.led and side == "left":
            _draw_led(draw, (bx0 + bx1) / 2.0, h2 * 0.34, max(3.0, bz2 * 0.24), spec.led)
        return layer2.resize((sw, h), Image.Resampling.LANCZOS)

    # 1. Hardware signature accents & pods (drawn BEFORE bezel so nothing bleeds onto glass).
    _draw_hardware_accents(draw, spec, x0, x1, h2, side, w2, bz2)

    # 2. Control scaling (ergonomic cap so wide HDMI panels stay realistically proportioned).
    unit = min(uw, h2 * 0.25)
    ctrl_cy = h2 * 0.53
    panel_shell = (32, 33, 38) if spec.extra == "nes_black_bar" else spec.shell

    # --- Dispatch by control family ---
    if spec.controls == "keyboard":
        if spec.grille != "none":
            vent_y = h2 * (0.165 if spec.stripe_mode == "rainbow_strip" else 0.19)
            _draw_speaker_grille(draw, spec.grille, cx, vent_y, min(uw * 0.84, h2 * 0.18), h2 * 0.085, spec.shell)
        kb_top = h2 * 0.32
        kb_bot = h2 * 0.88 if spec.stripe_mode != "corner_diag" else h2 * 0.78
        _draw_keyboard_panel(draw, x0 + 2, kb_top, x1 - 2, kb_bot, spec, side)

    elif spec.controls == "cabinet":
        # Arcade / Vertical cabinet controls sit cleanly inside the lower control deck.
        deck_cx = cx
        deck_cy = h2 * 0.71
        deck_unit = min(uw * 0.88, h2 * 0.24)
        if side == "left":
            _draw_stick_ball(draw, deck_cx, deck_cy, deck_unit * 0.80, spec.dpad_color, (18, 20, 28))
            _draw_shaded_button(draw, deck_cx, h2 * 0.555, max(5.0, deck_unit * 0.09), (226, 228, 232), rim=(48, 52, 64))
        else:
            bcols = spec.buttons if len(spec.buttons) >= 6 else (spec.accent,) * 6
            if uw >= 108:
                r = deck_unit * 0.13
                dx = deck_unit * 0.29
                dy = deck_unit * 0.29
                arch = (-r * 0.25, -r * 0.55, 0.0)
                for row in range(2):
                    for col in range(3):
                        bx = deck_cx + (col - 1) * dx
                        by = deck_cy + (row - 0.5) * dy + arch[col]
                        _draw_shaded_button(draw, bx, by, r, bcols[row * 3 + col], rim=spec.button_rim, concave=True)
            else:
                r = max(5.0, uw * 0.15)
                dx = uw * 0.23
                dy = uw * 0.34
                for row in range(3):
                    for col in range(2):
                        bx = deck_cx + (col - 0.5) * (dx * 2)
                        by = deck_cy + (row - 1) * dy
                        _draw_shaded_button(draw, bx, by, r, bcols[row * 2 + col], rim=spec.button_rim, concave=True)
            cw = max(10.0, min(28.0, uw * 0.26))
            ch = cw * 1.15
            cy_coin = h2 * 0.875
            _draw_rounded_rect(draw, (deck_cx - cw / 2, cy_coin - ch / 2, deck_cx + cw / 2, cy_coin + ch / 2), 3.0, fill=(228, 120, 24, 235), outline=(90, 40, 14, 240), width=2)

    elif spec.controls == "dpad_ab":
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.78, spec.dpad_color, panel_shell)
            _draw_pill(draw, cx, h2 * 0.76, min(uw * 0.56, unit * 0.42), max(5.0, unit * 0.11), _shift(spec.dpad_color, 18), spec.shell, angle_deg=-24.0)
            if spec.grille == "vents":
                _draw_speaker_grille(draw, "vents", cx, h2 * 0.19, min(uw * 0.82, unit * 0.85), h2 * 0.08, spec.shell)
        else:
            b0 = spec.buttons[0] if spec.buttons else spec.accent
            b1 = spec.buttons[1] if len(spec.buttons) > 1 else b0
            r = max(6.2, unit * 0.175)
            dx = min(uw * 0.20, unit * 0.20)
            dy = max(r * 1.05, unit * 0.16)

            # Iconic Game Boy indented diagonal pill capsule behind A/B (fits cleanly in uw).
            if spec.extra == "gb_capsule":
                cap_w = min(uw * 0.90, dx * 2 + r * 2.9)
                _draw_pill(draw, cx, ctrl_cy, cap_w, r * 2.55, _shift(spec.shell, -14), spec.shell, angle_deg=-28.0)

            # Iconic NES light-grey square button sockets inside the black controller bar.
            if spec.extra == "nes_black_bar":
                sq = r * 1.48
                for bx, by in ((cx - dx, ctrl_cy + dy), (cx + dx, ctrl_cy - dy)):
                    _draw_rounded_rect(draw, (bx - sq, by - sq, bx + sq, by + sq), 3.0, fill=_rgba(spec.shell, 240))

            dot0 = spec.button_dots[0] if len(spec.button_dots) > 0 else None
            dot1 = spec.button_dots[1] if len(spec.button_dots) > 1 else None
            btn_rim = None if spec.extra == "nes_black_bar" else spec.button_rim
            _draw_shaded_button(draw, cx - dx, ctrl_cy + dy, r, b0, rim=btn_rim, dot_color=dot0)
            _draw_shaded_button(draw, cx + dx, ctrl_cy - dy, r, b1, rim=btn_rim, dot_color=dot1)

            if spec.extra == "pce_turbo":
                for sx in (cx - dx * 0.8, cx + dx * 0.8):
                    _draw_pill(draw, sx, ctrl_cy - dy - r * 2.2, max(8.0, r * 1.25), max(4.5, r * 0.55), (54, 56, 64), spec.shell)

            if spec.extra == "lynx_double" and uw >= 90:
                sr = r * 0.72
                _draw_shaded_button(draw, cx - dx * 0.9, ctrl_cy + dy + r * 2.4, sr, b0, rim=spec.button_rim)
                _draw_shaded_button(draw, cx + dx * 0.9, ctrl_cy + dy + r * 1.5, sr, b1, rim=spec.button_rim)

            _draw_pill(draw, cx, h2 * 0.74, min(uw * 0.56, unit * 0.42), max(5.0, unit * 0.11), _shift(spec.dpad_color, 18), spec.shell, angle_deg=-24.0)
            if spec.grille in ("slots", "dots"):
                _draw_speaker_grille(draw, spec.grille, cx, h2 * 0.855, min(uw * 0.76, unit * 0.78), min(h2 * 0.12, unit * 0.52), spec.shell)
            elif spec.grille == "vents":
                _draw_speaker_grille(draw, "vents", cx, h2 * 0.19, min(uw * 0.82, unit * 0.85), h2 * 0.08, spec.shell)

    elif spec.controls in ("dpad_abxy", "dpad_4face"):
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.78, spec.dpad_color, spec.shell)
            _draw_pill(draw, cx, h2 * 0.75, min(uw * 0.54, unit * 0.38), max(5.0, unit * 0.10), _shift(spec.dpad_color, 22), spec.shell, angle_deg=-26.0 if spec.extra == "snes_pills" else 0.0)
            if spec.grille == "vents":
                _draw_speaker_grille(draw, "vents", cx, h2 * 0.86, min(uw * 0.74, unit * 0.75), h2 * 0.06, spec.shell)
        else:
            bcols = spec.buttons if len(spec.buttons) >= 4 else (spec.accent,) * 4
            dots = spec.button_dots
            scale_k = 0.145 if spec.extra == "snes_pills" else 0.16
            r = max(5.6, min(uw * scale_k, unit * scale_k))
            dx = min(uw * (0.245 if spec.extra == "snes_pills" else 0.275), unit * 0.265)
            dy = min(uw * (0.260 if spec.extra == "snes_pills" else 0.290), unit * 0.275)

            dish_r = max(dx, dy) + r * 1.42
            if dish_r * 2 <= uw - 4:
                _draw_recessed_dish(draw, cx, ctrl_cy, dish_r, spec.shell_dark if spec.extra == "snes_pills" else spec.shell)

            # Iconic SNES slanted oval pill cradles behind X-A and Y-B pairs (safely inside uw).
            if spec.extra == "snes_pills" and uw >= 96:
                pill_col = _shift(spec.shell, 18)
                pill_len = min(uw * 0.74, dx * 1.8 + r * 1.85)
                _draw_pill(draw, cx - dx * 0.48, ctrl_cy - dy * 0.48, pill_len, r * 2.35, pill_col, spec.shell_dark, angle_deg=-42.0)
                _draw_pill(draw, cx + dx * 0.48, ctrl_cy + dy * 0.48, pill_len, r * 2.35, pill_col, spec.shell_dark, angle_deg=-42.0)

            positions = ((0, -dy), (-dx, 0), (dx, 0), (0, dy))
            for idx, (ox, oy) in enumerate(positions):
                dc = dots[idx] if idx < len(dots) else None
                _draw_shaded_button(draw, cx + ox, ctrl_cy + oy, r, bcols[idx], rim=None if spec.extra == "snes_pills" else spec.button_rim, dot_color=dc)

            _draw_pill(draw, cx, h2 * 0.75, min(uw * 0.54, unit * 0.38), max(5.0, unit * 0.10), _shift(spec.dpad_color, 22), spec.shell, angle_deg=-26.0 if spec.extra == "snes_pills" else 0.0)
            if spec.grille == "dots":
                _draw_speaker_grille(draw, "dots", cx, h2 * 0.86, min(uw * 0.72, unit * 0.72), h2 * 0.09, spec.shell)

    elif spec.controls == "dpad_3btn":
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.80, spec.dpad_color, spec.shell)
        else:
            bcols = spec.buttons if len(spec.buttons) >= 3 else (spec.accent,) * 3
            if uw >= 110:
                r = unit * 0.135
                pod_w = min(uw * 0.88, unit * 0.84)
                _draw_pill(draw, cx, ctrl_cy, pod_w, r * 2.85, _shift(spec.shell, 18), spec.shell, angle_deg=-22.0)
                offsets = ((-unit * 0.25, unit * 0.11), (0.0, -unit * 0.015), (unit * 0.25, -unit * 0.11))
            else:
                r = max(5.5, uw * 0.16)
                dx = uw * 0.23
                dy = uw * 0.35
                offsets = ((-dx, dy), (0.0, 0.0), (dx, -dy))

            for idx, (ox, oy) in enumerate(offsets):
                _draw_shaded_button(draw, cx + ox, ctrl_cy + oy, r, bcols[idx], rim=spec.button_rim, concave=True)

            _draw_pill(draw, cx, ctrl_cy - max(unit * 0.36, uw * 0.65), min(uw * 0.58, unit * 0.42), max(5.0, unit * 0.11), _shift(spec.accent, -10) if spec.extra == "md_pod" else (78, 82, 92), spec.shell, angle_deg=-18.0)

    elif spec.controls == "dpad_6btn":
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.80, spec.dpad_color, spec.shell)
            if spec.grille == "vents":
                _draw_speaker_grille(draw, "vents", cx, h2 * 0.82, min(uw * 0.78, unit * 0.78), h2 * 0.09, spec.shell)
        else:
            bcols = spec.buttons if len(spec.buttons) >= 6 else (spec.accent,) * 6
            if uw >= 110:
                r_lo = unit * 0.13
                r_hi = unit * 0.10
                dx = unit * 0.26
                for col in range(3):
                    ox = (col - 1) * dx
                    arc_y = (1 - col) * (unit * 0.06)
                    _draw_shaded_button(draw, cx + ox, ctrl_cy - unit * 0.15 + arc_y, r_hi, bcols[col + 3], rim=spec.button_rim)
                    _draw_shaded_button(draw, cx + ox, ctrl_cy + unit * 0.15 + arc_y, r_lo, bcols[col], rim=spec.button_rim)
            else:
                r = max(4.8, uw * 0.135)
                dx = uw * 0.22
                dy = uw * 0.34
                for row in range(3):
                    for col in range(2):
                        _draw_shaded_button(draw, cx + (col - 0.5) * (dx * 2), ctrl_cy + (row - 1) * dy, r, bcols[row * 2 + col], rim=spec.button_rim)
            _draw_pill(draw, cx, h2 * 0.76, min(uw * 0.52, unit * 0.36), max(5.0, unit * 0.10), spec.accent, spec.shell)

    elif spec.controls == "n64_pad":
        if side == "left":
            _draw_dpad_cross(draw, cx, h2 * 0.35, unit * 0.68, spec.dpad_color, spec.shell)
            _draw_stick_oct(draw, cx, h2 * 0.65, unit * 0.72, (166, 170, 178), spec.shell)
        else:
            c_col = spec.buttons[2]
            a_col = spec.buttons[0]
            b_col = spec.buttons[1]
            s_col = spec.buttons[3]
            cr = max(4.2, min(uw * 0.125, unit * 0.115))
            cdx = min(uw * 0.24, unit * 0.22)
            c_cy = h2 * 0.38
            for ox, oy in ((0, -cdx), (0, cdx), (-cdx, 0), (cdx, 0)):
                _draw_shaded_button(draw, cx + ox, c_cy + oy, cr, c_col, rim=spec.button_rim)

            ab_r = max(5.8, min(uw * 0.175, unit * 0.17))
            ab_dx = min(uw * 0.20, unit * 0.20)
            _draw_shaded_button(draw, cx - ab_dx, h2 * 0.60, ab_r, b_col, rim=spec.button_rim)
            _draw_shaded_button(draw, cx + ab_dx, h2 * 0.68, ab_r, a_col, rim=spec.button_rim)
            _draw_shaded_button(draw, cx, h2 * 0.82, max(5.0, ab_r * 0.78), s_col, rim=spec.button_rim)

    elif spec.controls == "stick_4btn":
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.80, spec.dpad_color, spec.shell)
        else:
            bcols = spec.buttons if len(spec.buttons) >= 4 else (spec.accent,) * 4
            if uw >= 110:
                r = unit * 0.12
                step = unit * 0.20
                offsets = ((-step * 1.45, step * 0.45), (-step * 0.48, -step * 0.12), (step * 0.48, -step * 0.35), (step * 1.45, -step * 0.08))
            else:
                r = max(5.0, uw * 0.15)
                dx = uw * 0.20
                dy = uw * 0.34
                offsets = ((-dx, dy * 1.35), (dx, dy * 0.45), (-dx, -dy * 0.45), (dx, -dy * 1.35))
            for idx, (ox, oy) in enumerate(offsets):
                _draw_shaded_button(draw, cx + ox, ctrl_cy + oy, r, bcols[idx], rim=spec.button_rim, concave=True)

    elif spec.controls == "stick_fire":
        if side == "left":
            _draw_stick_ball(draw, cx, ctrl_cy, unit * 0.80, spec.dpad_color, spec.shell)
        else:
            b0 = spec.buttons[0] if spec.buttons else spec.accent
            r = max(8.0, min(uw * 0.26, unit * 0.25))
            if len(spec.buttons) > 1:
                _draw_shaded_button(draw, cx, ctrl_cy - r * 1.45, r * 0.85, spec.buttons[0], rim=spec.button_rim)
                _draw_shaded_button(draw, cx, ctrl_cy + r * 1.45, r * 0.85, spec.buttons[1], rim=spec.button_rim)
            else:
                _draw_shaded_button(draw, cx, ctrl_cy, r, b0, rim=spec.button_rim)

    elif spec.controls == "stick_keypad":
        if side == "left":
            _draw_dpad(draw, spec.dpad_style, cx, ctrl_cy, unit * 0.80, spec.dpad_color, spec.shell)
        else:
            kw = min(uw * 0.82, unit * 0.78)
            kh = kw * 1.32
            _draw_keypad(draw, cx, h2 * 0.60, kw, kh, spec.shell, spec.accent, spec.button_rim)
            bcols = spec.buttons if spec.buttons else (spec.accent,)
            r = max(5.5, min(uw * 0.16, unit * 0.15))
            if len(bcols) >= 3 and uw >= 90:
                for idx in range(3):
                    _draw_shaded_button(draw, cx + (idx - 1) * (r * 2.5), h2 * 0.36, r * 0.9, bcols[idx], rim=spec.button_rim)
            elif len(bcols) >= 2:
                _draw_shaded_button(draw, cx - r * 1.25, h2 * 0.36, r * 0.9, bcols[0], rim=spec.button_rim)
                _draw_shaded_button(draw, cx + r * 1.25, h2 * 0.36, r * 0.9, bcols[1], rim=spec.button_rim)
            else:
                _draw_shaded_button(draw, cx, h2 * 0.36, r, bcols[0], rim=spec.button_rim)

    # 3. Draw dark glass bezel lip LAST so no shell detail or arc ever bleeds onto the glass!
    bx0, bx1 = _draw_side_bezel(draw, spec, w2, h2, bz2, side)

    # 4. LED indicators (placed on bezel lip for handhelds, upper shell for home consoles/PCs).
    led_r = max(3.5, min(8.5, bz2 * 0.22))
    if spec.led is not None:
        if spec.controls == "dpad_ab" and spec.extra in ("gb_capsule", "vb_visor") and bz2 >= 18:
            if side == "left":
                _draw_led(draw, (bx0 + bx1) / 2.0, h2 * 0.34, led_r, spec.led)
        elif side == "left":
            _draw_led(draw, cx - uw * 0.22 if spec.led2 else cx, h2 * 0.095, led_r, spec.led)
            if spec.led2 is not None:
                _draw_led(draw, cx + uw * 0.22, h2 * 0.095, led_r, spec.led2)

    return layer2.resize((sw, h), Image.Resampling.LANCZOS)


# --- Typography, Glow LED & Procedural Brand Emblem Helpers ---

_WIN_FONTS_DIR = Path("C:/Windows/Fonts")
_FONT_ROLE_CANDIDATES: Dict[str, Tuple[str, ...]] = {
    "regular": ("segoeui.ttf", "arial.ttf", "tahoma.ttf"),
    "light": ("segoeuisl.ttf", "segoeuil.ttf", "segoeui.ttf", "arial.ttf"),
    "semibold": ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"),
    "bold": ("segoeuib.ttf", "arialbd.ttf", "tahomabd.ttf"),
    "arial_bold": ("arialbd.ttf", "segoeuib.ttf", "tahomabd.ttf"),
    "bold_italic": ("GILBI___.TTF", "arialbi.ttf", "segoeuiz.ttf", "verdanaz.ttf"),
    "heavy_italic": ("FRAHVIT.TTF", "GILBI___.TTF", "seguibli.ttf", "arialbi.ttf", "ariblk.ttf"),
    "black": ("ariblk.ttf", "seguibl.ttf", "FRAHV.TTF", "arialbd.ttf"),
    "playful": ("comicbd.ttf", "ARLRDBD.TTF", "BRLNSB.TTF", "ariblk.ttf"),
    "rounded": ("ARLRDBD.TTF", "comicbd.ttf", "BRLNSB.TTF", "ariblk.ttf"),
}
_FONT_PATH_CACHE: Dict[str, Optional[str]] = {}
_FONT_CACHE: Dict[Tuple[str, int], Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]] = {}


def _resolve_font_path(role: str) -> Optional[str]:
    """Find the first available Windows TrueType font path for ``role`` (cached)."""
    if role in _FONT_PATH_CACHE:
        return _FONT_PATH_CACHE[role]
    candidates = _FONT_ROLE_CANDIDATES.get(role, _FONT_ROLE_CANDIDATES["bold"])
    found: Optional[str] = None
    if _WIN_FONTS_DIR.is_dir():
        for fname in candidates:
            candidate = _WIN_FONTS_DIR / fname
            if candidate.is_file():
                found = str(candidate)
                break
    _FONT_PATH_CACHE[role] = found
    return found


def _get_font(size: int, role: str = "bold") -> Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]:
    """Return a cached real TrueType font from C:/Windows/Fonts (with safe Pillow fallback)."""
    sz = max(6, int(round(size)))
    key = (role, sz)
    cached = _FONT_CACHE.get(key)
    if cached is not None:
        return cached
    font_path = _resolve_font_path(role)
    font: Optional[Union[ImageFont.FreeTypeFont, ImageFont.ImageFont]] = None
    if font_path is not None:
        try:
            font = ImageFont.truetype(font_path, size=sz)
        except OSError:
            font = None
    if font is None:
        try:
            font = ImageFont.load_default(size=sz)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_CACHE[key] = font
    return font


def _get_micro_grain_tile(seed: int = 7331, amplitude: float = 3.2) -> Image.Image:
    """Return a cached 256x256 organic micro-grain noise tile centered at 128."""
    key = f"micro_grain_{seed}_{amplitude:.2f}"
    cached = _TEXTURE_CACHE.get(key)
    if cached is not None:
        return cached
    tw, th = 256, 256
    rng = random.Random(seed)
    # Fine pixel grain + subtle soft molded-plastic pebble micro-texture.
    fine_vals = bytearray(tw * th)
    coarse_vals = bytearray(tw * th)
    for idx in range(tw * th):
        g = rng.gauss(0.0, amplitude)
        fine_vals[idx] = _clamp(128.0 + g)
        c = rng.gauss(0.0, amplitude * 0.70)
        coarse_vals[idx] = _clamp(128.0 + c)
    fine = Image.frombytes("L", (tw, th), bytes(fine_vals))
    coarse = Image.frombytes("L", (tw, th), bytes(coarse_vals)).filter(ImageFilter.GaussianBlur(radius=1.1))
    tile = Image.blend(fine, coarse, 0.35)
    _TEXTURE_CACHE[key] = tile
    return tile


def _apply_surface_grain(img_rgb: Image.Image, seed: int = 7331, amplitude: float = 3.0) -> Image.Image:
    """Add realistic 1-2% subtle surface grain/micro-texture to eliminate synthetic smoothness/banding."""
    w, h = img_rgb.size
    tile = _get_micro_grain_tile(seed=seed, amplitude=amplitude)
    grain_l = _tile_image(tile, (w, h))
    # Map centered-at-128 grayscale noise directly as signed delta via add/subtract (preserves true dark blacks).
    pos_l = grain_l.point(lambda p: max(0, p - 128))
    neg_l = grain_l.point(lambda p: max(0, 128 - p))
    pos_rgb = Image.merge("RGB", (pos_l, pos_l, pos_l))
    neg_rgb = Image.merge("RGB", (neg_l, neg_l, neg_l))
    out = ImageChops.add(img_rgb, pos_rgb)
    out = ImageChops.subtract(out, neg_rgb)
    return out


def _composite_rgba(dst_rgb: Image.Image, src_rgba: Image.Image, x: int, y: int) -> None:
    """Alpha-composite ``src_rgba`` onto an RGB ``dst_rgb`` at ``(x, y)`` with safe clipping."""
    dw, dh = dst_rgb.size
    sw, sh = src_rgba.size
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(dw, x + sw)
    y1 = min(dh, y + sh)
    if x1 <= x0 or y1 <= y0:
        return
    sx0 = x0 - x
    sy0 = y0 - y
    sx1 = sx0 + (x1 - x0)
    sy1 = sy0 + (y1 - y0)
    roi = dst_rgb.crop((x0, y0, x1, y1)).convert("RGBA")
    src_crop = src_rgba.crop((sx0, sy0, sx1, sy1))
    blended = Image.alpha_composite(roi, src_crop)
    dst_rgb.paste(blended.convert("RGB"), (x0, y0))


def _saturate_led_hue(color: RGB, gain: float = 1.0, suppress_minor: float = 0.35) -> RGB:
    """Return a rich deeply-saturated hue for outer optical LED bloom diffusion."""
    m = max(color[0], color[1], color[2], 1)
    out = []
    for ch in color:
        ratio = ch / m
        if ratio < 0.45:
            val = ch * suppress_minor * gain
        else:
            val = ch * gain
        out.append(_clamp(val))
    return (out[0], out[1], out[2])


def _draw_photoreal_led(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    r: float,
    color: RGB,
    bloom_scale: float = 1.0,
    bloom_strength: float = 1.0,
    recessed_ring: bool = False,
    arcs: int = 0,
    arc_color: RGB = (118, 122, 128),
    arcs_before_veil: bool = True,
    mode: str = "full",
    ruby_dome: bool = False,
) -> None:
    """Draw a photorealistic hardware LED with 5 stacked Gaussian-blurred bloom layers.

    Supports ``mode="full"`` (default), ``mode="under"`` (wide/mid bezel bleed behind
    printed labels), and ``mode="over"`` (tight core + subtle atmospheric veil over labels)
    so printed text like POWER stays crisp while sitting inside real diffuse LED light.
    """
    if r <= 0.8:
        return

    w, h = dst_rgb.size
    wide_sigma = max(4.0, r * 5.6 * bloom_scale)
    pad = int(math.ceil(wide_sigma * 3.1 + r * 4.5))
    x0 = max(0, int(math.floor(cx)) - pad)
    y0 = max(0, int(math.floor(cy)) - pad)
    x1 = min(w, int(math.ceil(cx)) + pad)
    y1 = min(h, int(math.ceil(cy)) + pad)
    if x1 <= x0 or y1 <= y0:
        return

    rw, rh = x1 - x0, y1 - y0
    lx = cx - x0
    ly = cy - y0

    do_under = mode in ("full", "under")
    do_over = mode in ("full", "over")

    # Optional subtle dark recessed socket ring (authentic GBC bezel LED housing).
    if do_under and recessed_ring and r >= 2.5:
        ring_rgba = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring_rgba, "RGBA")
        rr_out = r * 1.72
        rr_in = r * 1.18
        rd.ellipse([lx - rr_out, ly - rr_out, lx + rr_out, ly + rr_out], fill=(3, 3, 5, 195))
        rd.ellipse([lx - rr_in, ly - rr_in, lx + rr_in, ly + rr_in], fill=(34, 6, 8, 175))
        ring_rgba = ring_rgba.filter(ImageFilter.GaussianBlur(radius=max(0.8, r * 0.26)))
        _composite_rgba(dst_rgb, ring_rgba, x0, y0)

    # Optional GBC curved power-wave arcs immediately right of LED (bold crisp tapered crescents).
    if do_under and arcs > 0 and r >= 2.5 and arcs_before_veil:
        arc_layer = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        ad = ImageDraw.Draw(arc_layer, "RGBA")
        base_w = max(3, int(round(r * 0.44)))
        for idx in range(arcs):
            ar = r * (1.88 + idx * 0.96)
            ox = lx + r * 0.34
            alpha = max(168, 224 - idx * 14)
            box = [ox - ar, ly - ar, ox + ar, ly + ar]
            ad.arc(box, start=-41, end=41, fill=_rgba(arc_color, alpha), width=base_w)
        arc_layer = arc_layer.filter(ImageFilter.GaussianBlur(radius=0.65))
        _composite_rgba(dst_rgb, arc_layer, x0, y0)

    def _blur_disc_rgb(disc_r: float, col: RGB, sigma: float, strength: float) -> Image.Image:
        buf = Image.new("RGB", (rw, rh), (0, 0, 0))
        bd = ImageDraw.Draw(buf)
        bd.ellipse([lx - disc_r, ly - disc_r, lx + disc_r, ly + disc_r], fill=col)
        if sigma >= 0.35:
            buf = buf.filter(ImageFilter.GaussianBlur(radius=sigma))
        if abs(strength - 1.0) > 0.01:
            s = max(0.0, strength)
            buf = buf.point(lambda p: _clamp(p * s))
        return buf

    wide_col = _saturate_led_hue(color, gain=0.95, suppress_minor=0.20)
    mid_col = _saturate_led_hue(color, gain=1.0, suppress_minor=0.34)
    inner_col = _mix(color, (255, 162, 162) if color[0] > max(color[1], color[2]) else (255, 255, 255), 0.26)
    hot_col = _mix(color, (255, 238, 240) if color[0] > max(color[1], color[2]) else (244, 255, 246), 0.68 if not ruby_dome else 0.56)
    pin_col = (255, 248, 246) if not ruby_dome else (255, 222, 220)

    glow = Image.new("RGB", (rw, rh), (0, 0, 0))

    if do_under:
        # 1. Ultra-wide atmospheric lens bleed (bathes surrounding bezel in diffuse LED light).
        under_mult = 0.88 if mode == "under" else 1.0
        glow = ImageChops.add(
            glow,
            _blur_disc_rgb(
                disc_r=r * 4.2 * bloom_scale,
                col=wide_col,
                sigma=wide_sigma,
                strength=0.98 * bloom_strength * under_mult,
            ),
        )
        # 2. Broad saturated mid-halo.
        glow = ImageChops.add(
            glow,
            _blur_disc_rgb(
                disc_r=r * 2.35 * bloom_scale,
                col=mid_col,
                sigma=max(2.0, r * 2.55 * bloom_scale),
                strength=1.02 * bloom_strength * under_mult,
            ),
        )

    if do_over:
        if mode == "over":
            # Subtle 18% atmospheric red veil over nearby printed labels so they sit physically in the glow.
            glow = ImageChops.add(
                glow,
                _blur_disc_rgb(
                    disc_r=r * 3.8 * bloom_scale,
                    col=wide_col,
                    sigma=wide_sigma * 0.85,
                    strength=0.22 * bloom_strength,
                ),
            )
        # 3. Rich luminous inner bloom (or glossy ruby-red dome body for GBC).
        glow = ImageChops.add(
            glow,
            _blur_disc_rgb(
                disc_r=r * (1.38 if ruby_dome else 1.32),
                col=mid_col if ruby_dome else inner_col,
                sigma=max(1.2, r * (0.95 if ruby_dome else 1.08)),
                strength=1.0,
            ),
        )
        # 4. Hot white-pink core.
        glow = ImageChops.add(
            glow,
            _blur_disc_rgb(
                disc_r=r * (0.76 if ruby_dome else 0.86),
                col=hot_col,
                sigma=max(0.7, r * (0.52 if ruby_dome else 0.48)),
                strength=0.92 if ruby_dome else 1.0,
            ),
        )
        # 5. Incandescent center pinpoint.
        glow = ImageChops.add(
            glow,
            _blur_disc_rgb(
                disc_r=r * (0.38 if ruby_dome else 0.48),
                col=pin_col,
                sigma=max(0.4, r * 0.25),
                strength=0.82 if ruby_dome else 1.0,
            ),
        )

    roi = dst_rgb.crop((x0, y0, x1, y1))
    lit = ImageChops.add(roi, glow)
    dst_rgb.paste(lit, (x0, y0))


def _draw_glow_led(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    r: float,
    color: RGB,
    halo_mult: float = 4.8,
    halo_alpha: float = 0.82,
    arcs: int = 0,
    arc_color: RGB = (162, 168, 180),
) -> None:
    """Draw a realistic smoothly-glowing hardware LED using stacked Gaussian bloom."""
    bloom_scale = max(0.55, min(1.5, halo_mult / 4.8))
    _draw_photoreal_led(
        dst_rgb,
        cx,
        cy,
        r,
        color,
        bloom_scale=bloom_scale,
        bloom_strength=max(0.45, min(1.25, halo_alpha)),
        recessed_ring=(arcs > 0),
        arcs=arcs,
        arc_color=arc_color,
    )


def _draw_text_safe(
    draw: ImageDraw.ImageDraw,
    pos: Tuple[float, float],
    text: str,
    font: Union[ImageFont.FreeTypeFont, ImageFont.ImageFont],
    fill: RGBA,
    stroke_width: int = 0,
    stroke_fill: Optional[RGBA] = None,
) -> None:
    """Call draw.text with stroke_width when supported by the loaded font."""
    if stroke_width > 0 and isinstance(font, ImageFont.FreeTypeFont):
        draw.text(
            pos,
            text,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill if stroke_fill is not None else fill,
        )
    else:
        draw.text(pos, text, font=font, fill=fill)


def _measure_text_safe(
    font: Union[ImageFont.FreeTypeFont, ImageFont.ImageFont],
    text: str,
    stroke_width: int = 0,
) -> Tuple[int, int, int, int]:
    """Measure tight text bbox safely across Pillow font types."""
    if hasattr(font, "getbbox"):
        try:
            if stroke_width > 0 and isinstance(font, ImageFont.FreeTypeFont):
                return font.getbbox(text, stroke_width=stroke_width)
            return font.getbbox(text)
        except TypeError:
            return font.getbbox(text)
    return (0, 0, len(text) * 8, 12)


def _render_text_sprite(
    segments: Sequence[Tuple[str, RGB]],
    font_size: int,
    alpha: int = 255,
    bold: int = 0,
    italic_shear: float = 0.0,
    scale_x: float = 1.0,
    tracking: float = 0.0,
    outline_color: Optional[RGBA] = None,
    outline_width: int = 0,
    char_tilts: Optional[Sequence[float]] = None,
    char_scales: Optional[Sequence[float]] = None,
    font_role: str = "semibold",
    supersample: int = 2,
    print_blur: float = 0.0,
) -> Image.Image:
    """Render styled text with real Windows TTF fonts at 2x supersampling + LANCZOS + optional print blur."""
    ss = max(1, int(supersample))
    fs_hi = max(8, int(round(font_size * ss)))
    base_font = _get_font(fs_hi, role=font_role)
    stroke_w = max(0, int(round(bold * ss)))
    outline_w = max(0, int(round(outline_width * ss)))
    track_hi = tracking * ss

    # Measure total width and max ascent/descent across all segments/chars.
    pieces: List[Tuple[str, RGB, float, float]] = []
    if char_tilts is not None or char_scales is not None or abs(track_hi) > 0.01:
        idx = 0
        for seg_text, seg_col in segments:
            for ch in seg_text:
                tilt = char_tilts[idx] if (char_tilts and idx < len(char_tilts)) else 0.0
                sc = char_scales[idx] if (char_scales and idx < len(char_scales)) else 1.0
                pieces.append((ch, seg_col, tilt, sc))
                idx += 1
    else:
        for seg_text, seg_col in segments:
            pieces.append((seg_text, seg_col, 0.0, 1.0))

    if not pieces:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))

    pad = max(16, fs_hi // 2 + outline_w * 2 + stroke_w * 2)
    est_w = pad * 2
    max_h = int(fs_hi * 1.85) + pad * 2
    advances: List[float] = []
    for txt, _, _, sc in pieces:
        fnt = _get_font(int(round(fs_hi * sc)), role=font_role) if abs(sc - 1.0) > 0.02 else base_font
        if txt == " ":
            adv = max(4.0 * ss, fs_hi * 0.30 * sc)
        else:
            bb = _measure_text_safe(fnt, txt, stroke_width=stroke_w)
            adv = max(1.0, float(bb[2] - bb[0]))
            if len(txt) == 1:
                adv += max(1.0 * ss, fs_hi * 0.055)
        advances.append(adv)
        est_w += int(math.ceil(adv + abs(track_hi))) + 6

    canvas = Image.new("RGBA", (max(16, est_w), max(16, max_h)), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas, "RGBA")
    baseline_y = pad + int(fs_hi * 1.08)

    cursor_x = float(pad)
    for (txt, col, tilt, sc), adv in zip(pieces, advances):
        if txt == " ":
            cursor_x += adv + track_hi
            continue
        fnt = _get_font(int(round(fs_hi * sc)), role=font_role) if abs(sc - 1.0) > 0.02 else base_font
        bb = _measure_text_safe(fnt, txt, stroke_width=stroke_w)
        tw = max(1, bb[2] - bb[0])
        th = max(1, bb[3] - bb[1])
        ch_pad = max(10, outline_w + stroke_w + 6)

        if abs(tilt) > 0.2:
            ch_img = Image.new("RGBA", (tw + ch_pad * 2, th + ch_pad * 2), (0, 0, 0, 0))
            ch_draw = ImageDraw.Draw(ch_img, "RGBA")
            ox = ch_pad - bb[0]
            oy = ch_pad - bb[1]
            if outline_color is not None and outline_w > 0:
                _draw_text_safe(
                    ch_draw,
                    (ox, oy),
                    txt,
                    fnt,
                    fill=outline_color,
                    stroke_width=stroke_w + outline_w,
                    stroke_fill=outline_color,
                )
            _draw_text_safe(
                ch_draw,
                (ox, oy),
                txt,
                fnt,
                fill=_rgba(col, 255),
                stroke_width=stroke_w,
                stroke_fill=_rgba(col, 255),
            )
            rot = ch_img.rotate(tilt, resample=Image.Resampling.BICUBIC, expand=True)
            px = int(round(cursor_x + adv * 0.5 - rot.width * 0.5))
            py = int(round(baseline_y - th * 0.5 - rot.height * 0.5))
            canvas.alpha_composite(rot, (max(0, px), max(0, py)))
        else:
            tx = cursor_x - bb[0]
            ty = baseline_y - bb[3]
            if outline_color is not None and outline_w > 0:
                _draw_text_safe(
                    draw,
                    (tx, ty),
                    txt,
                    fnt,
                    fill=outline_color,
                    stroke_width=stroke_w + outline_w,
                    stroke_fill=outline_color,
                )
            _draw_text_safe(
                draw,
                (tx, ty),
                txt,
                fnt,
                fill=_rgba(col, 255),
                stroke_width=stroke_w,
                stroke_fill=_rgba(col, 255),
            )
        cursor_x += adv + track_hi

    bbox = canvas.getbbox()
    if bbox is None:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    sprite = canvas.crop(bbox)

    # Optional smooth right-leaning italic shear via exact inverse affine mapping.
    if abs(italic_shear) > 0.005:
        sw, sh = sprite.size
        extra = int(math.ceil(abs(italic_shear) * sh)) + 4 * ss
        c_shift = -italic_shear * sh if italic_shear > 0 else 0.0
        out_w = sw + extra
        sprite = sprite.transform(
            (out_w, sh),
            Image.Transform.AFFINE,
            (1.0, italic_shear, c_shift, 0.0, 1.0, 0.0),
            resample=Image.Resampling.BICUBIC,
        )
        bb2 = sprite.getbbox()
        if bb2 is not None:
            sprite = sprite.crop(bb2)

    # Downsample from supersampled size (and apply optional horizontal scale_x) cleanly via LANCZOS.
    target_w = max(1, int(round((sprite.width / ss) * scale_x)))
    target_h = max(1, int(round(sprite.height / ss)))
    if (target_w, target_h) != sprite.size:
        sprite = sprite.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # Subtle Gaussian softening so text looks silk-screened/pad-printed onto plastic, not vector-overlaid.
    if print_blur > 0.05:
        bpad = int(math.ceil(print_blur * 3.0)) + 2
        padded = Image.new("RGBA", (sprite.width + bpad * 2, sprite.height + bpad * 2), (0, 0, 0, 0))
        padded.paste(sprite, (bpad, bpad))
        sprite = padded.filter(ImageFilter.GaussianBlur(radius=print_blur))

    if alpha < 255:
        a_ch = sprite.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0)))
        sprite.putalpha(a_ch)

    return sprite


def _paste_sprite_fit(
    dst_rgb: Image.Image,
    sprite: Image.Image,
    cx: float,
    cy: float,
    max_w: Optional[float] = None,
    max_h: Optional[float] = None,
    rotate_deg: float = 0.0,
) -> Tuple[int, int]:
    """Rotate, scale-to-fit (downscale only), and center-composite an RGBA sprite onto ``dst_rgb``."""
    img = sprite
    ang = rotate_deg % 360.0
    if abs(ang - 90.0) < 0.01:
        img = img.transpose(Image.Transpose.ROTATE_90)
    elif abs(ang - 270.0) < 0.01:
        img = img.transpose(Image.Transpose.ROTATE_270)
    elif abs(ang - 180.0) < 0.01:
        img = img.transpose(Image.Transpose.ROTATE_180)
    elif abs(ang) > 0.01:
        img = img.rotate(rotate_deg, resample=Image.Resampling.BICUBIC, expand=True)

    sw, sh = img.size
    scale = 1.0
    if max_w is not None and max_w > 1.0 and sw > max_w:
        scale = min(scale, max_w / sw)
    if max_h is not None and max_h > 1.0 and sh > max_h:
        scale = min(scale, max_h / sh)
    if scale < 0.999:
        nw = max(1, int(round(sw * scale)))
        nh = max(1, int(round(sh * scale)))
        img = img.resize((nw, nh), Image.Resampling.LANCZOS)
        sw, sh = nw, nh

    px = int(round(cx - sw * 0.5))
    py = int(round(cy - sh * 0.5))
    _composite_rgba(dst_rgb, img, px, py)
    return sw, sh


def _draw_small_label(
    dst_rgb: Image.Image,
    text: str,
    cx: float,
    cy: float,
    font_size: int,
    color: RGB,
    alpha: int = 235,
    bold: int = 0,
    max_w: Optional[float] = None,
    max_h: Optional[float] = None,
    tracking: float = 0.0,
    rotate_deg: float = 0.0,
    font_role: str = "semibold",
    print_blur: float = 0.0,
) -> Tuple[int, int]:
    """Render a crisp small label fitted safely within ``max_w`` x ``max_h``."""
    spr = _render_text_sprite(
        [(text, color)],
        font_size=font_size,
        alpha=alpha,
        bold=bold,
        tracking=tracking,
        font_role=font_role,
        supersample=2,
        print_blur=print_blur,
    )
    return _paste_sprite_fit(dst_rgb, spr, cx, cy, max_w=max_w, max_h=max_h, rotate_deg=rotate_deg)


def _draw_nintendo_oval(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    width: float,
    color: RGB,
    alpha: int = 215,
    rotate_deg: float = 0.0,
    max_w: Optional[float] = None,
    max_h: Optional[float] = None,
    print_blur: float = 0.0,
) -> None:
    """Draw the iconic Nintendo racetrack-oval wordmark procedurally at crisp 2x oversampling."""
    w_hi = max(84, int(round(width * 2.0)))
    h_hi = max(24, int(round(w_hi * 0.285)))
    spr = Image.new("RGBA", (w_hi + 12, h_hi + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")
    sw = max(2, int(round(h_hi * 0.11)))
    box = (6.0, 6.0, float(w_hi + 6), float(h_hi + 6))
    d.rounded_rectangle(box, radius=h_hi * 0.5, outline=_rgba(color, 255), width=sw)

    # Chunky geometric bold "Nintendo" lettering centered inside the racetrack oval.
    txt_spr = _render_text_sprite(
        [("Nintendo", color)],
        font_size=max(12, int(round(h_hi * 0.56))),
        bold=0,
        scale_x=0.90,
        tracking=max(0.5, h_hi * 0.02),
        font_role="black",
        supersample=2,
    )
    inner_w = w_hi - h_hi * 0.48
    inner_h = h_hi - sw * 2.9
    if txt_spr.width > inner_w or txt_spr.height > inner_h:
        sc = min(inner_w / max(1, txt_spr.width), inner_h / max(1, txt_spr.height))
        txt_spr = txt_spr.resize(
            (max(1, int(round(txt_spr.width * sc))), max(1, int(round(txt_spr.height * sc)))),
            Image.Resampling.LANCZOS,
        )
    tx = int(round((w_hi + 12 - txt_spr.width) * 0.5))
    ty = int(round((h_hi + 12 - txt_spr.height) * 0.5))
    spr.alpha_composite(txt_spr, (tx, ty))

    target_w = max(12, int(round(width)))
    target_h = max(4, int(round(target_w * spr.height / spr.width)))
    spr = spr.resize((target_w, target_h), Image.Resampling.LANCZOS)
    if print_blur > 0.05:
        bpad = int(math.ceil(print_blur * 3.0)) + 2
        padded = Image.new("RGBA", (spr.width + bpad * 2, spr.height + bpad * 2), (0, 0, 0, 0))
        padded.paste(spr, (bpad, bpad))
        spr = padded.filter(ImageFilter.GaussianBlur(radius=print_blur))
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy, max_w=max_w, max_h=max_h, rotate_deg=rotate_deg)


def _draw_playstation_emblem(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    size: float,
    monochrome_rgb: Optional[RGB] = None,
    alpha: int = 242,
) -> None:
    """Draw the iconic PlayStation standing-P + perspective-S emblem (4-color or chrome-white)."""
    if size < 8:
        return
    u = max(48.0, size * 2.5)
    w_hi = int(round(u * 1.45))
    h_hi = int(round(u * 1.18))
    ox = w_hi * 0.50
    oy = h_hi * 0.52
    spr = Image.new("RGBA", (w_hi, h_hi), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")

    def _p(nx: float, ny: float) -> Tuple[float, float]:
        return (ox + nx * u, oy + ny * u)

    c_p = monochrome_rgb if monochrome_rgb is not None else (216, 40, 48)
    c_s_l = monochrome_rgb if monochrome_rgb is not None else (238, 194, 34)
    c_s_m = monochrome_rgb if monochrome_rgb is not None else (38, 174, 130)
    c_s_r = monochrome_rgb if monochrome_rgb is not None else (44, 118, 214)

    # 1. Flat perspective S - left wing sweeping back-left behind the P stem.
    s_left = [
        _p(-0.14, 0.13),
        _p(-0.36, 0.19),
        _p(-0.52, 0.26),
        _p(-0.56, 0.33),
        _p(-0.50, 0.40),
        _p(-0.34, 0.45),
        _p(-0.16, 0.43),
        _p(-0.14, 0.34),
        _p(-0.29, 0.36),
        _p(-0.37, 0.33),
        _p(-0.34, 0.28),
        _p(-0.22, 0.24),
        _p(-0.14, 0.22),
    ]
    d.polygon(s_left, fill=_rgba(c_s_l, 255))

    # 2. Flat perspective S - right-mid bend (green in 4-color mode).
    s_mid = [
        _p(0.11, 0.19),
        _p(0.28, 0.14),
        _p(0.44, 0.17),
        _p(0.54, 0.23),
        _p(0.54, 0.31),
        _p(0.41, 0.35),
        _p(0.32, 0.27),
        _p(0.34, 0.24),
        _p(0.23, 0.23),
        _p(0.11, 0.27),
    ]
    d.polygon(s_mid, fill=_rgba(c_s_m, 255))

    # 3. Flat perspective S - front-right sweeping tail (blue in 4-color mode).
    s_front = [
        _p(0.54, 0.29),
        _p(0.46, 0.37),
        _p(0.28, 0.44),
        _p(0.11, 0.48),
        _p(0.11, 0.38),
        _p(0.27, 0.34),
        _p(0.39, 0.29),
    ]
    d.polygon(s_front, fill=_rgba(c_s_r, 255))

    # 4. Upright standing P stem + iconic open-cut right loop.
    p_stem = [
        _p(-0.11, -0.46),
        _p(0.08, -0.41),
        _p(0.08, 0.47),
        _p(-0.11, 0.41),
    ]
    d.polygon(p_stem, fill=_rgba(c_p, 255))

    p_loop = [
        _p(0.11, -0.40),
        _p(0.27, -0.34),
        _p(0.37, -0.21),
        _p(0.39, -0.05),
        _p(0.35, 0.10),
        _p(0.24, 0.17),
        _p(0.11, 0.13),
        _p(0.11, 0.01),
        _p(0.19, 0.03),
        _p(0.22, -0.06),
        _p(0.20, -0.17),
        _p(0.11, -0.21),
    ]
    d.polygon(p_loop, fill=_rgba(c_p, 255))

    bb = spr.getbbox()
    if bb is not None:
        spr = spr.crop(bb)
    out_w = max(8, int(round(size * 1.25)))
    out_h = max(8, int(round(out_w * spr.height / max(1, spr.width))))
    spr = spr.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy)


def _draw_sega_wordmark(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    width: float,
    color: RGB = (38, 120, 224),
    alpha: int = 235,
    rotate_deg: float = 0.0,
    max_w: Optional[float] = None,
    max_h: Optional[float] = None,
) -> None:
    """Draw the iconic SEGA double-line inline geometric wordmark."""
    W, H = 460, 128
    # Draw outer thick strokes in alpha mask, then punch out thin inner spine channel!
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)

    def _stroke_path(pts: Sequence[Tuple[float, float]], lw: int, val: int) -> None:
        r = lw * 0.5
        for i in range(len(pts) - 1):
            md.line([pts[i], pts[i + 1]], fill=val, width=lw)
        for px, py in pts:
            md.ellipse([px - r, py - r, px + r, py + r], fill=val)

    y_top, y_mid, y_bot = 24.0, 64.0, 104.0
    # 4 iconic geometric inline letters: S, E, G, A.
    letters_paths: List[List[Tuple[float, float]]] = [
        # S
        [(106, y_top), (38, y_top), (26, 40), (38, y_mid), (94, y_mid), (108, 84), (94, y_bot), (24, y_bot)],
        # E outer C-bracket
        [(214, y_top), (140, y_top), (140, y_bot), (214, y_bot)],
        # E middle bar
        [(144, y_mid), (202, y_mid)],
        # G
        [(324, y_top), (256, y_top), (242, 46), (242, 82), (256, y_bot), (322, y_bot), (322, y_mid), (284, y_mid)],
        # A
        [(352, y_bot), (394, y_top), (436, y_bot)],
        # A crossbar
        [(372, 78), (416, 78)],
    ]

    for path in letters_paths:
        _stroke_path(path, lw=28, val=255)
    for path in letters_paths:
        _stroke_path(path, lw=9, val=0)

    spr = Image.new("RGBA", (W, H), (color[0], color[1], color[2], 255))
    spr.putalpha(mask)
    bb = spr.getbbox()
    if bb is not None:
        spr = spr.crop(bb)
    out_w = max(16, int(round(width)))
    out_h = max(6, int(round(out_w * spr.height / max(1, spr.width))))
    spr = spr.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy, max_w=max_w, max_h=max_h, rotate_deg=rotate_deg)


def _draw_snk_wordmark(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    width: float,
    color: RGB = (44, 154, 232),
    alpha: int = 238,
    rotate_deg: float = 0.0,
    max_w: Optional[float] = None,
    max_h: Optional[float] = None,
) -> None:
    """Draw the iconic chunky chamfered geometric SNK block wordmark."""
    W, H = 360, 110
    spr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")
    col = _rgba(color, 255)
    cut = (0, 0, 0, 0)

    # S: bold chamfered block S
    d.polygon([(20, 14), (108, 14), (108, 36), (48, 36), (48, 44), (108, 44), (108, 96), (16, 96), (16, 74), (78, 74), (78, 64), (16, 64)], fill=col)
    # N: bold heavy diagonal N
    d.polygon([(128, 96), (128, 14), (160, 14), (196, 62), (196, 14), (226, 14), (226, 96), (194, 96), (158, 48), (158, 96)], fill=col)
    # K: bold angular K
    d.polygon([(246, 14), (278, 14), (278, 44), (310, 14), (346, 14), (304, 54), (348, 96), (310, 96), (278, 64), (278, 96), (246, 96)], fill=col)
    _ = cut

    bb = spr.getbbox()
    if bb is not None:
        spr = spr.crop(bb)
    out_w = max(14, int(round(width)))
    out_h = max(6, int(round(out_w * spr.height / max(1, spr.width))))
    spr = spr.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy, max_w=max_w, max_h=max_h, rotate_deg=rotate_deg)


def _draw_bandai_emblem(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    size: float,
    alpha: int = 235,
) -> None:
    """Draw the iconic red Bandai square emblem with crisp stacked BAN / DAI lettering."""
    sz = max(48, int(round(size * 2.0)))
    spr = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")
    d.rounded_rectangle([2, 2, sz - 3, sz - 3], radius=sz * 0.14, fill=(212, 32, 42, 255))
    d.rounded_rectangle([5, 5, sz - 6, sz - 6], radius=sz * 0.10, outline=(255, 255, 255, 110), width=max(1, sz // 28))

    for row_idx, word in enumerate(("BAN", "DAI")):
        w_spr = _render_text_sprite([(word, (250, 250, 252))], font_size=max(12, int(sz * 0.34)), bold=max(1, sz // 36))
        max_rw = sz * 0.78
        max_rh = sz * 0.36
        if w_spr.width > max_rw or w_spr.height > max_rh:
            sc = min(max_rw / max(1, w_spr.width), max_rh / max(1, w_spr.height))
            w_spr = w_spr.resize(
                (max(1, int(round(w_spr.width * sc))), max(1, int(round(w_spr.height * sc)))),
                Image.Resampling.LANCZOS,
            )
        wx = int(round((sz - w_spr.width) * 0.5))
        wy = int(round(sz * (0.28 if row_idx == 0 else 0.70) - w_spr.height * 0.5))
        spr.alpha_composite(w_spr, (wx, wy))

    out_sz = max(12, int(round(size)))
    spr = spr.resize((out_sz, out_sz), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy)


def _draw_atari_fuji(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    size: float,
    color: RGB = (224, 110, 32),
    with_text: bool = False,
    alpha: int = 235,
) -> None:
    """Draw the iconic 3-prong symmetrical Atari Fuji emblem (+ optional ATARI label)."""
    u = max(48.0, size * 2.5)
    w_hi = int(round(u * 1.40))
    h_hi = int(round(u * (1.35 if with_text else 1.05)))
    ox = w_hi * 0.5
    top_y = u * 0.08
    bot_y = u * 0.86
    spr = Image.new("RGBA", (w_hi, h_hi), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")
    col = _rgba(color, 255)

    # Center vertical Fuji pillar.
    cw = u * 0.075
    d.rectangle([ox - cw, top_y, ox + cw, bot_y], fill=col)

    # Symmetrical curved left & right Fuji prongs flaring smoothly outward at base.
    steps = 16
    gap = u * 0.145
    pw = u * 0.11
    for sign in (-1.0, 1.0):
        outer: List[Tuple[float, float]] = []
        inner: List[Tuple[float, float]] = []
        for i in range(steps + 1):
            t = i / steps
            y = top_y + t * (bot_y - top_y)
            flare = (t ** 2.35) * (u * 0.44)
            x_in = ox + sign * (gap + flare)
            x_out = ox + sign * (gap + pw + flare * 1.08)
            outer.append((x_out, y))
            inner.append((x_in, y))
        inner.reverse()
        d.polygon(outer + inner, fill=col)

    if with_text:
        t_spr = _render_text_sprite(
            [("ATARI", color)],
            font_size=max(12, int(round(u * 0.25))),
            bold=max(1, int(round(u * 0.025))),
            tracking=u * 0.05,
        )
        max_tw = w_hi * 0.86
        if t_spr.width > max_tw:
            sc = max_tw / t_spr.width
            t_spr = t_spr.resize((max(1, int(round(t_spr.width * sc))), max(1, int(round(t_spr.height * sc)))), Image.Resampling.LANCZOS)
        tx = int(round((w_hi - t_spr.width) * 0.5))
        ty = int(round(bot_y + u * 0.10))
        spr.alpha_composite(t_spr, (tx, min(h_hi - t_spr.height, ty)))

    bb = spr.getbbox()
    if bb is not None:
        spr = spr.crop(bb)
    out_h = max(10, int(round(size * (1.28 if with_text else 1.0))))
    out_w = max(10, int(round(out_h * spr.width / max(1, spr.height))))
    spr = spr.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy)


def _draw_nec_wordmark(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    width: float,
    color: RGB = (30, 96, 198),
    alpha: int = 228,
) -> None:
    """Draw the crisp bold italic NEC wordmark."""
    spr = _render_text_sprite(
        [("NEC", color)],
        font_size=max(18, int(round(width * 0.48))),
        alpha=alpha,
        bold=max(2, int(round(width * 0.04))),
        italic_shear=0.18,
        scale_x=1.12,
        tracking=width * 0.04,
    )
    _paste_sprite_fit(dst_rgb, spr, cx, cy, max_w=width, max_h=width * 0.45)


def _draw_commodore_emblem(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    size: float,
    c_color: RGB = (40, 62, 138),
    alpha: int = 235,
) -> None:
    """Draw the iconic Commodore C= chicken-lips emblem."""
    sz = max(48, int(round(size * 2.4)))
    w_hi = int(round(sz * 1.25))
    spr = Image.new("RGBA", (w_hi, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr, "RGBA")
    r_out = sz * 0.44
    r_in = sz * 0.23
    ccx, ccy = sz * 0.48, sz * 0.50

    # Thick C arc (draw full circle, cut inner hole and right opening).
    mask = Image.new("L", (w_hi, sz), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([ccx - r_out, ccy - r_out, ccx + r_out, ccy + r_out], fill=255)
    md.ellipse([ccx - r_in, ccy - r_in, ccx + r_in, ccy + r_in], fill=0)
    md.rectangle([ccx + r_in * 0.45, ccy - r_out * 0.56, w_hi, ccy + r_out * 0.56], fill=0)
    c_layer = Image.new("RGBA", (w_hi, sz), (c_color[0], c_color[1], c_color[2], 255))
    c_layer.putalpha(mask)
    spr.alpha_composite(c_layer)

    # Iconic twin angled flag bars: upper blue/dark flag, lower crimson-red flag.
    fx0 = ccx + r_in * 0.48
    fx1 = w_hi - sz * 0.06
    fh = sz * 0.145
    gap = sz * 0.055
    d.polygon([(fx0, ccy - gap - fh), (fx1, ccy - gap - fh), (fx1 - sz * 0.09, ccy - gap), (fx0, ccy - gap)], fill=_rgba(c_color, 255))
    d.polygon([(fx0, ccy + gap), (fx1 - sz * 0.09, ccy + gap), (fx1, ccy + gap + fh), (fx0, ccy + gap + fh)], fill=(216, 44, 42, 255))

    bb = spr.getbbox()
    if bb is not None:
        spr = spr.crop(bb)
    out_h = max(10, int(round(size)))
    out_w = max(10, int(round(out_h * spr.width / max(1, spr.height))))
    spr = spr.resize((out_w, out_h), Image.Resampling.LANCZOS)
    if alpha < 255:
        spr.putalpha(spr.getchannel("A").point(lambda p: _clamp(p * (alpha / 255.0))))
    _paste_sprite_fit(dst_rgb, spr, cx, cy)


# --- PSP Glossy Piano-Black Lower Faceplate Renderer (LCD 720x75) ---

def _get_diagonal_gloss_map(size: Tuple[int, int]) -> Image.Image:
    """Return a cached smooth diagonal glass reflection luminance map (0..255)."""
    w, h = size
    key = f"diag_gloss_{w}x{h}"
    cached = _TEXTURE_CACHE.get(key)
    if cached is not None:
        return cached

    gw, gh = 192, 108
    vals = bytearray(gw * gh)
    for y in range(gh):
        v = y / max(1, gh - 1)
        row_off = y * gw
        for x in range(gw):
            u = x / max(1, gw - 1)
            # Continuous diagonal coordinate sweeping across left, right, top & bottom bands.
            t = 0.56 * u + 0.44 * v
            # Broad primary sheen + delicate secondary streak (left/top zone)
            # and complementary sheen + whisper (right/bottom zone).
            g1 = math.exp(-((t - 0.23) / 0.095) ** 2) * 0.72
            g2 = math.exp(-((t - 0.315) / 0.022) ** 2) * 0.55
            g3 = math.exp(-((t - 0.635) / 0.105) ** 2) * 0.62
            g4 = math.exp(-((t - 0.725) / 0.024) ** 2) * 0.42
            # Subtle ambient top-left glass lift.
            amb = max(0.0, (1.0 - t) * 0.14)
            val = min(1.0, g1 + g2 + g3 + g4 + amb)
            vals[row_off + x] = _clamp(val * 255.0)

    small = Image.frombytes("L", (gw, gh), bytes(vals))
    full = small.resize((w, h), Image.Resampling.BILINEAR)
    _TEXTURE_CACHE[key] = full
    return full


def _draw_psp_wordmark(
    dst_rgb: Image.Image,
    cx: float,
    cy: float,
    width: float,
    height: float,
    color: RGB = (224, 228, 236),
) -> None:
    """Draw the iconic wide sleek metallic-silver PSP wordmark matching psp_ref.png."""
    pad = 18
    pw = int(math.ceil(width)) + pad * 2
    ph = int(math.ceil(height)) + pad * 2
    ox = pad
    oy = pad

    t = max(4.2, height * 0.088)
    ht = t * 0.5
    gap = width * 0.082
    let_w = (width - gap * 2.0) / 3.0
    x_start = float(ox)
    y0 = float(oy) + ht
    y1 = float(oy) + height - ht
    ym = (y0 + y1) * 0.50

    def _p_pts(lx0: float) -> List[Tuple[float, float]]:
        lx1 = lx0 + let_w
        return [(lx0, y0), (lx1, y0), (lx1, ym), (lx0, ym), (lx0, y1)]

    def _s_pts(lx0: float) -> List[Tuple[float, float]]:
        lx1 = lx0 + let_w
        lxm = (lx0 + lx1) * 0.5
        return [(lx0, y1), (lxm, y1), (lxm, y0), (lx1, y0)]

    paths = [
        _p_pts(x_start),
        _s_pts(x_start + let_w + gap),
        _p_pts(x_start + (let_w + gap) * 2.0),
    ]

    # Build crisp alpha mask of the geometric PSP bars.
    mask = Image.new("L", (pw, ph), 0)
    md = ImageDraw.Draw(mask)
    for pts in paths:
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            md.rectangle([min(ax, bx) - ht, min(ay, by) - ht, max(ax, bx) + ht, max(ay, by) + ht], fill=255)

    # Soft recessed drop shadow underneath the metallic silver logo.
    sh_alpha = mask.filter(ImageFilter.GaussianBlur(radius=2.8)).point(lambda p: _clamp(p * 0.72))
    sh_layer = Image.new("RGBA", (pw, ph), (0, 0, 0, 255))
    sh_layer.putalpha(sh_alpha)

    # Subtle vertical silver-chrome gradient across the letters (brighter top, deeper bottom).
    grad_strip = Image.new("RGB", (1, 4))
    grad_strip.putpixel((0, 0), _shift(color, 18))
    grad_strip.putpixel((0, 1), color)
    grad_strip.putpixel((0, 2), _shift(color, -14))
    grad_strip.putpixel((0, 3), _shift(color, -28))
    metal_rgb = grad_strip.resize((pw, ph), Image.Resampling.BILINEAR)
    soft_mask = mask.filter(ImageFilter.GaussianBlur(radius=0.65))
    logo_rgba = metal_rgb.convert("RGBA")
    logo_rgba.putalpha(soft_mask.point(lambda p: _clamp(p * 0.94)))

    px = int(round(cx - pw * 0.5))
    py = int(round(cy - ph * 0.5))
    _composite_rgba(dst_rgb, sh_layer, px, py + 3)
    _composite_rgba(dst_rgb, logo_rgba, px, py)


def _draw_psp_real_button(
    dst_rgb: Image.Image,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    is_circle: bool = False,
) -> None:
    """Render a studio-lit 3D glossy PSP button with directional chrome rim & feathered glass reflection."""
    bw = x1 - x0
    bh = y1 - y0
    rad = bh * 0.5
    pad = 22
    pw = int(math.ceil(bw)) + pad * 2
    ph = int(math.ceil(bh)) + pad * 2
    bx0 = float(pad)
    by0 = float(pad)
    bx1 = bx0 + bw
    by1 = by0 + bh

    # 1. Soft dark recessed button-socket shadow in the piano-black faceplate.
    sh_mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(sh_mask).rounded_rectangle(
        [bx0 - 6.0, by0 - 4.0, bx1 + 6.0, by1 + 7.5],
        radius=rad + 6.0,
        fill=255,
    )
    sh_mask = sh_mask.filter(ImageFilter.GaussianBlur(radius=6.0)).point(lambda p: _clamp(p * 0.88))
    sh_rgba = Image.new("RGBA", (pw, ph), (0, 0, 0, 255))
    sh_rgba.putalpha(sh_mask)

    # 2. Subtle outer bezel recess catch-light along bottom/top socket lip.
    lip_mask = Image.new("L", (pw, ph), 0)
    ld = ImageDraw.Draw(lip_mask)
    ld.rounded_rectangle([bx0 - 4.5, by0 - 3.5, bx1 + 4.5, by1 + 4.5], radius=rad + 4.5, fill=255)
    ld.rounded_rectangle([bx0 - 1.5, by0 - 1.5, bx1 + 1.5, by1 + 1.5], radius=rad + 1.5, fill=0)
    lip_mask = lip_mask.filter(ImageFilter.GaussianBlur(radius=2.2))
    lip_grad = Image.new("RGB", (1, 5))
    lip_grad.putpixel((0, 0), (14, 15, 19))
    lip_grad.putpixel((0, 1), (8, 9, 12))
    lip_grad.putpixel((0, 2), (24, 26, 32))
    lip_grad.putpixel((0, 3), (62, 66, 74))
    lip_grad.putpixel((0, 4), (92, 96, 106))
    lip_rgba = lip_grad.resize((pw, ph), Image.Resampling.BILINEAR).convert("RGBA")
    lip_rgba.putalpha(lip_mask.point(lambda p: _clamp(p * 0.68)))

    # 3. Sculpted chrome-silver outer rim with realistic directional studio reflection
    # (gleaming bright top & bottom curves, deeper gunmetal-chrome on left/right flanks!).
    outer_mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(outer_mask).rounded_rectangle([bx0, by0, bx1, by1], radius=rad, fill=255)
    rim_w = 3.7
    inner_mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(inner_mask).rounded_rectangle(
        [bx0 + rim_w, by0 + rim_w, bx1 - rim_w, by1 - rim_w],
        radius=max(2.0, rad - rim_w),
        fill=255,
    )
    rim_ring = ImageChops.subtract(outer_mask, inner_mask).filter(ImageFilter.GaussianBlur(radius=0.65))

    # Build 2D directional metallic reflection map for the chrome rim.
    gw, gh = 48, 32
    rim_vals = bytearray(gw * gh * 3)
    for gy in range(gh):
        v = gy / max(1, gh - 1)
        # Bright on top curve (v~0.08) and bottom curve (v~0.92), deeper metallic in middle (v~0.50).
        v_top = math.exp(-((v - 0.06) / 0.24) ** 2) * 0.92
        v_bot = math.exp(-((v - 0.94) / 0.26) ** 2) * 0.78
        v_base = 0.26 + v_top + v_bot
        row_off = gy * gw * 3
        for gx in range(gw):
            u = gx / max(1, gw - 1)
            # Slightly softer brightness toward far left/right flanks so oval chrome bends in 3D.
            h_mod = 0.62 + 0.38 * math.sin(u * math.pi)
            lum = min(1.0, v_base * h_mod)
            r_c = _clamp(42 + lum * 158)
            g_c = _clamp(45 + lum * 161)
            b_c = _clamp(51 + lum * 167)
            idx = row_off + gx * 3
            rim_vals[idx] = r_c
            rim_vals[idx + 1] = g_c
            rim_vals[idx + 2] = b_c
    rim_tex = Image.frombytes("RGB", (gw, gh), bytes(rim_vals)).resize((pw, ph), Image.Resampling.BICUBIC)
    rim_rgba = rim_tex.convert("RGBA")
    rim_rgba.putalpha(rim_ring.point(lambda p: _clamp(p * 0.94)))

    # 4. Glossy piano-black domed interior face + Gaussian-feathered curved glass meniscus reflection!
    dome_grad = Image.new("RGB", (1, 7))
    dome_cols = (
        (26, 28, 34),
        (16, 18, 22),
        (9, 10, 13),
        (6, 7, 9),
        (9, 10, 13),
        (17, 19, 24),
        (28, 30, 36),
    )
    for i, col in enumerate(dome_cols):
        dome_grad.putpixel((0, i), col)
    dome_rgb = dome_grad.resize((pw, ph), Image.Resampling.BILINEAR)

    # Soft feathered top meniscus reflection strictly clipped inside the domed cap (ZERO hard box!).
    hl_mask = Image.new("L", (pw, ph), 0)
    hl_ins_x = bw * (0.18 if is_circle else 0.08)
    ImageDraw.Draw(hl_mask).rounded_rectangle(
        [bx0 + hl_ins_x, by0 + rim_w + 1.0, bx1 - hl_ins_x, by0 + bh * 0.43],
        radius=max(3.0, bh * 0.24),
        fill=255,
    )
    hl_mask = hl_mask.filter(ImageFilter.GaussianBlur(radius=max(5.0, bh * 0.11)))
    hl_mask = ImageChops.multiply(hl_mask, inner_mask).point(lambda p: _clamp(p * 0.24))
    hl_rgba = Image.new("RGBA", (pw, ph), (222, 228, 240, 255))
    hl_rgba.putalpha(hl_mask)

    # Subtle curved lower rim bounce inside the cap.
    bo_mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(bo_mask).rounded_rectangle(
        [bx0 + bw * 0.14, by1 - bh * 0.18, bx1 - bw * 0.14, by1 - rim_w],
        radius=max(2.0, bh * 0.10),
        fill=255,
    )
    bo_mask = bo_mask.filter(ImageFilter.GaussianBlur(radius=4.5))
    bo_mask = ImageChops.multiply(bo_mask, inner_mask).point(lambda p: _clamp(p * 0.16))
    bo_rgba = Image.new("RGBA", (pw, ph), (200, 206, 220, 255))
    bo_rgba.putalpha(bo_mask)

    dome_rgba = dome_rgb.convert("RGBA")
    dome_rgba.putalpha(inner_mask.filter(ImageFilter.GaussianBlur(radius=0.5)))

    px = int(round(x0 - pad))
    py = int(round(y0 - pad))
    _composite_rgba(dst_rgb, sh_rgba, px, py)
    _composite_rgba(dst_rgb, lip_rgba, px, py)
    _composite_rgba(dst_rgb, dome_rgba, px, py)
    _composite_rgba(dst_rgb, hl_rgba, px, py)
    _composite_rgba(dst_rgb, bo_rgba, px, py)
    _composite_rgba(dst_rgb, rim_rgba, px, py)


def _render_psp_bottom_bar(base_rgb: Image.Image, spec: StyleSpec, w: int, bar_h: int, offset_y: int) -> Image.Image:
    """Render photorealistic glossy piano-black PSP faceplate bar at 3x supersampling (matching psp_ref.png)."""
    ss = 3
    w3, h3 = w * ss, bar_h * ss

    # 1. Studio-lit glossy piano-black sculpted acrylic surface (smooth 2D contour + softbox vignette).
    gw, gh = 180, 64
    vals = bytearray(gw * gh * 3)
    for gy in range(gh):
        v = gy / max(1, gh - 1)
        # Sculpted upper curved acrylic reflection ridge (peaks smoothly around v=0.138 just like psp_ref.png),
        # rolling cleanly into deep obsidian piano-black (v=0.25..0.88), then refined satin lower bezel catch-light.
        upper_crest = math.exp(-((v - 0.132) / 0.060) ** 2) * 126.0
        upper_soft = math.exp(-((v - 0.148) / 0.082) ** 2) * 20.0
        lower_curve = math.exp(-((v - 0.62) / 0.24) ** 2) * 4.2
        # Refined satin chrome lower lip catch-light centered right on the bottom rim (v=0.947 -> 1x y=476).
        bottom_trim = math.exp(-((v - 0.947) / 0.021) ** 2) * 108.0
        lcd_recess = 1.0 - math.exp(-((v / 0.044) ** 2)) * 0.72

        row_off = gy * gw * 3
        for gx in range(gw):
            u = gx / max(1, gw - 1)
            # Smooth studio softbox horizontal falloff (graceful luminous sweep across width).
            h_studio = 0.78 + 0.22 * (math.sin(u * math.pi) ** 0.62)
            # Very faint broad oblique room reflection across the glossy black acrylic.
            diag_t = 0.62 * u + 0.38 * v
            faint_glass = math.exp(-((diag_t - 0.34) / 0.24) ** 2) * 5.0

            base_l = 4.2 * lcd_recess + (upper_crest + upper_soft) * h_studio + lower_curve * h_studio + faint_glass
            trim_l = bottom_trim * (0.78 + 0.22 * math.sin(u * math.pi))
            r_c = _clamp(base_l * 0.98 + trim_l * 0.96)
            g_c = _clamp(base_l * 0.99 + trim_l * 0.99)
            b_c = _clamp(base_l * 1.03 + trim_l * 1.05 + 1.0)
            idx = row_off + gx * 3
            vals[idx] = r_c
            vals[idx + 1] = g_c
            vals[idx + 2] = b_c

    layer3 = Image.frombytes("RGB", (gw, gh), bytes(vals)).resize((w3, h3), Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(layer3, "RGBA")
    fw, fh = float(w3), float(h3)
    sx = fw / 2160.0

    # 2. Recessed dark LCD edge lip right at top boundary.
    draw.rectangle([0, 0, fw, 6.0], fill=(3, 3, 5, 255))
    draw.line([(0, fh - 2.0), (fw, fh - 2.0)], fill=(8, 9, 12, 230), width=3)

    # 3. Button bar layout (proportional to psp_ref.png while showing complete HOME and START pills).
    row_cy = fh * 0.628
    btn_h = min(112.0, fh * 0.495)
    btn_r = btn_h * 0.50
    glyph_col = (214, 218, 226)

    # --- A. Far-left PlayStation HOME pill button ---
    home_cx = 114.0 * sx
    home_w = 174.0 * sx
    _draw_psp_real_button(layer3, home_cx - home_w * 0.5, row_cy - btn_r, home_cx + home_w * 0.5, row_cy + btn_r)
    _draw_playstation_emblem(layer3, home_cx, row_cy, size=btn_h * 0.56, monochrome_rgb=glyph_col, alpha=238)

    # --- B. VOL (-) round button, "VOL" label, VOL (+) round button ---
    vol_m_cx = 334.0 * sx
    vol_lbl_cx = 448.0 * sx
    vol_p_cx = 562.0 * sx

    _draw_psp_real_button(layer3, vol_m_cx - btn_r, row_cy - btn_r, vol_m_cx + btn_r, row_cy + btn_r, is_circle=True)
    m_len = btn_r * 0.36
    m_lw = max(3, int(round(btn_r * 0.088)))
    draw.line([(vol_m_cx - m_len, row_cy), (vol_m_cx + m_len, row_cy)], fill=_rgba(glyph_col, 238), width=m_lw)

    _draw_small_label(
        layer3,
        "VOL",
        vol_lbl_cx,
        row_cy,
        font_size=max(22, int(round(btn_h * 0.38))),
        color=(204, 208, 216),
        alpha=230,
        bold=0,
        max_w=(vol_p_cx - vol_m_cx - btn_h - 14.0),
        tracking=1.4,
        font_role="regular",
        print_blur=0.60,
    )

    _draw_psp_real_button(layer3, vol_p_cx - btn_r, row_cy - btn_r, vol_p_cx + btn_r, row_cy + btn_r, is_circle=True)
    p_len = btn_r * 0.36
    draw.line([(vol_p_cx - p_len, row_cy), (vol_p_cx + p_len, row_cy)], fill=_rgba(glyph_col, 238), width=m_lw)
    draw.line([(vol_p_cx, row_cy - p_len), (vol_p_cx, row_cy + p_len)], fill=_rgba(glyph_col, 238), width=m_lw)

    # --- C. Small recessed microphone oval slot (dark groove + delicate silver bottom catch-light) ---
    slot_cx = 690.0 * sx
    slot_w = 50.0 * sx
    slot_h = 19.0
    slot_patch_w = int(slot_w) + 24
    slot_patch_h = int(slot_h) + 24
    sp = Image.new("RGBA", (slot_patch_w, slot_patch_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sp, "RGBA")
    sx0, sy0 = 12.0, 12.0
    sx1, sy1 = sx0 + slot_w, sy0 + slot_h
    sd.rounded_rectangle([sx0 - 2.0, sy0 - 1.5, sx1 + 2.0, sy1 + 2.5], radius=(slot_h + 4.0) * 0.5, outline=(132, 138, 150, 160), width=2)
    sd.rounded_rectangle([sx0 - 1.5, sy0 - 2.0, sx1 + 1.5, sy1 - 1.5], radius=slot_h * 0.5, outline=(8, 9, 12, 230), width=2)
    sd.rounded_rectangle([sx0, sy0, sx1, sy1], radius=slot_h * 0.5, fill=(3, 4, 6, 255))
    sp = sp.filter(ImageFilter.GaussianBlur(radius=0.55))
    _composite_rgba(layer3, sp, int(round(slot_cx - slot_patch_w * 0.5)), int(round(row_cy - slot_patch_h * 0.5)))

    # --- D. Center iconic wide sleek metallic-silver "PSP" wordmark ---
    psp_cx = 1072.0 * sx
    psp_w = 548.0 * sx
    psp_h = min(74.0, btn_h * 0.67)
    _draw_psp_wordmark(layer3, psp_cx, row_cy, psp_w, psp_h, color=(226, 230, 238))

    # --- E. Display / Brightness button (oval squircle + rounded-rectangle screen glyph) ---
    disp_cx = 1456.0 * sx
    disp_hw = btn_r * 1.14
    _draw_psp_real_button(layer3, disp_cx - disp_hw, row_cy - btn_r, disp_cx + disp_hw, row_cy + btn_r, is_circle=True)
    dw = btn_r * 0.90
    dh = btn_r * 0.70
    icon_patch = Image.new("RGBA", (int(dw) + 20, int(dh) + 20), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(icon_patch, "RGBA")
    idraw.rounded_rectangle(
        [10.0, 10.0, 10.0 + dw, 10.0 + dh],
        radius=dh * 0.30,
        fill=None,
        outline=_rgba(glyph_col, 236),
        width=max(3, int(round(btn_r * 0.082))),
    )
    icon_patch = icon_patch.filter(ImageFilter.GaussianBlur(radius=0.55))
    _composite_rgba(layer3, icon_patch, int(round(disp_cx - icon_patch.width * 0.5)), int(round(row_cy - icon_patch.height * 0.5)))

    # --- F. Sound / Note round button (delicate crisp eighth-note glyph) ---
    snd_cx = 1598.0 * sx
    _draw_psp_real_button(layer3, snd_cx - btn_r, row_cy - btn_r, snd_cx + btn_r, row_cy + btn_r, is_circle=True)
    np_sz = int(btn_h)
    note_patch = Image.new("RGBA", (np_sz, np_sz), (0, 0, 0, 0))
    nd = ImageDraw.Draw(note_patch, "RGBA")
    ncx, ncy = np_sz * 0.5, np_sz * 0.5
    nr_x = btn_r * 0.21
    nr_y = btn_r * 0.16
    nx = ncx - btn_r * 0.10
    ny = ncy + btn_r * 0.24
    nd.ellipse([nx - nr_x, ny - nr_y, nx + nr_x, ny + nr_y], fill=_rgba(glyph_col, 236))
    stem_x = nx + nr_x * 0.78
    stem_top = ncy - btn_r * 0.40
    stem_w = max(3, int(round(btn_r * 0.082)))
    nd.line([(stem_x, ny), (stem_x, stem_top)], fill=_rgba(glyph_col, 236), width=stem_w)
    flag_pts = [
        (stem_x, stem_top),
        (stem_x + btn_r * 0.28, stem_top + btn_r * 0.14),
        (stem_x + btn_r * 0.34, stem_top + btn_r * 0.32),
        (stem_x + btn_r * 0.20, stem_top + btn_r * 0.45),
        (stem_x + btn_r * 0.23, stem_top + btn_r * 0.30),
        (stem_x, stem_top + btn_r * 0.16),
    ]
    nd.polygon(flag_pts, fill=_rgba(glyph_col, 236))
    note_patch = note_patch.filter(ImageFilter.GaussianBlur(radius=0.55))
    _composite_rgba(layer3, note_patch, int(round(snd_cx - ncx)), int(round(row_cy - ncy)))

    # --- G. "SELECT" and "START" glossy pill buttons ---
    sel_cx = 1796.0 * sx
    sta_cx = 2028.0 * sx
    pill_w = 212.0 * sx
    for p_cx, label in ((sel_cx, "SELECT"), (sta_cx, "START")):
        _draw_psp_real_button(layer3, p_cx - pill_w * 0.5, row_cy - btn_r, p_cx + pill_w * 0.5, row_cy + btn_r)
        _draw_small_label(
            layer3,
            label,
            p_cx,
            row_cy,
            font_size=max(22, int(round(btn_h * 0.365))),
            color=glyph_col,
            alpha=234,
            bold=0,
            max_w=pill_w * 0.80,
            max_h=btn_h * 0.54,
            tracking=1.2,
            font_role="regular",
            print_blur=0.60,
        )

    out_1x = layer3.resize((w, bar_h), Image.Resampling.LANCZOS)
    # Microscopic glossy-surface anti-banding micro-grain (~0.6%).
    return _apply_surface_grain(out_1x, seed=9101, amplitude=1.2)


# --- Handheld Realistic Screen Bezel/Lens Renderer ---

@dataclass(frozen=True)
class HandheldSpec:
    lens: RGB                        # Soft mid-tone dark bezel color near viewport center
    edge: RGB                        # Deep outer-edge vignette color (near-black)
    shell: RGB                       # Authentic hardware accent reference color
    lens_gloss: float = 0.70         # Very faint broad glass reflection gain
    grain_amp: float = 2.6           # Subtle 1-2% micro-texture / grain amplitude
    grain_seed: int = 1001
    led_color: Optional[RGB] = None
    led_y_frac: float = 0.40
    led_arcs: int = 0
    recessed_led: bool = False
    bloom_scale: float = 0.95
    bloom_strength: float = 0.90
    dual_lines: Optional[Tuple[RGB, RGB]] = None  # GB vertical right-band accent lines (left_col, right_col)
    frame_line: Optional[RGB] = None              # Only where real hardware has a thin printed inner bezel line (GG)
    rgb_pips: bool = False
    emblem: str = "none"  # "nintendo", "sega", "snk", "bandai", "atari", "none"
    mode: str = "lens"    # "lens", "psp", "vb"


BLACK: RGB = (0, 0, 0)  # Game Boy, Color and Advance: plain black, as their own screens

HANDHELD_SPECS: Dict[str, HandheldSpec] = {
    "gb": HandheldSpec(
        lens=BLACK,
        edge=BLACK,
        shell=(201, 197, 188),
        lens_gloss=0.0,
        grain_amp=0.0,
        grain_seed=1001,
        led_color=(250, 26, 20),
        led_y_frac=0.482,
        led_arcs=0,
        bloom_scale=1.42,            # Wide atmospheric red LED bleed across left bezel (as in gb_ref.png)
        bloom_strength=1.24,
        dual_lines=((80, 96, 180), (192, 68, 142)),  # Sleek thin vertical navy + magenta lines (gb_ref.png)
        emblem="nintendo",
    ),
    "gbc": HandheldSpec(
        lens=BLACK,
        edge=BLACK,
        shell=(24, 140, 148),
        lens_gloss=0.0,
        grain_amp=0.0,
        grain_seed=1002,
        led_color=(244, 28, 22),
        led_y_frac=0.382,
        led_arcs=3,
        recessed_led=True,
        bloom_scale=0.76,
        bloom_strength=0.84,
        emblem="nintendo",
    ),
    "gba": HandheldSpec(
        lens=BLACK,
        edge=BLACK,
        shell=(79, 69, 158),
        lens_gloss=0.0,
        grain_amp=0.0,
        grain_seed=1003,
        led_color=(42, 226, 86),
        led_y_frac=0.40,
        bloom_scale=0.98,
        bloom_strength=0.92,
        emblem="nintendo",
    ),
    "gg": HandheldSpec(
        lens=(17, 19, 22),           # Glossy obsidian-black Sega Game Gear lens
        edge=(4, 5, 7),
        shell=(30, 32, 38),
        lens_gloss=0.78,
        grain_amp=1.6,
        grain_seed=1004,
        led_color=(244, 34, 28),
        led_y_frac=0.36,
        bloom_scale=0.98,
        bloom_strength=0.92,
        frame_line=(106, 112, 124),  # Real Game Gear thin subtle printed bezel hairline
        rgb_pips=True,
        emblem="sega",
    ),
    "ngp": HandheldSpec(
        lens=(24, 26, 30),           # Satin cool-graphite charcoal glass lens
        edge=(7, 8, 10),
        shell=(194, 199, 208),
        lens_gloss=0.66,
        grain_amp=1.8,
        grain_seed=1005,
        led_color=(244, 34, 28),
        led_y_frac=0.34,
        bloom_scale=0.94,
        bloom_strength=0.88,
        emblem="snk",
    ),
    "ngpc": HandheldSpec(
        lens=(16, 21, 30),           # Glossy deep midnight-navy black glass lens
        edge=(4, 6, 11),
        shell=(36, 79, 148),
        lens_gloss=0.80,
        grain_amp=1.6,
        grain_seed=1006,
        led_color=(246, 32, 26),
        led_y_frac=0.34,
        bloom_scale=0.98,
        bloom_strength=0.92,
        emblem="snk",
    ),
    "ws": HandheldSpec(
        lens=(25, 27, 33),           # Cool matte gunmetal-slate bezel
        edge=(8, 9, 12),
        shell=(208, 213, 220),
        lens_gloss=0.64,
        grain_amp=1.8,
        grain_seed=1007,
        led_color=(48, 220, 96),
        led_y_frac=0.38,
        bloom_scale=0.94,
        bloom_strength=0.88,
        emblem="bandai",
    ),
    "wsc": HandheldSpec(
        lens=(18, 24, 32),           # Cool glossy steel-charcoal lens
        edge=(6, 8, 13),
        shell=(184, 205, 226),
        lens_gloss=0.78,
        grain_amp=1.6,
        grain_seed=1008,
        led_color=(48, 228, 108),
        led_y_frac=0.38,
        bloom_scale=0.98,
        bloom_strength=0.90,
        emblem="bandai",
    ),
    "lynx": HandheldSpec(
        lens=(17, 18, 21),           # Deep matte carbon-black Atari Lynx bezel
        edge=(4, 5, 6),
        shell=(58, 61, 68),
        lens_gloss=0.62,
        grain_amp=1.9,
        grain_seed=1009,
        led_color=(246, 144, 28),
        led_y_frac=0.36,
        bloom_scale=1.05,
        bloom_strength=0.95,
        emblem="atari",
    ),
    "pokemini": HandheldSpec(
        lens=(18, 23, 33),           # Satin deep sapphire-charcoal glass lens
        edge=(5, 8, 13),
        shell=(59, 147, 216),
        lens_gloss=0.76,
        grain_amp=1.7,
        grain_seed=1010,
        led_color=(46, 224, 98),
        led_y_frac=0.38,
        bloom_scale=0.96,
        bloom_strength=0.90,
        emblem="nintendo",
    ),
    "psp": HandheldSpec(
        lens=(10, 11, 14),
        edge=(4, 4, 6),
        shell=(14, 15, 20),
        mode="psp",
    ),
    "vb": HandheldSpec(
        lens=(13, 11, 13),           # Pitch-matte black optical visor interior
        edge=(4, 3, 4),
        shell=(200, 29, 37),
        lens_gloss=0.32,
        grain_amp=1.8,
        grain_seed=1012,
        led_color=(255, 28, 26),
        emblem="nintendo",
        mode="vb",
    ),
}


def _rounded_rect_poly(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    r_tl: float,
    r_tr: float,
    r_br: float,
    r_bl: float,
    side_bow: float = 0.0,
    steps: int = 24,
) -> List[Tuple[float, float]]:
    """Build a smooth polygon for a rectangle with independent per-corner radii & optional bowed sides."""
    w = max(1.0, x1 - x0)
    h = max(1.0, y1 - y0)

    def _fit_pair(a: float, b: float, limit: float) -> Tuple[float, float]:
        a = max(0.0, a)
        b = max(0.0, b)
        if a + b > limit and (a + b) > 0:
            s = limit / (a + b)
            return a * s, b * s
        return a, b

    r_tl, r_tr = _fit_pair(r_tl, r_tr, w)
    r_bl, r_br = _fit_pair(r_bl, r_br, w)
    r_tl, r_bl = _fit_pair(r_tl, r_bl, h)
    r_tr, r_br = _fit_pair(r_tr, r_br, h)

    pts: List[Tuple[float, float]] = []

    def _arc(cx: float, cy: float, r: float, a0: float, a1: float) -> None:
        if r <= 0.5:
            pts.append((cx, cy))
            return
        for i in range(steps + 1):
            ang = a0 + (a1 - a0) * (i / steps)
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))

    # 1. Top-left arc (left -> top).
    _arc(x0 + r_tl, y0 + r_tl, r_tl, math.pi, 1.5 * math.pi)
    # 2. Top-right arc (top -> right).
    _arc(x1 - r_tr, y0 + r_tr, r_tr, 1.5 * math.pi, 2.0 * math.pi)
    # Optional C1-smooth bowed right vertical edge (zero tangent kink at corners).
    if abs(side_bow) > 0.25 and (y1 - r_br) > (y0 + r_tr + 4.0):
        ry0, ry1 = y0 + r_tr, y1 - r_br
        for i in range(1, 20):
            t = i / 20.0
            bow = side_bow * (math.sin(t * math.pi) ** 2)
            pts.append((x1 + bow, ry0 + t * (ry1 - ry0)))
    # 3. Bottom-right arc (right -> bottom).
    _arc(x1 - r_br, y1 - r_br, r_br, 0.0, 0.5 * math.pi)
    # 4. Bottom-left arc (bottom -> left).
    _arc(x0 + r_bl, y1 - r_bl, r_bl, 0.5 * math.pi, math.pi)
    # Optional C1-smooth bowed left vertical edge (zero tangent kink at corners).
    if abs(side_bow) > 0.25 and (y1 - r_bl) > (y0 + r_tl + 4.0):
        ly0, ly1 = y1 - r_bl, y0 + r_tl
        for i in range(1, 20):
            t = i / 20.0
            bow = side_bow * (math.sin(t * math.pi) ** 2)
            pts.append((x0 - bow, ly0 + t * (ly1 - ly0)))

    return pts


def _build_realistic_bezel_surface(
    size2: Tuple[int, int],
    vp2: Tuple[int, int, int, int],
    bezel_mid: RGB,
    bezel_edge: RGB,
    gloss_strength: float,
    outer_tint_rgb: Optional[RGB] = None,
    outer_tint_strength: float = 0.0,
) -> Image.Image:
    """Create a realistic dark handheld bezel surface with soft wide gradients, outer vignette, and faint broad glass sheen."""
    w2, h2 = size2
    vx2, vy2, vw2, vh2 = vp2
    gw, gh = 180, 120
    vx_n = vx2 / max(1.0, float(w2))
    rx_n = (vx2 + vw2) / max(1.0, float(w2))
    vy_n = vy2 / max(1.0, float(h2))
    by_n = (vy2 + vh2) / max(1.0, float(h2))
    is_letterbox = vx2 == 0 and vw2 >= w2 and (vy2 > 0 or (vy2 + vh2) < h2)

    vals = bytearray(gw * gh * 3)
    for gy in range(gh):
        v = gy / max(1, gh - 1)
        # Gentle vertical ambient room-light falloff (soft peak around upper-middle, darker top & bottom).
        v_light = 0.56 + 0.48 * math.exp(-((v - 0.44) / 0.44) ** 2)
        row_off = gy * gw * 3
        for gx in range(gw):
            u = gx / max(1, gw - 1)
            if is_letterbox:
                # Distance from outer top/bottom edges toward viewport.
                if v < vy_n and vy_n > 1e-4:
                    t_edge = min(1.0, v / vy_n)
                elif v > by_n and (1.0 - by_n) > 1e-4:
                    t_edge = min(1.0, (1.0 - v) / (1.0 - by_n))
                else:
                    t_edge = 1.0
                # Also add gentle horizontal outer-corner vignette on letterboxed strips.
                h_vig = 0.72 + 0.28 * (math.sin(u * math.pi) ** 0.65)
                t_vig = (t_edge ** 0.62) * h_vig
                band_factor = t_vig
            else:
                # Pillarboxed side bezel: smooth continuous horizontal vignette from outer edge -> viewport!
                if u < vx_n and vx_n > 1e-4:
                    t_h = min(1.0, u / vx_n)
                elif u > rx_n and (1.0 - rx_n) > 1e-4:
                    t_h = min(1.0, (1.0 - u) / (1.0 - rx_n))
                else:
                    t_h = 1.0
                # Soft smooth curve so outermost edge is deepest near-black and gently lifts inward.
                band_factor = (t_h ** 0.58) * v_light

            t_mix = max(0.0, min(1.0, band_factor))
            r_f = bezel_edge[0] * (1.0 - t_mix) + bezel_mid[0] * t_mix
            g_f = bezel_edge[1] * (1.0 - t_mix) + bezel_mid[1] * t_mix
            b_f = bezel_edge[2] * (1.0 - t_mix) + bezel_mid[2] * t_mix

            # Very faint, very broad oblique glass reflection (felt as natural smooth acrylic, NEVER a hard stripe!).
            diag = 0.56 * u + 0.44 * v
            sheen = (
                math.exp(-((diag - 0.30) / 0.26) ** 2) * 5.2
                + math.exp(-((diag - 0.74) / 0.28) ** 2) * 2.6
            ) * gloss_strength * (0.30 + 0.70 * t_mix)
            r_f += sheen * 0.96
            g_f += sheen * 0.99
            b_f += sheen * 1.05

            # Optional ultra-soft outer edge atmospheric tint (used subtly on Virtual Boy red visor hood).
            if outer_tint_rgb is not None and outer_tint_strength > 0.0:
                if is_letterbox:
                    d_out = min(v, 1.0 - v)
                    t_hood = math.exp(-((d_out / 0.022) ** 2)) * outer_tint_strength
                else:
                    d_out = min(u, 1.0 - u)
                    t_hood = math.exp(-((d_out / 0.012) ** 2)) * outer_tint_strength
                r_f += outer_tint_rgb[0] * t_hood
                g_f += outer_tint_rgb[1] * t_hood
                b_f += outer_tint_rgb[2] * t_hood

            idx = row_off + gx * 3
            vals[idx] = _clamp(r_f)
            vals[idx + 1] = _clamp(g_f)
            vals[idx + 2] = _clamp(b_f)

    surf = Image.frombytes("RGB", (gw, gh), bytes(vals)).resize((w2, h2), Image.Resampling.BICUBIC)
    return surf


def _draw_soft_lcd_shadow(
    dst_rgb: Image.Image,
    vp2: Tuple[int, int, int, int],
    shadow_radius: float = 5.5,
) -> None:
    """Draw a soft Gaussian-blurred recessed shadow around the LCD viewport opening (NO hard outline)."""
    w2, h2 = dst_rgb.size
    vx2, vy2, vw2, vh2 = vp2
    x0, y0, x1, y1 = float(vx2), float(vy2), float(vx2 + vw2), float(vy2 + vh2)

    # Create soft inward-to-outward Gaussian shadow bordering the LCD opening.
    sh_mask = Image.new("L", (w2, h2), 0)
    sd = ImageDraw.Draw(sh_mask)
    pad = max(2.0, shadow_radius * 0.65)
    sd.rectangle([x0 - pad, y0 - pad, x1 + pad, y1 + pad], fill=255)
    sh_mask = sh_mask.filter(ImageFilter.GaussianBlur(radius=shadow_radius))
    sh_mask = sh_mask.point(lambda p: _clamp(p * 0.82))

    shadow_rgba = Image.new("RGBA", (w2, h2), (2, 2, 3, 255))
    shadow_rgba.putalpha(sh_mask)
    blended = Image.alpha_composite(dst_rgb.convert("RGBA"), shadow_rgba).convert("RGB")
    dst_rgb.paste(blended, (0, 0))

    # Fill viewport interior with deep cavity black before LANCZOS downsampling so zero ringing bleeds across border.
    ImageDraw.Draw(dst_rgb).rectangle([x0, y0, x1, y1], fill=(2, 2, 3))


# Our own outlines of the GAME BOY and ADVANCE lettering: (outer shape, holes), y 58-320 and 100-280.
_GAME_BOY_SHAPES = (
    (((287, 72), (245, 60), (205, 58), (150, 72), (100, 108), (66, 165), (58, 215), (70, 265), (105, 302), (160, 320),
      (210, 314), (246, 298), (263, 190), (166, 190), (160, 238), (200, 238), (196, 262), (170, 268), (140, 258),
      (118, 230), (113, 200), (125, 165), (150, 135), (185, 117), (225, 112), (277, 126)), ()),
    (((228, 315), (330, 65), (406, 65), (440, 315), (386, 315), (374, 242), (318, 242), (290, 315)),
     (((340, 190), (370, 190), (358, 152)),)),
    (((400, 315), (495, 65), (551, 65), (576, 195), (628, 65), (692, 65), (699, 315), (648, 315), (641, 165),
      (580, 315), (543, 315), (516, 180), (468, 315)), ()),
    (((707, 315), (740, 65), (880, 65), (871, 125), (787, 125), (782, 160), (858, 160), (850, 218), (773, 218),
      (767, 257), (852, 257), (845, 315)), ()),
    (((912, 315), (950, 65), (1045, 65), (1085, 75), (1108, 105), (1108, 140), (1085, 180), (1108, 205), (1110, 240),
      (1095, 280), (1060, 308), (1030, 315)),
     (((998, 120), (1035, 120), (1050, 135), (1045, 155), (1030, 163), (992, 163)),
      ((983, 218), (1035, 218), (1050, 232), (1048, 250), (1030, 262), (976, 262)))),
    (((1232, 62), (1275, 72), (1307, 105), (1322, 160), (1312, 220), (1285, 275), (1245, 308), (1203, 319), (1160, 310),
      (1127, 275), (1113, 222), (1120, 160), (1147, 105), (1188, 72)),
     (((1226, 117), (1250, 127), (1266, 155), (1266, 195), (1250, 235), (1226, 258), (1204, 264), (1182, 254),
       (1167, 228), (1167, 188), (1180, 148), (1203, 123)),)),
    (((1292, 65), (1352, 65), (1384, 140), (1426, 65), (1490, 65), (1402, 210), (1388, 315), (1330, 315), (1347, 200)), ()),
)
_ADVANCE_SHAPES = (
    (((1485, 280), (1590, 100), (1640, 100), (1716, 238), (1716, 280), (1673, 280), (1610, 160), (1563, 238), (1610, 238),
      (1610, 280)), ()),
    (((1716, 100), (1860, 100), (1905, 118), (1930, 160), (1933, 200), (1915, 245), (1880, 272), (1840, 280), (1716, 280)),
     (((1765, 145), (1845, 145), (1872, 165), (1880, 190), (1870, 215), (1845, 235), (1765, 235)),)),
    (((1893, 100), (1950, 100), (2015, 213), (2072, 100), (2128, 100), (2030, 280), (1995, 280)), ()),
    (((2052, 280), (2158, 100), (2205, 100), (2282, 238), (2282, 280), (2242, 280), (2178, 160), (2130, 238), (2178, 238),
      (2178, 280)), ()),
    (((2282, 100), (2325, 100), (2443, 205), (2443, 100), (2490, 100), (2490, 280), (2455, 280), (2332, 175), (2332, 280),
      (2282, 280)), ()),
    (((2504, 118), (2522, 100), (2680, 100), (2698, 118), (2698, 172), (2650, 172), (2650, 145), (2555, 145), (2555, 235),
      (2650, 235), (2650, 207), (2698, 207), (2698, 262), (2680, 280), (2522, 280), (2504, 262)), ()),
    (((2712, 100), (2900, 100), (2900, 148), (2765, 148), (2765, 165), (2845, 165), (2845, 210), (2765, 210), (2765, 235),
      (2900, 235), (2900, 280), (2712, 280)), ()),
)


def _game_boy_lettering(height: int, color: RGB, advance: bool = False) -> Image.Image:
    """GAME BOY, or GAME BOY ADVANCE in one line, `height` pixels tall. It needs no font."""
    shapes = _GAME_BOY_SHAPES + (_ADVANCE_SHAPES if advance else ())
    x1 = 2910 if advance else 1500
    mask = Image.new("L", (x1 - 48, 282), 0)
    for outer, holes in shapes:
        letter = Image.new("L", mask.size, 0)
        d = ImageDraw.Draw(letter)
        d.polygon([(x - 48, y - 48) for x, y in outer], fill=255)
        for hole in holes:
            d.polygon([(x - 48, y - 48) for x, y in hole], fill=0)
        mask = ImageChops.lighter(mask, letter)
    # Rounds the corners of the polygons
    mask = mask.filter(ImageFilter.GaussianBlur(radius=5)).point(lambda v: max(0, min(255, (v - 96) * 4)))
    mask = mask.crop(mask.getbbox())
    mask = mask.resize((max(1, round(mask.width * height / mask.height)), height), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", mask.size, color + (255,))
    out.putalpha(mask)
    return out


def _build_gbc_wordmark_sprite(font_size: int) -> Image.Image:
    """Build authentic GAME BOY COLOR wordmark matching gbc_ref.png (Gill Sans Bold Italic + playful printed COLOR)."""
    gb_spr = _game_boy_lettering(int(round(font_size * 1.15)), (236, 236, 238))
    # Authentic satin-printed playful chunky multicolor "COLOR" (matching gbc_ref.png hue & bounce).
    color_segs: List[Tuple[str, RGB]] = [
        ("C", (198, 42, 74)),     # satin berry crimson
        ("O", (74, 62, 174)),     # rich indigo-violet
        ("L", (44, 156, 68)),     # rich emerald green
        ("O", (216, 176, 36)),    # warm golden-amber yellow
        ("R", (32, 148, 188)),    # cool cyan-teal blue
    ]
    col_sz = int(round(font_size * 1.22))
    col_spr = _render_text_sprite(
        color_segs,
        font_size=col_sz,
        bold=max(2, int(round(col_sz * 0.042))),
        tracking=-font_size * 0.045,
        char_tilts=(-9.0, 7.0, -6.0, 8.0, -5.0),
        char_scales=(1.04, 0.98, 1.07, 0.97, 1.05),
        font_role="playful",
        supersample=2,
        print_blur=0.65,
    )
    gap = max(8, int(round(font_size * 0.28)))
    out_w = gb_spr.width + gap + col_spr.width
    out_h = max(gb_spr.height, col_spr.height)
    combo = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    combo.alpha_composite(gb_spr, (0, (out_h - gb_spr.height) // 2))
    combo.alpha_composite(col_spr, (gb_spr.width + gap, (out_h - col_spr.height) // 2))
    return combo


def _draw_handheld_emblem(
    lens_surf: Image.Image,
    style: str,
    emblem: str,
    cx: float,
    cy: float,
    band_w2: float,
    is_hdmi: bool,
) -> None:
    """Draw a subtly pad-printed company/brand emblem on the handheld dark bezel."""
    if emblem == "none" or band_w2 < 54.0:
        return
    max_w = min(band_w2 * 0.62, 175.0 if is_hdmi else 112.0)
    if emblem == "nintendo":
        # Subtle low-contrast printed ink so it blends organically into the dark bezel (never clipart-loud).
        col = (94, 92, 96) if style == "gb" else ((88, 92, 98) if style == "gbc" else (112, 118, 130))
        alpha = 148 if style in ("gb", "gbc") else 162
        _draw_nintendo_oval(lens_surf, cx, cy, width=max_w, color=col, alpha=alpha, max_w=max_w, print_blur=0.65)
    elif emblem == "sega":
        _draw_sega_wordmark(lens_surf, cx, cy, width=min(max_w, 160.0), color=(44, 112, 198), alpha=188, max_w=max_w)
    elif emblem == "snk":
        col = (52, 136, 202) if style == "ngp" else (96, 168, 218)
        _draw_snk_wordmark(lens_surf, cx, cy, width=min(max_w * 0.84, 148.0), color=col, alpha=182, max_w=max_w)
    elif emblem == "bandai":
        sz = min(band_w2 * 0.42, 72.0)
        _draw_bandai_emblem(lens_surf, cx, cy, size=sz, alpha=186)
    elif emblem == "atari":
        sz = min(band_w2 * 0.44, 70.0)
        _draw_atari_fuji(lens_surf, cx, cy, size=sz, color=(212, 108, 30), with_text=(band_w2 >= 110.0), alpha=190)


def _draw_handheld_right_wordmark(
    lens_surf: Image.Image,
    style: str,
    rx_c: float,
    band_r2: float,
    h2: float,
    is_hdmi: bool,
) -> None:
    """Draw authentic printed-on-plastic vertical console wordmark on the handheld right bezel."""
    max_w = min(band_r2 * 0.48, 114.0 if is_hdmi else 58.0)
    if style in ("ws", "wsc", "lynx", "gba", "pokemini"):
        max_w = min(band_r2 * 0.52, 82.0)
    if max_w < 16.0:
        return

    if style == "gb":
        # Classic DMG: chunky heavy bold italic printed silver-white "GAME BOY" + small "TM" reading top-to-bottom (gb_ref.png).
        fs = 88 if is_hdmi else 62
        gb_spr = _game_boy_lettering(fs * 2, (238, 238, 240))
        tm_spr = _render_text_sprite(
            [("TM", (176, 178, 184))],
            font_size=max(12, int(round(fs * 0.5))),
            alpha=215,
            bold=0,
            font_role="semibold",
            supersample=2,
            print_blur=0.55,
        )
        gap = max(5, fs // 11)
        combo = Image.new("RGBA", (gb_spr.width + gap + tm_spr.width, gb_spr.height), (0, 0, 0, 0))
        combo.alpha_composite(gb_spr, (0, 0))
        combo.alpha_composite(tm_spr, (gb_spr.width + gap, max(0, gb_spr.height - tm_spr.height - 2)))
        cy = h2 * 0.512
        max_h = h2 * 0.315
        _paste_sprite_fit(
            lens_surf,
            combo,
            rx_c,
            cy,
            max_w=min(band_r2 * 0.56, 128.0 if is_hdmi else 68.0),
            max_h=max_h,
            rotate_deg=-90.0,
        )

    elif style == "gbc":
        # GBC: "GAME BOY COLOR" reading bottom-to-top (rotate +90) exactly like gbc_ref.png!
        fs = 74 if is_hdmi else 52
        spr = _build_gbc_wordmark_sprite(fs)
        _paste_sprite_fit(
            lens_surf,
            spr,
            rx_c,
            h2 * 0.50,
            max_w=min(band_r2 * 0.52, 118.0 if is_hdmi else 66.0),
            max_h=h2 * 0.55,
            rotate_deg=90.0,
        )

    elif style == "gba":
        spr = _game_boy_lettering(120, (238, 238, 240), advance=True)
        _paste_sprite_fit(lens_surf, spr, rx_c, h2 * 0.50, max_w=max_w, max_h=h2 * 0.62, rotate_deg=-90.0)

    elif style == "gg":
        fs = 72 if is_hdmi else 48
        spr = _render_text_sprite(
            [("GAME GEAR", (196, 202, 214))],
            font_size=fs,
            alpha=228,
            bold=0,
            italic_shear=0.04,
            scale_x=0.96,
            tracking=fs * 0.025,
            font_role="heavy_italic",
            supersample=2,
            print_blur=0.65,
        )
        _paste_sprite_fit(lens_surf, spr, rx_c, h2 * 0.58, max_w=min(band_r2 * 0.42, 92.0 if is_hdmi else 52.0), max_h=h2 * 0.45, rotate_deg=-90.0)

    elif style == "ngp":
        fs = 64 if is_hdmi else 44
        spr = _render_text_sprite(
            [("NEOGEO ", (198, 172, 96)), ("POCKET", (198, 204, 214))],
            font_size=fs,
            alpha=224,
            bold=0,
            italic_shear=0.06,
            scale_x=0.94,
            tracking=fs * 0.02,
            font_role="bold_italic",
            supersample=2,
            print_blur=0.65,
        )
        _paste_sprite_fit(lens_surf, spr, rx_c, h2 * 0.50, max_w=min(band_r2 * 0.40, 88.0 if is_hdmi else 50.0), max_h=h2 * 0.60, rotate_deg=-90.0)

    elif style == "ngpc":
        fs = 60 if is_hdmi else 42
        ng_spr = _render_text_sprite(
            [("NEOGEO POCKET", (190, 196, 208))],
            font_size=fs,
            alpha=225,
            bold=0,
            italic_shear=0.05,
            scale_x=0.92,
            font_role="bold_italic",
            supersample=2,
            print_blur=0.65,
        )
        col_segs = [
            ("C", (206, 48, 54)),
            ("O", (222, 154, 34)),
            ("L", (52, 172, 82)),
            ("O", (36, 152, 206)),
            ("R", (142, 86, 204)),
        ]
        c_spr = _render_text_sprite(
            col_segs,
            font_size=int(fs * 1.06),
            alpha=228,
            bold=0,
            tracking=fs * 0.025,
            font_role="rounded",
            supersample=2,
            print_blur=0.65,
        )
        gap = max(10, fs // 3)
        out_h = max(ng_spr.height, c_spr.height)
        combo = Image.new("RGBA", (ng_spr.width + gap + c_spr.width, out_h), (0, 0, 0, 0))
        combo.alpha_composite(ng_spr, (0, (out_h - ng_spr.height) // 2))
        combo.alpha_composite(c_spr, (ng_spr.width + gap, (out_h - c_spr.height) // 2))
        _paste_sprite_fit(lens_surf, combo, rx_c, h2 * 0.50, max_w=min(band_r2 * 0.40, 88.0 if is_hdmi else 50.0), max_h=h2 * 0.66, rotate_deg=-90.0)

    elif style == "ws":
        fs = 52
        spr = _render_text_sprite(
            [("WonderSwan", (202, 208, 218))],
            font_size=fs,
            alpha=225,
            bold=0,
            italic_shear=0.08,
            tracking=1.2,
            font_role="bold",
            supersample=2,
            print_blur=0.65,
        )
        _paste_sprite_fit(lens_surf, spr, rx_c, h2 * 0.50, max_w=max_w, max_h=h2 * 0.54, rotate_deg=-90.0)

    elif style == "wsc":
        fs = 48
        w_spr = _render_text_sprite(
            [("WonderSwan", (198, 204, 214))],
            font_size=fs,
            alpha=224,
            bold=0,
            italic_shear=0.08,
            font_role="bold",
            supersample=2,
            print_blur=0.65,
        )
        c_segs = [
            ("C", (60, 178, 224)),
            ("o", (74, 194, 122)),
            ("l", (226, 188, 50)),
            ("o", (224, 118, 60)),
            ("r", (206, 78, 138)),
        ]
        c_spr = _render_text_sprite(
            c_segs,
            font_size=int(fs * 1.04),
            alpha=228,
            bold=0,
            italic_shear=0.08,
            tracking=0.8,
            font_role="rounded",
            supersample=2,
            print_blur=0.65,
        )
        gap = 14
        out_h = max(w_spr.height, c_spr.height)
        combo = Image.new("RGBA", (w_spr.width + gap + c_spr.width, out_h), (0, 0, 0, 0))
        combo.alpha_composite(w_spr, (0, (out_h - w_spr.height) // 2))
        combo.alpha_composite(c_spr, (w_spr.width + gap, (out_h - c_spr.height) // 2))
        _paste_sprite_fit(lens_surf, combo, rx_c, h2 * 0.50, max_w=max_w, max_h=h2 * 0.64, rotate_deg=-90.0)

    elif style == "lynx":
        fs = 64
        spr = _render_text_sprite(
            [("LYNX", (222, 122, 28))],
            font_size=fs,
            alpha=230,
            bold=0,
            italic_shear=0.06,
            scale_x=1.14,
            tracking=4.5,
            font_role="heavy_italic",
            supersample=2,
            print_blur=0.65,
        )
        _paste_sprite_fit(lens_surf, spr, rx_c, h2 * 0.50, max_w=max_w, max_h=h2 * 0.34, rotate_deg=-90.0)

    elif style == "pokemini":
        fs = 52
        p_spr = _render_text_sprite(
            [("POKEMON", (226, 192, 42))],
            font_size=fs,
            alpha=230,
            bold=0,
            outline_color=(32, 68, 152, 210),
            outline_width=2,
            tracking=1.2,
            font_role="black",
            supersample=2,
            print_blur=0.65,
        )
        m_spr = _render_text_sprite(
            [("mini", (214, 220, 232))],
            font_size=int(fs * 0.88),
            alpha=226,
            bold=0,
            italic_shear=0.10,
            font_role="rounded",
            supersample=2,
            print_blur=0.65,
        )
        gap = 14
        out_h = max(p_spr.height, m_spr.height)
        combo = Image.new("RGBA", (p_spr.width + gap + m_spr.width, out_h), (0, 0, 0, 0))
        combo.alpha_composite(p_spr, (0, (out_h - p_spr.height) // 2))
        combo.alpha_composite(m_spr, (p_spr.width + gap, (out_h - m_spr.height) // 2))
        _paste_sprite_fit(lens_surf, combo, rx_c, h2 * 0.50, max_w=max_w, max_h=h2 * 0.56, rotate_deg=-90.0)


def _render_handheld_vb(canvas: Tuple[int, int], vp: Tuple[int, int, int, int]) -> Image.Image:
    """Render realistic Virtual Boy pitch-matte optical visor with soft crimson outer hood light falloff."""
    w, h = canvas
    vx, vy, vw, vh = vp
    w2, h2 = w * 2, h * 2
    vx2, vy2, vw2, vh2 = vx * 2, vy * 2, vw * 2, vh * 2
    hspec = HANDHELD_SPECS["vb"]

    # Pitch-matte black visor interior with ultra-soft crimson hood light falloff at outermost rim (NO flat red slab!).
    base = _build_realistic_bezel_surface(
        (w2, h2),
        (vx2, vy2, vw2, vh2),
        bezel_mid=hspec.lens,
        bezel_edge=hspec.edge,
        gloss_strength=hspec.lens_gloss,
        outer_tint_rgb=(128, 16, 22),
        outer_tint_strength=0.65,
    )
    red_glow = hspec.led_color or (255, 28, 26)
    left_w = max(0, vx)
    top_h = max(0, vy)

    if left_w == 0 and top_h > 0:
        # Letterboxed LCD (30px top & bottom -> 60px at 2x).
        top2 = float(vy2)
        bot_y0 = float(vy2 + vh2)
        top_cy = top2 * 0.48
        band_h = max(12.0, top2 - 12.0)

        # Draw wide red glow under POWER, then printed labels/emblem, then bright core over!
        _draw_photoreal_led(
            base,
            w2 * 0.068,
            top_cy,
            min(6.4, band_h * 0.14),
            red_glow,
            bloom_scale=1.18,
            bloom_strength=1.08,
            mode="under",
        )
        _draw_small_label(
            base,
            "POWER",
            w2 * 0.118,
            top_cy,
            font_size=max(14, int(round(band_h * 0.38))),
            color=(210, 200, 204),
            alpha=224,
            bold=0,
            max_h=band_h * 0.54,
            font_role="semibold",
            print_blur=0.55,
        )
        vb_spr = _render_text_sprite(
            [("VIRTUAL BOY", (208, 34, 40))],
            font_size=max(20, int(round(band_h * 0.64))),
            alpha=225,
            bold=0,
            italic_shear=0.05,
            scale_x=1.08,
            tracking=2.4,
            font_role="heavy_italic",
            supersample=2,
            print_blur=0.65,
        )
        _paste_sprite_fit(base, vb_spr, w2 * 0.50, top_cy, max_w=w2 * 0.40, max_h=band_h * 0.68)
        _draw_nintendo_oval(
            base,
            w2 * 0.895,
            top_cy,
            width=min(112.0, band_h * 2.7),
            color=(162, 34, 40),
            alpha=178,
            max_h=band_h * 0.62,
            print_blur=0.65,
        )
        _draw_photoreal_led(
            base,
            w2 * 0.068,
            top_cy,
            min(6.4, band_h * 0.14),
            red_glow,
            bloom_scale=1.18,
            bloom_strength=1.08,
            mode="over",
        )

        # Soft shadowed rubber nose-bridge contour along bottom visor (blurred, ZERO hard polygon lines).
        nb_layer = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
        nd = ImageDraw.Draw(nb_layer, "RGBA")
        nb_y0 = bot_y0 + 16.0
        bridge = [
            (w2 * 0.41, h2 + 4.0),
            (w2 * 0.46, nb_y0 + 6.0),
            (w2 * 0.50, nb_y0),
            (w2 * 0.54, nb_y0 + 6.0),
            (w2 * 0.59, h2 + 4.0),
        ]
        nd.polygon(bridge, fill=(22, 19, 24, 185))
        nb_layer = nb_layer.filter(ImageFilter.GaussianBlur(radius=4.5))
        _composite_rgba(base, nb_layer, 0, 0)

        _draw_soft_lcd_shadow(base, (vx2, vy2, vw2, vh2), shadow_radius=5.0)
    else:
        # Pillarboxed HDMI (23px left & right -> 46px at 2x).
        left_in_w = float(vx2)
        if left_in_w >= 18.0:
            lcx = left_in_w * 0.52
            _draw_small_label(
                base,
                "POWER",
                lcx,
                h2 * 0.43,
                font_size=17,
                color=(184, 174, 178),
                alpha=205,
                bold=0,
                max_w=left_in_w * 0.64,
                max_h=h2 * 0.11,
                rotate_deg=-90.0,
                font_role="semibold",
                print_blur=0.55,
            )
            _draw_photoreal_led(base, lcx, h2 * 0.34, min(5.4, left_in_w * 0.13), red_glow, bloom_scale=1.0, bloom_strength=0.95)

        right_in_x0 = float(vx2 + vw2)
        right_in_w = float(w2) - right_in_x0
        if right_in_w >= 18.0:
            rcx = right_in_x0 + right_in_w * 0.48
            vb_spr = _render_text_sprite(
                [("VIRTUAL BOY", (212, 36, 42))],
                font_size=26,
                alpha=220,
                bold=0,
                italic_shear=0.05,
                tracking=1.8,
                font_role="heavy_italic",
                supersample=2,
                print_blur=0.65,
            )
            _paste_sprite_fit(base, vb_spr, rcx, h2 * 0.50, max_w=right_in_w * 0.64, max_h=h2 * 0.44, rotate_deg=-90.0)

        _draw_soft_lcd_shadow(base, (vx2, vy2, vw2, vh2), shadow_radius=4.5)

    out_rgb = base.resize((w, h), Image.Resampling.LANCZOS)
    out_rgb = _apply_surface_grain(out_rgb, seed=hspec.grain_seed, amplitude=hspec.grain_amp)
    out = out_rgb.convert("RGBA")
    cl_x0, cl_y0 = max(0, vx), max(0, vy)
    cl_x1, cl_y1 = min(w, vx + vw), min(h, vy + vh)
    if cl_x1 > cl_x0 and cl_y1 > cl_y0:
        out.paste(Image.new("RGBA", (cl_x1 - cl_x0, cl_y1 - cl_y0), (0, 0, 0, 0)), (cl_x0, cl_y0))
    return out


def _render_handheld_lens(style: str, canvas: Tuple[int, int], vp: Tuple[int, int, int, int]) -> Image.Image:
    """Render a photorealistic handheld dark bezel/lens surround (matching gb_ref.png & gbc_ref.png)."""
    w, h = canvas
    vx, vy, vw, vh = vp
    hspec = HANDHELD_SPECS[style]
    is_hdmi = w >= 1000

    w2, h2 = w * 2, h * 2
    vx2, vy2, vw2, vh2 = vx * 2, vy * 2, vw * 2, vh * 2
    left_w = max(0, vx)
    right_w = max(0, w - (vx + vw))
    top_h = max(0, vy)
    bot_h = max(0, h - (vy + vh))

    # 1. Continuous, velvety dark bezel surface with soft wide gradients, outer vignette & faint broad glass sheen.
    if hspec.lens == BLACK:
        canvas2 = Image.new("RGB", (w2, h2), BLACK)
    else:
        canvas2 = _build_realistic_bezel_surface(
            (w2, h2),
            (vx2, vy2, vw2, vh2),
            bezel_mid=hspec.lens,
            bezel_edge=hspec.edge,
            gloss_strength=hspec.lens_gloss,
        )

    if left_w == 0 and right_w == 0 and (top_h > 0 or bot_h > 0):
        # Slim letterboxed horizontal surround (WonderSwan 8/9px, Lynx 10/11px on LCD):
        # Smooth dark glass bezel with edge vignette, soft LCD shadow, and delicate LED bloom.
        # Game Boy Advance has no bezel above or below the picture: plain black, without name or light
        if style != "gba" and hspec.led_color is not None and vy2 >= 10:
            _draw_photoreal_led(
                canvas2,
                w2 * 0.055,
                vy2 * 0.46,
                min(3.4, vy2 * 0.18),
                hspec.led_color,
                bloom_scale=0.85,
                bloom_strength=0.82,
            )
        _draw_soft_lcd_shadow(canvas2, (vx2, vy2, vw2, vh2), shadow_radius=3.5)
    else:
        # Pillarboxed side bezel bands (full immersive lens to canvas edges — NO artificial shell slabs or hard boxes!).
        band_l2 = float(vx2)
        band_r2 = float(w2 - (vx2 + vw2))
        lcx = band_l2 * 0.49
        rcx = float(vx2 + vw2) + band_r2 * 0.51

        # 2. Real-hardware Game Gear subtle thin printed inner bezel hairline (ONLY where real device has it).
        if hspec.frame_line is not None and min(band_l2, band_r2) >= 60.0:
            fi = 14.0 if is_hdmi else 10.0
            rad_gg = 28.0 if is_hdmi else 18.0
            hl_layer = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hl_layer, "RGBA")
            frame_poly = _rounded_rect_poly(
                fi,
                fi,
                float(w2) - fi,
                float(h2) - fi,
                rad_gg,
                rad_gg,
                rad_gg,
                rad_gg,
                steps=24,
            )
            hd.polygon(frame_poly, outline=_rgba(hspec.frame_line, 88), width=3 if is_hdmi else 2)
            hl_layer = hl_layer.filter(ImageFilter.GaussianBlur(radius=0.75))
            _composite_rgba(canvas2, hl_layer, 0, 0)

        # 3. Game Boy DMG iconic twin thin VERTICAL accent lines (navy left, magenta right) down upper right band.
        if hspec.dual_lines is not None:
            col_left, col_right = hspec.dual_lines
            line_w = max(5.2, min(10.5, band_r2 * 0.028))
            line_gap = max(6.0, min(12.5, band_r2 * 0.032))
            y_end = float(h2) * 0.345
            x_l = rcx - (line_gap * 0.5 + line_w)
            x_r = rcx + (line_gap * 0.5)

            # Render lines onto an RGBA strip with subtle top vignette & slight print softening.
            strip_pad = 12
            sx0 = max(0, int(math.floor(x_l)) - strip_pad)
            sx1 = min(w2, int(math.ceil(x_r + line_w)) + strip_pad)
            sh = int(math.ceil(y_end)) + strip_pad
            lines_rgba = Image.new("RGBA", (sx1 - sx0, sh), (0, 0, 0, 0))
            ld = ImageDraw.Draw(lines_rgba, "RGBA")
            ld.rectangle([x_l - sx0, 0.0, x_l - sx0 + line_w, y_end], fill=_rgba(col_left, 232))
            ld.rectangle([x_r - sx0, 0.0, x_r - sx0 + line_w, y_end], fill=_rgba(col_right, 232))
            lines_rgba = lines_rgba.filter(ImageFilter.GaussianBlur(radius=0.65))
            # Subtle vertical ambient falloff near very top edge (y=0) so stripes sit physically on the lens.
            v_fade = Image.new("L", (1, 5))
            for idx_v, val_v in enumerate((175, 225, 248, 255, 250)):
                v_fade.putpixel((0, idx_v), val_v)
            v_fade_full = v_fade.resize((sx1 - sx0, sh), Image.Resampling.BILINEAR)
            a_mod = ImageChops.multiply(lines_rgba.getchannel("A"), v_fade_full)
            lines_rgba.putalpha(a_mod)
            _composite_rgba(canvas2, lines_rgba, sx0, 0)

        # 4. Game Gear iconic 3 slanted RGB color pills above "GAME GEAR" on the right band (soft printed feel).
        if hspec.rgb_pips:
            pw = min(band_r2 * 0.30, 64.0 if is_hdmi else 40.0)
            ph = max(8.0, pw * 0.33)
            py_base = float(h2) * 0.19
            pips_layer = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pips_layer, "RGBA")
            rgb_cols = ((196, 42, 46), (42, 152, 76), (42, 108, 198))
            for idx, col in enumerate(rgb_cols):
                py = py_base + idx * (ph * 1.65)
                _draw_pill(pd, rcx, py, pw, ph, col, hspec.lens, angle_deg=-24.0)
            pips_layer = pips_layer.filter(ImageFilter.GaussianBlur(radius=0.65))
            _composite_rgba(canvas2, pips_layer, 0, 0)

        # 5. Left band: 2-pass physical LED lighting (wide bezel bleed -> crisp printed POWER -> LED core + subtle atmospheric veil!).
        if hspec.led_color is not None:
            led_y = float(h2) * hspec.led_y_frac
            if style == "gbc":
                led_r = max(7.6, min(16.0 if is_hdmi else 11.2, band_l2 * 0.060))
                led_x = band_l2 * 0.25
                lbl_x = band_l2 * 0.46
                arc_col = (122, 126, 132)
            elif hspec.led_arcs > 0:
                led_r = max(6.8, min(14.5 if is_hdmi else 9.6, band_l2 * 0.052))
                led_x = band_l2 * 0.27
                lbl_x = band_l2 * 0.47
                arc_col = (114, 118, 126)
            else:
                led_r = max(6.8, min(14.5 if is_hdmi else 9.4, band_l2 * 0.051))
                led_x = lcx
                lbl_x = lcx
                arc_col = (148, 152, 160)

            # Pass 1: wide & mid Gaussian bloom bathes the dark bezel surface behind POWER.
            _draw_photoreal_led(
                canvas2,
                led_x,
                led_y,
                led_r,
                hspec.led_color,
                bloom_scale=hspec.bloom_scale,
                bloom_strength=hspec.bloom_strength,
                recessed_ring=hspec.recessed_led,
                arcs=hspec.led_arcs,
                arc_color=arc_col,
                mode="under",
                ruby_dome=(style == "gbc"),
            )

            # Printed POWER label (sits cleanly on the red-lit bezel just like gb_ref.png / gbc_ref.png).
            if style == "gb":
                lbl_col = (240, 236, 234)
                lbl_role = "arial_bold"
                lbl_alpha = 240
                lbl_y = led_y + led_r * 3.15
                lbl_fs = max(14, min(28 if is_hdmi else 21, int(round(band_l2 * 0.128))))
            elif style == "gbc":
                lbl_col = (142, 146, 152)
                lbl_role = "regular"
                lbl_alpha = 222
                lbl_y = led_y + led_r * 3.48
                lbl_fs = max(14, min(28 if is_hdmi else 20, int(round(band_l2 * 0.125))))
            else:
                lbl_col = (182, 186, 196)
                lbl_role = "regular"
                lbl_alpha = 216
                lbl_y = led_y + led_r * 3.45
                lbl_fs = max(13, min(26 if is_hdmi else 18, int(round(band_l2 * 0.118))))

            _draw_small_label(
                canvas2,
                "POWER",
                lbl_x,
                lbl_y,
                font_size=lbl_fs,
                color=lbl_col,
                alpha=lbl_alpha,
                bold=0,
                max_w=band_l2 * 0.70,
                tracking=1.0 if is_hdmi else 0.5,
                font_role=lbl_role,
                print_blur=0.52,
            )

            # Lower left brand emblem (subtle silk-screened ink).
            _draw_handheld_emblem(canvas2, style, hspec.emblem, lcx, float(h2) * 0.86, band_l2, is_hdmi)

            # Pass 2: incandescent LED core + subtle atmospheric light veil over nearby ink.
            _draw_photoreal_led(
                canvas2,
                led_x,
                led_y,
                led_r,
                hspec.led_color,
                bloom_scale=hspec.bloom_scale,
                bloom_strength=hspec.bloom_strength,
                recessed_ring=False,
                arcs=0,
                mode="over",
                ruby_dome=(style == "gbc"),
            )
        else:
            _draw_handheld_emblem(canvas2, style, hspec.emblem, lcx, float(h2) * 0.86, band_l2, is_hdmi)

        # 6. Right band: authentic printed-on-plastic vertical console wordmark.
        _draw_handheld_right_wordmark(canvas2, style, rcx, band_r2, float(h2), is_hdmi)

        # 7. Soft Gaussian inner LCD recess shadow (ZERO hard outline wires!).
        _draw_soft_lcd_shadow(canvas2, (vx2, vy2, vw2, vh2), shadow_radius=6.5 if is_hdmi else 5.2)

    # 8. High-quality LANCZOS downsample 2x -> 1x + subtle 1-2% micro-grain (eliminates banding & synthetic smoothness).
    out_rgb = canvas2.resize((w, h), Image.Resampling.LANCZOS)
    out_rgb = _apply_surface_grain(out_rgb, seed=hspec.grain_seed, amplitude=hspec.grain_amp)
    out = out_rgb.convert("RGBA")

    # Guarantee viewport alpha == 0 and outside strictly opaque alpha == 255.
    cl_x0, cl_y0 = max(0, vx), max(0, vy)
    cl_x1, cl_y1 = min(w, vx + vw), min(h, vy + vh)
    if cl_x1 > cl_x0 and cl_y1 > cl_y0:
        out.paste(Image.new("RGBA", (cl_x1 - cl_x0, cl_y1 - cl_y0), (0, 0, 0, 0)), (cl_x0, cl_y0))
    return out


def _render_handheld(style: str, canvas: Tuple[int, int], vp: Tuple[int, int, int, int]) -> Image.Image:
    """Dispatch handheld screen-surround rendering."""
    hspec = HANDHELD_SPECS[style]
    if hspec.mode == "vb":
        return _render_handheld_vb(canvas, vp)
    if hspec.mode == "psp":
        w, h = canvas
        vx, vy, vw, vh = vp
        spec = STYLES["psp"]
        out_rgb = Image.new("RGB", (w, h), (4, 4, 6))
        bot_h = max(0, h - (vy + vh))
        if bot_h > 0:
            bar = _render_psp_bottom_bar(out_rgb, spec, w, bot_h, vy + vh)
            out_rgb.paste(bar, (0, vy + vh))
        img = out_rgb.convert("RGBA")
        cl_x0, cl_y0 = max(0, vx), max(0, vy)
        cl_x1, cl_y1 = min(w, vx + vw), min(h, vy + vh)
        if cl_x1 > cl_x0 and cl_y1 > cl_y0:
            img.paste(Image.new("RGBA", (cl_x1 - cl_x0, cl_y1 - cl_y0), (0, 0, 0, 0)), (cl_x0, cl_y0))
        return img
    return _render_handheld_lens(style, canvas, vp)


# --- Letterboxed Top & Bottom Strip Renderer (VB / WonderSwan / Lynx on LCD) ---

def _render_horizontal_strip(
    base_rgb: Image.Image,
    spec: StyleSpec,
    w: int,
    strip_h: int,
    position: str,
    offset_y: int,
) -> Image.Image:
    """Render top or bottom molded shell rail + bezel lip for letterboxed viewports."""
    crop = base_rgb.crop((0, offset_y, w, offset_y + strip_h))
    layer2 = crop.resize((w * 2, strip_h * 2), Image.Resampling.BILINEAR)
    draw = ImageDraw.Draw(layer2, "RGBA")
    w2, h2 = float(w * 2), float(strip_h * 2)

    # Adaptive dark glass bezel lip right next to the viewport edge.
    bz2 = min(14.0, max(4.0, h2 * 0.24))
    if position == "top":
        by0, by1 = h2 - bz2, h2
        sy0, sy1 = 2.0, h2 - bz2 - 2.0
    else:
        by0, by1 = 0.0, bz2
        sy0, sy1 = bz2 + 2.0, h2 - 2.0

    # Bezel lip + recessed inner seam.
    draw.rectangle([0, by0, w2, by1], fill=_rgba(spec.bezel, 255))
    if position == "top":
        draw.line([(0, by0), (w2, by0)], fill=_rgba(_shift(spec.shell, -44), 235), width=2)
        draw.line([(0, h2 - 2), (w2, h2 - 2)], fill=_rgba(_shift(spec.bezel, -22), 255), width=2)
    else:
        draw.line([(0, by1), (w2, by1)], fill=_rgba(_shift(spec.shell, -44), 235), width=2)
        draw.line([(0, 1), (w2, 1)], fill=_rgba(_shift(spec.bezel, -22), 255), width=2)

    sh2 = sy1 - sy0
    cy = (sy0 + sy1) / 2.0

    if sh2 >= 32.0:
        # Generous bar (e.g. Virtual Boy 30px top & bottom on LCD): sculpted visor details!
        if position == "top":
            _draw_rounded_rect(draw, (w2 * 0.36, sy0 + 4, w2 * 0.64, sy1 - 4), 8.0, fill=_rgba(spec.bezel, 235), outline=_rgba(_shift(spec.shell, 24), 160), width=2)
            _draw_speaker_grille(draw, "vents", w2 * 0.22, cy, w2 * 0.12, sh2 * 0.68, spec.shell)
            _draw_speaker_grille(draw, "vents", w2 * 0.78, cy, w2 * 0.12, sh2 * 0.68, spec.shell)
            draw.line([(w2 * 0.88, cy), (w2 * 0.96, cy)], fill=_rgba(spec.accent, 210), width=4)
            if spec.led:
                _draw_led(draw, w2 * 0.08, cy, min(7.0, sh2 * 0.18), spec.led)
        else:
            # Lower visor control strip: symmetrical dual D-pad accents + A/B + center dark bridge.
            _draw_rounded_rect(draw, (w2 * 0.38, sy0 + 4, w2 * 0.62, sy1 - 4), 8.0, fill=_rgba(spec.bezel, 235))
            d_sz = min(sh2 * 0.82, 38.0)
            _draw_dpad_cross(draw, w2 * 0.14, cy, d_sz, spec.dpad_color, spec.shell)
            _draw_dpad_cross(draw, w2 * 0.86, cy, d_sz, spec.dpad_color, spec.shell)
            br = min(sh2 * 0.26, 11.0)
            _draw_shaded_button(draw, w2 * 0.26, cy, br, spec.accent, rim=spec.button_rim)
            _draw_shaded_button(draw, w2 * 0.31, cy, br, spec.dpad_color, rim=spec.button_rim)
            _draw_shaded_button(draw, w2 * 0.69, cy, br, spec.dpad_color, rim=spec.button_rim)
            _draw_shaded_button(draw, w2 * 0.74, cy, br, spec.accent, rim=spec.button_rim)
            _draw_pill(draw, w2 * 0.46, cy, 40.0, 12.0, (52, 54, 62), spec.bezel)
            _draw_pill(draw, w2 * 0.54, cy, 40.0, 12.0, (52, 54, 62), spec.bezel)
    else:
        # Slim top/bottom handheld rail (WonderSwan 8-9px, Lynx 10-11px on LCD).
        if sh2 >= 8.0:
            draw.line([(w2 * 0.03, cy), (w2 * 0.14, cy)], fill=_rgba(spec.accent, 210), width=max(2, int(sh2 * 0.18)))
            draw.line([(w2 * 0.86, cy), (w2 * 0.97, cy)], fill=_rgba(spec.accent, 210), width=max(2, int(sh2 * 0.18)))
        if position == "top":
            if spec.led:
                _draw_led(draw, w2 * 0.07, cy, max(2.2, min(4.5, sh2 * 0.30)), spec.led)
            for frac in (0.44, 0.50, 0.56):
                _draw_pill(draw, w2 * frac, cy, max(16.0, w2 * 0.032), max(3.5, sh2 * 0.48), _shift(spec.shell, -28), spec.shell)
        else:
            pill_col = _shift(spec.dpad_color, 16)
            for frac in (0.36, 0.45, 0.55, 0.64):
                _draw_pill(draw, w2 * frac, cy, max(18.0, w2 * 0.036), max(4.0, sh2 * 0.56), pill_col, spec.shell)
            for idx in range(5):
                px = w2 * 0.86 + idx * 10.0
                r_dot = max(1.6, sh2 * 0.16)
                draw.ellipse([px - r_dot, cy - r_dot, px + r_dot, cy + r_dot], fill=_rgba(_shift(spec.shell, -54), 235))

    return layer2.resize((w, strip_h), Image.Resampling.LANCZOS)


# --- Themed Console Bezel Renderer (All Non-Handheld Consoles, PCs & Arcade) ---

@dataclass(frozen=True)
class ConsoleTheme:
    shell: RGB
    bezel: RGB = (22, 24, 29)
    surface: str = "matte"        # "matte", "glossy", "wood_horiz", "brushed", "crt", "cabinet"
    bezel_kind: str = "tv"        # "tv", "crt", "gloss"
    light_shift: int = 12
    dark_shift: int = -14


CONSOLE_THEMES: Dict[str, ConsoleTheme] = {
    # Nintendo home consoles
    "nes": ConsoleTheme(shell=(208, 206, 200), bezel=(20, 21, 25), surface="matte", bezel_kind="tv"),
    "famicom": ConsoleTheme(shell=(234, 228, 212), bezel=(34, 16, 22), surface="glossy", bezel_kind="tv", light_shift=10, dark_shift=-12),
    "snes": ConsoleTheme(shell=(202, 200, 208), bezel=(26, 26, 32), surface="matte", bezel_kind="tv"),
    "sfc": ConsoleTheme(shell=(212, 210, 204), bezel=(28, 30, 35), surface="matte", bezel_kind="tv"),
    "n64": ConsoleTheme(shell=(54, 57, 66), bezel=(18, 19, 24), surface="matte", bezel_kind="tv"),
    # Sega home consoles
    "sg1000": ConsoleTheme(shell=(218, 208, 188), bezel=(24, 22, 22), surface="matte", bezel_kind="tv"),
    "sms": ConsoleTheme(shell=(28, 30, 36), bezel=(15, 16, 20), surface="matte", bezel_kind="tv"),
    "md": ConsoleTheme(shell=(26, 27, 33), bezel=(14, 15, 19), surface="glossy", bezel_kind="gloss"),
    "megacd": ConsoleTheme(shell=(26, 29, 38), bezel=(14, 16, 22), surface="glossy", bezel_kind="gloss"),
    "32x": ConsoleTheme(shell=(32, 34, 40), bezel=(16, 17, 22), surface="matte", bezel_kind="tv"),
    "saturn": ConsoleTheme(shell=(62, 66, 78), bezel=(18, 20, 26), surface="matte", bezel_kind="tv"),
    "dc": ConsoleTheme(shell=(232, 234, 238), bezel=(34, 38, 46), surface="matte", bezel_kind="tv", light_shift=8, dark_shift=-14),
    # NEC home consoles
    "pce": ConsoleTheme(shell=(236, 234, 226), bezel=(26, 27, 32), surface="matte", bezel_kind="tv", light_shift=8, dark_shift=-12),
    "pcecd": ConsoleTheme(shell=(38, 41, 50), bezel=(16, 18, 23), surface="glossy", bezel_kind="gloss"),
    "sgfx": ConsoleTheme(shell=(36, 38, 44), bezel=(16, 17, 22), surface="matte", bezel_kind="tv"),
    "pcfx": ConsoleTheme(shell=(222, 218, 208), bezel=(28, 30, 36), surface="matte", bezel_kind="tv"),
    # SNK home consoles
    "neogeo": ConsoleTheme(shell=(22, 23, 28), bezel=(12, 13, 17), surface="glossy", bezel_kind="gloss"),
    "ngcd": ConsoleTheme(shell=(34, 36, 44), bezel=(15, 16, 21), surface="matte", bezel_kind="gloss"),
    # Atari consoles & computer
    "a2600": ConsoleTheme(shell=(126, 74, 38), bezel=(18, 18, 22), surface="wood_horiz", bezel_kind="tv"),
    "a5200": ConsoleTheme(shell=(28, 30, 36), bezel=(16, 17, 21), surface="matte", bezel_kind="tv"),
    "a7800": ConsoleTheme(shell=(28, 30, 36), bezel=(16, 17, 21), surface="matte", bezel_kind="tv"),
    "jaguar": ConsoleTheme(shell=(44, 46, 54), bezel=(17, 18, 23), surface="matte", bezel_kind="tv"),
    "atarist": ConsoleTheme(shell=(194, 198, 196), bezel=(36, 38, 44), surface="matte", bezel_kind="tv"),
    # Classic 2nd-gen consoles
    "coleco": ConsoleTheme(shell=(28, 29, 34), bezel=(15, 16, 20), surface="matte", bezel_kind="tv"),
    "intv": ConsoleTheme(shell=(98, 60, 34), bezel=(24, 18, 14), surface="wood_horiz", bezel_kind="tv"),
    "odyssey2": ConsoleTheme(shell=(34, 36, 42), bezel=(18, 20, 25), surface="matte", bezel_kind="tv"),
    # Home computers
    "msx": ConsoleTheme(shell=(34, 36, 43), bezel=(16, 18, 22), surface="matte", bezel_kind="tv"),
    "c64": ConsoleTheme(shell=(176, 162, 138), bezel=(34, 28, 24), surface="matte", bezel_kind="tv"),
    "amiga": ConsoleTheme(shell=(222, 216, 198), bezel=(36, 35, 32), surface="matte", bezel_kind="tv"),
    "zx": ConsoleTheme(shell=(22, 23, 27), bezel=(13, 14, 18), surface="matte", bezel_kind="tv"),
    "cpc": ConsoleTheme(shell=(30, 32, 38), bezel=(15, 16, 20), surface="matte", bezel_kind="tv"),
    # Sony & 3DO
    "psx": ConsoleTheme(shell=(186, 190, 196), bezel=(28, 30, 36), surface="matte", bezel_kind="tv"),
    "3do": ConsoleTheme(shell=(26, 28, 34), bezel=(14, 15, 20), surface="glossy", bezel_kind="gloss"),
    # Arcade, CRT Monitors, Fantasy & Generic
    "arcade": ConsoleTheme(shell=(22, 24, 34), bezel=(14, 15, 20), surface="cabinet", bezel_kind="crt"),
    "vertical": ConsoleTheme(shell=(20, 22, 32), bezel=(14, 15, 20), surface="cabinet", bezel_kind="crt"),
    "dos": ConsoleTheme(shell=(212, 206, 188), bezel=(24, 26, 30), surface="crt", bezel_kind="crt"),
    "scummvm": ConsoleTheme(shell=(192, 188, 176), bezel=(24, 26, 30), surface="crt", bezel_kind="crt"),
    "pico8": ConsoleTheme(shell=(248, 236, 226), bezel=(29, 43, 83), surface="matte", bezel_kind="tv", light_shift=6, dark_shift=-12),
    "generic": ConsoleTheme(shell=(46, 50, 58), bezel=(16, 18, 22), surface="crt", bezel_kind="crt"),
}

_CONSOLE_STYLE_ALIASES: Dict[str, str] = {
    "fds": "famicom",
    "vectrex": "vertical",
}


def _get_console_texture(kind: str) -> Image.Image:
    """Return cached deterministic grayscale surface tile centered at 128."""
    cache_key = f"console_tex_{kind}"
    cached = _TEXTURE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if kind == "wood_horiz":
        # Rich horizontal walnut woodgrain veneer (Atari 2600, Intellivision).
        rng = random.Random(2600)
        tw, th = 128, 64
        vals = bytearray(tw * th)
        row_phase = [rng.uniform(0.0, math.tau) for _ in range(th)]
        row_bias = [rng.uniform(-19.0, 19.0) for _ in range(th)]
        for y in range(th):
            bias = row_bias[y]
            phase = row_phase[y]
            row_off = y * tw
            for x in range(tw):
                wx = (x / tw) * math.tau
                grain = (
                    math.sin(y * 0.62 + math.sin(wx) * 1.5 + phase * 0.22) * 17.0
                    + math.sin(y * 1.48 + wx * 2.0) * 6.5
                    + bias * 0.72
                    + rng.uniform(-3.0, 3.0)
                )
                vals[row_off + x] = _clamp(128.0 + grain)
        tile = Image.frombytes("L", (tw, th), bytes(vals))
    elif kind == "cabinet":
        # Subtle pebble-textured laminated arcade cabinet wood.
        rng = random.Random(1984)
        tw, th = 64, 64
        data = bytes(rng.randint(118, 138) for _ in range(tw * th))
        tile = Image.frombytes("L", (tw, th), data)
    else:
        return _get_noise_tile(kind if kind in ("matte", "wood", "brushed") else "matte")

    _TEXTURE_CACHE[cache_key] = tile
    return tile


def _build_console_canvas(size: Tuple[int, int], theme: ConsoleTheme) -> Image.Image:
    """Build 1x RGB shaded material canvas for a console/computer/monitor/cabinet."""
    w, h = size
    top_col = _shift(theme.shell, theme.light_shift)
    mid_col = theme.shell
    bot_col = _shift(theme.shell, theme.dark_shift)

    strip = Image.new("RGB", (1, 5))
    strip.putpixel((0, 0), top_col)
    strip.putpixel((0, 1), _mix(top_col, mid_col, 0.55))
    strip.putpixel((0, 2), mid_col)
    strip.putpixel((0, 3), _mix(mid_col, bot_col, 0.55))
    strip.putpixel((0, 4), bot_col)
    base = strip.resize((w, h), Image.Resampling.BILINEAR)

    # Gentle horizontal molded edge falloff so plastic reads three-dimensional.
    hstrip = Image.new("RGB", (9, 1))
    hvals = (110, 128, 133, 129, 128, 129, 133, 128, 110)
    for idx, hv in enumerate(hvals):
        hstrip.putpixel((idx, 0), (hv, hv, hv))
    base = ImageChops.soft_light(base, hstrip.resize((w, h), Image.Resampling.BILINEAR))

    if theme.surface == "wood_horiz":
        tex = _tile_image(_get_console_texture("wood_horiz"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)
        base = ImageChops.soft_light(base, tex)
        # Warm subtle vertical varnish sheen.
        sheen = Image.new("RGB", (1, 6))
        for idx, sv in enumerate((136, 146, 134, 126, 124, 118)):
            sheen.putpixel((0, idx), (sv, sv, sv))
        base = ImageChops.soft_light(base, sheen.resize((w, h), Image.Resampling.BILINEAR))
    elif theme.surface == "glossy":
        sheen = Image.new("RGB", (1, 8))
        for idx, sv in enumerate((138, 154, 144, 128, 124, 122, 126, 118)):
            sheen.putpixel((0, idx), (sv, sv, sv))
        base = ImageChops.soft_light(base, sheen.resize((w, h), Image.Resampling.BILINEAR))
        tex = _tile_image(_get_noise_tile("matte"), (w, h)).convert("RGB")
        base = ImageChops.blend(base, ImageChops.soft_light(base, tex), 0.35)
    elif theme.surface == "cabinet":
        tex = _tile_image(_get_console_texture("cabinet"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)
    elif theme.surface == "brushed":
        tex = _tile_image(_get_noise_tile("brushed"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)
    else:
        tex = _tile_image(_get_noise_tile("matte"), (w, h)).convert("RGB")
        base = ImageChops.soft_light(base, tex)

    draw = ImageDraw.Draw(base, "RGBA")
    hi = _rgba(_shift(theme.shell, 24), 175)
    lo = _rgba(_shift(theme.shell, -30), 195)
    draw.line([(0, 0), (w - 1, 0)], fill=hi, width=1)
    draw.line([(0, 0), (0, h - 1)], fill=hi, width=1)
    draw.line([(0, h - 1), (w - 1, h - 1)], fill=lo, width=1)
    draw.line([(w - 1, 0), (w - 1, h - 1)], fill=lo, width=1)
    return base


# --- Console Hardware 2x Primitives ---

def _draw_seam_h(
    draw: ImageDraw.ImageDraw,
    x0: float,
    x1: float,
    y: float,
    shell: RGB,
    width: int = 2,
) -> None:
    if x1 <= x0:
        return
    draw.line([(x0, y), (x1, y)], fill=_rgba(_shift(shell, -44), 215), width=width)
    draw.line([(x0, y + width), (x1, y + width)], fill=_rgba(_shift(shell, 26), 145), width=max(1, width - 1))


def _draw_seam_v(
    draw: ImageDraw.ImageDraw,
    x: float,
    y0: float,
    y1: float,
    shell: RGB,
    width: int = 2,
) -> None:
    if y1 <= y0:
        return
    draw.line([(x, y0), (x, y1)], fill=_rgba(_shift(shell, -44), 215), width=width)
    draw.line([(x + width, y0), (x + width, y1)], fill=_rgba(_shift(shell, 26), 145), width=max(1, width - 1))


def _draw_panel_recess(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    fill_rgb: RGB,
    shell_rgb: RGB,
    radius: float = 6.0,
) -> None:
    x0, y0, x1, y1 = box
    if x1 <= x0 + 4 or y1 <= y0 + 4:
        return
    _draw_rounded_rect(draw, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), radius + 2, fill=_rgba(_shift(shell_rgb, -36), 190))
    _draw_rounded_rect(draw, (x0, y0 + 2, x1 + 2, y1 + 2), radius, fill=_rgba(_shift(shell_rgb, 24), 125))
    _draw_rounded_rect(draw, (x0, y0, x1, y1), radius, fill=_rgba(fill_rgb, 248))
    _draw_rounded_rect(draw, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), max(1.0, radius - 1), outline=_rgba(_shift(fill_rgb, -28), 185), width=2)


def _draw_rib_band(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    base_rgb: RGB,
    pitch: float = 9.0,
    horiz: bool = True,
    slant: float = 0.0,
    groove_depth: int = 34,
) -> None:
    """Draw realistic 3D molded ribs or cooling louver slats."""
    x0, y0, x1, y1 = box
    if x1 <= x0 + 3 or y1 <= y0 + 3:
        return
    is_dark = (base_rgb[0] + base_rgb[1] + base_rgb[2]) < 120
    face_rgb = _shift(base_rgb, 8) if is_dark else base_rgb
    draw.rectangle([x0, y0, x1, y1], fill=_rgba(face_rgb, 250))
    dark = (6, 7, 10, 245) if is_dark else _rgba(_shift(base_rgb, -groove_depth), 235)
    hi = _rgba(_shift(base_rgb, 34 if is_dark else 22), 175 if is_dark else 145)
    p = max(4.5, pitch)
    gw = max(2, int(round(p * 0.42)))
    if horiz:
        y = y0 + p * 0.5
        while y < y1 - 2.0:
            if abs(slant) < 0.5:
                draw.line([(x0 + 2, y), (x1 - 2, y)], fill=dark, width=gw)
                draw.line([(x0 + 2, y + gw * 0.72), (x1 - 2, y + gw * 0.72)], fill=hi, width=1)
            else:
                ly0 = max(y0 + 1, min(y1 - 1, y - slant * 0.5))
                ly1 = max(y0 + 1, min(y1 - 1, y + slant * 0.5))
                draw.line([(x0 + 2, ly0), (x1 - 2, ly1)], fill=dark, width=gw)
                draw.line([(x0 + 2, min(y1 - 1, ly0 + gw * 0.72)), (x1 - 2, min(y1 - 1, ly1 + gw * 0.72))], fill=hi, width=1)
            y += p
    else:
        x = x0 + p * 0.5
        while x < x1 - 2.0:
            draw.line([(x, y0 + 2), (x, y1 - 2)], fill=dark, width=gw)
            draw.line([(x + gw * 0.72, y0 + 2), (x + gw * 0.72, y1 - 2)], fill=hi, width=1)
            x += p


def _draw_brushed_metal_band(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    metal_rgb: RGB,
    horiz: bool = True,
    radius: float = 0.0,
) -> None:
    """Draw a gleaming brushed aluminum / chrome / brass / gold metallic strip."""
    x0, y0, x1, y1 = box
    if x1 <= x0 + 2 or y1 <= y0 + 2:
        return
    if radius > 0.5:
        _draw_rounded_rect(draw, box, radius, fill=_rgba(metal_rgb, 255))
    else:
        draw.rectangle([x0, y0, x1, y1], fill=_rgba(metal_rgb, 255))

    w = x1 - x0
    h = y1 - y0
    # Smooth specular bands across the brushed surface.
    if horiz:
        bands = (
            (0.06, 0.22, _shift(metal_rgb, 34), 175),
            (0.24, 0.36, _shift(metal_rgb, 52), 140),
            (0.55, 0.74, _shift(metal_rgb, -24), 140),
            (0.84, 0.96, _shift(metal_rgb, -38), 165),
        )
        for f0, f1, col, al in bands:
            draw.rectangle([x0 + 1, y0 + h * f0, x1 - 1, y0 + h * f1], fill=_rgba(col, al))
        # Fine brushed hairlines.
        step = max(3.0, h / 10.0)
        yy = y0 + step
        idx = 0
        while yy < y1 - 2:
            col = _shift(metal_rgb, 26 if idx % 2 == 0 else -18)
            draw.line([(x0 + 2, yy), (x1 - 2, yy)], fill=_rgba(col, 85), width=1)
            yy += step
            idx += 1
    else:
        bands = (
            (0.08, 0.26, _shift(metal_rgb, 36), 170),
            (0.28, 0.40, _shift(metal_rgb, 54), 135),
            (0.60, 0.80, _shift(metal_rgb, -24), 145),
            (0.84, 0.96, _shift(metal_rgb, -38), 165),
        )
        for f0, f1, col, al in bands:
            draw.rectangle([x0 + w * f0, y0 + 1, x0 + w * f1, y1 - 1], fill=_rgba(col, al))

    # Crisp top/left highlight & bottom/right shadow bevel.
    draw.line([(x0, y0 + 1), (x1, y0 + 1)], fill=_rgba(_shift(metal_rgb, 62), 225), width=2)
    draw.line([(x0, y1 - 1), (x1, y1 - 1)], fill=_rgba(_shift(metal_rgb, -56), 235), width=2)


def _draw_slide_switch(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    sw: float,
    sh: float,
    knob_rgb: RGB,
    track_rgb: RGB,
    shell_rgb: RGB,
    orient: str = "vert",
    pos: float = 0.28,
) -> None:
    """Draw a recessed console slide switch (SNES, Famicom, MD, PCE, Coleco, Intv)."""
    if sw < 6 or sh < 6:
        return
    # Recessed track channel.
    x0, y0, x1, y1 = cx - sw / 2, cy - sh / 2, cx + sw / 2, cy + sh / 2
    r_tr = min(sw, sh) * 0.22
    _draw_rounded_rect(draw, (x0 - 2.5, y0 - 2.5, x1 + 2.5, y1 + 2.5), r_tr + 2, fill=_rgba(_shift(shell_rgb, -32), 195))
    _draw_rounded_rect(draw, (x0 - 1, y0 + 1.5, x1 + 2, y1 + 2.5), r_tr + 1, fill=_rgba(_shift(shell_rgb, 24), 120))
    _draw_rounded_rect(draw, (x0, y0, x1, y1), r_tr, fill=_rgba(track_rgb, 250))

    # Sliding tactile knob.
    ins = max(2.0, min(sw, sh) * 0.10)
    if orient == "vert":
        kh = max(8.0, (sh - ins * 2) * 0.52)
        ky0 = y0 + ins + (sh - ins * 2 - kh) * pos
        kbox = (x0 + ins, ky0, x1 - ins, ky0 + kh)
    else:
        kw = max(8.0, (sw - ins * 2) * 0.52)
        kx0 = x0 + ins + (sw - ins * 2 - kw) * pos
        kbox = (kx0, y0 + ins, kx0 + kw, y1 - ins)

    kx0, ky0, kx1, ky1 = kbox
    kr = max(2.0, min(kx1 - kx0, ky1 - ky0) * 0.22)
    # Cast shadow.
    _draw_rounded_rect(draw, (kx0 + 1.5, ky0 + 2.5, kx1 + 1.5, ky1 + 2.5), kr, fill=(0, 0, 0, 145))
    # Knob body + top bevel.
    _draw_rounded_rect(draw, (kx0, ky0, kx1, ky1), kr, fill=_rgba(_shift(knob_rgb, -18), 255))
    _draw_rounded_rect(draw, (kx0 + 1.5, ky0 + 1.5, kx1 - 1.5, ky1 - 2.5), max(1.5, kr * 0.7), fill=_rgba(knob_rgb, 255))
    draw.line([(kx0 + 3, ky0 + 2), (kx1 - 3, ky0 + 2)], fill=_rgba(_shift(knob_rgb, 42), 195), width=2)

    # Tactile finger grip ridges on the slider cap.
    if orient == "vert" and (ky1 - ky0) >= 14:
        for frac in (0.34, 0.50, 0.66):
            ry = ky0 + (ky1 - ky0) * frac
            draw.line([(kx0 + 4, ry), (kx1 - 4, ry)], fill=_rgba(_shift(knob_rgb, -36), 190), width=2)
            draw.line([(kx0 + 4, ry + 2), (kx1 - 4, ry + 2)], fill=_rgba(_shift(knob_rgb, 34), 130), width=1)
    elif orient == "horiz" and (kx1 - kx0) >= 14:
        for frac in (0.34, 0.50, 0.66):
            rx = kx0 + (kx1 - kx0) * frac
            draw.line([(rx, ky0 + 4), (rx, ky1 - 4)], fill=_rgba(_shift(knob_rgb, -36), 190), width=2)
            draw.line([(rx + 2, ky0 + 4), (rx + 2, ky1 - 4)], fill=_rgba(_shift(knob_rgb, 34), 130), width=1)


def _draw_chrome_toggle(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    up: bool = True,
) -> None:
    """Draw a gleaming brushed-chrome Atari 2600 metal toggle switch in a black bezel."""
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    # Beveled black slot housing.
    _draw_rounded_rect(draw, (x0 - 3, y0 - 3, x1 + 3, y1 + 3), 4.0, fill=(14, 14, 17, 250), outline=(66, 68, 76, 175), width=1)
    draw.rectangle([x0, y0, x1, y1], fill=(8, 8, 10, 255))

    # Brushed chrome metal lever shaft + angled tip.
    lw = max(5.0, w * 0.64)
    lh = max(11.0, h * 0.66)
    ly_shift = -h * 0.14 if up else h * 0.14
    lx0, ly0 = cx - lw / 2, cy + ly_shift - lh / 2
    lx1, ly1 = cx + lw / 2, cy + ly_shift + lh / 2
    # Shadow inside slot.
    _draw_rounded_rect(draw, (lx0 + 1.5, ly0 + 3.0, lx1 + 1.5, ly1 + 3.0), 3.0, fill=(0, 0, 0, 175))
    # Chrome body.
    _draw_rounded_rect(draw, (lx0, ly0, lx1, ly1), 2.8, fill=(182, 188, 198, 255))
    # Left metallic sheen + right dark reflection.
    draw.rectangle([lx0 + 1.5, ly0 + 2, lx0 + lw * 0.45, ly1 - 2], fill=(238, 242, 248, 225))
    draw.rectangle([lx0 + lw * 0.68, ly0 + 2, lx1 - 1.5, ly1 - 2], fill=(116, 122, 134, 210))
    # Bright metallic tip highlight.
    tip_y = ly0 + 2 if up else ly1 - 4
    draw.line([(lx0 + 2, tip_y), (lx1 - 2, tip_y)], fill=(255, 255, 255, 235), width=2)


def _draw_console_button(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    bw: float,
    bh: float,
    btn_rgb: RGB,
    shell_rgb: RGB,
    round_shape: bool = False,
    concave: bool = False,
    accent_ring: Optional[RGB] = None,
) -> None:
    """Draw a physical console pushbutton (Power, Reset, Open, Eject)."""
    if bw < 5 or bh < 5:
        return
    if round_shape:
        r = min(bw, bh) * 0.5
        _draw_recessed_dish(draw, cx, cy, r * 1.18, shell_rgb)
        if accent_ring is not None:
            rr = r * 1.10
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=_rgba(accent_ring, 220), width=max(2, int(r * 0.14)))
        _draw_shaded_button(draw, cx, cy, r, btn_rgb, rim=None, concave=concave)
        return

    x0, y0, x1, y1 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
    rad = max(2.5, min(bw, bh) * 0.16)
    pad = max(2.5, min(bw, bh) * 0.12)
    # Recessed housing well.
    _draw_rounded_rect(draw, (x0 - pad, y0 - pad, x1 + pad, y1 + pad), rad + pad * 0.5, fill=_rgba(_shift(shell_rgb, -38), 235))
    if accent_ring is not None:
        _draw_rounded_rect(draw, (x0 - pad, y0 - pad, x1 + pad, y1 + pad), rad + pad * 0.5, outline=_rgba(accent_ring, 230), width=2)
    # Drop shadow.
    _draw_rounded_rect(draw, (x0 + 1.5, y0 + 2.5, x1 + 1.5, y1 + 2.5), rad, fill=(0, 0, 0, 145))
    # Button cap.
    _draw_rounded_rect(draw, (x0, y0, x1, y1), rad, fill=_rgba(_shift(btn_rgb, -20), 255))
    ins = max(1.5, min(bw, bh) * 0.08)
    _draw_rounded_rect(draw, (x0 + ins, y0 + ins, x1 - ins, y1 - ins * 1.2), max(1.5, rad * 0.75), fill=_rgba(btn_rgb, 255))
    # Top specular bevel.
    draw.line([(x0 + rad, y0 + ins), (x1 - rad, y0 + ins)], fill=_rgba(_shift(btn_rgb, 36), 190), width=2)


def _draw_eject_bar(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    bw: float,
    bh: float,
    bar_rgb: RGB,
    shell_rgb: RGB,
    accent_rgb: Optional[RGB] = None,
) -> None:
    """Draw a wide beveled cartridge eject bar/lever with grip ribs."""
    _draw_console_button(draw, cx, cy, bw, bh, bar_rgb, shell_rgb, round_shape=False, accent_ring=accent_rgb)
    # Horizontal tactile grip lines along center.
    if bh >= 16 and bw >= 24:
        for dy in (-bh * 0.14, bh * 0.14):
            draw.line([(cx - bw * 0.34, cy + dy), (cx + bw * 0.34, cy + dy)], fill=_rgba(_shift(bar_rgb, -32), 185), width=2)
            draw.line([(cx - bw * 0.34, cy + dy + 2), (cx + bw * 0.34, cy + dy + 2)], fill=_rgba(_shift(bar_rgb, 30), 130), width=1)


def _draw_led_rect(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    lw: float,
    lh: float,
    color: RGB,
) -> None:
    """Draw a crisp square/rectangular recessed glowing hardware LED."""
    if lw < 3 or lh < 3:
        return
    # Soft outer halo.
    _draw_rounded_rect(draw, (cx - lw * 1.15, cy - lh * 1.15, cx + lw * 1.15, cy + lh * 1.15), max(lw, lh) * 0.65, fill=_rgba(color, 44))
    _draw_rounded_rect(draw, (cx - lw * 0.80, cy - lh * 0.80, cx + lw * 0.80, cy + lh * 0.80), max(lw, lh) * 0.45, fill=_rgba(color, 84))
    # Dark recessed socket.
    _draw_rounded_rect(draw, (cx - lw * 0.60, cy - lh * 0.60, cx + lw * 0.60, cy + lh * 0.60), 2.5, fill=(14, 15, 18, 240))
    # Glowing core.
    _draw_rounded_rect(draw, (cx - lw * 0.46, cy - lh * 0.46, cx + lw * 0.46, cy + lh * 0.46), 1.8, fill=_rgba(color, 255))
    # Hot specular pinpoint.
    _draw_rounded_rect(draw, (cx - lw * 0.25, cy - lh * 0.28, cx + lw * 0.18, cy + lh * 0.08), 1.2, fill=(255, 252, 245, 200))


def _draw_led_wedge(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    color: RGB,
) -> None:
    """Draw Dreamcast's signature recessed glowing orange triangular power LED (no swirl logo)."""
    h = size * 0.92
    w = size * 0.88
    # Soft orange ambient glow.
    draw.ellipse([cx - size * 1.25, cy - size * 1.25, cx + size * 1.25, cy + size * 1.25], fill=_rgba(color, 42))
    draw.ellipse([cx - size * 0.82, cy - size * 0.82, cx + size * 0.82, cy + size * 0.82], fill=_rgba(color, 80))
    # Dark recessed triangular bezel socket (pointing downward like real Dreamcast LED).
    outer = [(cx - w * 0.64, cy - h * 0.46), (cx + w * 0.64, cy - h * 0.46), (cx, cy + h * 0.68)]
    draw.polygon(outer, fill=(48, 52, 60, 235))
    inner = [(cx - w * 0.48, cy - h * 0.34), (cx + w * 0.48, cy - h * 0.34), (cx, cy + h * 0.50)]
    draw.polygon(inner, fill=_rgba(color, 255))
    core = [(cx - w * 0.22, cy - h * 0.20), (cx + w * 0.22, cy - h * 0.20), (cx, cy + h * 0.14)]
    draw.polygon(core, fill=(255, 234, 205, 215))


def _draw_screw(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    metal_rgb: RGB = (118, 122, 132),
    phillips: bool = True,
) -> None:
    """Draw a crisp small recessed screw or arcade carriage bolt."""
    if r < 2.2:
        return
    draw.ellipse([cx - r - 1.5, cy - r - 1.5, cx + r + 1.5, cy + r + 1.5], fill=(0, 0, 0, 120))
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(_shift(metal_rgb, -18), 255))
    draw.ellipse([cx - r * 0.86, cy - r * 0.86, cx + r * 0.86, cy + r * 0.86], fill=_rgba(metal_rgb, 255))
    draw.ellipse([cx - r * 0.58, cy - r * 0.64, cx + r * 0.28, cy + r * 0.22], fill=_rgba(_shift(metal_rgb, 46), 145))
    if phillips and r >= 3.8:
        slot = r * 0.55
        sc = _rgba(_shift(metal_rgb, -56), 225)
        sw = max(1, int(round(r * 0.28)))
        draw.line([(cx - slot, cy - slot * 0.35), (cx + slot, cy + slot * 0.35)], fill=sc, width=sw)
        draw.line([(cx + slot * 0.35, cy - slot), (cx - slot * 0.35, cy + slot)], fill=sc, width=sw)


def _draw_thumbwheel(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    wheel_rgb: RGB,
    shell_rgb: RGB,
) -> None:
    """Draw a recessed edge-on rotary thumbwheel (CRT brightness/contrast, volume)."""
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    _draw_rounded_rect(draw, (x0 - 2.5, y0 - 2.5, x1 + 2.5, y1 + 2.5), 4.0, fill=_rgba(_shift(shell_rgb, -46), 235))
    _draw_rounded_rect(draw, (x0, y0, x1, y1), 3.0, fill=_rgba(wheel_rgb, 255))
    # Knurled notches.
    step = max(4.0, w / 6.0)
    xx = x0 + step
    while xx < x1 - 2:
        draw.line([(xx, y0 + 2), (xx, y1 - 2)], fill=_rgba(_shift(wheel_rgb, -38), 215), width=2)
        draw.line([(xx + 1.5, y0 + 2), (xx + 1.5, y1 - 2)], fill=_rgba(_shift(wheel_rgb, 28), 140), width=1)
        xx += step


def _draw_cart_edge(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    shell_rgb: RGB,
    dark_rgb: RGB,
    accent_rgb: Optional[RGB] = None,
) -> None:
    """Draw a recessed cartridge slot edge / spring-loaded dust flap."""
    if x1 <= x0 + 8 or y1 <= y0 + 8:
        return
    _draw_panel_recess(draw, (x0, y0, x1, y1), _shift(shell_rgb, -14), shell_rgb, radius=5.0)
    # Dark cartridge insertion slit running across center.
    mid_y = (y0 + y1) * 0.5
    slit_h = max(4.0, (y1 - y0) * 0.24)
    _draw_rounded_rect(draw, (x0 + 8, mid_y - slit_h * 0.5, x1 - 8, mid_y + slit_h * 0.5), 2.5, fill=_rgba(dark_rgb, 252))
    draw.line([(x0 + 9, mid_y + slit_h * 0.5 + 1.5), (x1 - 9, mid_y + slit_h * 0.5 + 1.5)], fill=_rgba(_shift(shell_rgb, 30), 150), width=2)
    if accent_rgb is not None:
        draw.rectangle([x0 + 6, y0 + 4, x1 - 6, y0 + 8], fill=_rgba(accent_rgb, 235))


def _draw_cd_ring_arc(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    shell_rgb: RGB,
    trim_rgb: Optional[RGB] = None,
    double: bool = True,
) -> None:
    """Draw a sculpted recessed top-loading circular CD lid groove arc."""
    if radius < 16:
        return
    # Outer catchlight + main dark lid groove.
    draw.ellipse(
        [cx - radius + 2, cy - radius + 2, cx + radius + 2, cy + radius + 2],
        outline=_rgba(_shift(shell_rgb, 28), 145),
        width=3,
    )
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        outline=_rgba(_shift(shell_rgb, -46), 220),
        width=4,
    )
    if trim_rgb is not None:
        r_t = radius - 6.0
        draw.ellipse([cx - r_t, cy - r_t, cx + r_t, cy + r_t], outline=_rgba(trim_rgb, 230), width=3)
    if double:
        r2 = radius * 0.84
        draw.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], outline=_rgba(_shift(shell_rgb, -28), 150), width=2)


def _draw_floppy_drive(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    fw: float,
    fh: float,
    shell_rgb: RGB,
    led_rgb: Optional[RGB] = None,
) -> None:
    """Draw a realistic 3.5-inch floppy disk drive faceplate with slot & eject button."""
    if fw < 26 or fh < 14:
        return
    # Keep faceplate aspect sleek and realistic even if caller passes a tall height budget.
    eff_h = min(fh, fw * 0.52)
    x0, y0, x1, y1 = cx - fw / 2, cy - eff_h / 2, cx + fw / 2, cy + eff_h / 2
    _draw_panel_recess(draw, (x0, y0, x1, y1), _shift(shell_rgb, -10), shell_rgb, radius=4.0)
    # Sleek thin horizontal disk slot + shallow downward thumb notch (authentic 3.5" Sony/Mitsumi profile!).
    sy = y0 + eff_h * 0.34
    sh = max(4.0, eff_h * 0.12)
    _draw_rounded_rect(draw, (x0 + fw * 0.08, sy - sh / 2, x1 - fw * 0.08, sy + sh / 2), 2.0, fill=(22, 24, 28, 252))
    # Subtle shallow recessed thumb dip strictly below the slot center.
    nw = fw * 0.24
    nh = max(6.0, eff_h * 0.20)
    _draw_rounded_rect(draw, (cx - nw / 2, sy + sh * 0.2, cx + nw / 2, sy + sh * 0.2 + nh), 3.0, fill=_rgba(_shift(shell_rgb, -34), 220))
    draw.line([(x0 + fw * 0.12, sy), (x1 - fw * 0.12, sy)], fill=(54, 58, 66, 175), width=1)
    # Crisp rectangular eject pushbutton lower-right.
    eb_w = max(14.0, fw * 0.22)
    eb_h = max(8.0, eff_h * 0.22)
    _draw_console_button(draw, x1 - fw * 0.22, y1 - eff_h * 0.24, eb_w, eb_h, _shift(shell_rgb, -14), shell_rgb)
    # Horizontal slim green drive activity LED lower-left.
    if led_rgb is not None:
        _draw_led_rect(draw, x0 + fw * 0.22, y1 - eff_h * 0.24, max(12.0, fw * 0.13), max(5.0, eff_h * 0.10), led_rgb)


def _draw_port_socket(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    kind: str = "round",
    shell_rgb: RGB = (60, 62, 70),
) -> None:
    """Draw recessed hardware ports (7-pin NES, headphone jack, PS1 memcard, round controller port)."""
    if kind == "jack":
        r = min(w, h) * 0.5
        draw.ellipse([cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25], fill=(144, 150, 162, 235))
        draw.ellipse([cx - r * 0.85, cy - r * 0.85, cx + r * 0.85, cy + r * 0.85], fill=(10, 11, 14, 255))
        return
    if kind == "round":
        r = min(w, h) * 0.5
        _draw_recessed_dish(draw, cx, cy, r * 1.15, shell_rgb)
        draw.ellipse([cx - r * 0.86, cy - r * 0.86, cx + r * 0.86, cy + r * 0.86], fill=(18, 20, 25, 250))
        # Tiny pin holes.
        pr = max(1.4, r * 0.14)
        for ox, oy in ((-r * 0.34, -r * 0.18), (0, -r * 0.30), (r * 0.34, -r * 0.18), (-r * 0.26, r * 0.26), (r * 0.26, r * 0.26)):
            draw.ellipse([cx + ox - pr, cy + oy - pr, cx + ox + pr, cy + oy + pr], fill=(96, 102, 114, 220))
        return
    if kind == "nes7":
        # Iconic asymmetric notched NES 7-pin controller port socket!
        x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
        cham = min(w, h) * 0.32
        poly = [(x0, y0), (x1 - cham, y0), (x1, y0 + cham), (x1, y1), (x0, y1)]
        draw.polygon(poly, fill=(14, 15, 18, 255), outline=(82, 86, 94, 200))
        # 7 tiny brass pin dots (4 on bottom row, 3 on top row).
        pr = max(1.4, min(w, h) * 0.085)
        for i in range(4):
            px = x0 + w * (0.20 + i * 0.20)
            draw.ellipse([px - pr, y1 - h * 0.30 - pr, px + pr, y1 - h * 0.30 + pr], fill=(166, 154, 118, 225))
        for i in range(3):
            px = x0 + w * (0.20 + i * 0.20)
            draw.ellipse([px - pr, y0 + h * 0.32 - pr, px + pr, y0 + h * 0.32 + pr], fill=(166, 154, 118, 225))
        return
    # Memory card / rectangular controller slot.
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    _draw_rounded_rect(draw, (x0, y0, x1, y1), 3.0, fill=(26, 28, 34, 245), outline=_rgba(_shift(shell_rgb, -40), 210), width=2)
    draw.rectangle([x0 + 4, cy - 2, x1 - 4, cy + 2], fill=(10, 11, 14, 255))


def _draw_jewel_cluster(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    colors: Sequence[RGB],
    r: float,
    layout: str = "diamond",
    shell_rgb: RGB = (50, 52, 60),
    dark_pods: bool = False,
) -> None:
    """Draw refined small round hardware-color accent buttons/dots (ZERO logos/symbols)."""
    if not colors or r < 2.2:
        return
    if layout == "diamond" and len(colors) >= 4:
        step = r * 2.25
        # Subtle recessed circular accent pod behind the 4 dots.
        _draw_recessed_dish(draw, cx, cy, step + r * 1.45, shell_rgb)
        offsets = ((0, -step), (-step, 0), (step, 0), (0, step))
        for (ox, oy), col in zip(offsets, colors[:4]):
            if dark_pods:
                _draw_shaded_button(draw, cx + ox, cy + oy, r, (54, 58, 66), rim=_shift(shell_rgb, -24))
                # Clean solid round colored center dot (no trademark glyphs!).
                dr = r * 0.48
                draw.ellipse([cx + ox - dr, cy + oy - dr, cx + ox + dr, cy + oy + dr], fill=_rgba(col, 245))
                draw.ellipse([cx + ox - dr * 0.45, cy + oy - dr * 0.55, cx + ox + dr * 0.15, cy + oy + dr * 0.05], fill=(255, 255, 255, 130))
            else:
                _draw_shaded_button(draw, cx + ox, cy + oy, r, col, rim=_shift(shell_rgb, -22))
    elif layout == "arc4" and len(colors) >= 4:
        step = r * 2.25
        offsets = ((-step * 1.45, r * 0.65), (-step * 0.48, -r * 0.18), (step * 0.48, -r * 0.45), (step * 1.45, -r * 0.05))
        for (ox, oy), col in zip(offsets, colors[:4]):
            _draw_shaded_button(draw, cx + ox, cy + oy, r, col, rim=(214, 174, 58), concave=True)
    elif layout == "stack_v":
        step = r * 2.55
        n = len(colors)
        for idx, col in enumerate(colors):
            oy = (idx - (n - 1) * 0.5) * step
            if dark_pods:
                _draw_shaded_button(draw, cx, cy + oy, r, (52, 56, 64), rim=_shift(shell_rgb, -24))
                dr = r * 0.48
                draw.ellipse([cx - dr, cy + oy - dr, cx + dr, cy + oy + dr], fill=_rgba(col, 245))
            else:
                _draw_shaded_button(draw, cx, cy + oy, r, col, rim=_shift(shell_rgb, -24))
    elif layout == "row_h":
        step = r * 2.45
        n = len(colors)
        for idx, col in enumerate(colors):
            ox = (idx - (n - 1) * 0.5) * step
            _draw_shaded_button(draw, cx + ox, cy, r, col, rim=_shift(shell_rgb, -24))


def _draw_key_accent(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    cols: int,
    rows: int,
    palette: Sequence[RGB],
    shell_rgb: RGB,
    style: str = "sculpted",
) -> None:
    """Draw a compact, authentic computer keycap cluster with realistic square/wide key proportions."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 18 or h < 18 or cols <= 0 or rows <= 0:
        return

    # Auto-adjust row count so keys ALWAYS have authentic computer keycap proportions
    # (square/slightly wide — never stretched tall skinny dominoes!).
    pad = 5.0 if style == "membrane" else max(4.0, min(w, h) * 0.07)
    gap = 3.5 if style == "membrane" else max(3.0, min(w, h) * 0.045)
    iw, ih = w - pad * 2, h - pad * 2
    cw = (iw - gap * (cols - 1)) / cols
    if cw < 4:
        return
    target_ratio = 0.72 if style in ("chiclet", "slanted") else 0.92
    target_ch = max(7.0, cw * target_ratio)
    eff_rows = max(rows, int(round((ih + gap) / (target_ch + gap))))
    ch = (ih - gap * (eff_rows - 1)) / eff_rows
    if ch < 4:
        eff_rows = rows
        ch = (ih - gap * (eff_rows - 1)) / eff_rows
    if ch < 3.5:
        return

    if style == "membrane":
        # Magnavox Odyssey2 / Videopac flat brushed-silver ruled membrane touch pad!
        _draw_rounded_rect(draw, (x0, y0, x1, y1), 5.0, fill=(142, 148, 158, 245), outline=(212, 218, 228, 225), width=2)
        for r in range(eff_rows):
            for c in range(cols):
                kx = x0 + pad + c * (cw + gap)
                ky = y0 + pad + r * (ch + gap)
                if r == 0 and len(palette) > 1:
                    col = palette[1] if c in (0, cols - 1) else palette[-1]
                elif r == eff_rows - 1 and c == cols - 1 and len(palette) > 1:
                    col = palette[1]
                else:
                    col = palette[0]
                draw.rectangle([kx, ky, kx + cw, ky + ch], fill=_rgba(col, 245), outline=(206, 212, 222, 210), width=1)
        return

    # Recessed dark keyboard well.
    well = _shift(shell_rgb, -42)
    _draw_panel_recess(draw, (x0, y0, x1, y1), well, shell_rgb, radius=5.0)

    for r in range(eff_rows):
        for c in range(cols):
            # Bottom row: merge into a wide spacebar/return cap when >= 3 cols!
            if r == eff_rows - 1 and cols >= 3 and c > 0:
                continue
            cur_w = iw if (r == eff_rows - 1 and cols >= 3) else cw
            kx = x0 + pad + c * (cw + gap)
            ky = y0 + pad + r * (ch + gap)

            if r == 0 and len(palette) > 1:
                col = palette[min(len(palette) - 1, 1 + (c % (len(palette) - 1)))]
            elif r == eff_rows - 1 and len(palette) > 1:
                col = palette[1] if style != "chiclet" else palette[0]
            elif c == cols - 1 and r in (1, 2) and len(palette) > 2:
                col = palette[2]
            elif c == 0 and r in (1, eff_rows - 2) and len(palette) > 1:
                col = palette[1]
            else:
                col = palette[0]

            if style == "slanted":
                # Atari ST iconic slanted parallelogram function keys!
                sk = min(cur_w * 0.22, 7.0)
                poly = [(kx + sk, ky), (kx + cur_w, ky), (kx + cur_w - sk, ky + ch), (kx, ky + ch)]
                spoly = [(px + 1.5, py + 2.0) for px, py in poly]
                draw.polygon(spoly, fill=(0, 0, 0, 130))
                draw.polygon(poly, fill=_rgba(col, 255), outline=_rgba(_shift(col, 30), 170))
            elif style == "chiclet":
                # ZX Spectrum rounded rubber chiclet keys!
                rad = min(cur_w, ch) * 0.32
                _draw_rounded_rect(draw, (kx + 1.5, ky + 2.0, kx + cur_w + 1.5, ky + ch + 2.0), rad, fill=(0, 0, 0, 140))
                _draw_rounded_rect(draw, (kx, ky, kx + cur_w, ky + ch), rad, fill=_rgba(col, 255))
                _draw_rounded_rect(draw, (kx + 2, ky + 1.5, kx + cur_w - 2, ky + ch * 0.55), max(1.5, rad * 0.6), fill=_rgba(_shift(col, 24), 145))
            else:
                # Classic sculpted 80s trapezoidal keycap.
                _draw_rounded_rect(draw, (kx + 1.5, ky + 2.0, kx + cur_w + 1.5, ky + ch + 2.0), 3.0, fill=(0, 0, 0, 135))
                _draw_rounded_rect(draw, (kx, ky, kx + cur_w, ky + ch), 3.0, fill=_rgba(_shift(col, -20), 255))
                ins = max(1.8, min(cur_w, ch) * 0.14)
                _draw_rounded_rect(draw, (kx + ins, ky + ins * 0.7, kx + cur_w - ins, ky + ch - ins * 1.3), 2.0, fill=_rgba(_shift(col, 14), 255))


def _draw_t_molding_rail(
    draw: ImageDraw.ImageDraw,
    x0: float,
    x1: float,
    h2: float,
    color: RGB,
) -> None:
    """Draw a 3D rounded glossy plastic arcade cabinet T-molding outer rail."""
    w = x1 - x0
    if w < 3:
        return
    draw.rectangle([x0, 0, x1, h2], fill=_rgba(_shift(color, -24), 255))
    draw.rectangle([x0 + w * 0.12, 0, x1 - w * 0.12, h2], fill=_rgba(color, 255))
    # Bright curved specular highlight band.
    draw.rectangle([x0 + w * 0.24, 0, x0 + w * 0.48, h2], fill=_rgba(_shift(color, 58), 210))
    draw.line([(x0 + w * 0.34, 0), (x0 + w * 0.34, h2)], fill=(255, 255, 255, 165), width=max(1, int(w * 0.12)))
    # Cabinet laminate joint shadow.
    draw.line([(x0, 0), (x0, h2)], fill=(0, 0, 0, 195), width=2)
    draw.line([(x1, 0), (x1, h2)], fill=(0, 0, 0, 195), width=2)


def _draw_console_tv_bezel(
    draw: ImageDraw.ImageDraw,
    w2: float,
    h2: float,
    bz2: float,
    bezel_rgb: RGB,
    shell_rgb: RGB,
    side: str,
    bezel_kind: str = "tv",
) -> None:
    """Draw the dark inner TV/monitor bezel lip hugging the game picture edge."""
    bx0, bx1 = (w2 - bz2, w2) if side == "left" else (0.0, bz2)
    inner_edge = w2 if side == "left" else 0.0
    outer_edge = bx0 if side == "left" else bx1
    sign = 1.0 if side == "left" else -1.0  # points from outer_edge toward screen

    # 1. Outer molded recess seam where the console shell steps down into the dark screen surround.
    draw.line([(outer_edge - sign * 3.0, 0), (outer_edge - sign * 3.0, h2)], fill=_rgba(_shift(shell_rgb, 24), 155), width=2)
    draw.line([(outer_edge - sign * 1.0, 0), (outer_edge - sign * 1.0, h2)], fill=_rgba(_shift(shell_rgb, -56), 240), width=3)

    # 2. Dark TV/monitor bezel body with vertical ambient lighting gradient.
    draw.rectangle([bx0, 0, bx1, h2], fill=_rgba(bezel_rgb, 255))
    draw.rectangle([bx0, 0, bx1, h2 * 0.34], fill=_rgba(_shift(bezel_rgb, 14), 52))
    draw.rectangle([bx0, h2 * 0.70, bx1, h2], fill=_rgba(_shift(bezel_rgb, -14), 76))

    # 3. Sloped inner monitor chamfer (angles visually inward toward the picture!).
    slope_w = max(4.0, bz2 * (0.48 if bezel_kind == "crt" else 0.34))
    if side == "left":
        sx0, sx1 = w2 - slope_w, w2
    else:
        sx0, sx1 = 0.0, slope_w
    # Graduated darkening across the inner bezel bevel.
    steps = 5
    for idx in range(steps):
        t = (idx + 1) / steps
        if side == "left":
            rx0 = sx0 + (idx / steps) * slope_w
            rx1 = sx0 + ((idx + 1) / steps) * slope_w
        else:
            rx0 = slope_w - ((idx + 1) / steps) * slope_w
            rx1 = slope_w - (idx / steps) * slope_w
        shade = _shift(bezel_rgb, -int(round(t * 20)))
        draw.rectangle([rx0, 0, rx1, h2], fill=_rgba(shade, 255))

    # Crisp chamfer ridge line where flat bezel turns inward toward the screen.
    ridge_x = sx0 if side == "left" else sx1
    draw.line([(ridge_x, 0), (ridge_x, h2)], fill=_rgba(_shift(bezel_rgb, 34), 125 if bezel_kind != "gloss" else 165), width=2)

    # Extra outer glass sheen for glossy AV consoles.
    if bezel_kind == "gloss":
        sh_x = outer_edge + sign * max(3.0, bz2 * 0.16)
        draw.line([(sh_x, 0), (sh_x, h2)], fill=(255, 255, 255, 38), width=2)

    # Subtle CRT monitor top/bottom corner darkening strictly confined inside [bx0, bx1]!
    if bezel_kind == "crt" and bz2 >= 20.0:
        cap_h = bz2 * 1.35
        draw.rectangle([bx0, 0, bx1, cap_h], fill=(4, 5, 8, 44))
        draw.rectangle([bx0, h2 - cap_h, bx1, h2], fill=(4, 5, 8, 52))

    # Crisp dark screen-aperture recess lip directly against the picture opening.
    lip_w = max(3.0, min(6.0, bz2 * 0.18))
    if side == "left":
        draw.rectangle([w2 - lip_w, 0, w2, h2], fill=(5, 6, 9, 255))
    else:
        draw.rectangle([0, 0, lip_w, h2], fill=(5, 6, 9, 255))


# --- Per-Console Hardware Bezel Artists (39 Distinct Non-Handheld Systems) ---

def _draw_console_side(
    style: str,
    side_img: Image.Image,
    draw: ImageDraw.ImageDraw,
    side: str,
    sx0: float,
    sx1: float,
    w2: float,
    h2: float,
    bz2: float,
    is_narrow: bool,
    theme: ConsoleTheme,
) -> None:
    """Render unmistakable, hardware-authentic console bezel details into one side panel."""
    uw = sx1 - sx0
    cx = (sx0 + sx1) * 0.5
    unit = min(uw, h2 * 0.24)
    shell = theme.shell
    is_left = (side == "left")

    # =========================================================================
    # A. NINTENDO HOME CONSOLES
    # =========================================================================
    if style == "nes":
        # NES-001 Front-Loader: two-tone light grey top / dark charcoal skirt,
        # iconic black ribbed stripe, crimson red accent line, square Power/Reset & red LED.
        dark_grey = (94, 97, 104)
        black_rib = (24, 25, 29)
        red = (214, 34, 38)
        split_y = h2 * 0.64

        # Lower charcoal-grey NES skirt!
        draw.rectangle([0, split_y, w2, h2], fill=_rgba(dark_grey, 242))
        draw.rectangle([0, split_y, w2, split_y + 10], fill=(18, 19, 22, 230))
        _draw_seam_h(draw, 0, w2, split_y + 10, dark_grey, width=2)

        if is_narrow:
            # 40px LCD: bold black horizontal ribbed stripe + crisp red accent + LED / square buttons.
            rib_w = max(16.0, uw * 0.34)
            rx0 = (sx1 - rib_w - 2) if is_left else (sx0 + 2)
            _draw_rib_band(draw, (rx0, 0, rx0 + rib_w, h2), black_rib, pitch=11.0, horiz=True, groove_depth=20)
            # Bold crimson NES accent line right beside the black ribbed stripe.
            red_x = (rx0 - 6.0) if is_left else (rx0 + rib_w + 2.0)
            draw.rectangle([red_x, 0, red_x + 4.0, h2], fill=_rgba(red, 245))
            # Outer strip cues: left = square red LED + twin charcoal Power/Reset buttons;
            # right = dark cartridge bay door recess + twin crimson button jewel dots.
            ox = (sx0 + red_x) * 0.5 if is_left else (red_x + 4.0 + sx1) * 0.5
            if is_left:
                _draw_led_rect(draw, ox, h2 * 0.72, 11.0, 11.0, (244, 44, 38))
                _draw_console_button(draw, ox, h2 * 0.80, 18.0, 14.0, (66, 69, 76), dark_grey)
                _draw_console_button(draw, ox, h2 * 0.88, 18.0, 14.0, (66, 69, 76), dark_grey)
            else:
                _draw_panel_recess(draw, (ox - 10, h2 * 0.16, ox + 10, h2 * 0.52), (186, 184, 178), shell, radius=3.0)
                _draw_jewel_cluster(draw, ox, h2 * 0.78, (red, red), 7.0, layout="stack_v", shell_rgb=dark_grey)
        else:
            # 160px HDMI: full NES-001 architectural front-loader bezel!
            rib_w = max(36.0, uw * 0.22)
            rx0 = (sx1 - rib_w - 6) if is_left else (sx0 + 6)
            _draw_rib_band(draw, (rx0, 0, rx0 + rib_w, h2), black_rib, pitch=12.0, horiz=True, groove_depth=22)
            # Outer beveled trim around black rib channel.
            _draw_seam_v(draw, rx0 - 2, 0, h2, shell, width=2)
            _draw_seam_v(draw, rx0 + rib_w + 2, 0, h2, shell, width=2)

            # Main console deck zone (outside the vertical ribbed column).
            ax0, ax1 = (sx0 + 8, rx0 - 12) if is_left else (rx0 + rib_w + 12, sx1 - 8)
            acx = (ax0 + ax1) * 0.5
            aw = ax1 - ax0

            # Crisp horizontal crimson NES stripe across upper light-grey deck.
            draw.rectangle([ax0, h2 * 0.085, ax1, h2 * 0.098], fill=_rgba(red, 245))
            _draw_seam_h(draw, ax0, ax1, h2 * 0.115, shell, width=2)

            if is_left:
                # Upper deck: recessed flip-door contour with beveled lip & top cooling vent slats!
                _draw_panel_recess(draw, (ax0 + 6, h2 * 0.16, ax1 - 6, h2 * 0.44), (192, 190, 184), shell, radius=5.0)
                _draw_rib_band(draw, (ax0 + 14, h2 * 0.19, ax1 - 14, h2 * 0.32), (180, 178, 172), pitch=13.0, horiz=True, groove_depth=24)
                _draw_seam_h(draw, ax0 + 12, ax1 - 12, h2 * 0.36, (192, 190, 184), width=2)
                draw.rectangle([ax0 + 14, h2 * 0.395, ax1 - 14, h2 * 0.415], fill=_rgba(red, 235))
                # Mid deck: twin iconic 7-pin NES controller port sockets in dark recessed bay.
                _draw_panel_recess(draw, (ax0 + 8, h2 * 0.48, ax1 - 8, h2 * 0.60), (42, 44, 50), shell, radius=4.0)
                _draw_port_socket(draw, acx - aw * 0.22, h2 * 0.54, aw * 0.34, h2 * 0.055, kind="nes7")
                _draw_port_socket(draw, acx + aw * 0.22, h2 * 0.54, aw * 0.34, h2 * 0.055, kind="nes7")
                # Lower charcoal skirt: recessed square red POWER LED + Power & Reset rectangular buttons!
                _draw_panel_recess(draw, (ax0 + 10, h2 * 0.70, ax1 - 10, h2 * 0.90), (52, 55, 62), dark_grey, radius=5.0)
                _draw_led_rect(draw, acx, h2 * 0.735, 16.0, 14.0, (246, 44, 38))
                _draw_console_button(draw, acx - aw * 0.19, h2 * 0.83, aw * 0.31, h2 * 0.068, (156, 158, 164), (52, 55, 62))
                _draw_console_button(draw, acx + aw * 0.19, h2 * 0.83, aw * 0.31, h2 * 0.068, (156, 158, 164), (52, 55, 62))
            else:
                # Right upper deck: cartridge flip-up bay door edge with recessed finger notch!
                _draw_panel_recess(draw, (ax0 + 6, h2 * 0.16, ax1 - 6, h2 * 0.56), (196, 194, 188), shell, radius=6.0)
                # Finger grip groove & red stripe across flip lid.
                _draw_rounded_rect(draw, (acx - aw * 0.24, h2 * 0.51, acx + aw * 0.24, h2 * 0.54), 5.0, fill=(138, 140, 146, 235))
                draw.rectangle([ax0 + 12, h2 * 0.21, ax1 - 12, h2 * 0.222], fill=_rgba(red, 240))
                _draw_rib_band(draw, (ax0 + 14, h2 * 0.26, ax1 - 14, h2 * 0.44), (178, 176, 170), pitch=14.0, horiz=True, groove_depth=24)
                # Lower charcoal skirt: dark matte NES controller accent plate with twin light-grey sockets & crimson A/B dots!
                _draw_panel_recess(draw, (ax0 + 10, h2 * 0.70, ax1 - 10, h2 * 0.90), (26, 27, 32), dark_grey, radius=5.0)
                sq = min(aw * 0.17, 26.0)
                for bx, by in ((acx - aw * 0.18, h2 * 0.82), (acx + aw * 0.18, h2 * 0.78)):
                    _draw_rounded_rect(draw, (bx - sq, by - sq, bx + sq, by + sq), 4.0, fill=(210, 208, 202, 245))
                    _draw_shaded_button(draw, bx, by, sq * 0.68, red)
            _draw_screw(draw, acx, h2 * 0.955, 5.5, (124, 128, 136))

    elif style == "famicom":
        # HVC-001 Famicom: glossy cream-white shell + deep maroon shoulders + brushed champagne gold!
        maroon = (134, 24, 42)
        gold = (206, 166, 72)
        cream = shell

        # Bold top & bottom deep Famicom maroon shoulder bands!
        draw.rectangle([0, 0, w2, h2 * 0.17], fill=_rgba(maroon, 250))
        draw.rectangle([0, h2 * 0.80, w2, h2], fill=_rgba(maroon, 250))
        _draw_seam_h(draw, 0, w2, h2 * 0.17, maroon, width=3)
        _draw_seam_h(draw, 0, w2, h2 * 0.80, cream, width=3)

        if is_narrow:
            # 40px LCD: cream center + deep maroon top/bottom + vertical brushed gold plate!
            _draw_brushed_metal_band(draw, (sx0 + 6, h2 * 0.21, sx1 - 6, h2 * 0.76), gold, horiz=False, radius=4.0)
            if is_left:
                _draw_slide_switch(draw, cx, h2 * 0.36, uw * 0.44, h2 * 0.11, cream, maroon, gold, orient="vert", pos=0.22)
                _draw_slide_switch(draw, cx, h2 * 0.60, uw * 0.44, h2 * 0.11, cream, maroon, gold, orient="vert", pos=0.72)
            else:
                # Iconic cream eject slider in maroon trough + twin dark maroon/gold round buttons!
                _draw_slide_switch(draw, cx, h2 * 0.35, uw * 0.56, h2 * 0.12, cream, maroon, gold, orient="vert", pos=0.50)
                _draw_jewel_cluster(draw, cx, h2 * 0.62, ((34, 28, 30), (34, 28, 30)), 9.5, layout="stack_v", shell_rgb=gold)
        else:
            # 160px HDMI: full HVC-001 cream / maroon / brushed metallic gold hardware!
            # Recessed outer maroon side trim strips.
            trim_w = uw * 0.13
            if is_left:
                draw.rectangle([0, h2 * 0.17, sx0 + trim_w, h2 * 0.80], fill=_rgba(maroon, 245))
            else:
                draw.rectangle([sx1 - trim_w, h2 * 0.17, w2, h2 * 0.80], fill=_rgba(maroon, 245))

            ax0 = (sx0 + trim_w + 10) if is_left else (sx0 + 10)
            ax1 = (sx1 - 10) if is_left else (sx1 - trim_w - 10)
            acx = (ax0 + ax1) * 0.5
            aw = ax1 - ax0

            # Horizontal brushed gold accent bars bordering the maroon shoulders.
            _draw_brushed_metal_band(draw, (ax0, h2 * 0.185, ax1, h2 * 0.215), gold, horiz=True, radius=3.0)
            _draw_brushed_metal_band(draw, (ax0, h2 * 0.755, ax1, h2 * 0.785), gold, horiz=True, radius=3.0)

            # Maroon top deck vents.
            _draw_rib_band(draw, (sx0 + 14, h2 * 0.04, sx1 - 14, h2 * 0.13), maroon, pitch=12.0, horiz=True, groove_depth=30)

            if is_left:
                # Twin iconic cream-white POWER & RESET sliding switches on dark maroon tracks!
                _draw_panel_recess(draw, (ax0 + 4, h2 * 0.26, ax1 - 4, h2 * 0.54), maroon, cream, radius=8.0)
                _draw_slide_switch(draw, acx - aw * 0.22, h2 * 0.40, aw * 0.30, h2 * 0.20, cream, (48, 12, 20), maroon, orient="vert", pos=0.22)
                _draw_slide_switch(draw, acx + aw * 0.22, h2 * 0.40, aw * 0.30, h2 * 0.20, cream, (48, 12, 20), maroon, orient="vert", pos=0.76)
                # Brushed gold lower controller dock plate with dark maroon trim.
                _draw_brushed_metal_band(draw, (ax0 + 6, h2 * 0.58, ax1 - 6, h2 * 0.72), gold, horiz=True, radius=5.0)
                _draw_led_rect(draw, acx, h2 * 0.89, 22.0, 12.0, (242, 54, 42))
            else:
                # Iconic wide glossy cream cartridge EJECT slider in a deep maroon trough!
                _draw_panel_recess(draw, (ax0 + 4, h2 * 0.26, ax1 - 4, h2 * 0.45), maroon, cream, radius=8.0)
                _draw_eject_bar(draw, acx, h2 * 0.355, aw * 0.72, h2 * 0.095, cream, maroon, accent_rgb=gold)
                # Gold Player-2 controller dock plate with twin dark round buttons + mic grille dots!
                _draw_panel_recess(draw, (ax0 + 4, h2 * 0.49, ax1 - 4, h2 * 0.72), maroon, cream, radius=8.0)
                _draw_brushed_metal_band(draw, (ax0 + 12, h2 * 0.51, ax1 - 12, h2 * 0.70), gold, horiz=True, radius=5.0)
                br = min(aw * 0.14, 22.0)
                _draw_shaded_button(draw, acx - aw * 0.18, h2 * 0.625, br, (32, 28, 30), rim=(158, 122, 46))
                _draw_shaded_button(draw, acx + aw * 0.18, h2 * 0.585, br, (32, 28, 30), rim=(158, 122, 46))
                # Subtle Famicom mic dot grille in lower maroon band.
                _draw_speaker_grille(draw, "dots", acx, h2 * 0.89, aw * 0.55, h2 * 0.08, maroon)

    elif style == "snes":
        # North American SNES (SNS-001): cool light grey + dove-grey stepped deck +
        # unmistakable LAVENDER & DEEP PURPLE sliding switches, eject bar & concave/convex dots!
        dove = (146, 144, 156)
        lavender = (154, 134, 206)
        purple = (92, 70, 156)

        # Stepped dove-grey center architectural strip with angular SNS-001 bevels.
        _draw_panel_recess(draw, (sx0 + 3, h2 * 0.14, sx1 - 3, h2 * 0.86), dove, shell, radius=4.0)
        # Bold purple top/bottom accent header bars.
        draw.rectangle([sx0 + 2, h2 * 0.065, sx1 - 2, h2 * 0.095], fill=_rgba(purple, 245))
        draw.rectangle([sx0 + 2, h2 * 0.905, sx1 - 2, h2 * 0.935], fill=_rgba(lavender, 240))

        if is_narrow:
            # 40px LCD: unmistakable lavender/purple POWER & RESET switches (left) + purple EJECT bar & 4 purple/lavender dots (right)!
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.21, 13.0, 9.0, (242, 42, 38))
                _draw_slide_switch(draw, cx, h2 * 0.42, uw * 0.54, h2 * 0.15, lavender, (68, 66, 80), dove, orient="vert", pos=0.22)
                _draw_slide_switch(draw, cx, h2 * 0.68, uw * 0.54, h2 * 0.14, purple, (68, 66, 80), dove, orient="vert", pos=0.72)
            else:
                _draw_eject_bar(draw, cx, h2 * 0.28, uw * 0.66, h2 * 0.12, (176, 174, 186), dove, accent_rgb=purple)
                _draw_jewel_cluster(draw, cx, h2 * 0.62, (lavender, lavender, purple, purple), 8.5, layout="stack_v", shell_rgb=dove)
        else:
            # 160px HDMI: full boxy angular NA SNES SNS-001 console bezel!
            if is_left:
                # Top molded vents.
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.17, sx1 - 18, h2 * 0.26), dove, pitch=12.0, horiz=True, groove_depth=28)
                # Iconic rectangular red POWER LED!
                _draw_led_rect(draw, cx, h2 * 0.305, 22.0, 11.0, (244, 42, 38))
                # Iconic twin chunky lavender & purple POWER / RESET sliding switches!
                _draw_slide_switch(draw, cx - uw * 0.21, h2 * 0.48, uw * 0.29, h2 * 0.22, lavender, (64, 62, 76), dove, orient="vert", pos=0.22)
                _draw_slide_switch(draw, cx + uw * 0.21, h2 * 0.48, uw * 0.29, h2 * 0.22, purple, (64, 62, 76), dove, orient="vert", pos=0.75)
                # Angular stepped lower deck groove + subtle purple bar + recessed port slot.
                _draw_seam_h(draw, sx0 + 14, sx1 - 14, h2 * 0.65, dove, width=3)
                draw.rectangle([sx0 + 22, h2 * 0.68, sx1 - 22, h2 * 0.705], fill=_rgba(purple, 235))
                _draw_port_socket(draw, cx, h2 * 0.78, uw * 0.56, h2 * 0.055, kind="slot", shell_rgb=dove)
            else:
                # Top cartridge slot lip with purple trim edge!
                _draw_cart_edge(draw, sx0 + 16, h2 * 0.17, sx1 - 16, h2 * 0.29, dove, (46, 46, 54), accent_rgb=purple)
                # Wide beveled SNS-001 EJECT bar!
                _draw_eject_bar(draw, cx, h2 * 0.38, uw * 0.72, h2 * 0.08, (186, 184, 194), dove, accent_rgb=lavender)
                # Refined circular controller accent pod with 2 lavender concave + 2 deep purple convex buttons!
                _draw_jewel_cluster(draw, cx, h2 * 0.65, (lavender, lavender, purple, purple), min(uw * 0.088, 22.0), layout="diamond", shell_rgb=dove)
                # Twin slanted Start/Select micro-pills.
                _draw_pill(draw, cx - uw * 0.15, h2 * 0.81, uw * 0.22, 12.0, (96, 94, 108), dove, angle_deg=-26.0)
                _draw_pill(draw, cx + uw * 0.15, h2 * 0.81, uw * 0.22, 12.0, (96, 94, 108), dove, angle_deg=-26.0)

    elif style == "sfc":
        # Japanese / PAL Super Famicom (SHVC-001): smooth curved warm grey plastic +
        # 4 iconic glossy primary colors (Red, Yellow, Green, Blue)!
        mid_g = (146, 148, 154)
        sfc_cols = ((216, 44, 44), (236, 190, 26), (38, 156, 78), (34, 102, 208))  # R, Y, G, B

        # Soft rounded pill-cornered center console recess (contrasting NA SNES's boxy angles!).
        _draw_panel_recess(draw, (sx0 + 4, h2 * 0.13, sx1 - 4, h2 * 0.87), mid_g, shell, radius=min(uw * 0.32, 34.0))

        if is_narrow:
            # 40px LCD: iconic 4-color angled glossy pills + smooth rounded switch/LED!
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.20, 12.0, 9.0, (242, 44, 38))
                # 4 bold SFC color horizontal lozenges stacked cleanly!
                for idx, col in enumerate(sfc_cols):
                    py = h2 * (0.31 + idx * 0.048)
                    _draw_pill(draw, cx, py, uw * 0.56, 11.0, col, mid_g, angle_deg=-22.0)
                _draw_slide_switch(draw, cx, h2 * 0.68, uw * 0.50, h2 * 0.16, shell, (68, 70, 76), mid_g, orient="vert", pos=0.25)
            else:
                _draw_eject_bar(draw, cx, h2 * 0.24, uw * 0.64, h2 * 0.10, shell, mid_g)
                # 4 vibrant round button jewels (Blue, Green, Red, Yellow)!
                _draw_jewel_cluster(draw, cx, h2 * 0.60, (sfc_cols[3], sfc_cols[2], sfc_cols[0], sfc_cols[1]), 9.5, layout="stack_v", shell_rgb=mid_g)
        else:
            # 160px HDMI: smooth curved Super Famicom SHVC-001 console bezel!
            # Top 4-color glossy lozenge strip (evoking SFC emblem colors cleanly without any logo/text).
            for idx, col in enumerate(sfc_cols):
                px = sx0 + uw * (0.20 + idx * 0.20)
                _draw_pill(draw, px, h2 * 0.075, uw * 0.16, 16.0, col, shell, angle_deg=-34.0)

            if is_left:
                # Curved recessed top cooling ribs.
                _draw_rib_band(draw, (sx0 + 22, h2 * 0.18, sx1 - 22, h2 * 0.27), mid_g, pitch=12.0, horiz=True, groove_depth=26)
                _draw_led_rect(draw, cx, h2 * 0.315, 20.0, 11.0, (244, 44, 38))
                # Smooth curved grey Power & Reset slide switches.
                _draw_slide_switch(draw, cx - uw * 0.21, h2 * 0.48, uw * 0.28, h2 * 0.21, shell, (66, 68, 74), mid_g, orient="vert", pos=0.22)
                _draw_slide_switch(draw, cx + uw * 0.21, h2 * 0.48, uw * 0.28, h2 * 0.21, shell, (66, 68, 74), mid_g, orient="vert", pos=0.72)
                # Smooth lower curved accent bar with the 4 SFC colors.
                bw = (uw - 48.0) / 4.0
                for idx, col in enumerate(sfc_cols):
                    bx = sx0 + 24.0 + idx * bw
                    _draw_rounded_rect(draw, (bx + 2, h2 * 0.72, bx + bw - 2, h2 * 0.745), 4.0, fill=_rgba(col, 240))
                _draw_port_socket(draw, cx, h2 * 0.80, uw * 0.56, h2 * 0.05, kind="slot", shell_rgb=mid_g)
            else:
                # Curved cartridge slot bezel + smooth grey EJECT bar.
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.17, sx1 - 18, h2 * 0.29, mid_g, (44, 46, 52))
                _draw_eject_bar(draw, cx, h2 * 0.375, uw * 0.70, h2 * 0.075, shell, mid_g)
                # Iconic circular dark-grey controller pod with twin slanted light-grey pill cradles & 4 R/Y/G/B buttons!
                pod_cy = h2 * 0.64
                r = min(uw * 0.088, 22.0)
                step = r * 2.15
                _draw_recessed_dish(draw, cx, pod_cy, step + r * 1.55, mid_g)
                _draw_pill(draw, cx - step * 0.46, pod_cy - step * 0.46, step * 1.7 + r * 1.5, r * 2.35, shell, mid_g, angle_deg=-42.0)
                _draw_pill(draw, cx + step * 0.46, pod_cy + step * 0.46, step * 1.7 + r * 1.5, r * 2.35, shell, mid_g, angle_deg=-42.0)
                # Top=Blue, Left=Green, Right=Red, Bottom=Yellow
                for (ox, oy), col in zip(((0, -step), (-step, 0), (step, 0), (0, step)), (sfc_cols[3], sfc_cols[2], sfc_cols[0], sfc_cols[1])):
                    _draw_shaded_button(draw, cx + ox, pod_cy + oy, r, col)
                _draw_pill(draw, cx - uw * 0.14, h2 * 0.81, uw * 0.22, 12.0, (92, 94, 102), mid_g, angle_deg=-26.0)
                _draw_pill(draw, cx + uw * 0.14, h2 * 0.81, uw * 0.22, 12.0, (92, 94, 102), mid_g, angle_deg=-26.0)

    elif style == "n64":
        # Nintendo 64 (NUS-001): sculpted dark charcoal-slate with organic wave contours,
        # round red jewel power LED, curved cartridge flap, Expansion Pak ribbed bay,
        # and subtle yellow C / blue A / green B / red Start jewel accents!
        dark_ch = (34, 36, 44)
        hi_ch = (76, 80, 92)
        n64_y, n64_b, n64_g, n64_r = (236, 194, 28), (34, 110, 218), (38, 166, 84), (218, 44, 44)

        # Sweeping organic sculpted NUS-001 dome arcs along top & bottom shoulders.
        arc_r = uw * (1.8 if is_narrow else 1.35)
        arc_cx = (sx1 + arc_r * 0.35) if is_left else (sx0 - arc_r * 0.35)
        draw.ellipse([arc_cx - arc_r, h2 * 0.04, arc_cx + arc_r, h2 * 0.04 + arc_r * 2], outline=_rgba(hi_ch, 155), width=3)
        draw.ellipse([arc_cx - arc_r, h2 * 0.96 - arc_r * 2, arc_cx + arc_r, h2 * 0.96], outline=_rgba(hi_ch, 155), width=3)

        if is_narrow:
            # 40px LCD: charcoal sculpted contours + glowing red LED + curved power/reset + compact 4-color N64 jewels!
            if is_left:
                _draw_led(draw, cx, h2 * 0.18, 7.5, (244, 44, 38))
                _draw_slide_switch(draw, cx, h2 * 0.36, uw * 0.50, h2 * 0.14, (74, 78, 90), dark_ch, shell, orient="vert", pos=0.25)
                _draw_console_button(draw, cx, h2 * 0.56, uw * 0.52, uw * 0.52, (74, 78, 90), shell, round_shape=True)
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.72, sx1 - 6, h2 * 0.89), dark_ch, pitch=10.0, horiz=True, groove_depth=18)
            else:
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.11, sx1 - 6, h2 * 0.26), dark_ch, pitch=10.0, horiz=True, groove_depth=18)
                _draw_jewel_cluster(draw, cx, h2 * 0.56, (n64_y, n64_b, n64_g, n64_r), 8.5, layout="stack_v", shell_rgb=shell)
        else:
            # 160px HDMI: full sculpted NUS-001 charcoal console bezel!
            if is_left:
                # Curved Expansion Pak vented cover panel at upper-left.
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.10, sx1 - 16, h2 * 0.27), dark_ch, shell, radius=14.0)
                _draw_rib_band(draw, (sx0 + 24, h2 * 0.13, sx1 - 24, h2 * 0.24), dark_ch, pitch=11.0, horiz=True, groove_depth=16)
                # Iconic circular glowing red POWER LED!
                _draw_led(draw, cx, h2 * 0.335, 10.5, (246, 44, 38))
                # Sculpted rounded sliding POWER switch + round dome RESET button!
                _draw_slide_switch(draw, cx - uw * 0.20, h2 * 0.50, uw * 0.28, h2 * 0.19, (78, 82, 94), dark_ch, shell, orient="vert", pos=0.25)
                _draw_console_button(draw, cx + uw * 0.21, h2 * 0.50, uw * 0.28, uw * 0.28, (76, 80, 92), shell, round_shape=True)
                # Curved lower front controller-port bank silhouette (2 arched N64 ports).
                _draw_panel_recess(draw, (sx0 + 14, h2 * 0.70, sx1 - 14, h2 * 0.87), dark_ch, shell, radius=16.0)
                _draw_port_socket(draw, cx - uw * 0.20, h2 * 0.785, uw * 0.26, uw * 0.26, kind="round", shell_rgb=dark_ch)
                _draw_port_socket(draw, cx + uw * 0.20, h2 * 0.785, uw * 0.26, uw * 0.26, kind="round", shell_rgb=dark_ch)
            else:
                # Curved spring-loaded N64 cartridge bay flap!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.10, sx1 - 16, h2 * 0.29), dark_ch, shell, radius=18.0)
                _draw_rounded_rect(draw, (sx0 + 28, h2 * 0.18, sx1 - 28, h2 * 0.21), 5.0, fill=(14, 15, 19, 255))
                # Tasteful N64 button jewel pod: 4 small yellow C-buttons + blue A + green B + red Start!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.35, sx1 - 16, h2 * 0.74), dark_ch, shell, radius=24.0)
                cr = min(uw * 0.058, 14.0)
                cstep = cr * 2.25
                ccy = h2 * 0.455
                for ox, oy in ((0, -cstep), (0, cstep), (-cstep, 0), (cstep, 0)):
                    _draw_shaded_button(draw, cx + ox, ccy + oy, cr, n64_y, rim=(24, 25, 30))
                abr = min(uw * 0.088, 21.0)
                _draw_shaded_button(draw, cx - uw * 0.16, h2 * 0.59, abr, n64_g, rim=(24, 25, 30))
                _draw_shaded_button(draw, cx + uw * 0.16, h2 * 0.635, abr, n64_b, rim=(24, 25, 30))
                _draw_shaded_button(draw, cx, h2 * 0.695, abr * 0.72, n64_r, rim=(24, 25, 30))
                # Curved lower vent slits.
                _draw_rib_band(draw, (sx0 + 20, h2 * 0.79, sx1 - 20, h2 * 0.89), dark_ch, pitch=11.0, horiz=True, groove_depth=16)

    # =========================================================================
    # B. SEGA HOME CONSOLES
    # =========================================================================
    elif style == "sg1000":
        # Sega SG-1000: 1983 warm cream-beige + angular dark espresso-charcoal center band + vermilion red trim!
        charcoal = (42, 38, 36)
        red = (210, 44, 36)
        draw.rectangle([0, h2 * 0.24, w2, h2 * 0.76], fill=_rgba(charcoal, 248))
        draw.rectangle([0, h2 * 0.225, w2, h2 * 0.242], fill=_rgba(red, 245))
        draw.rectangle([0, h2 * 0.758, w2, h2 * 0.775], fill=_rgba(red, 245))

        if is_narrow:
            _draw_rib_band(draw, (sx0 + 5, h2 * 0.05, sx1 - 5, h2 * 0.18), shell, pitch=10.0, horiz=True, groove_depth=32)
            if is_left:
                _draw_led(draw, cx, h2 * 0.34, 6.5, (242, 50, 38))
                _draw_slide_switch(draw, cx, h2 * 0.54, uw * 0.48, h2 * 0.16, red, (20, 18, 18), charcoal, orient="vert", pos=0.25)
            else:
                _draw_jewel_cluster(draw, cx, h2 * 0.50, (red, red), 9.5, layout="stack_v", shell_rgb=charcoal)
            _draw_rib_band(draw, (sx0 + 5, h2 * 0.82, sx1 - 5, h2 * 0.94), shell, pitch=10.0, horiz=True, groove_depth=32)
        else:
            _draw_rib_band(draw, (sx0 + 16, h2 * 0.05, sx1 - 16, h2 * 0.18), shell, pitch=12.0, horiz=True, groove_depth=30)
            _draw_rib_band(draw, (sx0 + 16, h2 * 0.82, sx1 - 16, h2 * 0.94), shell, pitch=12.0, horiz=True, groove_depth=30)
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.31, 20.0, 11.0, (244, 52, 38))
                _draw_slide_switch(draw, cx, h2 * 0.47, uw * 0.34, h2 * 0.18, red, (20, 18, 18), charcoal, orient="vert", pos=0.24)
                _draw_console_button(draw, cx, h2 * 0.66, uw * 0.52, h2 * 0.065, (186, 178, 160), charcoal)
            else:
                _draw_cart_edge(draw, sx0 + 16, h2 * 0.29, sx1 - 16, h2 * 0.43, charcoal, (14, 13, 13), accent_rgb=red)
                # Vintage cream/red 2-button controller accent inside dark cradle.
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.48, sx1 - 18, h2 * 0.70), (54, 49, 46), charcoal, radius=8.0)
                br = min(uw * 0.095, 22.0)
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.62, br, red, rim=(188, 178, 160))
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.56, br, red, rim=(188, 178, 160))

    elif style == "sms":
        # Sega Master System Model 1: iconic matte black + crisp technical silver/white GRID +
        # bold angular CRIMSON RED beveled panels & red-bordered rectangular buttons!
        red = (212, 30, 40)
        silver = (182, 188, 198)
        grid_col = (74, 78, 92, 175)
        step = 18 if is_narrow else 28
        for gx in range(int(sx0), int(sx1), step):
            draw.line([(gx, 0), (gx, h2)], fill=grid_col, width=1)
        for gy in range(step // 2, int(h2), step):
            draw.line([(sx0, gy), (sx1, gy)], fill=grid_col, width=1)

        if is_narrow:
            # 40px LCD: technical grid + bold angular red & silver panel + red LED!
            draw.rectangle([sx0 + 4, h2 * 0.14, sx1 - 4, h2 * 0.24], fill=_rgba(red, 245))
            draw.rectangle([sx0 + 4, h2 * 0.24, sx1 - 4, h2 * 0.255], fill=_rgba(silver, 240))
            draw.rectangle([sx0 + 4, h2 * 0.76, sx1 - 4, h2 * 0.785], fill=_rgba(red, 240))
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.34, 14.0, 8.0, (248, 40, 42))
                _draw_console_button(draw, cx, h2 * 0.48, uw * 0.56, h2 * 0.075, (40, 42, 50), shell, accent_ring=red)
                _draw_console_button(draw, cx, h2 * 0.62, uw * 0.56, h2 * 0.075, (40, 42, 50), shell, accent_ring=silver)
            else:
                # Slim Sega Card horizontal slit + twin angular silver-rimmed buttons.
                _draw_cart_edge(draw, sx0 + 4, h2 * 0.36, sx1 - 4, h2 * 0.46, shell, (10, 11, 14), accent_rgb=silver)
                _draw_jewel_cluster(draw, cx, h2 * 0.62, ((58, 62, 72), (58, 62, 72)), 8.5, layout="stack_v", shell_rgb=silver)
        else:
            # 160px HDMI: pure 1985 angular Master System Model 1 industrial grid & crimson geometry!
            # Bold beveled crimson upper architectural panel with slanted bottom edge!
            poly_red = [
                (sx0 + 10, h2 * 0.06),
                (sx1 - 10, h2 * 0.06),
                (sx1 - 10, h2 * (0.17 if is_left else 0.22)),
                (sx0 + 10, h2 * (0.22 if is_left else 0.17)),
            ]
            draw.polygon(poly_red, fill=_rgba(red, 242), outline=_rgba(silver, 230))
            # Crisp thin silver geometric technical framing border.
            draw.rectangle([sx0 + 12, h2 * 0.26, sx1 - 12, h2 * 0.88], outline=_rgba(silver, 165), width=2)

            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.32, 24.0, 10.0, (248, 40, 42))
                # Iconic rectangular flush Power / Reset / Pause buttons outlined in red & silver!
                _draw_console_button(draw, cx, h2 * 0.44, uw * 0.62, h2 * 0.075, (38, 40, 48), shell, accent_ring=red)
                _draw_console_button(draw, cx, h2 * 0.56, uw * 0.62, h2 * 0.075, (38, 40, 48), shell, accent_ring=silver)
                _draw_console_button(draw, cx, h2 * 0.68, uw * 0.62, h2 * 0.075, (38, 40, 48), shell, accent_ring=silver)
                draw.rectangle([sx0 + 22, h2 * 0.80, sx1 - 22, h2 * 0.82], fill=_rgba(red, 235))
            else:
                # Angled cartridge door seam + slim Sega Card slot!
                _draw_cart_edge(draw, sx0 + 20, h2 * 0.30, sx1 - 20, h2 * 0.43, shell, (10, 11, 14), accent_rgb=red)
                # Slim horizontal Sega Card insertion slit below cartridge bay.
                _draw_panel_recess(draw, (sx0 + 26, h2 * 0.48, sx1 - 26, h2 * 0.55), (20, 21, 26), shell, radius=3.0)
                draw.rectangle([sx0 + 36, h2 * 0.51, sx1 - 36, h2 * 0.522], fill=(8, 9, 12, 255))
                draw.line([(sx0 + 36, h2 * 0.526), (sx1 - 36, h2 * 0.526)], fill=_rgba(silver, 180), width=2)
                # Square grid-styled 2-button Control Pad accent in lower frame!
                _draw_panel_recess(draw, (sx0 + 24, h2 * 0.61, sx1 - 24, h2 * 0.82), (24, 26, 32), shell, radius=4.0)
                br = min(uw * 0.095, 22.0)
                _draw_shaded_button(draw, cx - uw * 0.17, h2 * 0.72, br, (56, 60, 70), rim=silver, concave=True)
                _draw_shaded_button(draw, cx + uw * 0.17, h2 * 0.72, br, (56, 60, 70), rim=silver, concave=True)

    elif style == "md":
        # Sega Mega Drive / Genesis Model 1: jet-black glossy/matte sculpted deck,
        # dense RIBBED TOP cooling slats, iconic crimson red + brushed silver stripes,
        # recessed volume slider + headphone jack + curved 16-bit dome arc!
        red = (208, 30, 42)
        silver = (154, 160, 174)
        matte_blk = (20, 21, 26)

        # Iconic dense horizontal RIBBED TOP cooling deck across upper 26% of bezel!
        _draw_rib_band(draw, (sx0 + 2, h2 * 0.03, sx1 - 2, h2 * 0.25), matte_blk, pitch=10.5, horiz=True, groove_depth=16)
        # Bold crimson-red + brushed silver horizontal Model-1 racing stripes!
        draw.rectangle([0, h2 * 0.265, w2, h2 * 0.282], fill=_rgba(red, 245))
        _draw_brushed_metal_band(draw, (0, h2 * 0.285, w2, h2 * 0.300), silver, horiz=True)
        # Subtle lower red pinstripe.
        draw.rectangle([0, h2 * 0.895, w2, h2 * 0.908], fill=_rgba(red, 225))

        if is_narrow:
            # 40px LCD: ribbed top + red/silver bands + red LED + Power/Volume slider cue!
            if is_left:
                _draw_led(draw, cx, h2 * 0.37, 6.5, (244, 42, 42))
                _draw_slide_switch(draw, cx, h2 * 0.56, uw * 0.44, h2 * 0.20, (56, 58, 68), (12, 13, 16), shell, orient="vert", pos=0.30)
                _draw_port_socket(draw, cx, h2 * 0.78, 16.0, 16.0, kind="jack")
            else:
                # Curved silver-rimmed circular dome arc + crisp 3 dark silver-ringed dots.
                _draw_cd_ring_arc(draw, sx0 - uw * 0.65, h2 * 0.56, uw * 1.15, shell, trim_rgb=silver, double=False)
                _draw_jewel_cluster(draw, cx, h2 * 0.60, ((58, 62, 72),) * 3, 7.5, layout="stack_v", shell_rgb=silver)
        else:
            # 160px HDMI: full Model 1 Mega Drive / Genesis hardware showcase!
            # Curved glossy circular dome arc (tucked cleanly against inner edge so buttons never collide!).
            arc_cx = (sx1 + uw * 0.56) if is_left else (sx0 - uw * 0.56)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.50, uw * 0.90, shell, trim_rgb=silver, double=True)

            if is_left:
                # Glowing crimson POWER LED + sliding POWER switch + crisp light-grey RESET button cleanly placed!
                _draw_led(draw, cx - uw * 0.22, h2 * 0.355, 8.5, (246, 42, 42))
                _draw_slide_switch(draw, cx - uw * 0.22, h2 * 0.51, uw * 0.24, h2 * 0.19, (68, 72, 84), (12, 13, 16), shell, orient="vert", pos=0.28)
                _draw_console_button(draw, cx + uw * 0.16, h2 * 0.365, uw * 0.26, h2 * 0.055, (182, 186, 196), shell)
                # Iconic Model-1 recessed Volume slider + glossy stereo headphone jack at bottom!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.69, sx1 - 18, h2 * 0.85), matte_blk, shell, radius=6.0)
                _draw_slide_switch(draw, cx - uw * 0.10, h2 * 0.77, uw * 0.44, h2 * 0.055, (74, 78, 88), (10, 11, 14), matte_blk, orient="horiz", pos=0.62)
                _draw_port_socket(draw, sx1 - 44, h2 * 0.77, 22.0, 22.0, kind="jack")
            else:
                # Recessed cartridge slot door with bevel lip!
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.34, sx1 - 18, h2 * 0.47, shell, (10, 11, 14), accent_rgb=red)
                # Sleek curved 3-button Mega Drive accent pod + slanted red Start pill cleanly below ring!
                _draw_pill(draw, cx + uw * 0.06, h2 * 0.615, uw * 0.42, 14.0, red, shell, angle_deg=-18.0)
                pod_cy = h2 * 0.745
                r = min(uw * 0.095, 22.0)
                _draw_pill(draw, cx, pod_cy, uw * 0.76, r * 2.75, (40, 42, 50), shell, angle_deg=-20.0)
                for ox, oy in ((-uw * 0.21, r * 0.75), (0.0, 0.0), (uw * 0.21, -r * 0.75)):
                    _draw_shaded_button(draw, cx + ox, pod_cy + oy, r, (56, 60, 70), rim=silver, concave=True)

    elif style == "megacd":
        # Sega Mega-CD / Sega CD: sleek glossy midnight-black AV deck + electric COBALT BLUE &
        # brushed SILVER stripes + iconic twin GREEN READY + RED ACCESS status LEDs!
        blue = (38, 110, 214)
        silver = (176, 184, 198)
        dark_blk = (16, 18, 24)

        # Brushed silver + electric cobalt-blue vertical/horizontal AV trim stripes.
        draw.rectangle([0, h2 * 0.14, w2, h2 * 0.162], fill=_rgba(blue, 245))
        _draw_brushed_metal_band(draw, (0, h2 * 0.165, w2, h2 * 0.180), silver, horiz=True)
        draw.rectangle([0, h2 * 0.85, w2, h2 * 0.865], fill=_rgba(blue, 225))

        if is_narrow:
            # 40px LCD: cobalt/silver stripes + unmistakable Green READY + Red ACCESS LED pair + CD tray lip!
            if is_left:
                _draw_panel_recess(draw, (sx0 + 6, h2 * 0.26, sx1 - 6, h2 * 0.44), dark_blk, shell, radius=4.0)
                _draw_led(draw, cx, h2 * 0.31, 6.5, (52, 224, 102))
                _draw_led(draw, cx, h2 * 0.39, 6.5, (242, 50, 42))
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.56, sx1 - 6, h2 * 0.78), dark_blk, pitch=11.0, horiz=True, groove_depth=14)
            else:
                _draw_cd_ring_arc(draw, sx0 - uw * 0.55, h2 * 0.50, uw * 1.10, shell, trim_rgb=blue, double=False)
                _draw_console_button(draw, cx, h2 * 0.70, uw * 0.56, h2 * 0.06, (66, 72, 86), shell, accent_ring=silver)
        else:
            # 160px HDMI: full Mega-CD glossy CD-deck fascia!
            _draw_rib_band(draw, (sx0 + 18, h2 * 0.04, sx1 - 18, h2 * 0.115), dark_blk, pitch=10.0, horiz=True, groove_depth=14)
            if is_left:
                # Iconic smoked status window with bright GREEN READY + RED ACCESS LEDs!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.23, sx1 - 18, h2 * 0.37), (12, 14, 20), shell, radius=6.0)
                _draw_led(draw, cx - uw * 0.20, h2 * 0.30, 9.5, (52, 224, 102))
                _draw_led(draw, cx + uw * 0.20, h2 * 0.30, 9.5, (244, 52, 42))
                # Front-loading motorized CD tray bay seam + brushed metallic lip + EJECT button!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.44, sx1 - 16, h2 * 0.63), (18, 20, 28), shell, radius=5.0)
                _draw_brushed_metal_band(draw, (sx0 + 26, h2 * 0.52, sx1 - 26, h2 * 0.55), silver, horiz=True, radius=2.0)
                _draw_console_button(draw, cx, h2 * 0.72, uw * 0.52, h2 * 0.06, (56, 62, 76), shell, accent_ring=blue)
            else:
                # Model 2 curved top-loading CD lid arc outlined in cobalt blue & silver!
                _draw_cd_ring_arc(draw, sx0 - uw * 0.30, h2 * 0.44, uw * 0.94, shell, trim_rgb=blue, double=True)
                _draw_console_button(draw, cx + uw * 0.10, h2 * 0.68, uw * 0.34, uw * 0.34, (54, 60, 74), shell, round_shape=True, accent_ring=silver)
                _draw_brushed_metal_band(draw, (sx0 + 24, h2 * 0.78, sx1 - 24, h2 * 0.81), silver, horiz=True, radius=2.0)

    elif style == "32x":
        # Sega 32X: chunky ribbed matte-black contoured "mushroom" add-on +
        # bold industrial AMBER-GOLD & CRIMSON-RED dual accent stripes!
        gold = (228, 170, 30)
        red = (212, 34, 42)
        dark_blk = (20, 21, 26)

        # Bold chunky gold + red racing bars top and bottom.
        draw.rectangle([0, h2 * 0.145, w2, h2 * 0.168], fill=_rgba(gold, 245))
        draw.rectangle([0, h2 * 0.172, w2, h2 * 0.190], fill=_rgba(red, 245))
        draw.rectangle([0, h2 * 0.835, w2, h2 * 0.852], fill=_rgba(red, 235))
        draw.rectangle([0, h2 * 0.856, w2, h2 * 0.874], fill=_rgba(gold, 235))

        if is_narrow:
            # 40px LCD: heavy horizontal ribbed black armor + bold gold/red bands + recessed screws.
            _draw_rib_band(draw, (sx0 + 4, h2 * 0.24, sx1 - 4, h2 * 0.78), dark_blk, pitch=12.0, horiz=True, groove_depth=18)
            _draw_screw(draw, cx, h2 * 0.08, 6.0, (124, 128, 138))
            _draw_screw(draw, cx, h2 * 0.93, 6.0, (124, 128, 138))
            if is_left:
                _draw_led(draw, cx, h2 * 0.42, 6.5, (244, 46, 40))
        else:
            # 160px HDMI: aggressive contoured 32X add-on hardware!
            _draw_rib_band(draw, (sx0 + 14, h2 * 0.03, sx1 - 14, h2 * 0.12), dark_blk, pitch=11.0, horiz=True, groove_depth=16)
            # Sweeping mushroom-collar curved molding groove.
            arc_cx = (sx1 + uw * 0.45) if is_left else (sx0 - uw * 0.45)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.48, uw * 0.95, shell, trim_rgb=gold, double=False)

            if is_left:
                _draw_led(draw, cx, h2 * 0.26, 9.0, (244, 46, 40))
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.34, sx1 - 18, h2 * 0.62), dark_blk, pitch=13.0, horiz=True, groove_depth=18)
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.66, sx1 - 18, h2 * 0.78, shell, (10, 11, 14), accent_rgb=gold)
            else:
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.24, sx1 - 18, h2 * 0.44), dark_blk, pitch=13.0, horiz=True, groove_depth=18)
                # 6-button fighting-pad recessed accent cluster (3 small over 3 large)!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.49, sx1 - 16, h2 * 0.78), dark_blk, shell, radius=14.0)
                dx = uw * 0.21
                for col in range(3):
                    ox = (col - 1) * dx
                    ay = (1 - col) * 9.0
                    _draw_shaded_button(draw, cx + ox, h2 * 0.595 + ay, 13.0, (66, 70, 80), rim=gold)
                    _draw_shaded_button(draw, cx + ox, h2 * 0.685 + ay, 17.0, (56, 60, 70), rim=(130, 134, 146), concave=True)
            _draw_screw(draw, cx, h2 * 0.935, 6.5, (124, 128, 138))

    elif style == "saturn":
        # Sega Saturn: unmistakable DARK SLATE-GREY sculpted console + stepped slanted louver vents +
        # deep circular CD lid ring + signature OVAL Power/Reset buttons + cobalt-blue accent + green LED!
        slate_dark = (38, 42, 52)
        pewter = (98, 104, 120)
        blue = (48, 112, 214)

        # Signature Saturn cobalt-blue slim racing accent bar + recessed pewter step!
        draw.rectangle([0, h2 * 0.16, w2, h2 * 0.175], fill=_rgba(blue, 240))
        _draw_seam_h(draw, 0, w2, h2 * 0.84, shell, width=3)

        if is_narrow:
            # 40px LCD: dark slate grey + slanted vents + oval buttons + green LED + cobalt stripe!
            _draw_rib_band(draw, (sx0 + 4, h2 * 0.04, sx1 - 4, h2 * 0.14), slate_dark, pitch=10.0, horiz=True, slant=8.0, groove_depth=18)
            if is_left:
                _draw_led(draw, cx, h2 * 0.25, 6.5, (56, 220, 96))
                # Iconic Saturn OVAL Power & Reset pushbuttons!
                _draw_pill(draw, cx, h2 * 0.44, uw * 0.54, 24.0, pewter, shell, angle_deg=0.0)
                _draw_pill(draw, cx, h2 * 0.58, uw * 0.48, 20.0, (78, 84, 98), shell, angle_deg=0.0)
                _draw_rib_band(draw, (sx0 + 4, h2 * 0.72, sx1 - 4, h2 * 0.82), slate_dark, pitch=10.0, horiz=True, slant=-8.0, groove_depth=18)
            else:
                _draw_cd_ring_arc(draw, sx0 - uw * 0.55, h2 * 0.44, uw * 1.15, shell, trim_rgb=pewter, double=True)
                _draw_console_button(draw, cx, h2 * 0.72, uw * 0.56, uw * 0.56, pewter, shell, round_shape=True, accent_ring=blue)
        else:
            # 160px HDMI: full dark-grey Sega Saturn sculpted deck!
            # Signature slanted stepped Saturn cooling louvers along top & bottom shoulders!
            _draw_rib_band(draw, (sx0 + 16, h2 * 0.04, sx1 - 16, h2 * 0.135), slate_dark, pitch=12.0, horiz=True, slant=14.0 if is_left else -14.0, groove_depth=20)
            _draw_rib_band(draw, (sx0 + 16, h2 * 0.87, sx1 - 16, h2 * 0.96), slate_dark, pitch=12.0, horiz=True, slant=-14.0 if is_left else 14.0, groove_depth=20)

            # Deep circular top-loading CD lid contour arc!
            arc_cx = (sx1 + uw * 0.35) if is_left else (sx0 - uw * 0.35)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.40, uw * 0.96, shell, trim_rgb=pewter, double=True)

            if is_left:
                # Iconic green POWER + amber ACCESS LEDs + twin signature Saturn OVAL buttons!
                _draw_led(draw, cx - uw * 0.18, h2 * 0.24, 8.5, (56, 222, 98))
                _draw_led(draw, cx + uw * 0.18, h2 * 0.24, 7.5, (238, 166, 36))
                _draw_pill(draw, cx - uw * 0.06, h2 * 0.42, uw * 0.52, 34.0, pewter, shell)
                _draw_pill(draw, cx - uw * 0.06, h2 * 0.54, uw * 0.44, 28.0, (78, 84, 98), shell)
                # Recessed Saturn cartridge / RAM cart lip at lower left!
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.68, sx1 - 18, h2 * 0.79, shell, (20, 22, 28), accent_rgb=blue)
            else:
                # Iconic large circular Saturn OPEN button nestled neatly beside lower-right of CD lid!
                _draw_console_button(draw, cx + uw * 0.14, h2 * 0.45, uw * 0.34, uw * 0.34, pewter, shell, round_shape=True, accent_ring=blue)
                # Refined 6-button Saturn pad cluster in lower recessed pod!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.58, sx1 - 18, h2 * 0.81), slate_dark, shell, radius=14.0)
                dx = uw * 0.23
                for col in range(3):
                    ox = (col - 1) * dx
                    ay = (1 - col) * 9.0
                    _draw_shaded_button(draw, cx + ox, h2 * 0.66 + ay, 15.0, (86, 92, 110), rim=blue)
                    _draw_shaded_button(draw, cx + ox, h2 * 0.74 + ay, 19.5, (72, 78, 96), rim=pewter, concave=True)

    elif style == "dc":
        # Sega Dreamcast: crisp creamy-WHITE sculpted console + unmistakable glowing ORANGE
        # triangular/wedge power LED dot (NO swirl logo!) + flush curved Power/Open buttons + side slits!
        light_g = (188, 194, 204)
        orange = (242, 92, 26)
        dc_cols = ((40, 162, 84), (236, 190, 28), (36, 108, 210), (218, 46, 46))  # G, Y, B, R

        if is_narrow:
            # 40px LCD: clean creamy Dreamcast white + unmistakable orange triangular LED dot + curved lid seam + vent slits!
            arc_cx = (sx1 + uw * 0.65) if is_left else (sx0 - uw * 0.65)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.42, uw * 1.18, shell, trim_rgb=None, double=False)
            if is_left:
                _draw_led_wedge(draw, cx, h2 * 0.24, 15.0, orange)
                _draw_console_button(draw, cx, h2 * 0.48, uw * 0.58, h2 * 0.085, (214, 218, 224), shell)
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.70, sx1 - 6, h2 * 0.88), (214, 218, 224), pitch=11.0, horiz=False, groove_depth=46)
            else:
                _draw_console_button(draw, cx, h2 * 0.26, uw * 0.58, h2 * 0.085, (214, 218, 224), shell)
                _draw_jewel_cluster(draw, cx, h2 * 0.58, dc_cols, 7.5, layout="stack_v", shell_rgb=shell)
        else:
            # 160px HDMI: pure sculpted Dreamcast HKT-3000 white bezel!
            arc_cx = (sx1 + uw * 0.38) if is_left else (sx0 - uw * 0.38)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.37, uw * 0.94, shell, trim_rgb=None, double=True)

            if is_left:
                # Iconic recessed glowing ORANGE triangular/wedge POWER LED (ZERO swirl logo!)
                _draw_led_wedge(draw, cx, h2 * 0.145, 22.0, orange)
                # Big flush curved white POWER button!
                _draw_console_button(draw, cx - uw * 0.08, h2 * 0.32, uw * 0.48, h2 * 0.075, (220, 224, 230), shell)
                # Vertical side cooling vent louver slits (classic Dreamcast exhaust grille).
                _draw_rib_band(draw, (sx0 + 22, h2 * 0.54, sx1 - 22, h2 * 0.67), (212, 216, 222), pitch=13.0, horiz=False, groove_depth=52)
                # Recessed lower 4-port Dreamcast controller socket strip (2 shown per side).
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.73, sx1 - 18, h2 * 0.89), light_g, shell, radius=10.0)
                _draw_port_socket(draw, cx - uw * 0.20, h2 * 0.81, uw * 0.24, uw * 0.24, kind="round", shell_rgb=light_g)
                _draw_port_socket(draw, cx + uw * 0.20, h2 * 0.81, uw * 0.24, uw * 0.24, kind="round", shell_rgb=light_g)
            else:
                # Big flush curved white OPEN button + sleek framed VMU LCD window cleanly below CD lid arc!
                _draw_console_button(draw, cx + uw * 0.08, h2 * 0.20, uw * 0.48, h2 * 0.075, (220, 224, 230), shell)
                _draw_panel_recess(draw, (sx0 + 24, h2 * 0.45, sx1 - 24, h2 * 0.565), (214, 218, 224), shell, radius=10.0)
                _draw_panel_recess(draw, (sx0 + 38, h2 * 0.468, sx1 - 38, h2 * 0.547), (132, 150, 140), (214, 218, 224), radius=5.0)
                draw.line([(sx0 + 46, h2 * 0.485), (sx1 - 46, h2 * 0.485)], fill=(182, 200, 190, 130), width=3)
                # 4 crisp Dreamcast jewel button dots (G, Y, B, R)!
                _draw_jewel_cluster(draw, cx, h2 * 0.69, dc_cols, min(uw * 0.085, 20.0), layout="diamond", shell_rgb=shell)
                # Matching subtle lower louver slits.
                _draw_rib_band(draw, (sx0 + 26, h2 * 0.84, sx1 - 26, h2 * 0.91), (212, 216, 222), pitch=13.0, horiz=False, groove_depth=48)

    # =========================================================================
    # C. NEC HOME CONSOLES
    # =========================================================================
    elif style == "pce":
        # NEC PC Engine (White Core): compact crisp ivory-white shell +
        # unmistakable bright ORANGE-RED Power/HuCard lock slider + slim HuCard slot!
        orange_red = (224, 58, 34)
        warm_g = (182, 180, 172)

        # Clean squared perimeter bevel grooves evoking the ultra-compact white PC Engine!
        _draw_seam_h(draw, sx0 + 4, sx1 - 4, h2 * 0.09, shell, width=2)
        _draw_seam_h(draw, sx0 + 4, sx1 - 4, h2 * 0.91, shell, width=2)
        draw.rectangle([sx0 + 4, h2 * 0.11, sx1 - 4, h2 * 0.125], fill=_rgba(orange_red, 240))

        if is_narrow:
            # 40px LCD: crisp ivory white + bold orange-red lock slider + HuCard slot + 2 orange-red dots!
            if is_left:
                _draw_slide_switch(draw, cx, h2 * 0.32, uw * 0.56, h2 * 0.16, orange_red, (54, 56, 62), shell, orient="vert", pos=0.25)
                _draw_cart_edge(draw, sx0 + 5, h2 * 0.58, sx1 - 5, h2 * 0.74, shell, (26, 28, 34))
            else:
                _draw_jewel_cluster(draw, cx, h2 * 0.44, (orange_red, orange_red), 10.0, layout="stack_v", shell_rgb=shell)
                _draw_slide_switch(draw, cx, h2 * 0.72, uw * 0.46, h2 * 0.11, (64, 66, 74), warm_g, shell, orient="vert", pos=0.65)
        else:
            # 160px HDMI: ultra-crisp iconic white PC Engine bezel!
            if is_left:
                # Iconic horizontal orange-red POWER / HuCard locking slide switch!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.18, sx1 - 18, h2 * 0.36), warm_g, shell, radius=6.0)
                _draw_slide_switch(draw, cx, h2 * 0.27, uw * 0.66, h2 * 0.075, orange_red, (42, 44, 50), warm_g, orient="horiz", pos=0.72)
                # Iconic slim dark HuCard slot with protruding white card bevel edge!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.43, sx1 - 18, h2 * 0.66), (210, 208, 200), shell, radius=5.0)
                draw.rectangle([sx0 + 30, h2 * 0.515, sx1 - 30, h2 * 0.535], fill=(20, 22, 28, 255))
                _draw_rounded_rect(draw, (sx0 + 44, h2 * 0.535, sx1 - 44, h2 * 0.62), 4.0, fill=(242, 240, 232, 255), outline=(146, 144, 138, 220), width=2)
                draw.rectangle([sx0 + 54, h2 * 0.56, sx1 - 54, h2 * 0.575], fill=_rgba(orange_red, 225))
                _draw_rib_band(draw, (sx0 + 22, h2 * 0.74, sx1 - 22, h2 * 0.85), (212, 210, 202), pitch=12.0, horiz=True, groove_depth=34)
            else:
                # Twin iconic PC Engine Turbo slide switches above bold orange-red round I & II buttons!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.22, sx1 - 18, h2 * 0.74), (216, 214, 206), shell, radius=8.0)
                _draw_slide_switch(draw, cx - uw * 0.18, h2 * 0.34, uw * 0.24, h2 * 0.09, (52, 54, 62), (144, 142, 136), shell, orient="vert", pos=0.25)
                _draw_slide_switch(draw, cx + uw * 0.18, h2 * 0.34, uw * 0.24, h2 * 0.09, (52, 54, 62), (144, 142, 136), shell, orient="vert", pos=0.70)
                br = min(uw * 0.125, 28.0)
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.57, br, orange_red, rim=warm_g)
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.53, br, orange_red, rim=warm_g)
                _draw_pill(draw, cx - uw * 0.15, h2 * 0.68, uw * 0.22, 12.0, (58, 60, 68), (216, 214, 206))
                _draw_pill(draw, cx + uw * 0.15, h2 * 0.68, uw * 0.22, 12.0, (58, 60, 68), (216, 214, 206))
                _draw_speaker_grille(draw, "dots", cx, h2 * 0.82, uw * 0.55, h2 * 0.07, shell)
            _draw_screw(draw, sx0 + 22, h2 * 0.05, 5.0, (148, 148, 144))
            _draw_screw(draw, sx1 - 22, h2 * 0.05, 5.0, (148, 148, 144))

    elif style == "pcecd":
        # PC Engine Duo / TurboDuo: sleek curved dark graphite + TEAL-CYAN & VERMILION-ORANGE Duo stripes +
        # curved CD lid ring + green ACCESS LED!
        teal = (30, 174, 178)
        orange = (224, 74, 38)

        draw.rectangle([0, h2 * 0.14, w2, h2 * 0.158], fill=_rgba(teal, 245))
        draw.rectangle([0, h2 * 0.163, w2, h2 * 0.178], fill=_rgba(orange, 245))
        draw.rectangle([0, h2 * 0.86, w2, h2 * 0.875], fill=_rgba(teal, 230))

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.26, 6.5, (52, 224, 108))
                _draw_slide_switch(draw, cx, h2 * 0.46, uw * 0.46, h2 * 0.16, orange, (18, 20, 26), shell, orient="vert", pos=0.25)
                _draw_port_socket(draw, cx, h2 * 0.72, 16.0, 16.0, kind="jack")
            else:
                _draw_cd_ring_arc(draw, sx0 - uw * 0.55, h2 * 0.48, uw * 1.15, shell, trim_rgb=teal, double=False)
                _draw_jewel_cluster(draw, cx, h2 * 0.62, (orange, orange), 9.0, layout="stack_v", shell_rgb=shell)
        else:
            arc_cx = (sx1 + uw * 0.34) if is_left else (sx0 - uw * 0.34)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.42, uw * 0.96, shell, trim_rgb=teal, double=True)
            if is_left:
                _draw_led(draw, cx - uw * 0.18, h2 * 0.25, 8.5, (52, 224, 108))
                _draw_led(draw, cx + uw * 0.18, h2 * 0.25, 7.5, (242, 56, 42))
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.36, sx1 - 18, h2 * 0.50, shell, (12, 14, 18), accent_rgb=teal)
                # Headphone jack + volume thumbwheel!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.66, sx1 - 18, h2 * 0.80), (22, 24, 32), shell, radius=6.0)
                _draw_thumbwheel(draw, cx - uw * 0.14, h2 * 0.73, uw * 0.36, h2 * 0.045, (64, 68, 80), (22, 24, 32))
                _draw_port_socket(draw, cx + uw * 0.24, h2 * 0.73, 22.0, 22.0, kind="jack")
            else:
                _draw_console_button(draw, cx + uw * 0.08, h2 * 0.30, uw * 0.36, uw * 0.36, (56, 60, 74), shell, round_shape=True, accent_ring=teal)
                _draw_slide_switch(draw, cx - uw * 0.16, h2 * 0.54, uw * 0.22, h2 * 0.08, (68, 72, 84), (16, 18, 24), shell, orient="vert", pos=0.25)
                _draw_slide_switch(draw, cx + uw * 0.16, h2 * 0.54, uw * 0.22, h2 * 0.08, (68, 72, 84), (16, 18, 24), shell, orient="vert", pos=0.72)
                br = min(uw * 0.115, 25.0)
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.72, br, orange, rim=teal)
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.68, br, orange, rim=teal)

    elif style == "sgfx":
        # PC Engine SuperGrafx: heavy futuristic "engine block" dark gunmetal cooling fins +
        # brushed pewter-silver rib bars + fiery orange-red mode switch + hex bolts!
        pewter = (138, 144, 156)
        fiery = (232, 62, 34)
        dark_m = (22, 24, 29)

        # Heavy horizontal finned heat-sink louver blocks top & bottom!
        _draw_rib_band(draw, (sx0 + 2, h2 * 0.04, sx1 - 2, h2 * 0.24), dark_m, pitch=12.0, horiz=True, groove_depth=22)
        _draw_rib_band(draw, (sx0 + 2, h2 * 0.76, sx1 - 2, h2 * 0.96), dark_m, pitch=12.0, horiz=True, groove_depth=22)
        _draw_brushed_metal_band(draw, (0, h2 * 0.255, w2, h2 * 0.275), pewter, horiz=True)
        _draw_brushed_metal_band(draw, (0, h2 * 0.725, w2, h2 * 0.745), pewter, horiz=True)

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.34, 6.5, fiery)
                _draw_slide_switch(draw, cx, h2 * 0.54, uw * 0.54, h2 * 0.18, fiery, dark_m, shell, orient="vert", pos=0.25)
            else:
                _draw_jewel_cluster(draw, cx, h2 * 0.50, (fiery, fiery), 9.5, layout="stack_v", shell_rgb=pewter)
        else:
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.33, 24.0, 11.0, fiery)
                # Iconic PCE / SGFX dual-mode slide switch!
                _draw_slide_switch(draw, cx, h2 * 0.48, uw * 0.60, h2 * 0.085, fiery, dark_m, shell, orient="horiz", pos=0.72)
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.58, sx1 - 18, h2 * 0.69, shell, (10, 11, 14), accent_rgb=fiery)
            else:
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.31, sx1 - 18, h2 * 0.69), dark_m, shell, radius=6.0)
                _draw_slide_switch(draw, cx - uw * 0.18, h2 * 0.42, uw * 0.22, h2 * 0.09, pewter, (12, 13, 16), dark_m, orient="vert", pos=0.25)
                _draw_slide_switch(draw, cx + uw * 0.18, h2 * 0.42, uw * 0.22, h2 * 0.09, pewter, (12, 13, 16), dark_m, orient="vert", pos=0.72)
                br = min(uw * 0.115, 25.0)
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.60, br, fiery, rim=pewter)
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.56, br, fiery, rim=pewter)
            for sy in (h2 * 0.30, h2 * 0.70):
                _draw_screw(draw, sx0 + 14 if is_left else sx1 - 14, sy, 5.5, pewter)

    elif style == "pcfx":
        # NEC PC-FX: iconic 1994 vertical mini-tower cream-beige shell +
        # tall dark slate-grey VERTICAL cooling vent bay + crimson red & cobalt blue stripes + green LED!
        slate = (78, 82, 94)
        red = (206, 42, 48)
        blue = (42, 102, 198)

        # Twin PC-FX crimson & cobalt stripes!
        draw.rectangle([0, h2 * 0.14, w2, h2 * 0.156], fill=_rgba(red, 242))
        draw.rectangle([0, h2 * 0.162, w2, h2 * 0.178], fill=_rgba(blue, 242))

        if is_narrow:
            # 40px LCD: cream tower + dark slate vertical louver bay + crimson/cobalt bars + green LED!
            _draw_panel_recess(draw, (sx0 + 5, h2 * 0.24, sx1 - 5, h2 * 0.84), slate, shell, radius=4.0)
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.08, 14.0, 8.0, (54, 218, 98))
                _draw_rib_band(draw, (sx0 + 9, h2 * 0.28, sx1 - 9, h2 * 0.62), slate, pitch=9.5, horiz=True, groove_depth=28)
                _draw_console_button(draw, cx, h2 * 0.74, uw * 0.52, h2 * 0.065, shell, slate)
            else:
                _draw_rib_band(draw, (sx0 + 9, h2 * 0.28, sx1 - 9, h2 * 0.78), slate, pitch=9.5, horiz=False, groove_depth=28)
        else:
            # 160px HDMI: authentic PC-FX vertical PC-tower bezel!
            if is_left:
                # Top tower status LEDs (green Power + amber Access).
                _draw_led_rect(draw, cx - uw * 0.18, h2 * 0.08, 20.0, 10.0, (54, 218, 98))
                _draw_led_rect(draw, cx + uw * 0.18, h2 * 0.08, 18.0, 10.0, (238, 166, 36))
                # Iconic vertical dark-slate tower cooling louver column!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.23, sx1 - 18, h2 * 0.64), slate, shell, radius=6.0)
                _draw_rib_band(draw, (sx0 + 28, h2 * 0.26, sx1 - 28, h2 * 0.61), slate, pitch=12.0, horiz=True, groove_depth=28)
                # Flush Power & Reset vertical tower buttons.
                _draw_console_button(draw, cx - uw * 0.18, h2 * 0.74, uw * 0.28, h2 * 0.065, (182, 178, 170), shell, accent_ring=blue)
                _draw_console_button(draw, cx + uw * 0.18, h2 * 0.74, uw * 0.28, h2 * 0.065, (182, 178, 170), shell, accent_ring=red)
                _draw_seam_h(draw, sx0 + 14, sx1 - 14, h2 * 0.86, shell, width=2)
            else:
                # Right vertical tower expansion door seam + vertical louver grille + 6-button slate cluster!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.23, sx1 - 18, h2 * 0.54), slate, shell, radius=6.0)
                _draw_rib_band(draw, (sx0 + 28, h2 * 0.26, sx1 - 28, h2 * 0.51), slate, pitch=12.0, horiz=False, groove_depth=28)
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.60, sx1 - 18, h2 * 0.85), (192, 188, 180), shell, radius=8.0)
                dx = uw * 0.21
                for col in range(3):
                    ox = (col - 1) * dx
                    _draw_shaded_button(draw, cx + ox, h2 * 0.68, 14.0, slate, rim=shell)
                    _draw_shaded_button(draw, cx + ox, h2 * 0.76, 14.0, (104, 108, 120), rim=shell)

    # =========================================================================
    # D. SNK HOME CONSOLES
    # =========================================================================
    elif style == "neogeo":
        # Neo Geo AES: luxurious piano/matte JET-BLACK + gleaming metallic BRUSHED GOLD trim +
        # stepped side vents + 4-color SNK jewel arc (Red, Yellow, Green, Blue)!
        gold = (218, 178, 60)
        snk_cols = ((218, 42, 42), (236, 190, 28), (38, 166, 76), (36, 108, 212))  # R, Y, G, B

        if is_narrow:
            # 40px LCD: jet black + bold vertical brushed gold trim rail + 4 crisp SNK R/Y/G/B jewel dots!
            gx0 = (sx0 + 6) if is_left else (sx1 - 16)
            _draw_brushed_metal_band(draw, (gx0, h2 * 0.04, gx0 + 10, h2 * 0.96), gold, horiz=False, radius=2.0)
            ox = (gx0 + 10 + sx1) * 0.5 if is_left else (sx0 + gx0) * 0.5
            if is_left:
                _draw_led(draw, ox, h2 * 0.16, 6.0, (244, 44, 40))
                _draw_rib_band(draw, (ox - 12, h2 * 0.26, ox + 12, h2 * 0.58), (16, 17, 21), pitch=10.0, horiz=True, groove_depth=14)
                _draw_console_button(draw, ox, h2 * 0.74, 20.0, 20.0, (44, 46, 54), shell, accent_ring=gold)
            else:
                _draw_jewel_cluster(draw, ox, h2 * 0.50, snk_cols, 7.5, layout="stack_v", shell_rgb=gold)
        else:
            # 160px HDMI: luxury Neo Geo AES "PRO-GEAR" jet-black & metallic gold bezel!
            # Vertical brushed gold accent border rail + double gold horizontal fascia bars!
            gx0 = (sx0 + 12) if is_left else (sx1 - 24)
            _draw_brushed_metal_band(draw, (gx0, h2 * 0.04, gx0 + 12, h2 * 0.96), gold, horiz=False, radius=2.0)
            ax0, ax1 = (gx0 + 20, sx1 - 12) if is_left else (sx0 + 12, gx0 - 20)
            acx = (ax0 + ax1) * 0.5
            aw = ax1 - ax0

            _draw_brushed_metal_band(draw, (ax0, h2 * 0.11, ax1, h2 * 0.132), gold, horiz=True, radius=2.0)
            _draw_brushed_metal_band(draw, (ax0, h2 * 0.87, ax1, h2 * 0.888), gold, horiz=True, radius=2.0)

            if is_left:
                # Dense stepped AES cooling vents + Memory Card bay + square Reset & glowing red LED + headphone slider!
                _draw_rib_band(draw, (ax0 + 4, h2 * 0.18, ax1 - 4, h2 * 0.42), (14, 15, 19), pitch=11.0, horiz=True, groove_depth=14)
                _draw_panel_recess(draw, (ax0 + 6, h2 * 0.47, ax1 - 6, h2 * 0.59), (16, 17, 22), shell, radius=4.0)
                draw.rectangle([ax0 + 18, h2 * 0.525, ax1 - 18, h2 * 0.542], fill=(6, 7, 10, 255))
                draw.line([(ax0 + 18, h2 * 0.546), (ax1 - 18, h2 * 0.546)], fill=_rgba(gold, 190), width=2)
                _draw_led(draw, acx - aw * 0.24, h2 * 0.675, 8.5, (244, 44, 40))
                _draw_console_button(draw, acx + aw * 0.14, h2 * 0.675, aw * 0.36, h2 * 0.06, (44, 46, 56), shell, accent_ring=gold)
                # Headphone jack + volume slider at bottom.
                _draw_slide_switch(draw, acx - aw * 0.12, h2 * 0.79, aw * 0.46, h2 * 0.045, (64, 66, 76), (10, 11, 14), shell, orient="horiz", pos=0.58)
                _draw_port_socket(draw, acx + aw * 0.28, h2 * 0.79, 20.0, 20.0, kind="jack")
            else:
                # Iconic AES angled dual-flap cartridge bay edge + gold-rimmed 4-color SNK jewel arc!
                _draw_cart_edge(draw, ax0 + 4, h2 * 0.18, ax1 - 4, h2 * 0.36, shell, (8, 9, 12), accent_rgb=gold)
                _draw_panel_recess(draw, (ax0 + 4, h2 * 0.44, ax1 - 4, h2 * 0.78), (15, 16, 21), shell, radius=10.0)
                # 4 curved concave SNK jewel buttons (Red, Yellow, Green, Blue) in a sweeping gold-trimmed arc!
                br = min(aw * 0.105, 19.0)
                _draw_jewel_cluster(draw, acx, h2 * 0.61, snk_cols, br, layout="arc4", shell_rgb=(15, 16, 21))

    elif style == "ngcd":
        # Neo Geo CD Top-Loader: rounded matte charcoal + brushed PLATINUM-SILVER circular CD-lid trim +
        # champagne gold pinstripe + green POWER LED + 4 SNK colors!
        silver = (182, 188, 200)
        gold = (206, 168, 62)
        snk_cols = ((218, 42, 42), (236, 190, 28), (38, 166, 76), (36, 108, 212))

        _draw_brushed_metal_band(draw, (0, h2 * 0.145, w2, h2 * 0.165), silver, horiz=True)
        draw.rectangle([0, h2 * 0.170, w2, h2 * 0.180], fill=_rgba(gold, 235))

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.26, 6.5, (56, 224, 102))
                _draw_cd_ring_arc(draw, sx1 + uw * 0.55, h2 * 0.52, uw * 1.15, shell, trim_rgb=silver, double=False)
                _draw_console_button(draw, cx, h2 * 0.76, uw * 0.52, uw * 0.52, (62, 66, 76), shell, round_shape=True, accent_ring=silver)
            else:
                _draw_cd_ring_arc(draw, sx0 - uw * 0.55, h2 * 0.42, uw * 1.15, shell, trim_rgb=silver, double=False)
                _draw_jewel_cluster(draw, cx, h2 * 0.66, snk_cols, 7.5, layout="stack_v", shell_rgb=silver)
        else:
            arc_cx = (sx1 + uw * 0.34) if is_left else (sx0 - uw * 0.34)
            _draw_cd_ring_arc(draw, arc_cx, h2 * 0.44, uw * 0.96, shell, trim_rgb=silver, double=True)
            if is_left:
                _draw_led(draw, cx, h2 * 0.24, 9.0, (56, 224, 102))
                _draw_console_button(draw, cx - uw * 0.08, h2 * 0.40, uw * 0.34, uw * 0.34, (64, 68, 80), shell, round_shape=True, accent_ring=silver)
                _draw_rib_band(draw, (sx0 + 20, h2 * 0.66, sx1 - 20, h2 * 0.84), (22, 24, 30), pitch=12.0, horiz=True, groove_depth=16)
            else:
                _draw_console_button(draw, cx + uw * 0.08, h2 * 0.30, uw * 0.34, uw * 0.34, (64, 68, 80), shell, round_shape=True, accent_ring=gold)
                # Signature Neo Geo CD microswitch thumb-ring + 4 SNK jewel dots!
                _draw_jewel_cluster(draw, cx, h2 * 0.65, snk_cols, min(uw * 0.085, 20.0), layout="diamond", shell_rgb=shell)
            _draw_brushed_metal_band(draw, (sx0 + 18, h2 * 0.88, sx1 - 18, h2 * 0.896), silver, horiz=True)

    # =========================================================================
    # E. ATARI HOME CONSOLES & COMPUTER
    # =========================================================================
    elif style == "a2600":
        # Atari 2600 "Woody": iconic BLACK HORIZONTAL RIBBED TOP + warm WALNUT WOODGRAIN front +
        # bright ATARI ORANGE pinstripe + gleaming CHROME METAL TOGGLE SWITCHES!
        black_rib = (22, 22, 26)
        orange = (226, 94, 28)

        # Iconic matte-black horizontally ribbed upper deck (top 28% of bezel)!
        rib_bot = h2 * 0.28
        _draw_rib_band(draw, (0, 0, w2, rib_bot), black_rib, pitch=11.0, horiz=True, groove_depth=18)
        # Molded black lower base lip at bottom of woodgrain fascia.
        draw.rectangle([0, h2 * 0.91, w2, h2], fill=_rgba(black_rib, 250))
        # Iconic gleaming Atari orange-amber framing pinstripe bordering the walnut woodgrain panel!
        draw.rectangle([0, rib_bot, w2, rib_bot + 9.0], fill=_rgba(orange, 248))
        draw.rectangle([0, h2 * 0.902, w2, h2 * 0.910], fill=_rgba(orange, 238))
        # Dark recessed wood-to-plastic frame shadow.
        draw.line([(0, rib_bot + 9.0), (w2, rib_bot + 9.0)], fill=(18, 12, 8, 225), width=3)

        if is_narrow:
            # 40px LCD: black ribbed top + orange stripe + walnut woodgrain + 2 gleaming chrome toggle switches!
            _draw_chrome_toggle(draw, cx, h2 * 0.44, 16.0, 44.0, up=True)
            _draw_chrome_toggle(draw, cx, h2 * 0.64, 16.0, 44.0, up=not is_left)
            if not is_left:
                _draw_shaded_button(draw, cx, h2 * 0.81, 11.0, (224, 52, 32), rim=(196, 200, 208))
            else:
                _draw_screw(draw, cx, h2 * 0.81, 6.0, (196, 200, 208))
        else:
            # 160px HDMI: full showstopper Atari 2600 6-Switch Woody bezel!
            # Crisp orange frame border inset around the walnut front panel.
            draw.rectangle([sx0 + 10, rib_bot + 16, sx1 - 10, h2 * 0.885], outline=_rgba(orange, 175), width=2)
            # Row of 3 gleaming brushed-chrome metal toggle switches per side (= iconic 6-switcher)!
            sw_y = h2 * 0.44
            for i in range(3):
                sx = cx + (i - 1) * (uw * 0.27)
                _draw_chrome_toggle(draw, sx, sw_y, 24.0, 62.0, up=(i != 1 if is_left else i == 0))
            # Subtle thin silver metallic trim bar directly below the toggle bank.
            _draw_brushed_metal_band(draw, (sx0 + 22, h2 * 0.535, sx1 - 22, h2 * 0.550), (192, 196, 206), horiz=True)

            if is_left:
                # Recessed black cartridge bevel + subtle CX40 black hex stick bezel!
                _draw_cart_edge(draw, sx0 + 22, h2 * 0.60, sx1 - 22, h2 * 0.72, (74, 44, 24), (12, 12, 14), accent_rgb=orange)
                _draw_screw(draw, sx0 + 28, h2 * 0.83, 6.5, (192, 196, 204))
                _draw_screw(draw, sx1 - 28, h2 * 0.83, 6.5, (192, 196, 204))
            else:
                # Iconic CX40 classic single bright-red fire button jewel inside matte-black recessed plate!
                _draw_panel_recess(draw, (sx0 + 24, h2 * 0.61, sx1 - 24, h2 * 0.83), (24, 24, 28), (82, 48, 26), radius=10.0)
                _draw_shaded_button(draw, cx, h2 * 0.72, min(uw * 0.145, 32.0), (224, 48, 32), rim=(196, 200, 208))

    elif style == "a5200":
        # Atari 5200 SuperSystem: massive brutalist matte-black wedge sliced by a WIDE
        # gleaming BRUSHED ALUMINUM silver center fascia + orange-red pinstripe + keypad!
        silver = (184, 190, 202)
        orange = (218, 62, 34)
        dark_blk = (18, 19, 23)

        # Iconic wide gleaming brushed-aluminum silver horizontal fascia bar!
        _draw_brushed_metal_band(draw, (0, h2 * 0.14, w2, h2 * 0.25), silver, horiz=True)
        draw.rectangle([0, h2 * 0.253, w2, h2 * 0.268], fill=_rgba(orange, 245))
        _draw_rib_band(draw, (sx0 + 4, h2 * 0.03, sx1 - 4, h2 * 0.12), dark_blk, pitch=10.0, horiz=True, groove_depth=14)

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.35, 6.5, (242, 64, 40))
                _draw_console_button(draw, cx, h2 * 0.50, uw * 0.54, h2 * 0.09, (54, 58, 66), shell, accent_ring=silver)
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.68, sx1 - 5, h2 * 0.88), dark_blk, pitch=11.0, horiz=True, groove_depth=14)
            else:
                _draw_keypad(draw, cx, h2 * 0.58, uw * 0.72, h2 * 0.26, shell, orange, silver)
        else:
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.33, 24.0, 11.0, (242, 64, 40))
                _draw_console_button(draw, cx, h2 * 0.45, uw * 0.58, h2 * 0.075, (52, 56, 66), shell, accent_ring=silver)
                # Iconic 5200 4-port lower recessed bay (2 sockets shown).
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.62, sx1 - 18, h2 * 0.86), dark_blk, shell, radius=6.0)
                _draw_port_socket(draw, cx - uw * 0.20, h2 * 0.74, uw * 0.26, h2 * 0.075, kind="slot", shell_rgb=dark_blk)
                _draw_port_socket(draw, cx + uw * 0.20, h2 * 0.74, uw * 0.26, h2 * 0.075, kind="slot", shell_rgb=dark_blk)
            else:
                # Iconic Start / Pause / Reset silver-framed bar + 3x4 5200 keypad!
                for idx, col in enumerate((orange, (176, 182, 192), (176, 182, 192))):
                    bx = cx + (idx - 1) * (uw * 0.24)
                    _draw_console_button(draw, bx, h2 * 0.36, uw * 0.20, h2 * 0.055, col, shell)
                _draw_keypad(draw, cx, h2 * 0.64, uw * 0.72, h2 * 0.32, shell, orange, silver)

    elif style == "a7800":
        # Atari 7800 ProSystem: matte charcoal-black ribbed top + gleaming BRUSHED SILVER plate +
        # unmistakable 5-color RAINBOW SPECTRUM bar + gleaming CHROME bar console buttons!
        silver = (190, 196, 206)
        rainbow = ((220, 44, 42), (236, 134, 28), (242, 206, 34), (42, 172, 78), (38, 120, 218))
        dark_blk = (18, 19, 24)

        _draw_rib_band(draw, (sx0 + 2, h2 * 0.03, sx1 - 2, h2 * 0.16), dark_blk, pitch=10.0, horiz=True, groove_depth=14)
        _draw_brushed_metal_band(draw, (0, h2 * 0.175, w2, h2 * 0.245), silver, horiz=True)
        # Signature 5-color rainbow spectrum bar directly below the brushed aluminum band!
        rb_h = 6.0 if is_narrow else 8.0
        for idx, col in enumerate(rainbow):
            ry = h2 * 0.252 + idx * (rb_h + 1.5)
            draw.rectangle([sx0 + 2, ry, sx1 - 2, ry + rb_h], fill=_rgba(col, 244))

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.39, 6.0, (58, 220, 96))
                for idx in range(4):
                    by = h2 * (0.49 + idx * 0.09)
                    _draw_brushed_metal_band(draw, (sx0 + 8, by, sx1 - 8, by + 20), silver, horiz=True, radius=3.0)
            else:
                _draw_cart_edge(draw, sx0 + 4, h2 * 0.42, sx1 - 4, h2 * 0.56, shell, (10, 11, 14), accent_rgb=silver)
                _draw_jewel_cluster(draw, cx, h2 * 0.72, ((218, 46, 42), (218, 46, 42)), 9.5, layout="stack_v", shell_rgb=silver)
        else:
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.365, 22.0, 10.0, (58, 220, 96))
                # 4 sleek flush brushed-chrome rectangular bar buttons (Power, Pause, Select, Reset)!
                for idx in range(4):
                    by = h2 * (0.45 + idx * 0.105)
                    _draw_panel_recess(draw, (sx0 + 22, by - 4, sx1 - 22, by + 34), (14, 15, 19), shell, radius=4.0)
                    _draw_brushed_metal_band(draw, (sx0 + 28, by, sx1 - 28, by + 30), silver, horiz=True, radius=3.0)
            else:
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.38, sx1 - 18, h2 * 0.52, shell, (10, 11, 14), accent_rgb=silver)
                _draw_panel_recess(draw, (sx0 + 20, h2 * 0.58, sx1 - 20, h2 * 0.84), dark_blk, shell, radius=8.0)
                br = min(uw * 0.12, 26.0)
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.71, br, (220, 46, 42), rim=silver)
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.71, br, (220, 46, 42), rim=silver)

    elif style == "jaguar":
        # Atari Jaguar: dark matte charcoal-grey curved shell + bold CRIMSON-RED swept accent +
        # bright red power button + glowing red jewel LED + keypad!
        crimson = (212, 28, 44)
        dark_g = (28, 30, 36)

        # Swept Jaguar boomerang chevron slashes top & bottom!
        slant = 28.0 if is_narrow else 64.0
        for base_y in (h2 * 0.14, h2 * 0.84):
            if is_left:
                poly = [(sx0, base_y + slant), (sx1, base_y), (sx1, base_y + 18), (sx0, base_y + slant + 18)]
            else:
                poly = [(sx0, base_y), (sx1, base_y + slant), (sx1, base_y + slant + 18), (sx0, base_y + 18)]
            draw.polygon(poly, fill=_rgba(crimson, 242))

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.34, 7.0, (250, 36, 48))
                _draw_console_button(draw, cx, h2 * 0.48, uw * 0.54, uw * 0.54, crimson, shell)
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.62, sx1 - 5, h2 * 0.78), dark_g, pitch=10.0, horiz=True, groove_depth=16)
            else:
                _draw_keypad(draw, cx, h2 * 0.54, uw * 0.74, h2 * 0.28, shell, crimson, crimson)
        else:
            if is_left:
                _draw_led(draw, cx, h2 * 0.30, 10.0, (250, 36, 48))
                _draw_console_button(draw, cx, h2 * 0.42, uw * 0.42, h2 * 0.085, crimson, shell)
                # Curved Jaguar cooling louver bays.
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.55, sx1 - 18, h2 * 0.74), dark_g, pitch=12.0, horiz=True, slant=10.0, groove_depth=18)
            else:
                # 3 C-B-A buttons (red + charcoal) above 3x4 Jaguar keypad!
                for idx, col in enumerate(((72, 76, 88), (72, 76, 88), crimson)):
                    bx = cx + (idx - 1) * (uw * 0.25)
                    _draw_shaded_button(draw, bx, h2 * 0.34, 16.0, col, rim=crimson)
                _draw_keypad(draw, cx, h2 * 0.60, uw * 0.74, h2 * 0.32, shell, crimson, crimson)

    elif style == "atarist":
        # Atari 520ST / 1040ST: iconic Frog Design COOL DOVE-GREY angular wedge +
        # signature DEEP SLANTED COOLING LOUVERS + darker grey PARALLELOGRAM slanted F-keys +
        # green POWER LED + 3.5" floppy drive bay!
        cool_dark = (124, 128, 136)
        slanted_k = ((132, 136, 144), (112, 116, 124), (156, 160, 166))

        # Signature Frog Design angular recessed top louver hood!
        _draw_rib_band(draw, (sx0 + 4, h2 * 0.04, sx1 - 4, h2 * 0.24), (176, 180, 178), pitch=12.0, horiz=True, slant=18.0 if is_left else -18.0, groove_depth=52)
        _draw_seam_h(draw, 0, w2, h2 * 0.26, shell, width=3)

        if is_narrow:
            # 40px LCD: cool dove grey + signature slanted top louvers + slanted dark-grey F-keys + green LED!
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.34, 14.0, 9.0, (54, 214, 96))
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.44, sx1 - 6, h2 * 0.84), 2, 5, slanted_k, shell, style="slanted")
            else:
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.34, sx1 - 6, h2 * 0.64), 2, 4, slanted_k, shell, style="slanted")
                _draw_floppy_drive(draw, cx, h2 * 0.78, uw * 0.82, h2 * 0.14, shell, led_rgb=(238, 176, 40))
        else:
            # 160px HDMI: authentic Hartmut Esslinger / Frog Design Atari ST bezel!
            if is_left:
                # Green POWER & Amber FLOPPY rectangular LEDs.
                _draw_panel_recess(draw, (sx0 + 22, h2 * 0.30, sx1 - 22, h2 * 0.39), (152, 156, 156), shell, radius=4.0)
                _draw_led_rect(draw, cx - uw * 0.18, h2 * 0.345, 22.0, 10.0, (54, 214, 96))
                _draw_led_rect(draw, cx + uw * 0.18, h2 * 0.345, 22.0, 10.0, (238, 176, 40))
                # Signature slanted parallelogram F-key row!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.45, sx1 - 18, h2 * 0.63), 4, 2, slanted_k, shell, style="slanted")
                # Classic dove-grey sculpted keys below.
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.68, sx1 - 18, h2 * 0.88), 4, 3, ((214, 216, 210), cool_dark), shell, style="sculpted")
            else:
                # 3.5" Floppy drive bay + slanted F-keys + matching Frog Design lower louvers!
                _draw_floppy_drive(draw, cx, h2 * 0.38, uw * 0.78, h2 * 0.14, shell, led_rgb=(238, 176, 40))
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.52, sx1 - 18, h2 * 0.72), 4, 3, ((214, 216, 210), cool_dark), shell, style="sculpted")
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.78, sx1 - 18, h2 * 0.90), (176, 180, 178), pitch=12.0, horiz=True, slant=-18.0, groove_depth=48)

    # =========================================================================
    # F. CLASSIC 2ND-GEN CONSOLES
    # =========================================================================
    elif style == "coleco":
        # ColecoVision: matte jet-black box + unmistakable bold RED-ORANGE-YELLOW sunrise stripes +
        # crisp WHITE/SILVER Reset button & sliding Power switch!
        sunrise = ((216, 44, 38), (234, 126, 30), (242, 198, 34))
        white_b = (212, 216, 222)

        # Bold triple sunrise stripe across upper & subtle matching accent near bottom!
        bh = 10.0 if is_narrow else 14.0
        for idx, col in enumerate(sunrise):
            sy = h2 * 0.14 + idx * (bh + 3.0)
            draw.rectangle([sx0 + 2, sy, sx1 - 2, sy + bh], fill=_rgba(col, 246))
        draw.rectangle([sx0 + 4, h2 * 0.88, sx1 - 4, h2 * 0.895], fill=_rgba(sunrise[1], 230))

        if is_narrow:
            if is_left:
                _draw_slide_switch(draw, cx, h2 * 0.42, uw * 0.48, h2 * 0.16, (72, 76, 86), (12, 13, 16), shell, orient="vert", pos=0.25)
                _draw_console_button(draw, cx, h2 * 0.66, uw * 0.52, uw * 0.52, white_b, shell)
            else:
                _draw_keypad(draw, cx, h2 * 0.54, uw * 0.72, h2 * 0.28, shell, sunrise[1], white_b)
        else:
            if is_left:
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.03, sx1 - 18, h2 * 0.11), (18, 19, 23), pitch=10.0, horiz=True, groove_depth=14)
                _draw_slide_switch(draw, cx - uw * 0.20, h2 * 0.42, uw * 0.26, h2 * 0.18, (76, 80, 90), (12, 13, 16), shell, orient="vert", pos=0.25)
                _draw_console_button(draw, cx + uw * 0.20, h2 * 0.42, uw * 0.30, h2 * 0.08, white_b, shell)
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.60, sx1 - 18, h2 * 0.75, shell, (10, 11, 14), accent_rgb=sunrise[1])
            else:
                # Recessed Coleco controller cradle + 3x4 keypad + side fire buttons!
                _draw_shaded_button(draw, cx - uw * 0.18, h2 * 0.34, 18.0, (54, 146, 212), rim=white_b)
                _draw_shaded_button(draw, cx + uw * 0.18, h2 * 0.34, 18.0, sunrise[0], rim=white_b)
                _draw_keypad(draw, cx, h2 * 0.62, uw * 0.72, h2 * 0.32, shell, sunrise[1], white_b)

    elif style == "intv":
        # Mattel Intellivision: 1979 luxury hi-fi DARK WALNUT WOODGRAIN +
        # deep ESPRESSO-BROWN molded border + wide gleaming BRUSHED BRASS-GOLD faceplate & gold disc!
        espresso = (46, 32, 22)
        brass = (202, 168, 76)

        # Espresso-brown molded top/bottom bezels framing the dark walnut woodgrain!
        draw.rectangle([0, 0, w2, h2 * 0.14], fill=_rgba(espresso, 250))
        draw.rectangle([0, h2 * 0.86, w2, h2], fill=_rgba(espresso, 250))
        # Wide gleaming brushed brass-gold faceplate strips!
        _draw_brushed_metal_band(draw, (0, h2 * 0.145, w2, h2 * 0.225), brass, horiz=True)
        _draw_brushed_metal_band(draw, (0, h2 * 0.82, w2, h2 * 0.855), brass, horiz=True)

        if is_narrow:
            # 40px LCD: dark walnut wood + gleaming brass-gold bands + gold disc / power slide!
            if is_left:
                _draw_led(draw, cx, h2 * 0.32, 6.0, (242, 50, 38))
                _draw_slide_switch(draw, cx, h2 * 0.52, uw * 0.48, h2 * 0.18, espresso, (24, 16, 12), brass, orient="vert", pos=0.25)
            else:
                _draw_dpad_disc(draw, cx, h2 * 0.48, uw * 0.76, brass, espresso)
                _draw_console_button(draw, cx, h2 * 0.70, uw * 0.54, h2 * 0.08, espresso, shell, accent_ring=brass)
        else:
            # 160px HDMI: full 1979 Intellivision hi-fi walnut & brushed brass console!
            _draw_rib_band(draw, (sx0 + 18, h2 * 0.03, sx1 - 18, h2 * 0.11), espresso, pitch=11.0, horiz=True, groove_depth=20)
            if is_left:
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.28, sx1 - 18, h2 * 0.75), espresso, (72, 44, 24), radius=8.0)
                _draw_led(draw, cx, h2 * 0.34, 8.5, (244, 52, 38))
                _draw_slide_switch(draw, cx - uw * 0.18, h2 * 0.52, uw * 0.24, h2 * 0.20, brass, (22, 14, 10), espresso, orient="vert", pos=0.25)
                _draw_console_button(draw, cx + uw * 0.20, h2 * 0.52, uw * 0.26, uw * 0.26, (76, 54, 38), espresso, round_shape=True, accent_ring=brass)
                _draw_brushed_metal_band(draw, (sx0 + 28, h2 * 0.69, sx1 - 28, h2 * 0.715), brass, horiz=True)
            else:
                # Iconic brushed-gold 16-way Intellivision control disc + gold-framed 3x4 keypad!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.27, sx1 - 16, h2 * 0.77), espresso, (72, 44, 24), radius=8.0)
                _draw_keypad(draw, cx, h2 * 0.43, uw * 0.64, h2 * 0.24, espresso, brass, brass)
                _draw_dpad_disc(draw, cx, h2 * 0.655, min(uw * 0.56, 118.0), brass, espresso)

    elif style == "odyssey2":
        # Magnavox Odyssey2 / Philips Videopac: futuristic 1978 two-tone BRUSHED SILVER upper deck +
        # CHARCOAL-BLACK ribbed housing + flat silver-ruled MEMBRANE touch-key grid + crimson accents!
        silver = (174, 180, 190)
        red = (204, 46, 42)
        dark_blk = (22, 24, 30)

        # Gleaming brushed-silver upper console fascia!
        _draw_brushed_metal_band(draw, (0, 0, w2, h2 * 0.32), silver, horiz=True)
        draw.rectangle([0, h2 * 0.32, w2, h2 * 0.338], fill=_rgba(red, 244))

        if is_narrow:
            if is_left:
                _draw_console_button(draw, cx, h2 * 0.16, uw * 0.58, uw * 0.58, red, silver)
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.42, sx1 - 5, h2 * 0.84), dark_blk, pitch=11.0, horiz=True, groove_depth=14)
            else:
                _draw_cart_edge(draw, sx0 + 4, h2 * 0.10, sx1 - 4, h2 * 0.24, silver, dark_blk)
                _draw_key_accent(draw, (sx0 + 5, h2 * 0.40, sx1 - 5, h2 * 0.86), 2, 6, ((74, 78, 88), red, (124, 130, 142)), shell, style="membrane")
        else:
            if is_left:
                # Big chunky Odyssey2 red/silver square POWER pushbutton + silver cartridge bay!
                _draw_console_button(draw, cx, h2 * 0.16, uw * 0.44, h2 * 0.11, red, silver)
                _draw_led(draw, cx, h2 * 0.40, 8.5, (242, 54, 44))
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.48, sx1 - 18, h2 * 0.63, shell, (10, 11, 14), accent_rgb=silver)
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.70, sx1 - 18, h2 * 0.89), dark_blk, pitch=12.0, horiz=True, groove_depth=14)
            else:
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.07, sx1 - 18, h2 * 0.24), silver, pitch=12.0, horiz=True, groove_depth=36)
                # Iconic flat silver-ruled capacitive membrane keyboard panel!
                _draw_key_accent(draw, (sx0 + 16, h2 * 0.40, sx1 - 16, h2 * 0.88), 4, 6, ((72, 76, 86), red, (122, 128, 140)), shell, style="membrane")

    # =========================================================================
    # G. HOME COMPUTERS
    # =========================================================================
    elif style == "msx":
        # MSX / MSX2: sleek 1980s Japanese DARK CHARCOAL-BLACK angular computer +
        # twin cartridge slot lips + brushed gunmetal trim + crisp CRIMSON-RED pinstripe & cursor keys + red/green LEDs!
        gunmetal = (68, 72, 84)
        red = (214, 42, 44)
        dark_m = (20, 22, 27)

        _draw_brushed_metal_band(draw, (0, h2 * 0.125, w2, h2 * 0.142), gunmetal, horiz=True)
        draw.rectangle([0, h2 * 0.146, w2, h2 * 0.160], fill=_rgba(red, 245))
        draw.rectangle([0, h2 * 0.88, w2, h2 * 0.892], fill=_rgba(red, 220))

        if is_narrow:
            # 40px LCD: dark Japanese hi-tech shell + red stripe + twin LEDs + cartridge lip + crimson key accent!
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.06, 12.0, 7.0, (244, 48, 42))
                _draw_led_rect(draw, cx, h2 * 0.095, 12.0, 7.0, (54, 218, 96))
                _draw_cart_edge(draw, sx0 + 4, h2 * 0.24, sx1 - 4, h2 * 0.40, shell, (10, 11, 14), accent_rgb=gunmetal)
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.50, sx1 - 5, h2 * 0.80), dark_m, pitch=10.0, horiz=True, groove_depth=14)
            else:
                _draw_key_accent(draw, (sx0 + 5, h2 * 0.24, sx1 - 5, h2 * 0.80), 2, 6, ((66, 70, 80), red, (132, 136, 148)), shell, style="sculpted")
        else:
            # 160px HDMI: angular Japanese MSX2 HitBit / Panasonic computer bezel!
            if is_left:
                # Red POWER & green CAPS/KANA rectangular LEDs!
                _draw_led_rect(draw, cx - uw * 0.20, h2 * 0.065, 22.0, 10.0, (244, 48, 42))
                _draw_led_rect(draw, cx + uw * 0.20, h2 * 0.065, 22.0, 10.0, (54, 218, 96))
                # Iconic twin MSX top cartridge slots!
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.21, sx1 - 18, h2 * 0.35, shell, (10, 11, 14), accent_rgb=gunmetal)
                _draw_cart_edge(draw, sx0 + 18, h2 * 0.39, sx1 - 18, h2 * 0.53, shell, (10, 11, 14), accent_rgb=gunmetal)
                # Dark cooling louvers + compact sculpted MSX function keys with crimson accent!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.60, sx1 - 18, h2 * 0.82), 4, 3, ((62, 66, 76), red, (146, 150, 162)), shell, style="sculpted")
            else:
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.21, sx1 - 18, h2 * 0.39), dark_m, pitch=11.0, horiz=True, groove_depth=16)
                # Compact Japanese MSX cursor/key cluster with iconic red & cool-grey accents!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.45, sx1 - 18, h2 * 0.82), 4, 4, ((62, 66, 76), (146, 150, 162), red), shell, style="sculpted")

    elif style == "c64":
        # Commodore 64 "Breadbin": warm BEIGE-BROWN putty shell + deep CHOCOLATE-BROWN cooling ribs &
        # dark-brown sculpted keys + unmistakable 5-stripe RETRO RAINBOW bar + bright round red POWER LED!
        choc = (64, 46, 36)
        fkey = (128, 120, 108)
        rainbow = ((216, 46, 42), (234, 126, 30), (242, 198, 34), (42, 168, 78), (38, 116, 212))

        # Signature C64 Breadbin horizontal top & bottom dark-grooved louver vents!
        _draw_rib_band(draw, (sx0 + 4, h2 * 0.04, sx1 - 4, h2 * 0.17), (154, 140, 118), pitch=11.0, horiz=True, groove_depth=54)
        # Iconic 5-color Commodore rainbow badge bar (pure stripes, zero text/logo)!
        rb_h = 5.5 if is_narrow else 7.5
        for idx, col in enumerate(rainbow):
            ry = h2 * 0.205 + idx * (rb_h + 1.5)
            draw.rectangle([sx0 + 6, ry, sx1 - 6, ry + rb_h], fill=_rgba(col, 245))

        if is_narrow:
            # 40px LCD: warm breadbin beige-brown + dark chocolate louvers + 5-color rainbow + glowing red LED + chocolate F-keys!
            if is_left:
                _draw_led(draw, cx, h2 * 0.33, 7.0, (246, 40, 36))
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.42, sx1 - 6, h2 * 0.84), 2, 5, (choc, fkey), shell, style="sculpted")
            else:
                # Iconic stacked warm-grey C64 right-side F1/F3/F5/F7 keys!
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.34, sx1 - 6, h2 * 0.78), 1, 4, (fkey, choc), shell, style="sculpted")
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.83, sx1 - 5, h2 * 0.94), (154, 140, 118), pitch=10.0, horiz=True, groove_depth=52)
        else:
            # 160px HDMI: authentic Commodore 64 Breadbin bezel!
            if is_left:
                # Glowing round crimson POWER LED in dark recessed socket!
                _draw_led(draw, cx, h2 * 0.32, 10.5, (246, 40, 36))
                # Sculpted dark chocolate-brown breadbin key cluster!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.40, sx1 - 18, h2 * 0.78), 4, 4, (choc, (82, 64, 52), fkey), shell, style="sculpted")
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.83, sx1 - 18, h2 * 0.93), (154, 140, 118), pitch=11.0, horiz=True, groove_depth=52)
            else:
                # Signature side rocker switch / control port + warm-grey F1/F3/F5/F7 tall function keys!
                _draw_panel_recess(draw, (sx0 + 20, h2 * 0.31, sx1 - 20, h2 * 0.45), (144, 130, 110), shell, radius=6.0)
                _draw_slide_switch(draw, cx - uw * 0.18, h2 * 0.38, uw * 0.26, h2 * 0.085, choc, (36, 26, 20), (144, 130, 110), orient="vert", pos=0.25)
                _draw_port_socket(draw, cx + uw * 0.20, h2 * 0.38, uw * 0.24, uw * 0.24, kind="round", shell_rgb=(144, 130, 110))
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.50, sx1 - 18, h2 * 0.84), 3, 4, (choc, fkey, fkey), shell, style="sculpted")

    elif style == "amiga":
        # Commodore Amiga 500: warm CREAM-BEIGE late-80s wedge + crisp horizontal cooling louvers +
        # unmistakable twin rectangular RED Power + GREEN Floppy LEDs + 3.5" floppy bay!
        cool_g = (158, 154, 146)
        cream_k = (232, 226, 212)

        # Signature crisp horizontal Amiga 500 top cooling louver grille!
        _draw_rib_band(draw, (sx0 + 4, h2 * 0.04, sx1 - 4, h2 * 0.20), (206, 200, 184), pitch=11.0, horiz=True, groove_depth=46)
        _draw_seam_h(draw, 0, w2, h2 * 0.22, shell, width=3)

        if is_narrow:
            # 40px LCD: warm cream-beige + horizontal vents + iconic RED + GREEN rectangular LEDs + floppy slot!
            if is_left:
                _draw_panel_recess(draw, (sx0 + 6, h2 * 0.27, sx1 - 6, h2 * 0.42), (186, 180, 166), shell, radius=3.0)
                _draw_led_rect(draw, cx, h2 * 0.315, 16.0, 8.0, (242, 44, 42))
                _draw_led_rect(draw, cx, h2 * 0.375, 16.0, 8.0, (52, 218, 96))
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.48, sx1 - 6, h2 * 0.86), 2, 5, (cream_k, cool_g), shell, style="sculpted")
            else:
                _draw_floppy_drive(draw, cx, h2 * 0.36, uw * 0.82, h2 * 0.14, shell, led_rgb=(52, 218, 96))
                _draw_key_accent(draw, (sx0 + 6, h2 * 0.50, sx1 - 6, h2 * 0.86), 2, 4, (cream_k, cool_g), shell, style="sculpted")
        else:
            # 160px HDMI: authentic Amiga 500 cream-beige wedge bezel!
            if is_left:
                # Iconic recessed Amiga 500 dual rectangular POWER (Red) + DRIVE (Green) LED strip!
                _draw_panel_recess(draw, (sx0 + 20, h2 * 0.27, sx1 - 20, h2 * 0.37), (186, 180, 166), shell, radius=5.0)
                _draw_led_rect(draw, cx - uw * 0.20, h2 * 0.32, 28.0, 11.0, (242, 44, 42))
                _draw_led_rect(draw, cx + uw * 0.20, h2 * 0.32, 28.0, 11.0, (52, 218, 96))
                # Tasteful compact cream & cool-grey A500 keyboard accent!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.44, sx1 - 18, h2 * 0.82), 4, 4, (cream_k, cool_g, (176, 172, 164)), shell, style="sculpted")
                # Minimalist 3-dot Amiga palette micro-accent near bottom corner (no checkmark/logo!).
                for idx, col in enumerate(((216, 46, 46), (236, 190, 34), (44, 164, 92))):
                    draw.ellipse([cx + (idx - 1) * 18 - 4, h2 * 0.89 - 4, cx + (idx - 1) * 18 + 4, h2 * 0.89 + 4], fill=_rgba(col, 225))
            else:
                # Iconic 3.5" internal Amiga floppy bay + eject button!
                _draw_floppy_drive(draw, cx, h2 * 0.34, uw * 0.78, h2 * 0.14, shell, led_rgb=(52, 218, 96))
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.48, sx1 - 18, h2 * 0.82), 4, 4, (cream_k, cool_g, (176, 172, 164)), shell, style="sculpted")
                _draw_screw(draw, sx0 + 24, h2 * 0.90, 5.5, (148, 144, 136))
                _draw_screw(draw, sx1 - 24, h2 * 0.90, 5.5, (148, 144, 136))

    elif style == "zx":
        # Sinclair ZX Spectrum 48K: minimalist matte JET-BLACK wedge +
        # iconic bold 4-color diagonal RAINBOW STRIPE (Red, Yellow, Green, Cyan) +
        # blue-grey RUBBER CHICLET KEYS!
        zx_cols = ((224, 38, 38), (240, 198, 28), (38, 170, 74), (34, 174, 226))
        chiclet = ((92, 102, 116), (76, 86, 100), (112, 122, 136))
        plate = (34, 36, 42)

        # Brushed charcoal dark faceplate inset.
        _draw_panel_recess(draw, (sx0 + 4, h2 * 0.05, sx1 - 4, h2 * 0.95), plate, shell, radius=4.0)

        # Iconic bold 4-color strictly parallel 45-degree diagonal Spectrum rainbow ribbon!
        sw_r = max(10.0, uw * 0.23) if is_narrow else max(24.0, uw * 0.145)
        step_d = sw_r * 1.44
        for idx, col in enumerate(zx_cols):
            d = idx * step_d
            if not is_left:
                # Iconic sweeping lower-right 45-degree diagonal rainbow (red -> yellow -> green -> cyan)!
                # Line x + y = sx1 + (h2 - span) + d
                span = uw * 1.18
                y_r = h2 - span + d
                pts = [
                    (sx1 + 6, y_r),
                    (sx1 + 6, y_r + step_d * 0.92),
                    (sx1 + 6 - (h2 + 6 - (y_r + step_d * 0.92)), h2 + 6),
                    (sx1 + 6 - (h2 + 6 - y_r), h2 + 6),
                ]
            else:
                # Razor-sharp parallel upper-left 45-degree diagonal rainbow!
                # Line x + y = sx0 + y_l + d
                y_l = (uw * 0.92 if is_narrow else uw * 0.72) + d
                pts = [
                    (sx0 - 6, y_l),
                    (sx0 - 6, y_l + step_d * 0.92),
                    (sx0 - 6 + y_l + step_d * 0.92 + 6, -6),
                    (sx0 - 6 + y_l + 6, -6),
                ]
            draw.polygon(pts, fill=_rgba(col, 246))

        # Signature blue-grey rounded rubber chiclet keys cleanly framed away from the diagonal rainbow!
        if is_narrow:
            kb_y0, kb_y1 = (h2 * 0.34, h2 * 0.86) if is_left else (h2 * 0.14, h2 * 0.66)
            _draw_key_accent(draw, (sx0 + 7, kb_y0, sx1 - 7, kb_y1), 2, 7, chiclet, plate, style="chiclet")
        else:
            kb_y0, kb_y1 = (h2 * 0.32, h2 * 0.84) if is_left else (h2 * 0.14, h2 * 0.66)
            _draw_key_accent(draw, (sx0 + 18, kb_y0, sx1 - 18, kb_y1), 4, 8, chiclet, plate, style="chiclet")

    elif style == "cpc":
        # Amstrad CPC 464: matte charcoal-black + unmistakable brightly colored CYAN / EMERALD GREEN /
        # CRIMSON RED control keycaps + integrated SMOKED-GLASS CASSETTE DECK with twin spools!
        cyan = (34, 154, 216)
        green = (38, 172, 86)
        red = (218, 44, 44)
        key_pal = ((62, 66, 76), cyan, green, red)

        if is_narrow:
            # 40px LCD: charcoal black + bright cyan/green/red Amstrad key blocks + cassette spool window + red LED!
            if is_left:
                _draw_led(draw, cx, h2 * 0.10, 6.5, (244, 46, 42))
                _draw_key_accent(draw, (sx0 + 5, h2 * 0.18, sx1 - 5, h2 * 0.86), 2, 7, key_pal, shell, style="sculpted")
            else:
                # Compact smoked cassette window with 2 spools + colorful cyan/green/red transport/control keys!
                _draw_panel_recess(draw, (sx0 + 5, h2 * 0.08, sx1 - 5, h2 * 0.34), (14, 16, 20), shell, radius=4.0)
                sr = min(uw * 0.22, 13.0)
                for sy in (h2 * 0.16, h2 * 0.26):
                    draw.ellipse([cx - sr, sy - sr, cx + sr, sy + sr], outline=(116, 122, 136, 210), width=2)
                    draw.ellipse([cx - sr * 0.35, sy - sr * 0.35, cx + sr * 0.35, sy + sr * 0.35], fill=(82, 86, 98, 220))
                _draw_key_accent(draw, (sx0 + 5, h2 * 0.42, sx1 - 5, h2 * 0.86), 2, 5, (cyan, green, red, (62, 66, 76)), shell, style="sculpted")
        else:
            # 160px HDMI: authentic Amstrad CPC 464 hardware!
            if is_left:
                _draw_led(draw, cx - uw * 0.24, h2 * 0.085, 8.5, (244, 46, 42))
                _draw_thumbwheel(draw, cx + uw * 0.14, h2 * 0.085, uw * 0.36, h2 * 0.036, (58, 62, 72), shell)
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.16, sx1 - 18, h2 * 0.30), (18, 20, 24), pitch=11.0, horiz=True, groove_depth=14)
                # Signature colorful CPC 464 Cyan / Green / Red + dark-grey keycap panel!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.36, sx1 - 18, h2 * 0.86), 4, 5, key_pal, shell, style="sculpted")
            else:
                # Iconic integrated CPC 464 cassette data-recorder bay with smoked window & twin tape spools!
                _draw_panel_recess(draw, (sx0 + 16, h2 * 0.08, sx1 - 16, h2 * 0.38), (16, 18, 22), shell, radius=8.0)
                draw.rectangle([sx0 + 28, h2 * 0.13, sx1 - 28, h2 * 0.29], fill=(10, 12, 16, 250), outline=(88, 94, 108, 190), width=2)
                sr = min(uw * 0.13, 28.0)
                for ox in (-uw * 0.17, uw * 0.17):
                    draw.ellipse([cx + ox - sr, h2 * 0.21 - sr, cx + ox + sr, h2 * 0.21 + sr], outline=(136, 142, 156, 220), width=3)
                    draw.ellipse([cx + ox - sr * 0.38, h2 * 0.21 - sr * 0.38, cx + ox + sr * 0.38, h2 * 0.21 + sr * 0.38], fill=(96, 102, 114, 235))
                # 5 cassette transport piano keys below the tape window!
                for idx in range(5):
                    kx = sx0 + 26 + idx * ((uw - 52) / 5.0)
                    kw = (uw - 52) / 5.0 - 4.0
                    kcol = red if idx == 0 else (72, 76, 86)
                    _draw_rounded_rect(draw, (kx, h2 * 0.315, kx + kw, h2 * 0.36), 2.5, fill=_rgba(kcol, 245))
                # Signature colorful CPC 464 dark-grey + Cyan/Green/Red special keycap cluster!
                _draw_key_accent(draw, (sx0 + 18, h2 * 0.44, sx1 - 18, h2 * 0.86), 4, 6, ((62, 66, 76), green, cyan, red), shell, style="sculpted")

    # =========================================================================
    # H. SONY & 3DO CONSOLES
    # =========================================================================
    elif style == "psx":
        # Sony PlayStation (SCPH-1001): matte PlayStation LIGHT GREY + deep recessed circular CD-lid arc +
        # big flush circular POWER & OPEN buttons + small RESET button + green POWER LED +
        # vertical side cooling louvers + the 4 PS1 face-button colors as small round details (ZERO trademark icons!)
        mid_g = (146, 150, 158)
        psx_cols = ((54, 202, 156), (206, 114, 198), (228, 88, 116), (104, 140, 232))  # Mint, Pink, Coral, Periwinkle

        # Iconic recessed circular top-loader CD-lid groove arc sweeping into the panel!
        arc_r = uw * (1.28 if is_narrow else 1.02)
        arc_cx = (sx1 + arc_r * 0.48) if is_left else (sx0 - arc_r * 0.48)
        _draw_cd_ring_arc(draw, arc_cx, h2 * 0.34, arc_r, shell, trim_rgb=None, double=True)

        if is_narrow:
            # 40px LCD: PS1 light grey + CD lid arc + circular Power/Open + green LED + 4 small round PS1 pastel dots!
            if is_left:
                _draw_led_rect(draw, cx, h2 * 0.14, 12.0, 7.0, (54, 224, 98))
                _draw_console_button(draw, cx, h2 * 0.28, uw * 0.58, uw * 0.58, (162, 166, 174), shell, round_shape=True, concave=True)
                _draw_console_button(draw, cx, h2 * 0.44, uw * 0.36, uw * 0.36, (152, 156, 164), shell, round_shape=True)
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.64, sx1 - 6, h2 * 0.88), (170, 174, 180), pitch=10.5, horiz=False, groove_depth=46)
            else:
                _draw_console_button(draw, cx, h2 * 0.24, uw * 0.58, uw * 0.58, (162, 166, 174), shell, round_shape=True, concave=True)
                _draw_jewel_cluster(draw, cx, h2 * 0.58, psx_cols, 7.8, layout="stack_v", shell_rgb=shell, dark_pods=True)
                _draw_rib_band(draw, (sx0 + 6, h2 * 0.80, sx1 - 6, h2 * 0.92), (170, 174, 180), pitch=10.5, horiz=False, groove_depth=44)
        else:
            # 160px HDMI: authentic Sony PlayStation SCPH-1001 console bezel!
            if is_left:
                # Iconic bright GREEN Power LED + large flush circular POWER button + smaller circular RESET button!
                _draw_led_rect(draw, cx - uw * 0.22, h2 * 0.125, 16.0, 9.0, (54, 224, 98))
                _draw_console_button(draw, cx - uw * 0.08, h2 * 0.24, uw * 0.36, uw * 0.36, (162, 166, 174), shell, round_shape=True, concave=True)
                _draw_console_button(draw, cx - uw * 0.16, h2 * 0.41, uw * 0.22, uw * 0.22, (154, 158, 166), shell, round_shape=True, concave=True)
                # Signature PlayStation vertical side cooling louver slats!
                _draw_rib_band(draw, (sx0 + 20, h2 * 0.54, sx1 - 20, h2 * 0.68), (170, 174, 182), pitch=13.0, horiz=False, groove_depth=48)
                # Signature stacked Memory Card + Controller Port slot bay!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.74, sx1 - 18, h2 * 0.90), mid_g, shell, radius=6.0)
                _draw_port_socket(draw, cx, h2 * 0.79, uw * 0.56, h2 * 0.036, kind="slot", shell_rgb=mid_g)
                _draw_port_socket(draw, cx, h2 * 0.855, uw * 0.62, h2 * 0.044, kind="slot", shell_rgb=mid_g)
            else:
                # Iconic large flush circular OPEN button!
                _draw_console_button(draw, cx + uw * 0.08, h2 * 0.24, uw * 0.36, uw * 0.36, (162, 166, 174), shell, round_shape=True, concave=True)
                # Refined 4-dot diamond of small round charcoal buttons accented with the 4 PS1 pastel colors (ZERO trademark glyphs!)
                _draw_jewel_cluster(draw, cx, h2 * 0.56, psx_cols, min(uw * 0.082, 19.0), layout="diamond", shell_rgb=shell, dark_pods=True)
                # Matching vertical cooling vent slats at bottom right!
                _draw_rib_band(draw, (sx0 + 20, h2 * 0.76, sx1 - 20, h2 * 0.90), (170, 174, 182), pitch=13.0, horiz=False, groove_depth=48)

    elif style == "3do":
        # Panasonic 3DO FZ-1 REAL: sleek high-end AV jet-black component deck +
        # brushed gunmetal trim rails + motorized CD tray + green/amber LEDs + 3 clean R/Y/B geometric pips!
        gunmetal = (138, 146, 160)
        pips = ((218, 48, 48), (236, 194, 32), (38, 118, 218))

        _draw_brushed_metal_band(draw, (0, h2 * 0.14, w2, h2 * 0.158), gunmetal, horiz=True)
        _draw_brushed_metal_band(draw, (0, h2 * 0.84, w2, h2 * 0.855), gunmetal, horiz=True)

        if is_narrow:
            if is_left:
                _draw_led(draw, cx, h2 * 0.24, 6.5, (56, 220, 100))
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.34, sx1 - 5, h2 * 0.76), (16, 18, 22), pitch=12.0, horiz=True, slant=8.0, groove_depth=14)
            else:
                _draw_rib_band(draw, (sx0 + 5, h2 * 0.22, sx1 - 5, h2 * 0.56), (16, 18, 22), pitch=12.0, horiz=True, slant=-8.0, groove_depth=14)
                _draw_jewel_cluster(draw, cx, h2 * 0.71, pips, 7.5, layout="stack_v", shell_rgb=shell)
        else:
            if is_left:
                _draw_led(draw, cx - uw * 0.18, h2 * 0.23, 8.5, (56, 220, 100))
                _draw_led(draw, cx + uw * 0.18, h2 * 0.23, 7.5, (238, 166, 36))
                # Front motorized CD-tray drawer seam + Open/Close button!
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.32, sx1 - 18, h2 * 0.50), (14, 16, 21), shell, radius=4.0)
                _draw_brushed_metal_band(draw, (sx0 + 28, h2 * 0.40, sx1 - 28, h2 * 0.425), gunmetal, horiz=True)
                _draw_console_button(draw, cx, h2 * 0.59, uw * 0.48, h2 * 0.06, (52, 56, 66), shell, accent_ring=gunmetal)
                # Headphone jack + volume thumbwheel.
                _draw_thumbwheel(draw, cx - uw * 0.12, h2 * 0.74, uw * 0.36, h2 * 0.04, (58, 62, 74), shell)
                _draw_port_socket(draw, cx + uw * 0.24, h2 * 0.74, 22.0, 22.0, kind="jack")
            else:
                # Sculpted diagonal FZ-1 industrial ribs + 3 clean R/Y/B geometric pips + 3-button dark pod!
                _draw_rib_band(draw, (sx0 + 18, h2 * 0.21, sx1 - 18, h2 * 0.48), (16, 18, 23), pitch=13.0, horiz=True, slant=-12.0, groove_depth=16)
                _draw_jewel_cluster(draw, cx, h2 * 0.59, pips, 12.0, layout="row_h", shell_rgb=shell)
                _draw_panel_recess(draw, (sx0 + 18, h2 * 0.67, sx1 - 18, h2 * 0.80), (16, 18, 24), shell, radius=10.0)
                for ox in (-uw * 0.22, 0.0, uw * 0.22):
                    _draw_shaded_button(draw, cx + ox, h2 * 0.735, 16.0, (56, 60, 72), rim=gunmetal, concave=True)

    # =========================================================================
    # I. ARCADE CABINETS, PC CRT MONITORS, FANTASY & GENERIC
    # =========================================================================
    elif style in ("arcade", "vertical"):
        # Upright Arcade Cabinet / TATE Vertical Cabinet:
        # glossy 3D rounded T-molding outer edge (Cyan for arcade, Crimson Red for vertical),
        # bold retro diagonal geometric cabinet side art, carriage bolts, CRT hood,
        # and arcade control deck + glowing backlit orange coin-reject button!
        is_vert = (style == "vertical")
        tm_col = (224, 38, 52) if is_vert else (32, 184, 228)
        stripes = (
            ((226, 46, 42), (242, 134, 28), (246, 202, 38), (36, 176, 222))
            if not is_vert
            else ((226, 44, 52), (244, 150, 28), (246, 206, 42), (38, 176, 224))
        )

        # 1. Thick glossy rounded T-molding rail along outer cabinet edge!
        tm_w = max(12.0, min(28.0, w2 * 0.095))
        if is_left:
            _draw_t_molding_rail(draw, 0.0, tm_w, h2, tm_col)
            art_x0, art_x1 = tm_w + 4.0, sx1 - 2.0
        else:
            _draw_t_molding_rail(draw, w2 - tm_w, w2, h2, tm_col)
            art_x0, art_x1 = sx0 + 2.0, w2 - tm_w - 4.0
        aw = art_x1 - art_x0
        acx = (art_x0 + art_x1) * 0.5

        if is_narrow:
            # 40px LCD horizontal arcade: unmistakable cyan T-molding + vibrant diagonal cabinet side-art stripes +
            # glowing orange coin-reject square + metallic carriage bolt!
            band_h = 16.0
            slant = aw * 0.72
            for idx, col in enumerate(stripes):
                sy = h2 * 0.14 + idx * (band_h + 5.0)
                if is_left:
                    poly = [(art_x0, sy + slant), (art_x1, sy), (art_x1, sy + band_h), (art_x0, sy + slant + band_h)]
                else:
                    poly = [(art_x0, sy), (art_x1, sy + slant), (art_x1, sy + slant + band_h), (art_x0, sy + band_h)]
                draw.polygon(poly, fill=_rgba(col, 240))
            _draw_screw(draw, acx, h2 * 0.07, 5.5, (158, 166, 180), phillips=False)
            _draw_screw(draw, acx, h2 * 0.93, 5.5, (158, 166, 180), phillips=False)
            if is_left:
                _draw_shaded_button(draw, acx, h2 * 0.56, 11.0, (226, 44, 52), rim=(48, 52, 64))
                _draw_shaded_button(draw, acx, h2 * 0.72, 7.5, (232, 234, 240), rim=(48, 52, 64))
            else:
                _draw_jewel_cluster(draw, acx, h2 * 0.56, ((226, 44, 52), (242, 190, 32), (34, 178, 222)), 6.5, layout="stack_v", shell_rgb=shell)
                # Glowing backlit amber-orange arcade coin-reject button!
                _draw_led_rect(draw, acx, h2 * 0.79, 18.0, 22.0, (236, 126, 26))
        else:
            # Wide Arcade HDMI (160px) & Vertical LCD (180px) & Vertical HDMI (370px)!
            # Upper marquee speaker vents!
            _draw_rib_band(draw, (art_x0 + aw * 0.14, h2 * 0.035, art_x1 - aw * 0.14, h2 * 0.09), (14, 16, 24), pitch=10.0, horiz=True, groove_depth=12)

            # Bold sweeping 1980s geometric cabinet side-art stripes!
            band_h = max(18.0, min(46.0, h2 * 0.036))
            slant = min(aw * 0.52, h2 * 0.095)
            for idx, col in enumerate(stripes):
                sy = h2 * 0.12 + idx * (band_h + max(5.0, band_h * 0.22))
                if is_left:
                    poly = [(art_x0, sy + slant), (art_x1, sy), (art_x1, sy + band_h), (art_x0, sy + slant + band_h)]
                else:
                    poly = [(art_x0, sy), (art_x1, sy + slant), (art_x1, sy + slant + band_h), (art_x0, sy + band_h)]
                draw.polygon(poly, fill=_rgba(col, 238))
                draw.line([poly[0], poly[1]], fill=_rgba(_shift(col, 42), 185), width=2)

            # Subtle retro geometric pinstripe framing the cabinet side art.
            _draw_seam_h(draw, art_x0 + 8, art_x1 - 8, h2 * 0.455, shell, width=2)

            # Lower sculpted arcade control-panel deck + coin door recess!
            deck_x0, deck_x1 = art_x0 + aw * 0.07, art_x1 - aw * 0.07
            deck_y0, deck_y1 = h2 * 0.49, h2 * 0.91
            _draw_rounded_rect(
                draw,
                (deck_x0, deck_y0, deck_x1, deck_y1),
                radius=max(8.0, aw * 0.06),
                fill=(16, 18, 26, 244),
                outline=_rgba(_shift(tm_col, -12), 205),
                width=3,
            )
            # 4 domed metallic carriage bolt heads at the corners of the control deck!
            for bx in (deck_x0 + 14, deck_x1 - 14):
                for by in (deck_y0 + 14, deck_y1 - 14):
                    _draw_screw(draw, bx, by, 5.5, (158, 166, 180), phillips=False)

            deck_w = deck_x1 - deck_x0
            deck_unit = min(deck_w * 0.88, h2 * 0.23)
            deck_cy = h2 * 0.695
            if is_left:
                # White P1 start button + classic glossy red ball-top arcade joystick!
                _draw_shaded_button(draw, acx, h2 * 0.555, max(8.0, deck_unit * 0.085), (232, 234, 240), rim=(48, 52, 64))
                _draw_stick_ball(draw, acx, deck_cy, deck_unit * 0.78, (226, 42, 50), (16, 18, 26))
                # Coin door slot slit at bottom-left.
                _draw_rounded_rect(draw, (acx - 20, h2 * 0.845, acx + 20, h2 * 0.875), 3.0, fill=(28, 30, 40, 240), outline=(82, 88, 104, 180), width=2)
                draw.rectangle([acx - 3, h2 * 0.850, acx + 3, h2 * 0.870], fill=(6, 7, 10, 255))
            else:
                # 6 concave Sanwa/Happ-style vibrant arcade buttons (2x3 curved Japanese/American arch)!
                bcols = ((226, 44, 52), (242, 188, 32), (34, 178, 222), (226, 44, 52), (242, 188, 32), (34, 178, 222))
                r = max(11.0, min(deck_unit * 0.135, 28.0))
                dx = r * 2.30
                dy = r * 2.25
                arch = (-r * 0.24, -r * 0.56, 0.0)
                for row in range(2):
                    for col in range(3):
                        bx = acx + (col - 1) * dx
                        by = deck_cy - r * 0.35 + (row - 0.5) * dy + arch[col]
                        _draw_shaded_button(draw, bx, by, r, bcols[row * 3 + col], rim=(42, 46, 60), concave=True)
                # Glowing backlit amber-orange arcade coin-reject button!
                _draw_led_rect(draw, acx, h2 * 0.845, max(22.0, deck_unit * 0.14), max(26.0, deck_unit * 0.165), (238, 128, 24))

    elif style in ("dos", "scummvm"):
        # Authentic 1990s Beige Desktop CRT Monitor Frame!
        # DOS = Classic warm IBM/NEC beige 486 CRT monitor (chamfered inner CRT hood, top cooling louvers,
        # square power switch + green LED, contrast/brightness thumbwheels, subtle 3.5" floppy & Turbo LED cue).
        # ScummVM = 90s Multimedia warm-putty CRT monitor with slate-grey trim, perforated stereo side speakers,
        # teal/amber status LEDs, headphone jack & rotary volume wheel!
        is_scumm = (style == "scummvm")
        inner_hood = _shift(shell, -22)
        trim_col = (118, 122, 130) if is_scumm else _shift(shell, -32)

        # 1. Thick angled 3D molded CRT monitor outer bevel frame (sloping toward the dark screen!).
        hood_w = max(14.0, uw * (0.28 if is_narrow else 0.22))
        if is_left:
            hx0, hx1 = sx1 - hood_w, sx1
        else:
            hx0, hx1 = sx0, sx0 + hood_w
        # Graduated 3D bevel sloping inward toward the CRT glass bezel!
        for idx in range(4):
            t = (idx + 1) / 4.0
            rx0 = hx0 + (idx / 4.0) * hood_w if is_left else hx1 - ((idx + 1) / 4.0) * hood_w
            rx1 = hx0 + ((idx + 1) / 4.0) * hood_w if is_left else hx1 - (idx / 4.0) * hood_w
            draw.rectangle([rx0, 0, rx1, h2], fill=_rgba(_shift(shell, -int(round(t * 28))), 255))
        # Crisp molded corner ridge separating outer CRT face from sloped inner tube hood!
        ridge_x = hx0 if is_left else hx1
        _draw_seam_v(draw, ridge_x, 0, h2, shell, width=2)
        # Subtle CRT monitor upper/lower diagonal miter lines at corners!
        miter_y = h2 * 0.08
        if is_left:
            draw.line([(sx0, 0), (hx0, miter_y)], fill=_rgba(_shift(shell, -34), 165), width=2)
            draw.line([(sx0, h2), (hx0, h2 - miter_y)], fill=_rgba(_shift(shell, -34), 165), width=2)
        else:
            draw.line([(sx1, 0), (hx1, miter_y)], fill=_rgba(_shift(shell, -34), 165), width=2)
            draw.line([(sx1, h2), (hx1, h2 - miter_y)], fill=_rgba(_shift(shell, -34), 165), width=2)

        # Main outer monitor face zone (outside the sloped inner CRT hood).
        mx0, mx1 = (sx0 + 3, hx0 - 4) if is_left else (hx1 + 4, sx1 - 3)
        mcx = (mx0 + mx1) * 0.5
        mw = mx1 - mx0

        if is_narrow:
            # 40px LCD: unmistakable 90s beige CRT monitor bevel + vents/speakers + power button & green LED!
            if is_scumm:
                # Slate-grey multimedia accent rail + stereo speaker dot column + teal/green LEDs!
                draw.rectangle([mx0 + 2, h2 * 0.14, mx1 - 2, h2 * 0.16], fill=_rgba((54, 138, 188), 235))
                _draw_speaker_grille(draw, "dots", mcx, h2 * 0.44, mw * 0.90, h2 * 0.34, shell)
                if is_left:
                    _draw_port_socket(draw, mcx, h2 * 0.74, 15.0, 15.0, kind="jack")
                    _draw_thumbwheel(draw, mcx, h2 * 0.84, mw * 0.76, 16.0, trim_col, shell)
                else:
                    _draw_led_rect(draw, mcx, h2 * 0.73, 12.0, 7.0, (54, 218, 96))
                    _draw_console_button(draw, mcx, h2 * 0.83, mw * 0.74, 22.0, trim_col, shell)
            else:
                # Classic IBM/NEC beige DOS CRT monitor: top cooling vents + green power LED + square switch + contrast wheels!
                _draw_rib_band(draw, (mx0 + 2, h2 * 0.08, mx1 - 2, h2 * 0.26), inner_hood, pitch=10.0, horiz=True, groove_depth=36)
                if is_left:
                    # Subtle Turbo amber LED + case badge indent.
                    _draw_led_rect(draw, mcx, h2 * 0.76, 11.0, 7.0, (238, 164, 34))
                    _draw_panel_recess(draw, (mx0 + 4, h2 * 0.83, mx1 - 4, h2 * 0.90), (168, 162, 146), shell, radius=2.0)
                else:
                    _draw_thumbwheel(draw, mcx, h2 * 0.62, mw * 0.76, 15.0, (124, 120, 110), shell)
                    _draw_thumbwheel(draw, mcx, h2 * 0.69, mw * 0.76, 15.0, (124, 120, 110), shell)
                    _draw_led_rect(draw, mcx, h2 * 0.77, 12.0, 7.0, (54, 218, 96))
                    _draw_console_button(draw, mcx, h2 * 0.85, mw * 0.76, 22.0, (182, 176, 158), shell)
        else:
            # 160px HDMI: full rich 1990s beige desktop CRT monitor bezel!
            if is_scumm:
                # 1990s Multimedia CRT Monitor with integrated stereo side speakers + slate-grey accent recess!
                _draw_rib_band(draw, (mx0 + 12, h2 * 0.05, mx1 - 12, h2 * 0.14), inner_hood, pitch=12.0, horiz=True, groove_depth=36)
                draw.rectangle([mx0 + 10, h2 * 0.165, mx1 - 10, h2 * 0.180], fill=_rgba((54, 138, 188), 235))
                # Tall perforated multimedia side speaker grilles!
                _draw_panel_recess(draw, (mx0 + 12, h2 * 0.22, mx1 - 12, h2 * 0.60), (146, 144, 138), shell, radius=10.0)
                _draw_speaker_grille(draw, "dots", mcx, h2 * 0.34, mw * 0.72, h2 * 0.16, (146, 144, 138))
                _draw_speaker_grille(draw, "dots", mcx, h2 * 0.49, mw * 0.72, h2 * 0.16, (146, 144, 138))

                if is_left:
                    # Headphone jack + rotary multimedia volume thumbwheel + teal accent badge!
                    _draw_panel_recess(draw, (mx0 + 12, h2 * 0.67, mx1 - 12, h2 * 0.88), trim_col, shell, radius=6.0)
                    _draw_port_socket(draw, mcx - mw * 0.22, h2 * 0.74, 22.0, 22.0, kind="jack")
                    _draw_thumbwheel(draw, mcx + mw * 0.14, h2 * 0.74, mw * 0.38, h2 * 0.04, (74, 78, 86), trim_col)
                    _draw_led_rect(draw, mcx, h2 * 0.83, 24.0, 9.0, (54, 168, 214))
                else:
                    # Monitor control panel: green POWER + amber CD-AUDIO LEDs, contrast/brightness buttons, square power switch!
                    _draw_panel_recess(draw, (mx0 + 12, h2 * 0.67, mx1 - 12, h2 * 0.88), (156, 152, 144), shell, radius=6.0)
                    _draw_led_rect(draw, mcx - mw * 0.22, h2 * 0.72, 18.0, 9.0, (54, 218, 96))
                    _draw_led_rect(draw, mcx + mw * 0.22, h2 * 0.72, 18.0, 9.0, (238, 162, 36))
                    _draw_console_button(draw, mcx - mw * 0.20, h2 * 0.815, mw * 0.28, h2 * 0.06, trim_col, (156, 152, 144))
                    _draw_console_button(draw, mcx + mw * 0.20, h2 * 0.815, mw * 0.30, h2 * 0.065, (180, 176, 166), (156, 152, 144))
            else:
                # Classic early-90s IBM/NEC warm-beige MS-DOS CRT monitor frame!
                # Upper CRT heat-exhaust louver vents!
                _draw_rib_band(draw, (mx0 + 12, h2 * 0.05, mx1 - 12, h2 * 0.22), inner_hood, pitch=12.0, horiz=True, groove_depth=42)
                _draw_seam_h(draw, mx0 + 8, mx1 - 8, h2 * 0.26, shell, width=2)

                if is_left:
                    # Clean warm-beige monitor cheek + subtle recessed square metallic case badge (blank, no text!)
                    # + desktop 486 PC 3.5" floppy bay & amber TURBO LED cue!
                    _draw_panel_recess(draw, (mx0 + 28, h2 * 0.34, mx1 - 28, h2 * 0.44), (176, 172, 158), shell, radius=4.0)
                    _draw_brushed_metal_band(draw, (mx0 + 36, h2 * 0.37, mx1 - 36, h2 * 0.41), (186, 184, 176), horiz=True, radius=2.0)
                    _draw_floppy_drive(draw, mcx, h2 * 0.64, mw * 0.84, h2 * 0.14, shell, led_rgb=(54, 214, 94))
                    # Classic 486 amber TURBO LED + recessed reset pinhole button!
                    _draw_panel_recess(draw, (mx0 + 16, h2 * 0.77, mx1 - 16, h2 * 0.88), (184, 178, 162), shell, radius=5.0)
                    _draw_led_rect(draw, mcx - mw * 0.20, h2 * 0.825, 22.0, 10.0, (240, 164, 34))
                    _draw_console_button(draw, mcx + mw * 0.20, h2 * 0.825, mw * 0.24, h2 * 0.05, (158, 152, 138), (184, 178, 162))
                else:
                    # Classic CRT monitor lower-right control panel: twin recessed ridged Brightness / Contrast
                    # thumbwheels + glowing green POWER LED + chunky square beige monitor power pushbutton!
                    _draw_panel_recess(draw, (mx0 + 12, h2 * 0.50, mx1 - 12, h2 * 0.88), (184, 178, 162), shell, radius=6.0)
                    _draw_thumbwheel(draw, mcx, h2 * 0.575, mw * 0.58, h2 * 0.042, (120, 116, 106), (184, 178, 162))
                    _draw_thumbwheel(draw, mcx, h2 * 0.655, mw * 0.58, h2 * 0.042, (120, 116, 106), (184, 178, 162))
                    _draw_seam_h(draw, mx0 + 20, mx1 - 20, h2 * 0.715, (184, 178, 162), width=2)
                    _draw_led_rect(draw, mcx - mw * 0.22, h2 * 0.795, 20.0, 11.0, (54, 218, 96))
                    _draw_console_button(draw, mcx + mw * 0.16, h2 * 0.795, mw * 0.34, h2 * 0.075, shell, (184, 178, 162))
                _draw_screw(draw, mcx, h2 * 0.94, 5.5, (148, 144, 132))

    elif style == "pico8":
        # PICO-8 Fantasy Console (1:1 aspect -> wide 120px LCD & 280px HDMI!):
        # Authentic cozy PICO-8 PASTEL palette: warm cream shell (#FFF1E8), soft lavender recessed deck (#83769C),
        # deep PICO-8 indigo inner bezel (#1D2B53), stepped pixel-art pastel rainbow ribbon
        # (pink #FF77A8, peach #FFCCAA, yellow #FFEC27, sky blue #29ADFF, mint #00E436),
        # cartridge slot detail, and charming coral-pink & sky-blue buttons!
        lavender = (131, 118, 156)     # PICO-8 #83769C
        indigo = (29, 43, 83)          # PICO-8 #1D2B53
        pastel_pink = (255, 119, 168)  # PICO-8 #FF77A8
        peach = (255, 204, 170)        # PICO-8 #FFCCAA
        yellow = (255, 236, 39)        # PICO-8 #FFEC27
        sky = (41, 173, 255)           # PICO-8 #29ADFF
        mint = (0, 228, 54)            # PICO-8 #00E436
        coral = (255, 0, 77)           # PICO-8 #FF004D
        pastel_strip = (pastel_pink, peach, yellow, sky, lavender)

        # Cozy soft lavender recessed fantasy-console inner deck!
        pad_x = max(12.0, uw * 0.075)
        _draw_panel_recess(draw, (sx0 + pad_x, h2 * 0.045, sx1 - pad_x, h2 * 0.955), (234, 222, 214), shell, radius=16.0)

        # Crisp pixel-stepped PICO-8 pastel rainbow ribbon across upper & lower bands!
        rx0, rx1 = sx0 + pad_x + 10, sx1 - pad_x - 10
        rw = rx1 - rx0
        seg_h = max(8.0, h2 * 0.013)
        for idx, col in enumerate(pastel_strip):
            sy = h2 * 0.08 + idx * (seg_h + 2.0)
            # Playful 8-bit pixel step stagger!
            step_in = (idx % 2) * 8.0
            draw.rectangle([rx0 + step_in, sy, rx1 - step_in, sy + seg_h], fill=_rgba(col, 245))
        # Soft pastel lavender divider bar near bottom.
        draw.rectangle([rx0, h2 * 0.90, rx1, h2 * 0.918], fill=_rgba(lavender, 235))

        # Subtle fantasy-console cartridge bay + tactile controls!
        ctrl_u = min(rw * 0.84, h2 * 0.22)
        if is_left:
            # Cute mint-green PICO-8 power LED + recessed cart slot detail + crisp indigo cross D-pad!
            _draw_led(draw, cx, h2 * 0.23, max(7.0, ctrl_u * 0.042), mint)
            _draw_cart_edge(draw, rx0 + 8, h2 * 0.28, rx1 - 8, h2 * 0.38, (226, 214, 206), indigo, accent_rgb=pastel_pink)
            _draw_dpad_cross(draw, cx, h2 * 0.58, ctrl_u * 0.74, indigo, (234, 222, 214))
            _draw_pill(draw, cx, h2 * 0.79, min(rw * 0.44, ctrl_u * 0.46), max(10.0, ctrl_u * 0.095), lavender, (234, 222, 214), angle_deg=-18.0)
        else:
            # Cute 2-row stepped PICO-8 pastel pixel tile mosaic balancing the left cart slot!
            sq = min(rw * 0.155, 34.0)
            row1 = (coral, pastel_pink, peach, yellow)
            row2 = (yellow, mint, sky, lavender)
            for r_idx, row_cols in enumerate((row1, row2)):
                ry = h2 * 0.285 + r_idx * (sq * 1.18)
                for idx, col in enumerate(row_cols):
                    bx = cx + (idx - 1.5) * (sq * 1.18)
                    _draw_rounded_rect(draw, (bx - sq * 0.46, ry, bx + sq * 0.46, ry + sq * 0.92), 5.0, fill=_rgba(col, 242))
            br = max(13.0, ctrl_u * 0.175)
            dx = min(rw * 0.21, ctrl_u * 0.22)
            dy = max(br * 0.95, ctrl_u * 0.145)
            _draw_pill(draw, cx, h2 * 0.56, min(rw * 0.86, dx * 2 + br * 2.85), br * 2.50, lavender, (234, 222, 214), angle_deg=-26.0)
            _draw_shaded_button(draw, cx - dx, h2 * 0.56 + dy, br, coral)
            _draw_shaded_button(draw, cx + dx, h2 * 0.56 - dy, br, sky)
            _draw_speaker_grille(draw, "dots", cx, h2 * 0.80, min(rw * 0.68, ctrl_u * 0.72), min(h2 * 0.10, ctrl_u * 0.46), (234, 222, 214))

        for sy in (h2 * 0.065, h2 * 0.935):
            _draw_screw(draw, rx0 + 4 if is_left else rx1 - 4, sy, 4.5, lavender)

    else:
        # "generic" (and any fallback): Timeless Broadcast CRT / PVM Monitor Bezel!
        # Dark charcoal anodized aluminum industrial frame, subtle outer rail,
        # top horizontal cooling louvers, recessed corner rack screws, clean green tally/power LED,
        # tactile square power button, and twin micro calibration rotary knobs!
        anodized = (76, 82, 94)
        dark_ch = (28, 31, 38)

        # Brushed anodized dark-aluminum outer accent rail!
        rail_w = 8.0 if is_narrow else 18.0
        if is_left:
            _draw_brushed_metal_band(draw, (sx0, 0, sx0 + rail_w, h2), anodized, horiz=False)
            gx0, gx1 = sx0 + rail_w + 4.0, sx1 - 2.0
        else:
            _draw_brushed_metal_band(draw, (sx1 - rail_w, 0, sx1, h2), anodized, horiz=False)
            gx0, gx1 = sx0 + 2.0, sx1 - rail_w - 4.0
        gcx = (gx0 + gx1) * 0.5
        gw = gx1 - gx0

        if is_narrow:
            _draw_rib_band(draw, (gx0 + 3, h2 * 0.08, gx1 - 3, h2 * 0.26), dark_ch, pitch=10.0, horiz=True, groove_depth=16)
            _draw_screw(draw, gcx, h2 * 0.04, 5.0, anodized)
            _draw_screw(draw, gcx, h2 * 0.96, 5.0, anodized)
            if is_left:
                _draw_led_rect(draw, gcx, h2 * 0.76, 12.0, 8.0, (56, 216, 114))
                _draw_console_button(draw, gcx, h2 * 0.85, gw * 0.72, 22.0, (66, 72, 84), shell)
            else:
                _draw_thumbwheel(draw, gcx, h2 * 0.74, gw * 0.74, 15.0, (74, 80, 92), shell)
                _draw_thumbwheel(draw, gcx, h2 * 0.83, gw * 0.74, 15.0, (74, 80, 92), shell)
        else:
            _draw_rib_band(draw, (gx0 + 14, h2 * 0.06, gx1 - 14, h2 * 0.22), dark_ch, pitch=12.0, horiz=True, groove_depth=16)
            _draw_seam_h(draw, gx0 + 10, gx1 - 10, h2 * 0.26, shell, width=2)
            _draw_seam_h(draw, gx0 + 10, gx1 - 10, h2 * 0.64, shell, width=2)
            for sy in (h2 * 0.035, h2 * 0.965):
                _draw_screw(draw, gcx, sy, 6.0, anodized)
            if is_left:
                # Subtle recessed broadcast monitor front speaker dots + green tally LED + square power pushbutton!
                _draw_speaker_grille(draw, "dots", gcx, h2 * 0.44, gw * 0.56, h2 * 0.14, shell)
                _draw_panel_recess(draw, (gx0 + 16, h2 * 0.70, gx1 - 16, h2 * 0.88), dark_ch, shell, radius=6.0)
                _draw_led_rect(draw, gcx - gw * 0.20, h2 * 0.79, 20.0, 10.0, (56, 216, 114))
                _draw_console_button(draw, gcx + gw * 0.16, h2 * 0.79, gw * 0.34, h2 * 0.07, (70, 76, 88), dark_ch)
            else:
                # Clean recessed broadcast calibration control strip: 3 rotary knobs + headphone jack!
                _draw_panel_recess(draw, (gx0 + 16, h2 * 0.34, gx1 - 16, h2 * 0.58), dark_ch, shell, radius=6.0)
                for idx in range(3):
                    ky = h2 * (0.40 + idx * 0.065)
                    _draw_thumbwheel(draw, gcx, ky, gw * 0.52, h2 * 0.036, (76, 82, 96), dark_ch)
                _draw_panel_recess(draw, (gx0 + 16, h2 * 0.70, gx1 - 16, h2 * 0.88), dark_ch, shell, radius=6.0)
                _draw_port_socket(draw, gcx - gw * 0.18, h2 * 0.79, 22.0, 22.0, kind="jack")
                _draw_console_button(draw, gcx + gw * 0.18, h2 * 0.79, gw * 0.26, gw * 0.26, (72, 78, 90), dark_ch, round_shape=True)


# Subtle console name & authentic brand emblem metadata for every non-handheld bezel.
# Mapping: canon_style -> (vertical_name, name_rgb, emblem_kind)
CONSOLE_BRANDING: Dict[str, Tuple[str, RGB, str]] = {
    # Nintendo home consoles
    "nes": ("NINTENDO NES", (224, 48, 52), "nintendo"),
    "famicom": ("FAMICOM", (228, 186, 86), "nintendo"),
    "snes": ("SUPER NINTENDO", (172, 152, 232), "nintendo"),
    "sfc": ("SUPER FAMICOM", (214, 218, 228), "nintendo"),
    "n64": ("NINTENDO 64", (238, 198, 48), "nintendo"),
    # Sega home consoles
    "sg1000": ("SG-1000", (226, 66, 56), "sega"),
    "sms": ("MASTER SYSTEM", (228, 52, 60), "sega"),
    "md": ("MEGA DRIVE", (226, 54, 66), "sega"),
    "megacd": ("MEGA-CD", (78, 150, 240), "sega"),
    "32x": ("SEGA 32X", (238, 182, 46), "sega"),
    "saturn": ("SEGA SATURN", (94, 154, 240), "sega"),
    "dc": ("DREAMCAST", (244, 112, 44), "sega"),
    # NEC home consoles
    "pce": ("PC ENGINE", (238, 84, 54), "nec"),
    "pcecd": ("PC ENGINE CD", (56, 200, 204), "nec"),
    "sgfx": ("SUPERGRAFX", (240, 88, 54), "nec"),
    "pcfx": ("PC-FX", (90, 144, 232), "nec"),
    # SNK home consoles
    "neogeo": ("NEO GEO", (232, 190, 74), "snk"),
    "ngcd": ("NEO GEO CD", (206, 212, 226), "snk"),
    # Atari home consoles & computer
    "a2600": ("ATARI 2600", (238, 110, 40), "atari"),
    "a5200": ("ATARI 5200", (204, 210, 224), "atari"),
    "a7800": ("ATARI 7800", (212, 218, 230), "atari"),
    "jaguar": ("ATARI JAGUAR", (232, 52, 66), "atari"),
    "atarist": ("ATARI ST", (188, 196, 208), "atari"),
    # Classic 2nd-gen consoles
    "coleco": ("COLECOVISION", (242, 144, 42), "none"),
    "intv": ("INTELLIVISION", (220, 186, 94), "none"),
    "odyssey2": ("ODYSSEY 2", (220, 74, 68), "none"),
    # Home computers
    "msx": ("MSX", (228, 66, 68), "none"),
    "c64": ("COMMODORE 64", (224, 198, 152), "commodore"),
    "amiga": ("AMIGA", (226, 220, 204), "commodore"),
    "zx": ("ZX SPECTRUM", (78, 196, 240), "none"),
    "cpc": ("AMSTRAD CPC", (64, 182, 236), "none"),
    # Sony & 3DO
    "psx": ("PLAYSTATION", (138, 174, 242), "playstation"),
    "3do": ("3DO", (214, 220, 232), "3do"),
    # Arcade, PC, Fantasy, Generic
    "arcade": ("ARCADE", (56, 200, 240), "none"),
    "vertical": ("TATE ARCADE", (242, 84, 90), "none"),
    "dos": ("MS-DOS", (96, 220, 130), "none"),
    "scummvm": ("SCUMMVM", (98, 176, 226), "none"),
    "pico8": ("PICO-8", (255, 136, 180), "none"),
    "generic": ("RETRO", (166, 174, 190), "none"),
}


def _draw_console_emblem(
    canon: str,
    side_2x: Image.Image,
    side_name: str,
    sx0: float,
    sx1: float,
    h2: float,
    is_narrow: bool,
) -> None:
    """Draw the authentic company/brand emblem on open console bezel space (HDMI + legible LCD spots)."""
    info = CONSOLE_BRANDING.get(canon)
    if info is None:
        return
    _, _, emblem = info
    if emblem == "none":
        return

    uw = sx1 - sx0
    cx = (sx0 + sx1) * 0.5
    is_left = (side_name == "left")

    # PlayStation 4-color emblem on PS1 bezel (both HDMI & 40px LCD upper-right open grey space!).
    if canon == "psx" and not is_left:
        if is_narrow:
            _draw_playstation_emblem(side_2x, cx, h2 * 0.088, size=min(uw * 0.62, 34.0), alpha=238)
        else:
            _draw_playstation_emblem(side_2x, cx, h2 * 0.082, size=min(uw * 0.34, 72.0), alpha=242)
        return

    # Atari 2600 / 5200 iconic Fuji emblem fits even on narrow 40px LCD!
    if is_narrow:
        if canon == "a5200" and is_left:
            _draw_atari_fuji(side_2x, cx, h2 * 0.195, size=min(uw * 0.56, 30.0), color=(24, 26, 32), alpha=235)
        elif canon == "a2600" and is_left:
            _draw_atari_fuji(side_2x, cx, h2 * 0.340, size=min(uw * 0.54, 28.0), color=(234, 126, 40), alpha=230)
        return

    # HDMI (wide side panels): place each company emblem cleanly in an uncluttered header/footer spot.
    if canon == "nes" and is_left:
        # Open light-grey top header above the red stripe (left of vertical black rib column).
        rib_w = max(36.0, uw * 0.22)
        ax0, ax1 = sx0 + 8.0, sx1 - rib_w - 18.0
        if ax1 > ax0 + 36.0:
            _draw_nintendo_oval(side_2x, (ax0 + ax1) * 0.5, h2 * 0.044, width=min((ax1 - ax0) * 0.78, 128.0), color=(212, 32, 36), alpha=232)
    elif canon == "famicom" and is_left:
        trim_w = uw * 0.13
        ax0, ax1 = sx0 + trim_w + 10.0, sx1 - 10.0
        _draw_nintendo_oval(side_2x, (ax0 + ax1) * 0.5, h2 * 0.650, width=min((ax1 - ax0) * 0.68, 126.0), color=(116, 22, 36), alpha=228)
    elif canon == "snes" and is_left:
        _draw_nintendo_oval(side_2x, cx, h2 * 0.034, width=min(uw * 0.56, 134.0), color=(92, 70, 156), alpha=228)
    elif canon == "sfc" and is_left:
        _draw_nintendo_oval(side_2x, cx, h2 * 0.935, width=min(uw * 0.56, 134.0), color=(76, 78, 88), alpha=220)
    elif canon == "n64" and is_left:
        _draw_nintendo_oval(side_2x, cx, h2 * 0.052, width=min(uw * 0.56, 132.0), color=(196, 202, 216), alpha=215)

    elif canon == "sg1000" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.725, width=min(uw * 0.54, 118.0), color=(226, 220, 206), alpha=225)
    elif canon == "sms" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.938, width=min(uw * 0.54, 122.0), color=(204, 210, 222), alpha=225)
    elif canon == "md" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.952, width=min(uw * 0.54, 122.0), color=(192, 198, 212), alpha=225)
    elif canon == "megacd" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.930, width=min(uw * 0.54, 122.0), color=(78, 152, 240), alpha=230)
    elif canon == "32x" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.808, width=min(uw * 0.50, 114.0), color=(204, 210, 222), alpha=220)
    elif canon == "saturn" and not is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.245, width=min(uw * 0.54, 122.0), color=(206, 212, 226), alpha=225)
    elif canon == "dc" and is_left:
        _draw_sega_wordmark(side_2x, cx, h2 * 0.058, width=min(uw * 0.54, 124.0), color=(34, 114, 216), alpha=235)

    elif canon == "neogeo" and is_left:
        gx0 = sx0 + 12.0
        ax0, ax1 = gx0 + 20.0, sx1 - 12.0
        _draw_snk_wordmark(side_2x, (ax0 + ax1) * 0.5, h2 * 0.058, width=min((ax1 - ax0) * 0.62, 112.0), color=(224, 184, 66), alpha=232)
    elif canon == "ngcd" and is_left:
        _draw_snk_wordmark(side_2x, cx, h2 * 0.072, width=min(uw * 0.48, 114.0), color=(116, 198, 246), alpha=230)

    elif canon == "a2600" and is_left:
        _draw_atari_fuji(side_2x, cx, h2 * 0.348, size=min(uw * 0.28, 56.0), color=(234, 134, 46), with_text=False, alpha=235)
    elif canon == "a5200" and is_left:
        _draw_atari_fuji(side_2x, cx, h2 * 0.195, size=min(uw * 0.30, 62.0), color=(24, 26, 32), with_text=True, alpha=238)
    elif canon == "a7800" and is_left:
        _draw_atari_fuji(side_2x, cx, h2 * 0.210, size=min(uw * 0.24, 52.0), color=(24, 26, 32), with_text=False, alpha=235)
    elif canon == "jaguar" and is_left:
        _draw_atari_fuji(side_2x, cx, h2 * 0.068, size=min(uw * 0.28, 56.0), color=(226, 52, 66), with_text=True, alpha=232)
    elif canon == "atarist" and is_left:
        _draw_atari_fuji(side_2x, cx, h2 * 0.940, size=min(uw * 0.24, 48.0), color=(62, 66, 76), with_text=False, alpha=228)

    elif canon == "pce" and is_left:
        _draw_nec_wordmark(side_2x, cx, h2 * 0.048, width=min(uw * 0.44, 96.0), color=(28, 94, 198), alpha=232)
    elif canon == "pcecd" and is_left:
        _draw_nec_wordmark(side_2x, cx, h2 * 0.068, width=min(uw * 0.44, 96.0), color=(198, 206, 222), alpha=225)
    elif canon == "sgfx" and is_left:
        _draw_nec_wordmark(side_2x, cx, h2 * 0.402, width=min(uw * 0.42, 92.0), color=(204, 210, 224), alpha=225)
    elif canon == "pcfx" and not is_left:
        _draw_nec_wordmark(side_2x, cx, h2 * 0.070, width=min(uw * 0.44, 96.0), color=(34, 96, 198), alpha=232)

    elif canon == "c64" and not is_left:
        _draw_commodore_emblem(side_2x, cx, h2 * 0.912, size=min(uw * 0.24, 50.0), c_color=(52, 42, 36), alpha=230)
    elif canon == "amiga" and not is_left:
        _draw_commodore_emblem(side_2x, cx, h2 * 0.900, size=min(uw * 0.24, 50.0), c_color=(44, 68, 146), alpha=230)

    elif canon == "3do" and is_left:
        # Clean 3DO red circle / yellow square / blue triangle + "3DO" mark in upper black header.
        cy_3 = h2 * 0.070
        d = ImageDraw.Draw(side_2x, "RGBA")
        r3 = 9.0
        x_base = cx - 44.0
        d.ellipse([x_base - r3, cy_3 - r3, x_base + r3, cy_3 + r3], fill=(220, 48, 48, 235))
        d.rectangle([x_base + 15, cy_3 - r3, x_base + 15 + r3 * 2, cy_3 + r3], fill=(238, 194, 34, 235))
        tx = x_base + 48
        d.polygon([(tx, cy_3 - r3), (tx + r3 * 1.1, cy_3 + r3), (tx - r3 * 1.1, cy_3 + r3)], fill=(40, 122, 222, 235))
        _draw_small_label(side_2x, "3DO", cx + 34.0, cy_3, font_size=22, color=(216, 222, 234), alpha=230, bold=2)


def _draw_console_bezel_name(
    canon: str,
    side_2x: Image.Image,
    bz2: float,
    h2: float,
) -> None:
    """Draw the subtle vertical console name on the right dark inner bezel lip (when wide enough)."""
    if bz2 < 30.0:
        return
    info = CONSOLE_BRANDING.get(canon)
    if info is None:
        return
    name, col, _ = info
    # Center text cleanly on the flat outer portion of the right dark inner bezel lip (away from viewport edge at x=0).
    tx = bz2 * 0.62
    max_w = bz2 * 0.46
    max_h = h2 * 0.56
    fs = max(18, min(32, int(round(max_w * 1.15))))
    spr = _render_text_sprite(
        [(name, col)],
        font_size=fs,
        alpha=192,
        bold=1,
        italic_shear=0.10,
        tracking=max(1.5, fs * 0.08),
    )
    _paste_sprite_fit(side_2x, spr, tx, h2 * 0.50, max_w=max_w, max_h=max_h, rotate_deg=-90.0)


def _render_console_bezel(
    style: str,
    canvas: Tuple[int, int],
    vp: Tuple[int, int, int, int],
) -> Image.Image:
    """Render a hardware-themed console/computer/monitor/arcade bezel around ``vp``."""
    w, h = canvas
    vx, vy, vw, vh = vp
    canon = _CONSOLE_STYLE_ALIASES.get(style, style)
    theme = CONSOLE_THEMES.get(canon, CONSOLE_THEMES["generic"])

    base_1x = _build_console_canvas((w, h), theme)
    out_rgb = base_1x.copy()

    left_w = max(0, vx)
    right_w = max(0, w - (vx + vw))
    top_h = max(0, vy)
    bot_h = max(0, h - (vy + vh))

    def _bezel_px(side_w: int) -> int:
        if side_w <= 50:
            return 7      # 40px LCD -> 7px dark TV bezel lip + 33px hardware bezel!
        if side_w <= 130:
            return 16     # 120px pico8 LCD -> fits subtle vertical name legibly
        if side_w <= 200:
            return 24     # 160px HDMI / 180px vertical LCD -> fits subtle vertical name cleanly
        return min(30, max(24, int(side_w * 0.085)))

    for side_name, offset_x, sw in (("left", 0, left_w), ("right", vx + vw, right_w)):
        if sw <= 0:
            continue
        bz = _bezel_px(sw)
        crop = base_1x.crop((offset_x, 0, offset_x + sw, h))
        side_2x = crop.resize((sw * 2, h * 2), Image.Resampling.BILINEAR)
        draw = ImageDraw.Draw(side_2x, "RGBA")
        w2, h2 = float(sw * 2), float(h * 2)
        bz2 = float(bz * 2)
        is_narrow = (sw < 85)

        if side_name == "left":
            sx0, sx1 = 2.0, w2 - bz2 - 4.0
        else:
            sx0, sx1 = bz2 + 4.0, w2 - 2.0

        # 1. Draw bespoke console hardware artwork cleanly inside the side panel.
        if sx1 > sx0 + 8.0:
            _draw_console_side(canon, side_2x, draw, side_name, sx0, sx1, w2, h2, bz2, is_narrow, theme)
            _draw_console_emblem(canon, side_2x, side_name, sx0, sx1, h2, is_narrow)

        # 2. Draw dark inner TV/CRT/monitor bezel lip LAST so no hardware detail ever bleeds onto the bezel!
        _draw_console_tv_bezel(draw, w2, h2, bz2, theme.bezel, theme.shell, side_name, bezel_kind=theme.bezel_kind)

        # 3. Subtle vertical console name along the right dark inner bezel lip (HDMI & wide legible LCD).
        if side_name == "right" and bz >= 16:
            _draw_console_bezel_name(canon, side_2x, bz2, h2)

        out_rgb.paste(side_2x.resize((sw, h), Image.Resampling.LANCZOS), (offset_x, 0))

    # Handle any optional letterboxed top/bottom strips gracefully if ever requested.
    if top_h > 0:
        spec_fb = STYLES.get(canon, STYLES["generic"])
        out_rgb.paste(_render_horizontal_strip(base_1x, spec_fb, w, top_h, "top", 0), (0, 0))
    if bot_h > 0:
        spec_fb = STYLES.get(canon, STYLES["generic"])
        out_rgb.paste(_render_horizontal_strip(base_1x, spec_fb, w, bot_h, "bottom", vy + vh), (0, vy + vh))

    img = out_rgb.convert("RGBA")

    # Hard guarantee: every pixel inside [vx, vy, vx + vw, vy + vh) has alpha == 0.
    cl_x0, cl_y0 = max(0, vx), max(0, vy)
    cl_x1, cl_y1 = min(w, vx + vw), min(h, vy + vh)
    if cl_x1 > cl_x0 and cl_y1 > cl_y0:
        img.paste(Image.new("RGBA", (cl_x1 - cl_x0, cl_y1 - cl_y0), (0, 0, 0, 0)), (cl_x0, cl_y0))

    return img


# --- Public API ---

def render(style: str, canvas: Tuple[int, int], vp: Tuple[int, int, int, int]) -> Image.Image:
    """Render an RGBA overlay image of size ``canvas`` with ``vp`` fully transparent."""
    w, h = canvas
    vx, vy, vw, vh = vp

    # Full-canvas viewport -> return a completely transparent RGBA PNG.
    if vx <= 0 and vy <= 0 and vw >= w and vh >= h:
        return Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Dedicated real-device screen-lens surround renderer for all handheld consoles.
    if style in HANDHELD_SPECS:
        return _render_handheld(style, canvas, vp)

    # Dedicated hardware-themed console/computer/monitor/arcade bezel renderer.
    return _render_console_bezel(style, canvas, vp)


def _cfg_text(png_name: str) -> str:
    return (
        "overlays = 1\n"
        f"overlay0_overlay = {png_name}\n"
        "overlay0_full_screen = true\n"
        "overlay0_descs = 0\n"
    )


def _distinct_styles() -> List[Tuple[str, Profile]]:
    """Return ordered list of distinct (style, representative Profile) from PROFILES."""
    seen: Dict[str, Profile] = {}
    for prof in PROFILES.values():
        if prof.style not in seen:
            seen[prof.style] = prof
    return list(seen.items())


def _make_screen_backdrop(size: Tuple[int, int]) -> Image.Image:
    """Create a subtle dark CRT/LCD mockup backdrop for contact sheet previews."""
    tw, th = size
    bg = Image.new("RGBA", (tw, th), (24, 30, 42, 255))
    draw = ImageDraw.Draw(bg)
    # Faint screen grid so transparent viewports & bezel edges read clearly.
    for y in range(0, th, 4):
        draw.line([(0, y), (tw, y)], fill=(18, 22, 32, 255), width=1)
    for x in range(0, tw, 16):
        draw.line([(x, 0), (x, th)], fill=(28, 36, 50, 140), width=1)
    return bg


def _build_contact_sheet(
    items: Sequence[Tuple[str, Image.Image]],
    thumb_size: Tuple[int, int],
    cols: int = 6,
) -> Image.Image:
    tw, th = thumb_size
    pad = 16
    label_h = 22
    rows = max(1, math.ceil(len(items) / cols))
    sheet_w = pad + cols * (tw + pad)
    sheet_h = pad + rows * (th + label_h + pad)

    sheet = Image.new("RGB", (sheet_w, sheet_h), (20, 22, 28))
    draw = ImageDraw.Draw(sheet)
    backdrop = _make_screen_backdrop(thumb_size)

    try:
        font = ImageFont.load_default(size=13)
    except TypeError:
        font = ImageFont.load_default()

    for idx, (style_name, overlay_img) in enumerate(items):
        row, col = divmod(idx, cols)
        x = pad + col * (tw + pad)
        y = pad + row * (th + label_h + pad)

        thumb = overlay_img.resize((tw, th), Image.Resampling.LANCZOS)
        cell = backdrop.copy()
        cell.alpha_composite(thumb)
        sheet.paste(cell.convert("RGB"), (x, y))

        draw.rectangle([x - 1, y - 1, x + tw, y + th], outline=(62, 68, 82), width=1)
        draw.text((x + 4, y + th + 4), style_name, fill=(214, 220, 232), font=font)

    return sheet


def main(out_dir: Union[str, Path] = "build") -> None:
    """Generate overlays, RetroArch .cfg files, and preview contact sheets."""
    root = Path(out_dir)
    overlays_root = root / "overlays" / "SPKit"
    preview_root = root / "preview"
    preview_root.mkdir(parents=True, exist_ok=True)

    styles = _distinct_styles()
    previews: Dict[str, List[Tuple[str, Image.Image]]] = {name: [] for name in CANVASES}

    for style_name, prof in styles:
        style_dir = overlays_root / style_name
        style_dir.mkdir(parents=True, exist_ok=True)

        for canvas_name, canvas_size in CANVASES.items():
            vp = viewport(prof, canvas_size[0], canvas_size[1])
            img = render(style_name, canvas_size, vp)

            png_name = f"{canvas_name}.png"
            png_path = style_dir / png_name
            cfg_path = style_dir / f"{canvas_name}.cfg"

            img.save(png_path, format="PNG", optimize=True)
            with cfg_path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(_cfg_text(png_name))

            previews[canvas_name].append((style_name, img))

        name576, size576 = PICKLES_576
        img = render(style_name, size576, pickles_viewport(prof, *size576))
        img.save(style_dir / f"{name576}.png", format="PNG", optimize=True)

    lcd_sheet = _build_contact_sheet(previews["lcd"], thumb_size=(240, 160), cols=6)
    lcd_sheet.save(preview_root / "all_lcd.png", format="PNG", optimize=True)

    hdmi_sheet = _build_contact_sheet(previews["hdmi"], thumb_size=(256, 144), cols=6)
    hdmi_sheet.save(preview_root / "all_hdmi.png", format="PNG", optimize=True)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "build"
    main(target)
