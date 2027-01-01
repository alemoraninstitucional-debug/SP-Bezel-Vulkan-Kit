"""On-device framebuffer UI for muOS SP Kit (RG34XXSP).

Compatible with Python 3.8+ using stdlib only.
"""

import datetime
import os
from pathlib import Path
import sys
import time
import traceback
from typing import List, Optional, Sequence, Tuple, Union

from spkit import VERSION, update
from spkit.fb import InputReader, RGB, Screen
from spkit.folders import (
    DEFAULT_ROM_MOUNT_FILE,
    AssignResult,
    auto_assign_cores,
    create_rom_folders,
    load_systems,
    pick_roms_root,
    rom_mount_candidates,
)
from spkit.patch import (
    Paths,
    Result,
    STATUS_FILES_MISSING,
    STATUS_HOOK_MISSING,
    STATUS_INSTALLED,
    STATUS_NOT_INSTALLED,
    forget_cores,
    install,
    cores_without_bezel,
    pixeltether_needs_kit_driver,
    restore,
    screen_problem,
    status,
)
from vkit.core import DC, DRIVER, N64, NAMES, PS1, PSP, SYSTEMS, Kit

APP_TITLE = "SP Kit"
ERROR_FALLBACK_MSG = "Error, ver spkit.log"

ROM_MOUNT_FILE = DEFAULT_ROM_MOUNT_FILE
SD1_PATH = "/mnt/mmc"
SD2_PATH = "/mnt/sdcard"
MANIFEST_DIRS: Tuple[str, ...] = (
    "/opt/muos/share/info/manifest/core",
    "/run/muos/storage/info/manifest/core",
)

STAGE_OVERLAY_FILE = "/opt/muos/config/settings/advanced/stage_overlay"
STAGE_OVERLAY_WARNING = "Stage Overlay desactivado en Ajustes avanzados"
NEW_CORES_WARNING = "Hay cores nuevos: pulsa Instalar marcos"

REPAIR_LABEL = "Reparar marcos"
MENU_ITEMS: Tuple[Tuple[str, str], ...] = (
    ("install", "Instalar marcos"),
    ("restore", "Quitar marcos"),
    ("back", "Volver"),
)
MAIN_ITEMS: Tuple[Tuple[str, str], ...] = (
    ("bezels", "Marcos (bezels)"),
    ("vulkan", "Emuladores Vulkan"),
    ("folders", "Crear carpetas de ROMs"),
    ("update", "Actualizar SP Kit"),
    ("exit", "Salir"),
)
VULKAN_ITEMS: Tuple[Tuple[str, str], ...] = (
    ("vk_install", "Instalar emuladores"),
    ("vk_remove", "Desinstalar"),
    ("vk_fsr", "FSR1 en Dreamcast"),
    ("vk_old_driver", "Volver al driver anterior"),
    ("back", "Volver"),
)
MENUS = {"main": MAIN_ITEMS, "bezels": MENU_ITEMS, "vulkan": VULKAN_ITEMS}
# Cores that get a frame of their own: (Pickles, RetroArch folders only they use)
VULKAN_CORES = {
    N64: (["mupen64plus_vulkan"], ["Mupen64Plus-pirry"]),
    PS1: (["swanstation_vulkan"], []),
}
GO = "go"  # the button under a list

# Color palette (dark high-contrast slate theme)
COL_BG: RGB = (18, 22, 30)
COL_HEADER: RGB = (28, 35, 48)
COL_ACCENT: RGB = (74, 158, 255)
COL_CARD: RGB = (28, 34, 46)
COL_CARD_BORDER: RGB = (48, 58, 76)
COL_SEL_BG: RGB = (38, 74, 118)
COL_SEL_BORDER: RGB = (100, 180, 255)
COL_TEXT: RGB = (238, 242, 248)
COL_TEXT_DIM: RGB = (176, 186, 202)
COL_FOOTER: RGB = (22, 27, 37)
COL_OK: RGB = (76, 214, 118)
COL_WARN: RGB = (245, 192, 66)
COL_ERR: RGB = (235, 86, 86)


def default_app_dir() -> Path:
    """Return the SP Kit application directory containing spkit/ and payload/."""
    return Path(__file__).resolve().parent.parent


def status_label(patch_state: str) -> Tuple[str, RGB]:
    """Return Spanish status line and accent color for a patch.status() value."""
    if patch_state == STATUS_INSTALLED:
        return "Marcos: instalados", COL_OK
    if patch_state == STATUS_HOOK_MISSING:
        return "Marcos: falta reaplicar, usa Reparar", COL_WARN
    if patch_state == STATUS_FILES_MISSING:
        return "Marcos: faltan en esta tarjeta, usa Reparar", COL_WARN
    return "Marcos: no instalados", COL_TEXT_DIM


def vulkan_label(state: str) -> Tuple[str, RGB]:
    if state == "si":
        return "Vulkan: instalado", COL_OK
    if state == "parcial":
        return "Vulkan: incompleto, entra en Instalar emuladores", COL_WARN
    if state == "driver":
        return "Vulkan: solo el driver, sin emuladores", COL_TEXT_DIM
    return "Vulkan: no instalado", COL_TEXT_DIM


def menu_label(key: str, label: str, patch_state: str) -> str:
    """The install entry becomes "Reparar" while something is missing."""
    if key == "install" and patch_state in (STATUS_HOOK_MISSING, STATUS_FILES_MISSING):
        return REPAIR_LABEL
    return label


def _wrapped_line_count(max_w: int, text: str, scale: int) -> int:
    s = max(1, int(scale))
    max_chars = max(1, max_w // (8 * s))
    count = 0
    for raw_para in text.splitlines() or [""]:
        if not raw_para.strip():
            count += 1
            continue
        current = ""
        for word in raw_para.split(" "):
            if not current:
                while len(word) > max_chars:
                    count += 1
                    word = word[max_chars:]
                current = word
            elif len(current) + 1 + len(word) <= max_chars:
                current = current + " " + word
            else:
                count += 1
                while len(word) > max_chars:
                    count += 1
                    word = word[max_chars:]
                current = word
        if current:
            count += 1
    return count


def stage_overlay_disabled(path: str = STAGE_OVERLAY_FILE) -> bool:
    """True when the muOS Stage Overlay setting file contains 0."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read().strip() == "0"
    except OSError:
        return False


def resolve_roms_root(
    rom_mount_file: str = ROM_MOUNT_FILE,
    sd2: str = SD2_PATH,
    sd1: str = SD1_PATH,
) -> str:
    """Resolve the active ROMs directory.

    Reads ``rom_mount_file`` when present and non-empty; falls back to
    ``pick_roms_root(sd2, sd1)`` otherwise.
    """
    mount = ""
    for candidate in rom_mount_candidates(rom_mount_file):
        try:
            with open(candidate, "r", encoding="utf-8") as fh:
                mount = fh.read().strip()
        except OSError:
            continue
        if mount:
            break

    if mount:
        cleaned = mount.rstrip("/\\")
        if cleaned:
            if os.path.basename(cleaned).lower() == "roms":
                return cleaned
            return os.path.join(cleaned, "ROMS")

    return pick_roms_root(sd2, sd1)


def log_exception(log_path: Path, context: str, exc: BaseException) -> None:
    """Append an exception traceback with timestamp to spkit.log."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    tb = traceback.format_exc()
    if not tb or tb.strip() == "NoneType: None":
        tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    entry = "[%s] %s: %r\n%s\n" % (timestamp, context, exc, tb)
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(entry)
    except OSError:
        pass


def format_folders_lines(
    roms_root: str,
    created: Sequence[str],
    assign_result: AssignResult,
    *,
    preview_limit: int = 5,
) -> List[str]:
    """Build Spanish result-screen lines for folder creation and auto-assignment."""
    created_count = len(created)
    if created_count == 0:
        first_line = "Carpetas creadas: 0 (ya existían en %s)" % roms_root
    else:
        first_line = "Carpetas creadas: %d en %s" % (created_count, roms_root)

    lines: List[str] = [
        first_line,
        "Auto-asignadas: %d" % len(assign_result.assigned),
    ]

    manual = assign_result.needs_manual
    if not manual:
        lines.append("Asignación manual: 0")
    else:
        preview = list(manual[:preview_limit])
        names = ", ".join(preview)
        if len(manual) > len(preview):
            names += " (+%d más)" % (len(manual) - len(preview))
        lines.append("Asignación manual: %d (%s)" % (len(manual), names))

    if assign_result.error:
        lines.append("Aviso assign.json: %s" % assign_result.error)

    return lines


def run_create_folders(
    manifest_dirs: Optional[Sequence[str]] = None,
    rom_mount_file: str = ROM_MOUNT_FILE,
    sd2: str = SD2_PATH,
    sd1: str = SD1_PATH,
    root: Union[str, os.PathLike] = "/",
    app_dir: Optional[Union[str, os.PathLike]] = None,
    assign_path: Optional[Union[str, os.PathLike]] = None,
) -> Tuple[Result, List[str], AssignResult]:
    """Create missing CFW ROM folders and auto-assign unique muOS cores."""
    roms_root = resolve_roms_root(rom_mount_file=rom_mount_file, sd2=sd2, sd1=sd1)
    cleaned_roms = roms_root.rstrip("/\\")
    if os.path.basename(cleaned_roms).lower() == "roms":
        rom_mount = os.path.dirname(cleaned_roms)
    else:
        rom_mount = cleaned_roms

    created = create_rom_folders(roms_root)
    systems = load_systems(
        manifest_dirs,
        root=root,
        rom_mount=rom_mount,
        rom_mount_file=rom_mount_file,
        sd2=sd2,
        sd1=sd1,
    )

    if app_dir is not None:
        backup_dir: Optional[Path] = Path(app_dir) / "backup"
    elif os.fspath(root) in ("/", "\\"):
        backup_dir = default_app_dir() / "backup"
    else:
        backup_dir = None

    assign_res = auto_assign_cores(
        roms_root,
        systems,
        assign_path=assign_path,
        backup_dir=backup_dir,
        root=root,
        rom_mount=rom_mount,
        rom_mount_file=rom_mount_file,
        sd2=sd2,
        sd1=sd1,
    )
    lines = format_folders_lines(roms_root, created, assign_res)
    ok = assign_res.error is None
    return Result(ok=ok, message="\n".join(lines)), created, assign_res


class UIApp:
    """Interactive menu controller for SP Kit."""

    def __init__(
        self,
        screen: Screen,
        paths: Optional[Paths] = None,
        app_dir: Optional[Path] = None,
        manifest_dirs: Optional[Sequence[str]] = None,
        rom_mount_file: str = ROM_MOUNT_FILE,
        sd2: str = SD2_PATH,
        sd1: str = SD1_PATH,
        stage_overlay_file: str = STAGE_OVERLAY_FILE,
    ) -> None:
        self.stage_overlay_file = stage_overlay_file
        self.screen = screen
        self.paths = paths if paths is not None else Paths("/")
        self.app_dir = app_dir if app_dir is not None else default_app_dir()
        self.payload_dir = self.app_dir / "payload"
        self.log_path = self.app_dir / "spkit.log"
        self.manifest_dirs: Optional[Tuple[str, ...]] = (
            tuple(manifest_dirs) if manifest_dirs is not None else None
        )
        self.rom_mount_file = rom_mount_file
        self.sd2 = sd2
        self.sd1 = sd1

        self.kit = Kit(str(self.app_dir / "vulkan"), str(self.paths.root))
        self.warned = False
        self.menu: str = "main"
        self.selected: int = 0
        self.mode: str = "menu"  # "menu" | "list" | "result"
        self.list_key: str = ""  # vk_install or vk_remove
        self.rows: List[str] = []  # emulators, then DRIVER, then GO
        self.fixed: List[str] = []  # already installed: shown, cannot be unchecked
        self.checked: List[str] = []
        self.driver: str = ""
        self.result_title: str = ""
        self.result_ok: bool = True
        self.result_lines: List[str] = []
        self.running: bool = True
        self.updated = False

    def _safe_status(self) -> str:
        try:
            return status(self.paths)
        except Exception as exc:
            log_exception(self.log_path, "status", exc)
            return STATUS_NOT_INSTALLED

    def _safe_vulkan(self) -> str:
        try:
            return self.kit.status()
        except Exception as exc:
            log_exception(self.log_path, "vulkan status", exc)
            return "no"

    def _safe_parts(self) -> List[str]:
        try:
            return self.kit.parts()
        except Exception as exc:
            log_exception(self.log_path, "vulkan parts", exc)
            return []

    def _new_driver(self) -> dict:
        try:
            return self.kit.new_driver()
        except Exception as exc:
            log_exception(self.log_path, "new_driver", exc)
            return {}

    def _items(self) -> Tuple[Tuple[str, str], ...]:
        """The entries of this menu. Going back to the earlier driver is there only after changing it."""
        items = MENUS[self.menu]
        if self.menu == "vulkan" and not self._new_driver():
            items = tuple(x for x in items if x[0] != "vk_old_driver")
        return items

    def _open(self, menu: str) -> None:
        came_from = self.menu
        self.menu = menu
        keys = [k for k, _label in self._items()]
        self.selected = keys.index(came_from) if came_from in keys else 0
        self.render_menu()

    def _new_cores(self, patch_state: str) -> bool:
        """Only when all is well: otherwise "Reparar marcos" says it already."""
        try:
            return patch_state == STATUS_INSTALLED and bool(cores_without_bezel(self.paths))
        except Exception as exc:
            log_exception(self.log_path, "cores_without_bezel", exc)
            return False

    def _draw_header(self, subtitle: Optional[str] = None) -> None:
        s = self.screen
        s.clear(COL_BG)
        header_h = 68
        s.fill_rect(0, 0, s.width, header_h, COL_HEADER)
        s.fill_rect(0, header_h - 3, s.width, 3, COL_ACCENT)
        s.draw_text(28, 20, APP_TITLE, COL_TEXT, scale=3)
        if subtitle:
            sw, _ = s.measure_text(subtitle, scale=2)
            s.draw_text(max(200, s.width - sw - 28), 26, subtitle, COL_TEXT_DIM, scale=2)

    def _draw_footer(self, hint: str) -> None:
        s = self.screen
        footer_h = 44
        y0 = s.height - footer_h
        s.fill_rect(0, y0, s.width, footer_h, COL_FOOTER)
        s.fill_rect(0, y0, s.width, 2, COL_CARD_BORDER)
        s.draw_text_centered(y0 + 14, hint, COL_TEXT_DIM, scale=2)

    def render_menu(self) -> None:
        s = self.screen
        self._draw_header("Version " + VERSION if self.menu == "main" else None)

        card_x = 36
        card_w = s.width - 72
        # Five entries only fit if they are lower
        card_h, gap = (56, 14) if len(self._items()) < 5 else (44, 10)
        start_y = 150
        text_w = s.width - 48

        patch_state = self._safe_status() if self.menu != "vulkan" else STATUS_NOT_INSTALLED
        notices: List[Tuple[str, RGB]] = []
        if self.menu == "vulkan":
            st_text, st_color = vulkan_label(self._safe_vulkan())
            names = [NAMES[p].split()[0] for p in self._safe_parts()]
            if names:
                notices.append((", ".join(names), COL_TEXT_DIM))
            if self._new_driver():
                notices.append(("Driver actualizado: %s" % self._new_driver().get("name"), COL_TEXT_DIM))
            if not self.kit.tested_version():
                notices.append(("Probado con muOS 2612, tienes %s" % self.kit.version(), COL_WARN))
        elif patch_state == STATUS_NOT_INSTALLED and screen_problem(self.paths):
            st_text, st_color = "Marcos: solo para pantallas 3:2", COL_TEXT_DIM
        else:
            st_text, st_color = status_label(patch_state)
        cur_y = s.draw_wrapped_text(
            24, 86, text_w, st_text, st_color, scale=2, line_gap=4
        )
        if self.menu == "main":
            notices.append(vulkan_label(self._safe_vulkan()))
        if self._new_cores(patch_state):
            notices.append((NEW_CORES_WARNING, COL_WARN))
        if self.menu != "vulkan" and stage_overlay_disabled(self.stage_overlay_file):
            notices.append((STAGE_OVERLAY_WARNING, COL_WARN))

        total_lines_s2 = sum(_wrapped_line_count(text_w, txt, 2) for txt, _ in notices)
        needed_s2 = total_lines_s2 * (16 + 4) - 4
        notice_scale = 2 if (cur_y + needed_s2 <= start_y - 4) else 1
        for txt, col in notices:
            cur_y = s.draw_wrapped_text(
                24, cur_y, text_w, txt, col, scale=notice_scale, line_gap=4
            )

        for idx, (key, label) in enumerate(self._items()):
            if key == "vk_fsr":
                label += ": si" if self.kit.dc_fsr() else ": no"
            cy = start_y + idx * (card_h + gap)
            is_sel = idx == self.selected
            bg = COL_SEL_BG if is_sel else COL_CARD
            border = COL_SEL_BORDER if is_sel else COL_CARD_BORDER
            text_col = COL_TEXT if is_sel else COL_TEXT_DIM

            s.fill_rect(card_x, cy, card_w, card_h, bg)
            s.draw_rect(card_x, cy, card_w, card_h, border, thickness=2 if is_sel else 1)

            prefix = "> " if is_sel else "  "
            s.draw_text(card_x + 18, cy + (card_h - 16) // 2, prefix + menu_label(key, label, patch_state), text_col, scale=2)

        hint = "A: Elegir  B: %s" % ("Salir" if self.menu == "main" else "Volver")
        long_hint = "Arriba/Abajo: Mover  " + hint
        self._draw_footer(long_hint if s.measure_text(long_hint, scale=2)[0] <= s.width - 32 else hint)
        s.blit()

    def _open_list(self, key: str) -> None:
        """Checkboxes: what to install, or what to remove."""
        installed = self.kit.parts()
        self.driver = self.kit.driver()
        self.list_key = key
        if key == "vk_install":
            self.rows = list(SYSTEMS)
            self.fixed = installed
        else:
            # The driver of muOS itself is never ours to remove
            self.rows = installed + ([DRIVER] if self.driver == "kit" else [])
            self.fixed = []
        self.checked = list(self.fixed)
        self.rows = self.rows + [GO]
        self.selected = 0
        self.mode = "list"
        self.render_list()

    def _toggle(self, row: str) -> None:
        if row in self.fixed:
            return
        if row in self.checked:
            self.checked.remove(row)
            if row != DRIVER and DRIVER in self.checked:
                self.checked.remove(DRIVER)  # an emulator that stays needs it
        elif row == DRIVER:
            self.checked = [r for r in self.rows if r != GO]  # none of them works without it
        else:
            self.checked.append(row)

    def _list_button(self) -> str:
        new = [r for r in self.checked if r not in self.fixed]
        if self.list_key == "vk_remove":
            return "Desinstalar (%d)" % len(new)
        if new:
            return "Instalar (%d)" % len(new)
        return "Reparar los instalados" if self.fixed else "Instalar (0)"

    def _list_notice(self) -> Tuple[str, RGB]:
        if self.list_key == "vk_remove":
            if DRIVER in self.checked:
                if pixeltether_needs_kit_driver(self.paths):
                    return "Sin el driver no abren God of War ni PixelTether Vulkan.", COL_WARN
                return "Sin el driver no abre God of War.", COL_WARN
            return "Marca lo que quieres quitar. Tus partidas se quedan.", COL_TEXT_DIM
        return {
            "kit": "Driver Vulkan: ya instalado. Marca los emuladores.",
            "muos": "Driver Vulkan: se usa el de tu muOS. Marca los emuladores.",
        }.get(self.driver, "Driver Vulkan: no hay, se instala solo. Marca los emuladores."), COL_TEXT_DIM

    def render_list(self) -> None:
        s = self.screen
        self._draw_header("Instalar" if self.list_key == "vk_install" else "Desinstalar")
        text, color = self._list_notice()
        s.draw_wrapped_text(24, 84, s.width - 48, text, color, scale=2, line_gap=4)
        x, w, h, gap, top = 36, s.width - 72, 40, 7, 138
        for idx, row in enumerate(self.rows):
            y = top + idx * (h + gap)
            is_sel = idx == self.selected
            text_col = COL_TEXT if is_sel else COL_TEXT_DIM
            s.fill_rect(x, y, w, h, COL_SEL_BG if is_sel else COL_CARD)
            s.draw_rect(x, y, w, h, COL_SEL_BORDER if is_sel else COL_CARD_BORDER, thickness=2 if is_sel else 1)
            ty = y + (h - 16) // 2
            if row == GO:
                s.draw_text_centered(ty, self._list_button(), text_col, scale=2)
                continue
            s.draw_rect(x + 14, y + 10, 20, 20, text_col, thickness=2)
            if row in self.checked:
                s.fill_rect(x + 19, y + 15, 10, 10, COL_TEXT_DIM if row in self.fixed else COL_OK)
            s.draw_text(x + 48, ty, "Driver Vulkan" if row == DRIVER else NAMES[row], text_col, scale=2)
            if row in self.fixed:
                s.draw_text(x + w - 12 - 9 * 16, ty, "instalado", COL_OK, scale=2)
        go = self.rows[self.selected] == GO
        self._draw_footer("A: %s  B: Volver" % ("Empezar" if go else "Marcar"))
        s.blit()

    def _list_action(self, action: str) -> None:
        if action in ("up", "down"):
            self.selected = (self.selected + (1 if action == "down" else -1)) % len(self.rows)
        elif action == "b":
            self._close_list()
            self.render_menu()
            return
        elif action == "a":
            row = self.rows[self.selected]
            if row != GO:
                self._toggle(row)
            elif self.checked:
                self._run_list()
                return
        self.render_list()

    def _close_list(self) -> None:
        self.mode = "menu"
        self.selected = [k for k, _label in self._items()].index(self.list_key)

    def render_busy(self, title: str, message: str) -> None:
        s = self.screen
        self._draw_header(subtitle=title)
        box_x = 36
        box_y = 170
        box_w = s.width - 72
        box_h = 110
        s.fill_rect(box_x, box_y, box_w, box_h, COL_CARD)
        s.draw_rect(box_x, box_y, box_w, box_h, COL_ACCENT, thickness=2)
        s.draw_text_centered(box_y + 46, message, COL_TEXT, scale=2)
        self._draw_footer("Espere por favor...")
        s.blit()

    def render_result(self) -> None:
        s = self.screen
        self._draw_header()

        banner_x = 36
        banner_w = s.width - 72
        banner_y = 88
        banner_h = 48
        banner_col = COL_OK if self.result_ok else COL_ERR
        s.fill_rect(banner_x, banner_y, banner_w, banner_h, COL_CARD)
        s.draw_rect(banner_x, banner_y, banner_w, banner_h, banner_col, thickness=2)
        status_word = "OK" if self.result_ok else "ERROR"
        s.draw_text(
            banner_x + 16,
            banner_y + 16,
            "%s: %s" % (status_word, self.result_title),
            banner_col,
            scale=2,
        )

        body_x = 36
        body_y = 156
        body_w = s.width - 72
        body_h = s.height - body_y - 60
        s.fill_rect(body_x, body_y, body_w, body_h, COL_CARD)
        s.draw_rect(body_x, body_y, body_w, body_h, COL_CARD_BORDER, thickness=1)

        cur_y = body_y + 18
        max_y = body_y + body_h - 24
        for line in self.result_lines:
            if cur_y > max_y:
                break
            cur_y = s.draw_wrapped_text(
                body_x + 16,
                cur_y,
                body_w - 32,
                line,
                COL_TEXT,
                scale=2,
                line_gap=8,
            )
            cur_y += 4

        self._draw_footer("A / B: Cerrar SP Kit" if self.updated else "A / B: Volver al menú")
        s.blit()

    def render(self) -> None:
        if self.mode == "result":
            self.render_result()
        elif self.mode == "list":
            self.render_list()
        else:
            self.render_menu()

    def _show_result(self, title: str, ok: bool, lines: List[str]) -> None:
        self.result_title = title
        self.result_ok = ok
        self.result_lines = lines
        self.mode = "result"
        self.render_result()

    def _execute_selected(self) -> None:
        key, label = self._items()[self.selected]
        if key == "bezels" and self._safe_status() == STATUS_NOT_INSTALLED and screen_problem(self.paths):
            self._show_result(label, False, [screen_problem(self.paths), "Los emuladores Vulkan no los necesitan."])
            return
        if key in ("bezels", "vulkan"):
            self._open(key)
            return
        if key == "back":
            self._open("main")
            return
        if key.startswith("vk_"):
            self._execute_vulkan(key, label)
            return
        label = menu_label(key, label, self._safe_status())
        if key == "exit":
            self.running = False
            return

        if key == "update":
            self._execute_update(label)
            return

        if key == "folders":
            self.render_busy("Carpetas", "Creando carpetas de ROMs...")
            try:
                res, _created, _assign_res = run_create_folders(
                    manifest_dirs=self.manifest_dirs,
                    rom_mount_file=self.rom_mount_file,
                    sd2=self.sd2,
                    sd1=self.sd1,
                    root=self.paths.root,
                    app_dir=self.app_dir,
                )
                lines = res.message.splitlines() if res.message else []
                self._show_result(label, res.ok, lines)
            except Exception as exc:
                log_exception(self.log_path, "create_rom_folders", exc)
                self._show_result(label, False, [ERROR_FALLBACK_MSG])
            return

        if key == "install":
            self.render_busy("Marcos", "Instalando marcos...")
            try:
                res = install(self.paths, self.payload_dir)
                self._show_result(label, res.ok, [res.message])
            except Exception as exc:
                log_exception(self.log_path, "install", exc)
                self._show_result(label, False, [ERROR_FALLBACK_MSG])
            return

        if key == "restore":
            self.render_busy("Restaurar", "Restaurando configuración original...")
            try:
                res = restore(self.paths)
                self._show_result(label, res.ok, [res.message])
            except Exception as exc:
                log_exception(self.log_path, "restore", exc)
                self._show_result(label, False, [ERROR_FALLBACK_MSG])
            return

    def _execute_update(self, label: str) -> None:
        try:
            new = update.update(self.app_dir, lambda text: self.render_busy("No apagues", text))
        except Exception as exc:
            log_exception(self.log_path, "update", exc)
            self._show_result(label, False, [str(exc) if isinstance(exc, update.UpdateError) else ERROR_FALLBACK_MSG])
            return
        if not new:
            self._execute_driver_update(label)
            return
        # The running code is still the old one: close before touching anything else
        self.updated = True
        self._show_result(label, True, [
            "SP Kit %s instalado. Se cerrará: vuelve a abrirlo." % new,
            "Después elige Instalar marcos, y en Vulkan Instalar emuladores y Reparar, si los usas.",
        ])

    def _execute_driver_update(self, label: str) -> None:
        """The app is the newest: look for the Vulkan driver alone."""
        have = "Ya tienes la última versión: %s." % VERSION
        try:
            new = update.driver(self.app_dir, self.kit, lambda text: self.render_busy("No apagues", text))
        except Exception as exc:
            log_exception(self.log_path, "driver update", exc)
            self._show_result(label, False, [
                have, "Driver Vulkan: " + (str(exc) if isinstance(exc, update.UpdateError) else ERROR_FALLBACK_MSG)])
            return
        self._show_result(label, True, [have] if not new else [
            "Driver Vulkan nuevo: %s. No hay que instalar nada más." % new,
            "Si algún juego va peor: Emuladores Vulkan, Volver al driver anterior.",
        ])

    def _execute_vulkan(self, key: str, label: str) -> None:
        if key == "vk_old_driver":
            self.render_busy("No apagues", "Volviendo al driver anterior...")
            try:
                self.kit.drop_new_driver()
                self.selected = 0
                self._show_result(label, True, ["Vuelves a usar el driver que trae SP Kit %s." % VERSION])
            except Exception as exc:
                log_exception(self.log_path, key, exc)
                self._show_result(label, False, [str(exc) or ERROR_FALLBACK_MSG])
            return
        if key == "vk_fsr":
            if DC not in self._safe_parts():
                self._show_result(label, False, ["Instala primero Dreamcast Flycast."])
                return
            try:
                self.kit.set_dc_fsr(not self.kit.dc_fsr())
                self.render_menu()
            except Exception as exc:
                log_exception(self.log_path, key, exc)
                self._show_result(label, False, [ERROR_FALLBACK_MSG])
            return
        if key == "vk_install" and not self.kit.tested_version() and not self.warned:
            self.warned = True
            self._show_result(label, False, [
                "Se probo con muOS 2612 y tienes %s." % self.kit.version(),
                "Para instalar de todos modos, vuelve y elige Instalar otra vez.",
            ])
            return
        try:
            self._open_list(key)
            if self.rows == [GO]:
                self._close_list()
                self._show_result(label, False, ["No hay nada que desinstalar."])
        except Exception as exc:
            self.mode = "menu"
            log_exception(self.log_path, key, exc)
            self._show_result(label, False, [str(exc) or ERROR_FALLBACK_MSG])

    def _run_list(self) -> None:
        key, label = self.list_key, dict(VULKAN_ITEMS)[self.list_key]
        parts = [p for p in SYSTEMS if p in self.checked]
        self._close_list()
        busy = lambda text: self.render_busy("No apagues", text)
        frames = self._safe_status() != STATUS_NOT_INSTALLED and not screen_problem(self.paths)
        try:
            if key == "vk_install":
                self.kit.install(busy, parts)
                lines = []
                now = [NAMES[p].split()[0] for p in (N64, PSP) if p in parts and p not in self.fixed]
                if now:
                    lines.append("%s: ya con Vulkan al abrir un juego." % " y ".join(now))
                for part, core in ((PS1, "SwanStation Vulkan"), (DC, "Flycast Vulkan")):
                    if part in parts and part not in self.fixed:
                        lines.append("%s: elige %s en la lista de cores." % (NAMES[part].split()[0], core))
                if not lines:
                    lines.append("Los emuladores instalados están al día.")
                # The new cores need their frames too
                if frames:
                    busy("Poniendo los marcos")
                    res = install(self.paths, self.payload_dir)
                    if not res.ok:
                        lines.append("Marcos: " + res.message)
            else:
                self.kit.uninstall(busy, parts, DRIVER in self.checked)
                if frames:
                    cores = [VULKAN_CORES[p] for p in parts if p in VULKAN_CORES]
                    forget_cores(self.paths, sum((c[0] for c in cores), []), sum((c[1] for c in cores), []))
                lines = []
                if parts:
                    lines.append("%s: vuelve el emulador de muOS." % ", ".join(NAMES[p].split()[0] for p in parts))
                if DRIVER in self.checked:
                    lines.append("Driver Vulkan borrado.")
                lines.append("Tus partidas no se tocaron.")
            self._show_result(label, True, lines)
        except Exception as exc:
            log_exception(self.log_path, key, exc)
            self._show_result(label, False, [str(exc) or ERROR_FALLBACK_MSG])

    def handle_action(self, action: str) -> None:
        if self.mode == "result":
            if action in ("a", "b"):
                if self.updated:
                    self.running = False
                    return
                self.mode = "menu"
                self.render_menu()
            return

        if self.mode == "list":
            self._list_action(action)
            return

        if action == "up":
            self.selected = (self.selected - 1) % len(self._items())
            self.render_menu()
        elif action == "down":
            self.selected = (self.selected + 1) % len(self._items())
            self.render_menu()
        elif action == "a":
            self._execute_selected()
        elif action == "b":
            if self.menu == "main":
                self.running = False
            else:
                self._open("main")

    def show_fatal_error(self) -> None:
        try:
            self._show_result("Error", False, [ERROR_FALLBACK_MSG])
        except Exception:
            pass


def main() -> int:
    app_dir = default_app_dir()
    log_path = app_dir / "spkit.log"
    screen: Optional[Screen] = None
    reader: Optional[InputReader] = None

    try:
        screen = Screen()
        reader = InputReader()
        app = UIApp(screen=screen, paths=Paths("/"), app_dir=app_dir)
        # Drain any stale launch button press from muOS frontend
        time.sleep(0.15)
        reader.drain()
        app.render()

        while app.running:
            action = reader.read_action(timeout=0.05)
            if action is None:
                if not reader._fds:
                    time.sleep(0.05)
                continue
            app.handle_action(action)
            if app.running and app.mode == "result":
                reader.drain()
        return 0
    except Exception as exc:
        log_exception(log_path, "ui.main", exc)
        if screen is not None:
            try:
                app = UIApp(screen=screen, paths=Paths("/"), app_dir=app_dir)
                app.show_fatal_error()
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if reader is not None:
                        act = reader.read_action(timeout=0.1)
                        if act in ("a", "b"):
                            break
                    else:
                        time.sleep(0.1)
            except Exception:
                pass
        else:
            sys.stderr.write(ERROR_FALLBACK_MSG + "\n")
        return 1
    finally:
        if reader is not None:
            reader.close()
        if screen is not None:
            screen.close()


if __name__ == "__main__":
    sys.exit(main())
