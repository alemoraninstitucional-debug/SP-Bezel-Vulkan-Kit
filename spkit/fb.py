"""Linux framebuffer renderer and evdev input reader for muOS SP Kit.

Compatible with Python 3.8+ using stdlib only (runs on RG34XXSP device).
"""

from array import array
from collections import deque
import glob
import mmap
import os
import select
import struct
from typing import Deque, Dict, List, Optional, Sequence, Tuple
import unicodedata

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows host
    fcntl = None  # type: ignore

RGB = Tuple[int, int, int]

# Linux input event types and codes (linux/input-event-codes.h)
EV_KEY = 0x01
EV_ABS = 0x03

KEY_ESC = 1
KEY_BACKSPACE = 14
KEY_ENTER = 28
KEY_SPACE = 57
KEY_KPENTER = 96
KEY_UP = 103
KEY_DOWN = 108

BTN_SOUTH = 304  # A / south
BTN_EAST = 305   # B / east
BTN_NORTH = 307  # X / north (alt B)
BTN_WEST = 308   # Y / west (alt A)
BTN_DPAD_UP = 544
BTN_DPAD_DOWN = 545

ABS_Y = 0x01
ABS_HAT0Y = 0x11

ABS_Y_DEADZONE = 1000

# Linux fbdev / evdev ioctl constants
_FBIOGET_VSCREENINFO = 0x4600
# EVIOCGABS(abs) = _IOR('E', 0x40 + abs, struct input_absinfo [24 bytes])
_EVIOCGABS_BASE = 0x80184540

# struct input_event { struct timeval time; __u16 type; __u16 code; __s32 value; }
# Uses native C long for timeval fields: 24 bytes on 64-bit, 16 bytes on 32-bit.
EVENT_FORMAT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)

DEFAULT_FB_PATH = "/dev/fb0"
DEFAULT_SYSFS_DIR = "/sys/class/graphics/fb0"
DEFAULT_WIDTH = 720
DEFAULT_HEIGHT = 480
DEFAULT_BPP = 32

# Public-domain 8x8 monochrome bitmap font (MSB = leftmost pixel).
# Covers ASCII 32..126 plus Spanish accented vowels, n-tilde, diaeresis, and inverted !/?.
FONT_8X8: Dict[str, Tuple[int, ...]] = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "!": (0x30, 0x30, 0x30, 0x30, 0x30, 0x00, 0x30, 0x00),
    '"': (0x6C, 0x6C, 0x48, 0x00, 0x00, 0x00, 0x00, 0x00),
    "#": (0x6C, 0x6C, 0xFE, 0x6C, 0xFE, 0x6C, 0x6C, 0x00),
    "$": (0x18, 0x7E, 0xC0, 0x7C, 0x06, 0xFC, 0x18, 0x00),
    "%": (0x00, 0xC6, 0xCC, 0x18, 0x30, 0x66, 0xC6, 0x00),
    "&": (0x38, 0x6C, 0x38, 0x76, 0xDC, 0xCC, 0x76, 0x00),
    "'": (0x30, 0x30, 0x60, 0x00, 0x00, 0x00, 0x00, 0x00),
    "(": (0x18, 0x30, 0x60, 0x60, 0x60, 0x30, 0x18, 0x00),
    ")": (0x60, 0x30, 0x18, 0x18, 0x18, 0x30, 0x60, 0x00),
    "*": (0x00, 0x66, 0x3C, 0xFF, 0x3C, 0x66, 0x00, 0x00),
    "+": (0x00, 0x18, 0x18, 0x7E, 0x18, 0x18, 0x00, 0x00),
    ",": (0x00, 0x00, 0x00, 0x00, 0x00, 0x30, 0x30, 0x60),
    "-": (0x00, 0x00, 0x00, 0x7E, 0x00, 0x00, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x30, 0x30, 0x00),
    "/": (0x06, 0x0C, 0x18, 0x30, 0x60, 0xC0, 0x80, 0x00),
    "0": (0x7C, 0xC6, 0xCE, 0xDE, 0xF6, 0xE6, 0x7C, 0x00),
    "1": (0x30, 0x70, 0x30, 0x30, 0x30, 0x30, 0xFC, 0x00),
    "2": (0x7C, 0xC6, 0x06, 0x3C, 0x60, 0xC0, 0xFE, 0x00),
    "3": (0x7C, 0xC6, 0x06, 0x3C, 0x06, 0xC6, 0x7C, 0x00),
    "4": (0x1C, 0x3C, 0x6C, 0xCC, 0xFE, 0x0C, 0x0C, 0x00),
    "5": (0xFE, 0xC0, 0xFC, 0x06, 0x06, 0xC6, 0x7C, 0x00),
    "6": (0x3C, 0x60, 0xC0, 0xFC, 0xC6, 0xC6, 0x7C, 0x00),
    "7": (0xFE, 0xC6, 0x0C, 0x18, 0x30, 0x30, 0x30, 0x00),
    "8": (0x7C, 0xC6, 0xC6, 0x7C, 0xC6, 0xC6, 0x7C, 0x00),
    "9": (0x7C, 0xC6, 0xC6, 0x7E, 0x06, 0x0C, 0x78, 0x00),
    ":": (0x00, 0x30, 0x30, 0x00, 0x00, 0x30, 0x30, 0x00),
    ";": (0x00, 0x30, 0x30, 0x00, 0x00, 0x30, 0x30, 0x60),
    "<": (0x18, 0x30, 0x60, 0xC0, 0x60, 0x30, 0x18, 0x00),
    "=": (0x00, 0x00, 0x7E, 0x00, 0x7E, 0x00, 0x00, 0x00),
    ">": (0x60, 0x30, 0x18, 0x0C, 0x18, 0x30, 0x60, 0x00),
    "?": (0x7C, 0xC6, 0x0C, 0x18, 0x18, 0x00, 0x18, 0x00),
    "@": (0x7C, 0xC6, 0xDE, 0xDE, 0xDC, 0xC0, 0x7C, 0x00),
    "A": (0x38, 0x6C, 0xC6, 0xC6, 0xFE, 0xC6, 0xC6, 0x00),
    "B": (0xFC, 0xC6, 0xC6, 0xFC, 0xC6, 0xC6, 0xFC, 0x00),
    "C": (0x7C, 0xC6, 0xC0, 0xC0, 0xC0, 0xC6, 0x7C, 0x00),
    "D": (0xF8, 0xCC, 0xC6, 0xC6, 0xC6, 0xCC, 0xF8, 0x00),
    "E": (0xFE, 0xC0, 0xC0, 0xF8, 0xC0, 0xC0, 0xFE, 0x00),
    "F": (0xFE, 0xC0, 0xC0, 0xF8, 0xC0, 0xC0, 0xC0, 0x00),
    "G": (0x7C, 0xC6, 0xC0, 0xCE, 0xC6, 0xC6, 0x7E, 0x00),
    "H": (0xC6, 0xC6, 0xC6, 0xFE, 0xC6, 0xC6, 0xC6, 0x00),
    "I": (0x7E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00),
    "J": (0x1E, 0x0C, 0x0C, 0x0C, 0xCC, 0xCC, 0x78, 0x00),
    "K": (0xC6, 0xCC, 0xD8, 0xF0, 0xD8, 0xCC, 0xC6, 0x00),
    "L": (0xC0, 0xC0, 0xC0, 0xC0, 0xC0, 0xC0, 0xFE, 0x00),
    "M": (0xC6, 0xEE, 0xFE, 0xD6, 0xC6, 0xC6, 0xC6, 0x00),
    "N": (0xC6, 0xE6, 0xF6, 0xDE, 0xCE, 0xC6, 0xC6, 0x00),
    "O": (0x7C, 0xC6, 0xC6, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),
    "P": (0xFC, 0xC6, 0xC6, 0xFC, 0xC0, 0xC0, 0xC0, 0x00),
    "Q": (0x7C, 0xC6, 0xC6, 0xC6, 0xD6, 0xCC, 0x76, 0x00),
    "R": (0xFC, 0xC6, 0xC6, 0xFC, 0xD8, 0xCC, 0xC6, 0x00),
    "S": (0x7C, 0xC6, 0xC0, 0x7C, 0x06, 0xC6, 0x7C, 0x00),
    "T": (0xFE, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00),
    "U": (0xC6, 0xC6, 0xC6, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),
    "V": (0xC6, 0xC6, 0xC6, 0xC6, 0x6C, 0x38, 0x10, 0x00),
    "W": (0xC6, 0xC6, 0xC6, 0xD6, 0xFE, 0xEE, 0xC6, 0x00),
    "X": (0xC6, 0x6C, 0x38, 0x38, 0x6C, 0xC6, 0xC6, 0x00),
    "Y": (0xC6, 0xC6, 0x6C, 0x38, 0x18, 0x18, 0x18, 0x00),
    "Z": (0xFE, 0x06, 0x0C, 0x18, 0x30, 0x60, 0xFE, 0x00),
    "[": (0x78, 0x60, 0x60, 0x60, 0x60, 0x60, 0x78, 0x00),
    "\\": (0xC0, 0x60, 0x30, 0x18, 0x0C, 0x06, 0x02, 0x00),
    "]": (0x78, 0x18, 0x18, 0x18, 0x18, 0x18, 0x78, 0x00),
    "^": (0x10, 0x38, 0x6C, 0xC6, 0x00, 0x00, 0x00, 0x00),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF),
    "`": (0x30, 0x30, 0x18, 0x00, 0x00, 0x00, 0x00, 0x00),
    "a": (0x00, 0x00, 0x78, 0x0C, 0x7C, 0xCC, 0x76, 0x00),
    "b": (0xC0, 0xC0, 0xDC, 0xE6, 0xC6, 0xC6, 0xFC, 0x00),
    "c": (0x00, 0x00, 0x7C, 0xC6, 0xC0, 0xC6, 0x7C, 0x00),
    "d": (0x06, 0x06, 0x76, 0xCE, 0xC6, 0xC6, 0x7E, 0x00),
    "e": (0x00, 0x00, 0x7C, 0xC6, 0xFE, 0xC0, 0x7C, 0x00),
    "f": (0x1C, 0x30, 0x7C, 0x30, 0x30, 0x30, 0x30, 0x00),
    "g": (0x00, 0x00, 0x76, 0xCE, 0xC6, 0x7E, 0x06, 0x7C),
    "h": (0xC0, 0xC0, 0xDC, 0xE6, 0xC6, 0xC6, 0xC6, 0x00),
    "i": (0x18, 0x00, 0x38, 0x18, 0x18, 0x18, 0x7E, 0x00),
    "j": (0x0C, 0x00, 0x1C, 0x0C, 0x0C, 0xCC, 0xCC, 0x78),
    "k": (0xC0, 0xC0, 0xCC, 0xD8, 0xF0, 0xD8, 0xCC, 0x00),
    "l": (0x38, 0x18, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00),
    "m": (0x00, 0x00, 0xEC, 0xFE, 0xD6, 0xC6, 0xC6, 0x00),
    "n": (0x00, 0x00, 0xDC, 0xE6, 0xC6, 0xC6, 0xC6, 0x00),
    "o": (0x00, 0x00, 0x7C, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),
    "p": (0x00, 0x00, 0xFC, 0xC6, 0xC6, 0xFC, 0xC0, 0xC0),
    "q": (0x00, 0x00, 0x76, 0xCE, 0xC6, 0x7E, 0x06, 0x06),
    "r": (0x00, 0x00, 0xDC, 0xE6, 0xC0, 0xC0, 0xC0, 0x00),
    "s": (0x00, 0x00, 0x7E, 0xC0, 0x7C, 0x06, 0xFC, 0x00),
    "t": (0x30, 0x30, 0x7C, 0x30, 0x30, 0x36, 0x1C, 0x00),
    "u": (0x00, 0x00, 0xC6, 0xC6, 0xC6, 0xCE, 0x76, 0x00),
    "v": (0x00, 0x00, 0xC6, 0xC6, 0x6C, 0x38, 0x10, 0x00),
    "w": (0x00, 0x00, 0xC6, 0xC6, 0xD6, 0xFE, 0x6C, 0x00),
    "x": (0x00, 0x00, 0xC6, 0x6C, 0x38, 0x6C, 0xC6, 0x00),
    "y": (0x00, 0x00, 0xC6, 0xC6, 0xC6, 0x7E, 0x06, 0x7C),
    "z": (0x00, 0x00, 0xFE, 0x0C, 0x38, 0x60, 0xFE, 0x00),
    "{": (0x1C, 0x30, 0x30, 0xE0, 0x30, 0x30, 0x1C, 0x00),
    "|": (0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00),
    "}": (0x70, 0x18, 0x18, 0x0E, 0x18, 0x18, 0x70, 0x00),
    "~": (0x76, 0xDC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    # Spanish characters
    "\u00e1": (0x18, 0x30, 0x78, 0x0C, 0x7C, 0xCC, 0x76, 0x00),  # a acute
    "\u00e9": (0x18, 0x30, 0x7C, 0xC6, 0xFE, 0xC0, 0x7C, 0x00),  # e acute
    "\u00ed": (0x18, 0x30, 0x38, 0x18, 0x18, 0x18, 0x7E, 0x00),  # i acute
    "\u00f3": (0x18, 0x30, 0x7C, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),  # o acute
    "\u00fa": (0x18, 0x30, 0xC6, 0xC6, 0xC6, 0xCE, 0x76, 0x00),  # u acute
    "\u00fc": (0x66, 0x00, 0xC6, 0xC6, 0xC6, 0xCE, 0x76, 0x00),  # u diaeresis
    "\u00f1": (0x76, 0x00, 0xDC, 0xE6, 0xC6, 0xC6, 0xC6, 0x00),  # n tilde
    "\u00c1": (0x18, 0x30, 0x38, 0x6C, 0xC6, 0xFE, 0xC6, 0x00),  # A acute
    "\u00c9": (0x18, 0x30, 0xFE, 0xC0, 0xF8, 0xC0, 0xFE, 0x00),  # E acute
    "\u00cd": (0x18, 0x30, 0x7E, 0x18, 0x18, 0x18, 0x7E, 0x00),  # I acute
    "\u00d3": (0x18, 0x30, 0x7C, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),  # O acute
    "\u00da": (0x18, 0x30, 0xC6, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),  # U acute
    "\u00dc": (0x66, 0x00, 0xC6, 0xC6, 0xC6, 0xC6, 0x7C, 0x00),  # U diaeresis
    "\u00d1": (0x76, 0x00, 0xC6, 0xE6, 0xF6, 0xDE, 0xCE, 0x00),  # N tilde
    "\u00bf": (0x30, 0x00, 0x30, 0x60, 0xC6, 0xC6, 0x7C, 0x00),  # inverted ?
    "\u00a1": (0x30, 0x00, 0x30, 0x30, 0x30, 0x30, 0x30, 0x00),  # inverted !
}


def _glyph_for(ch: str) -> Tuple[int, ...]:
    glyph = FONT_8X8.get(ch)
    if glyph is not None:
        return glyph
    decomposed = unicodedata.normalize("NFKD", ch)
    for part in decomposed:
        if part in FONT_8X8:
            return FONT_8X8[part]
    return FONT_8X8["?"]


def _read_sysfs_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return None


def read_fb_geometry(
    sysfs_dir: str = DEFAULT_SYSFS_DIR,
) -> Tuple[int, int, int, int]:
    """Read (width, height, bpp, stride) from fb0 sysfs with 720x480x32 fallback."""
    width = DEFAULT_WIDTH
    height = DEFAULT_HEIGHT
    bpp = DEFAULT_BPP

    vsize = _read_sysfs_text(os.path.join(sysfs_dir, "virtual_size"))
    if vsize and "," in vsize:
        parts = vsize.split(",", 1)
        try:
            vw = int(parts[0].strip())
            vh = int(parts[1].strip())
            if vw > 0 and vh > 0:
                width = vw
                height = vh
        except ValueError:
            pass

    bpp_txt = _read_sysfs_text(os.path.join(sysfs_dir, "bits_per_pixel"))
    if bpp_txt:
        try:
            parsed_bpp = int(bpp_txt)
            if parsed_bpp in (16, 24, 32):
                bpp = parsed_bpp
        except ValueError:
            pass

    stride = width * (bpp // 8)
    stride_txt = _read_sysfs_text(os.path.join(sysfs_dir, "stride"))
    if stride_txt:
        try:
            parsed_stride = int(stride_txt)
            if parsed_stride >= width * (bpp // 8):
                stride = parsed_stride
        except ValueError:
            pass

    return width, height, bpp, stride


class Screen:
    """Framebuffer canvas backed by a bytearray and blitted to /dev/fb0."""

    def __init__(
        self,
        fb_path: Optional[str] = DEFAULT_FB_PATH,
        sysfs_dir: str = DEFAULT_SYSFS_DIR,
    ) -> None:
        self.fb_path = fb_path
        self.sysfs_dir = sysfs_dir

        width, height, bpp, stride = read_fb_geometry(sysfs_dir)
        self.width: int = width
        self.height: int = height
        self.virtual_height: int = height
        self.yoffset: int = 0
        self.bpp: int = bpp
        self.stride: int = stride
        self.red_offset: int = 16
        self.green_offset: int = 8
        self.blue_offset: int = 0

        self._fd: Optional[int] = None
        self._mm: Optional[mmap.mmap] = None

        if fb_path is not None:
            self._open_fb(fb_path)

        self.bytes_per_pixel: int = max(2, self.bpp // 8)
        # RG28XX: the panel is mounted on its side. Draw upright and turn it a quarter to the left in blit()
        self.panel_stride: int = self.stride
        self.turned: bool = self.width < self.height and self.bytes_per_pixel in (2, 4)
        if self.turned:
            self.width, self.height = self.height, self.width
            self.stride = self.width * self.bytes_per_pixel
        if self.stride < self.width * self.bytes_per_pixel:
            self.stride = self.width * self.bytes_per_pixel
        self.buf: bytearray = bytearray(self.stride * self.height)

    def _open_fb(self, fb_path: str) -> None:
        flags = os.O_RDWR
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
        self._fd = os.open(fb_path, flags)
        self._query_vscreeninfo()

        total_rows = max(self.virtual_height, self.yoffset + self.height)
        map_size = self.stride * total_rows
        if map_size > 0:
            try:
                if hasattr(mmap, "PROT_WRITE") and hasattr(mmap, "MAP_SHARED"):
                    self._mm = mmap.mmap(
                        self._fd,
                        map_size,
                        mmap.MAP_SHARED,
                        mmap.PROT_WRITE | mmap.PROT_READ,
                    )
                else:
                    self._mm = mmap.mmap(self._fd, map_size)
            except (OSError, ValueError):
                self._mm = None

    def _query_vscreeninfo(self) -> None:
        if self._fd is None or fcntl is None:
            return
        try:
            buf = bytearray(160)
            fcntl.ioctl(self._fd, _FBIOGET_VSCREENINFO, buf, True)
            xres, yres, xres_v, yres_v, _xoff, yoff, bpp, _gray = struct.unpack_from(
                "<8I", buf, 0
            )
            r_off, _r_len, _r_msb = struct.unpack_from("<3I", buf, 32)
            g_off, _g_len, _g_msb = struct.unpack_from("<3I", buf, 44)
            b_off, _b_len, _b_msb = struct.unpack_from("<3I", buf, 56)
            if xres > 0 and yres > 0:
                self.width = xres
                self.height = yres
            if yres_v >= self.height:
                self.virtual_height = yres_v
            if bpp in (16, 24, 32):
                self.bpp = bpp
                min_stride = max(self.width, xres_v) * (bpp // 8)
                if self.stride < min_stride:
                    self.stride = min_stride
            if 0 <= yoff and yoff + self.height <= max(self.virtual_height, yoff + self.height):
                self.yoffset = yoff
            if bpp == 32 and {r_off, g_off, b_off}.issubset({0, 8, 16, 24}):
                self.red_offset = r_off
                self.green_offset = g_off
                self.blue_offset = b_off
        except OSError:
            pass

    def _pack_pixel(self, color: RGB) -> bytes:
        r, g, b = color
        if self.bpp == 32:
            px = [0, 0, 0, 255]
            px[self.red_offset // 8] = r & 0xFF
            px[self.green_offset // 8] = g & 0xFF
            px[self.blue_offset // 8] = b & 0xFF
            return bytes(px)
        if self.bpp == 24:
            return bytes((b & 0xFF, g & 0xFF, r & 0xFF))
        # 16-bit RGB565 little-endian
        val = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | ((b & 0xF8) >> 3)
        return struct.pack("<H", val)

    def clear(self, color: RGB) -> None:
        self.fill_rect(0, 0, self.width, self.height, color)

    def fill_rect(self, x: int, y: int, w: int, h: int, color: RGB) -> None:
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.width, int(x + w))
        y1 = min(self.height, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        bpp = self.bytes_per_pixel
        row_bytes = self._pack_pixel(color) * (x1 - x0)
        row_len = len(row_bytes)
        stride = self.stride
        x_off = x0 * bpp
        buf = self.buf
        for row in range(y0, y1):
            start = row * stride + x_off
            buf[start : start + row_len] = row_bytes

    def draw_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        color: RGB,
        thickness: int = 1,
    ) -> None:
        if w <= 0 or h <= 0 or thickness <= 0:
            return
        t = min(thickness, w, h)
        self.fill_rect(x, y, w, t, color)
        self.fill_rect(x, y + h - t, w, t, color)
        self.fill_rect(x, y + t, t, max(0, h - 2 * t), color)
        self.fill_rect(x + w - t, y + t, t, max(0, h - 2 * t), color)

    def measure_text(self, text: str, scale: int = 2) -> Tuple[int, int]:
        s = max(1, int(scale))
        return len(text) * 8 * s, 8 * s

    def draw_text(
        self,
        x: int,
        y: int,
        text: str,
        color: RGB,
        scale: int = 2,
        bg: Optional[RGB] = None,
    ) -> None:
        s = max(1, int(scale))
        step = 8 * s
        if bg is not None and text:
            self.fill_rect(x, y, len(text) * step, step, bg)

        bpp = self.bytes_per_pixel
        stride = self.stride
        width = self.width
        height = self.height
        buf = self.buf
        px_block = self._pack_pixel(color) * s
        block_len = len(px_block)

        cx = int(x)
        cy = int(y)
        for ch in text:
            if cx >= width:
                break
            if cx + step > 0:
                glyph = _glyph_for(ch)
                for row_idx, bits in enumerate(glyph):
                    if not bits:
                        continue
                    py0 = cy + row_idx * s
                    if py0 >= height or py0 + s <= 0:
                        continue
                    for col_idx in range(8):
                        if bits & (0x80 >> col_idx):
                            px0 = cx + col_idx * s
                            if px0 >= width or px0 + s <= 0:
                                continue
                            # Fast path when pixel block is fully inside horizontal bounds
                            if px0 >= 0 and px0 + s <= width:
                                x_off = px0 * bpp
                                y_start = max(0, py0)
                                y_end = min(height, py0 + s)
                                for py in range(y_start, y_end):
                                    pos = py * stride + x_off
                                    buf[pos : pos + block_len] = px_block
                            else:
                                self.fill_rect(px0, py0, s, s, color)
            cx += step

    def draw_text_centered(
        self,
        y: int,
        text: str,
        color: RGB,
        scale: int = 2,
    ) -> None:
        tw, _ = self.measure_text(text, scale=scale)
        x = (self.width - tw) // 2
        self.draw_text(x, y, text, color, scale=scale)

    def draw_wrapped_text(
        self,
        x: int,
        y: int,
        max_w: int,
        text: str,
        color: RGB,
        scale: int = 2,
        line_gap: int = 6,
    ) -> int:
        s = max(1, int(scale))
        char_w = 8 * s
        max_chars = max(1, max_w // char_w)
        lines: List[str] = []
        for raw_para in text.splitlines() or [""]:
            if not raw_para.strip():
                lines.append("")
                continue
            words = raw_para.split(" ")
            current = ""
            for word in words:
                if not current:
                    if len(word) <= max_chars:
                        current = word
                    else:
                        while len(word) > max_chars:
                            lines.append(word[:max_chars])
                            word = word[max_chars:]
                        current = word
                elif len(current) + 1 + len(word) <= max_chars:
                    current = current + " " + word
                else:
                    lines.append(current)
                    if len(word) <= max_chars:
                        current = word
                    else:
                        while len(word) > max_chars:
                            lines.append(word[:max_chars])
                            word = word[max_chars:]
                        current = word
            if current:
                lines.append(current)

        cur_y = int(y)
        line_h = 8 * s + line_gap
        for line in lines:
            if line:
                self.draw_text(x, cur_y, line, color, scale=s)
            cur_y += line_h
        return cur_y

    def _panel_picture(self) -> bytearray:
        if not self.turned:
            return self.buf
        src = array("I" if self.bytes_per_pixel == 4 else "H", self.buf)
        out = bytearray(self.panel_stride * self.width)
        row = self.height * self.bytes_per_pixel
        for y in range(self.width):
            start = y * self.panel_stride
            out[start : start + row] = src[self.width - 1 - y :: self.width].tobytes()
        return out

    def blit(self) -> None:
        picture = self._panel_picture()
        offset = self.yoffset * self.panel_stride
        if self._mm is not None:
            end = offset + len(picture)
            if end <= len(self._mm):
                self._mm[offset:end] = picture
            else:
                self._mm[0 : min(len(self._mm), len(picture))] = picture[
                    : min(len(self._mm), len(picture))
                ]
        elif self._fd is not None:
            os.lseek(self._fd, offset, os.SEEK_SET)
            os.write(self._fd, picture)

    def present(self) -> None:
        self.blit()

    def close(self) -> None:
        if self._mm is not None:
            try:
                self._mm.close()
            except OSError:
                pass
            self._mm = None
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def __enter__(self) -> "Screen":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()


def map_event(ev_type: int, code: int, value: int) -> Optional[str]:
    """Map a single Linux input_event (type, code, value) to a UI action.

    Returns one of ``"up"``, ``"down"``, ``"a"``, ``"b"``, or ``None``.
    """
    if ev_type == EV_KEY:
        if value not in (1, 2):
            return None
        if code in (KEY_UP, BTN_DPAD_UP):
            return "up"
        if code in (KEY_DOWN, BTN_DPAD_DOWN):
            return "down"
        if value != 1:
            return None
        if code in (BTN_SOUTH, BTN_WEST, KEY_ENTER, KEY_KPENTER, KEY_SPACE):
            return "a"
        if code in (BTN_EAST, BTN_NORTH, KEY_ESC, KEY_BACKSPACE):
            return "b"
        return None

    if ev_type == EV_ABS:
        if code == ABS_HAT0Y:
            if value < 0:
                return "up"
            if value > 0:
                return "down"
            return None
        if code == ABS_Y:
            if value <= -ABS_Y_DEADZONE:
                return "up"
            if value >= ABS_Y_DEADZONE:
                return "down"
            return None

    return None


class InputReader:
    """Non-blocking reader across all /dev/input/event* devices using select."""

    def __init__(self, device_glob: str = "/dev/input/event*") -> None:
        self.device_glob = device_glob
        self._fds: List[int] = []
        self._abs_y_info: Dict[int, Tuple[int, int]] = {}
        self._abs_y_state: Dict[int, Optional[str]] = {}
        self._pending: Deque[str] = deque()
        self._open_devices()

    def _open_devices(self) -> None:
        flags = os.O_RDONLY
        if hasattr(os, "O_NONBLOCK"):
            flags |= os.O_NONBLOCK
        for path in sorted(glob.glob(self.device_glob)):
            try:
                fd = os.open(path, flags)
            except OSError:
                continue
            self._fds.append(fd)
            self._query_abs_y(fd)

    def _query_abs_y(self, fd: int) -> None:
        if fcntl is None:
            return
        try:
            buf = bytearray(24)
            fcntl.ioctl(fd, _EVIOCGABS_BASE + ABS_Y, buf, True)
            _val, minimum, maximum, _fuzz, _flat, _res = struct.unpack("<6i", buf)
            if maximum > minimum:
                self._abs_y_info[fd] = (minimum, maximum)
        except OSError:
            pass

    def _normalize_abs_y(self, fd: int, raw_value: int) -> int:
        info = self._abs_y_info.get(fd)
        if info is None:
            return raw_value
        minimum, maximum = info
        center = (minimum + maximum) / 2.0
        half_span = (maximum - minimum) / 2.0
        if half_span <= 0:
            return raw_value
        return int(((raw_value - center) / half_span) * 32767.0)

    def _process_fd(self, fd: int) -> bool:
        """Read available events from fd. Returns False if fd died."""
        try:
            data = os.read(fd, EVENT_SIZE * 32)
        except BlockingIOError:
            return True
        except OSError:
            return False

        if not data:
            return True

        n_events = len(data) // EVENT_SIZE
        for i in range(n_events):
            offset = i * EVENT_SIZE
            _sec, _usec, ev_type, code, value = struct.unpack_from(
                EVENT_FORMAT, data, offset
            )
            if ev_type == EV_ABS and code == ABS_Y:
                norm_val = self._normalize_abs_y(fd, value)
                # Use a ~40% stick tilt threshold when normalized to [-32767, 32767]
                if fd in self._abs_y_info:
                    if abs(norm_val) < 13000:
                        norm_val = 0
                action = map_event(ev_type, code, norm_val)
                prev = self._abs_y_state.get(fd)
                self._abs_y_state[fd] = action
                if action is not None and action != prev:
                    self._pending.append(action)
                continue

            action = map_event(ev_type, code, value)
            if action is not None:
                self._pending.append(action)
        return True

    def drain(self) -> None:
        """Discard any already-queued input events."""
        self._pending.clear()
        if not self._fds:
            return
        while True:
            try:
                readable, _, _ = select.select(self._fds, [], [], 0.0)
            except (OSError, ValueError):
                break
            if not readable:
                break
            dead: List[int] = []
            for fd in readable:
                if not self._process_fd(fd):
                    dead.append(fd)
            for fd in dead:
                self._remove_fd(fd)
            self._pending.clear()

    def read_action(self, timeout: float = 0.05) -> Optional[str]:
        if self._pending:
            return self._pending.popleft()
        if not self._fds:
            return None
        try:
            readable, _, _ = select.select(self._fds, [], [], timeout)
        except (OSError, ValueError):
            return None
        dead: List[int] = []
        for fd in readable:
            if not self._process_fd(fd):
                dead.append(fd)
        for fd in dead:
            self._remove_fd(fd)
        if self._pending:
            return self._pending.popleft()
        return None

    def _remove_fd(self, fd: int) -> None:
        if fd in self._fds:
            self._fds.remove(fd)
        self._abs_y_info.pop(fd, None)
        self._abs_y_state.pop(fd, None)
        try:
            os.close(fd)
        except OSError:
            pass

    def close(self) -> None:
        for fd in list(self._fds):
            self._remove_fd(fd)

    def __enter__(self) -> "InputReader":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
