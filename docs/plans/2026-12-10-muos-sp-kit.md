# muOS SP Kit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> Execution in this project: each task is delegated to Antigravity (`.agy/run.ps1`), Claude Code reviews the diff. Every brief starts with: "never run terminal commands containing | ; & > < or backticks".

**Goal:** A muOS application for the RG34XXSP that (1) creates the ROM folder tree from muOS's own system list and (2) installs/restores a RetroArch overlay patch whose overlay and viewport switch automatically between the 720×480 panel and HDMI.

**Architecture:** One Python package `spkit` (stdlib only, Python 3 at `/usr/bin/python3` on device) holds the system profile table and viewport math, shared by the PC overlay generator and the on-device app. The on-device hook is a POSIX `sh` file sourced from muOS's `lr-general.sh`: at each launch it picks the profile from the ROM folder, reads the live output size and writes a small RetroArch append-config with viewport + overlay. Install/restore is manifest + backup based.

**Tech Stack:** Python 3 stdlib (device), Pillow (PC only, art generation), POSIX sh + awk (hook), pytest (PC), Git Bash `sh` for hook tests.

**Spec:** `docs/specs/2026-12-10-muos-sp-kit-design.md`

## Verified muOS facts (from MustardOS/internal source, 2026-12-10)
- RetroArch launcher: `/opt/muos/script/launch/lr-general.sh`. It runs `RA_ARGS=$(CONFIGURE_RETROARCH)` (a string that is empty or `--appendconfig=a|b`), then `retroarch -v -f [$RA_ARGS] -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"`. `$CORE` = core file name (e.g. `gambatte_libretro.so`), `$FILE` = ROM path. `GET_VAR` is available there.
- Global cfg `/opt/muos/share/info/config/retroarch.cfg`; overrides dir `/opt/muos/share/info/config`; overlays dir `/opt/muos/share/emulator/retroarch/overlays`; default `input_overlay_opacity = 0.7`, `config_save_on_exit = false`.
- HDMI: `GET_VAR device screen/hdmi` → node path (SP: `/sys/class/extcon/hdmi/cable.0/state`, content `1` when connected). Output size: `GET_VAR device screen/external/width|height` when HDMI, else `screen/width|height` (SP: 720×480).
- Systems: core manifests merged from `/opt/muos/share/info/manifest/core/*.json` and `/run/muos/storage/info/manifest/core/*.json`; each top-level key = system name, value has `friendly` = list of folder names. Generated map `/run/muos/storage/info/manifest/assign.json` = {folder name → system}.
- ROM mount: `GET_VAR device storage/rom/mount` (file `/run/muos/device/storage/rom/mount`); SD1 `/mnt/mmc`, SD2 `/mnt/sdcard`.
- Standalone emulators (PPSSPP `ext-ppsspp.sh`, DraStic, mupen64plus standalone) do NOT go through RetroArch → overlays only apply when the system uses a RetroArch core.

## Global Constraints
- Panel canvas 720×480; HDMI canvas 1280×720; viewport recomputed from the live output size at launch.
- Game image always fills full height (or full width for PSP on the panel, top-aligned); overlay pixels inside the viewport are fully transparent (alpha 0).
- Overrides set: `aspect_ratio_index = "23"` (custom; Task 3 builder confirms the index against the RetroArch version's `ASPECT_RATIO_CUSTOM` enum, muOS default is "24"), `custom_viewport_x/y/width/height`, `video_scale_integer = "false"`, `input_overlay_enable = "true"`, `input_overlay_opacity = "1.000000"`, `input_overlay = <cfg path>`.
- Never edit `retroarch.cfg`, ROMs, BIOS, saves. Only files touched: `lr-general.sh` (one marked block) and the new dir `/opt/muos/share/emulator/retroarch/overlays/SPKit/`.
- Art evokes the original console (shell color, bezel, d-pad/buttons, speaker grille, PSP bar); no logos, brand names or trademarks.
- Vertical games: profile `vertical` (3:4) for Vectrex always, and for any ROM whose path contains `/Vertical/` or `/TATE/` (case-insensitive); folder tool creates a `Vertical` subfolder inside arcade, WonderSwan and Lynx folders.
- App folder name `SP Kit`; tests minimal (user policy): unit tests + one device field test.

## Review Focus
1. muOS update replaced `lr-general.sh` → status shows "hook missing", install re-applies, games still launch (hook absent = no-op).
2. Anchor line `RA_ARGS=$(CONFIGURE_RETROARCH)` not found → install refuses the hook part, reports it, changes nothing.
3. Install run twice → no duplicate hook block, backups not overwritten by patched files.
4. HDMI node missing/unreadable or size vars empty → hook falls back to 720×480 panel set.
5. ROM folder unknown to the profile table → generic 4:3 profile, never a crash or blocked launch.

---

### Task 1: Profiles and viewport math

**Files:** Create `spkit/__init__.py`, `spkit/profiles.py`, `tests/test_profiles.py`

**Interfaces — Produces:**
- `Profile(key: str, aspect: tuple[int,int], layout: str, style: str)`; layout ∈ `"side"`, `"top"`, `"none"`.
- `PROFILES: dict[str, Profile]` covering every system muOS runs on H700: NES/Famicom, FDS, SNES/SFC, N64, GB, GBC, GBA, Virtual Boy, Pokemon Mini, Master System, Game Gear, Mega Drive/Genesis, Mega CD, 32X, Saturn, Dreamcast, SG-1000, PC Engine/TG16, PCE-CD, SuperGrafx, PC-FX, Neo Geo, Neo Geo CD, NGP, NGPC, WonderSwan, WSC, Lynx, Atari 2600/5200/7800/Jaguar/ST, ColecoVision, Intellivision, Vectrex, Odyssey2/Videopac, MSX, C64, Amiga, ZX Spectrum, Amstrad CPC, PS1, PSP, 3DO, Arcade (FBNeo/MAME/CPS), DOS, ScummVM, PICO-8, plus `generic` (4:3) and `vertical` (3:4).
- `profile_for(system_name: str, rom_path: str, core_file: str) -> Profile` — `/Vertical/`/`/TATE/` in path wins; else keyword match on muOS system name / ROM folder name; else by core file; else `generic`.
- `viewport(profile, out_w, out_h) -> tuple[int,int,int,int]` (x, y, w, h).
- `write_tsv(path)` — dumps `key\taspect_w\taspect_h\tlayout\tstyle\tkeywords(comma)\tcores(comma)` for the hook.

- [ ] Step 1: tests `test_viewport_values` asserting: 4:3@720×480 → (40,0,640,480); 10:9@720×480 → (93,0,533,480); 3:2@720×480 → (0,0,720,480); 3:4@720×480 → (180,0,360,480); PSP(16:9,top)@720×480 → (0,0,720,405); PSP@1280×720 → (0,0,1280,720); 4:3@1280×720 → (160,0,960,720); 3:2@1280×720 → (100,0,1080,720); 3:4@1280×720 → (370,0,540,720). Rule: side = h full, w=round(h*a), x=(W-w)//2; top = w full, h=round(W/a) if < H, y=0, else side.
- [ ] Step 2: `test_profile_for`: ("Nintendo Game Boy", "/mnt/sdcard/ROMS/GB/x.gb", "gambatte_libretro.so").key == "gb"; path `/ROMS/Arcade/Vertical/1942.zip` → "vertical"; ("Unknown Thing", "/ROMS/zzz/a.bin", "x.so") → "generic"; Vectrex → "vertical"; GBA profile layout "none" on panel.
- [ ] Step 3: run `python -m pytest tests/test_profiles.py -q` → FAIL; implement; → PASS.
- [ ] Step 4: `git init` (first task only), commit.

### Task 2: Overlay art generator (PC)

**Files:** Create `tools/make_overlays.py`, `tests/test_overlays.py`; output `build/overlays/SPKit/<style>/{lcd,hdmi}.png` + `{lcd,hdmi}.cfg`, `build/preview/*.png`.

**Interfaces — Consumes:** `PROFILES`, `viewport`. **Produces:** `render(style: str, canvas: tuple[int,int], vp: tuple) -> PIL.Image` (RGBA); `main(out_dir)`.

- [ ] Step 1: tests: for 3 styles (`snes`, `gb`, `psp`) both canvases: image size == canvas; alpha at viewport center and at viewport corners (inset 1 px) == 0; alpha at (2, H//2) == 255 when vp.x > 0; for `psp` lcd alpha at (W//2, H-5) == 255; `.cfg` contains `overlay0_full_screen = true` and `overlay0_overlay = lcd.png`.
- [ ] Step 2: implement data-driven drawing: one `STYLE` dict per style (shell RGB, accent RGB, bezel RGB, control set `dpad_ab|dpad_abxy|dpad_4face|stick|keyboard|cabinet|psp_bar|none`, grille bool). Shared primitives: bezel lip around viewport, d-pad, round/oval buttons, start/select pills, grille slots; side panels split controls left/right; PSP lcd = bottom bar (shell, speaker grille, start/select, home pill); vertical = cabinet side art in arcade colors. No text, no logos.
- [ ] Step 3: `main` writes all styles + a contact sheet `build/preview/all_lcd.png` and `all_hdmi.png` (thumbnail grid) for the user to approve.
- [ ] Step 4: `python -m pytest tests/test_overlays.py -q` PASS; run `python tools/make_overlays.py build`; commit.

### Task 3: Launch hook

**Files:** Create `device/hook.sh`, `tests/test_hook.py`

**Interfaces — Consumes:** TSV from `write_tsv`, overlay layout from Task 2. **Produces:** file sourced inside `lr-general.sh`; env inputs `CORE`, `FILE`, `RA_ARGS`; optional `SPKIT_DIR` (default `/opt/muos/share/emulator/retroarch/overlays/SPKit`) and `SPKIT_DEV` (default `/run/muos/device`) for tests. Output: writes `/tmp/spkit.cfg` (override via `SPKIT_OUT`) and appends it to `RA_ARGS` (`--appendconfig=<f>` when empty, else `|<f>`).

- [ ] Step 1: tests run `sh -c '. device/hook.sh; printf %s "$RA_ARGS"'` with a fake `SPKIT_DEV` tree: (a) HDMI node content `1`, external 1280×720, FILE in `/ROMS/SNES/` → cfg has `custom_viewport_x = "160"`, `custom_viewport_width = "960"`, overlay path ends `snes/hdmi.cfg`; (b) node `0` → x 40, `lcd.cfg`; (c) node file missing → lcd values; (d) RA_ARGS initially `--appendconfig=/a.cfg` → becomes `--appendconfig=/a.cfg|<out>`; (e) unknown folder → generic; (f) profile layout none on lcd → `input_overlay_enable = "false"` and full viewport; (g) missing TSV → RA_ARGS unchanged, exit status 0.
- [ ] Step 2: implement in POSIX sh + one awk call; all work in a subshell so any failure leaves `RA_ARGS` untouched; never `exit`.
- [ ] Step 3: `python -m pytest tests/test_hook.py -q` PASS; commit.

### Task 4: Folder creator

**Files:** Create `spkit/folders.py`, `tests/test_folders.py`

**Interfaces — Produces:** `load_systems(manifest_dirs: list[str]) -> dict[str, list[str]]` (system → friendly names, merged, later dirs override); `pick_roms_root(sd2: str, sd1: str) -> str` (SD2 `ROMS` if SD2 mounted with `ROMS`, else SD1 `ROMS`); `create_rom_folders(roms_root, systems) -> list[str]` (first friendly name per system, skips any existing folder whose name matches any friendly name case-insensitively; adds `Vertical/` in arcade, WonderSwan, Lynx folders).

- [ ] Step 1: tests with tmp manifests: two systems, existing `snes` folder when friendly is `["SNES","snes"]` → not recreated; returned list exact; second run returns `[]`; malformed json file skipped.
- [ ] Step 2: implement; PASS; commit.

### Task 5: Patch install / restore / status

**Files:** Create `spkit/patch.py`, `tests/test_patch.py`

**Interfaces — Consumes:** `write_tsv`, build output. **Produces:** `Paths(root="/")`; `install(paths, payload_dir) -> Result`; `restore(paths) -> Result`; `status(paths) -> str` ∈ `"not_installed" | "installed" | "hook_missing"`. `Result(ok: bool, message: str)`.
- Install: copy payload to `SPKit/`; backup `lr-general.sh` to `SPKit/backup/lr-general.sh` only if no backup exists; insert block after the anchor line:
  `# >>> SPKIT` / `[ -r "/opt/muos/share/emulator/retroarch/overlays/SPKit/hook.sh" ] && . "/opt/muos/share/emulator/retroarch/overlays/SPKit/hook.sh"` / `# <<< SPKIT`; write `SPKit/manifest.json`.
- Restore: if backup exists and current file differs only by our block → write backup back; else remove our block (muOS updated it); delete `SPKit/`.

- [ ] Step 1: tests (tmp root with fake lr-general.sh): install → status installed, block present once; install twice → block once, backup equals original; anchor missing → ok False, file unchanged; restore → file byte-identical to original, `SPKit/` gone; simulated update (file replaced by new text without block) → status `hook_missing`.
- [ ] Step 2: implement; PASS; commit.

### Task 6: On-device UI and package

**Files:** Create `spkit/ui.py`, `spkit/fb.py`, `device/mux_launch.sh`, `tools/build_package.py`, `tests/test_package.py`

**Interfaces — Produces:** `fb.Screen` (writes `/dev/fb0` via mmap using `/sys/class/graphics/fb0/{virtual_size,bits_per_pixel,stride}`, built-in 8×8 bitmap font scaled ×2), input from `/dev/input/event*` (EV_KEY 304/305 or `input_player1_a_btn` index, EV_ABS HAT0Y); `ui.main()` menu: "Crear carpetas de ROMs", "Instalar parche de overlays" (shows status), "Restaurar original", "Salir"; result screen, B returns.
- `mux_launch.sh`: header `# HELP: Carpetas de ROMs y overlays para RG34XXSP` and `# ICON: retroarch`; `. /opt/muos/script/var/func.sh`; `SETUP_APP python3`; `cd` to its own dir; `/usr/bin/python3 -m spkit.ui`.
- `build_package.py` → `dist/SP-Kit-0.1.0.muxapp` (zip: `SP Kit/` with `mux_launch.sh`, `spkit/`, `payload/` = hook.sh + profiles.tsv + overlays).

- [ ] Step 1: `test_package`: zip contains `SP Kit/mux_launch.sh`, `SP Kit/payload/hook.sh`, `SP Kit/payload/profiles.tsv`, one `lcd.png` per style; `mux_launch.sh` uses LF line endings.
- [ ] Step 2: implement; PASS; full suite `python -m pytest -q` PASS; commit; send preview sheets + `.muxapp` to the user for a field test (verify on device: menu input, folder creation, SNES/GB/PSP(RetroArch core)/vertical arcade on panel and HDMI, restore).

---

## Addendum (2026-12-10): standalone emulators via muOS Stage Overlay

User asked for overlays on standalone PPSSPP and other standalones. Verified in MustardOS/frontend `stage/`: muOS's `libmustage.so` (LD_PRELOAD, loaded by `SETUP_STAGE_OVERLAY` in ext-*.sh and lr-general.sh) draws a "base" image over SDL/GLES output. Lookup order (first found wins), with `<dim>` = render size like `720x480/` then empty: `/run/muos/storage/info/catalogue/<system>/overlay/base/<dim><content|core|default>.png`, then active theme, then `/opt/muos/share/overlay/<system>/base/...`. `core` has any `_libretro` suffix stripped. The loader reads content/system/core from lines 1-3 of `/run/muos/overlay`. Disabled when `GET_VAR config boot/device_mode` = 1 (booted with HDMI) or `/opt/muos/config/settings/advanced/stage_overlay` = 0 (default 1).
DraStic (DS) is excluded: its screen layouts vary per user setting and an overlay could cover a screen.

### Task 7: Standalone PSP + N64 overlays
- Stage images are named by the standalone core id (e.g. `ext-ppsspp.png`, `ext-mupen64plus-*.png`, never `default.png`), so RetroArch launches never match them. Placed at `/run/muos/storage/info/catalogue/<system>/overlay/base/720x480/<core>.png` for the PSP and N64 system names found in the core manifests (plus the `catalogue` field if an entry has one). Content = the `psp`/`n64` lcd PNG. N64 skips `*-full` (stretched) cores. An existing file at that path is backed up and restored.
- PPSSPP layout: new `device/ppsspp_hook.sh`, sourced from a `# >>> SPKIT` block inserted before the line starting with `./PPSSPP` in `/opt/muos/script/launch/ext-ppsspp.sh` (backup + restore like lr-general.sh). At launch: device_mode 1 → `DisplayOffsetY = 0.500000`; else `DisplayOffsetY = 0.421875` (720×405 image top-aligned on 480), `DisplayOffsetX = 0.500000`, `DisplayScale = 1.000000`, `DisplayStretch = False`, edited on every matching line of `/opt/muos/share/emulator/ppsspp/.config/ppsspp/PSP/SYSTEM/ppsspp.ini` (any section); first install backs up the ini; restore puts it back. Missing ini or keys → no-op.
- UI: status screen warns "Stage Overlay desactivado en Ajustes avanzados" when that setting is 0.

---

## Addendum 2 (2026-12-10 19:21): field-test fixes + themed bezels

Field test on muOS **2606.0 Andromeda**: "no manifests found". Verified in tag `2606.0_Andromeda` (script/system/assign.sh): systems come from ONE file `core.json` (`/run/muos/storage/info/manifest/core.json` first, else `/opt/muos/share/info/manifest/core.json`), same shape (top-level key = system, `.friendly` = folder names). `assign.json` (folder → system) sits next to it in `/run/muos/storage/info/manifest/`. On SD1 the user path is `MUOS/info/manifest/`.

### Task 8: System detection fallbacks
`load_systems` accepts files and dirs. Search order: `/run/muos/storage/info/manifest/core.json`, `/opt/muos/share/info/manifest/core.json`, the old `core/` dirs, then `<rom mount>/MUOS/info/manifest/core.json`. If no core.json is found, build systems from `assign.json` by inverting it (system → folder names) at the same locations. UI and patch.py both use this one function. When nothing is found, the message lists the paths it tried.

### Task 9: Themed bezels for every non-handheld console
User: overlays must be themed BEZELS of each console, like the handheld screen surrounds, not generic strips. Each home console, computer and arcade style depicts its own hardware around the picture: shell colors, materials, textures, the real switches, slots, vents and stripes, and controller details where space allows. No logos, text or trademarks. The panel bands are narrow (40 px for 4:3), so use the most recognizable hardware detail that fits. On HDMI (160 px for 4:3) draw the full themed bezel. Keep the alpha rules and tests.

---

## Addendum 3 (2026-12-11): field-test fix — override precedence

Field test v0.2.0 showed two problems. (1) On stock cores no bezel appears. (2) On PixelTether cores the bezel appears, but the picture is shifted right and runs under the right-hand bezel.
Root cause, verified in tag 2606.0_Andromeda: muOS ships core overrides such as `share/info/config/Gambatte/Gambatte.cfg`, which sets `aspect_ratio_index = "22"` and its own `input_overlay`. RetroArch overrides beat `--appendconfig`, which explains (1). PixelTether cores have no such override, so our values load. muOS also adds `#include "retroarch.resolution.cfg"` (custom_viewport_width/height = full screen) to retroarch.cfg, and it wins over our width and height while our x still applies. That gives x=40 with width=720, which explains (2).

### Task 10: Content-directory override written by the hook
- The hook resolves the RetroArch core name. It first checks a built-in map for the PixelTether cores: `gpsp_pixeltether`→`gpSP PixelTether`, `gambatte_pixeltether`→`Gambatte PixelTether`, `nes_pixeltether`→`PixelTether Link (FCEUmm)`, `snes_pixeltether`→`PixelTether Link (Snes9x)`, `neogeo_pixeltether`→`PixelTether Link (FBNeo)`. Otherwise it reads `corename = "..."` from `/opt/muos/share/emulator/retroarch/info/<core file without .so>.info` (override with `SPKIT_RAINFO`).
- It writes a content-directory override at `/opt/muos/share/info/config/<corename>/<rom parent dir name>.cfg` (override with `SPKIT_RACFG`). The first line is `# SPKIT managed`, followed by the same keys as the append-config (aspect_ratio_index 23, custom_viewport_x/y/width/height, video_scale_integer false, input_overlay, input_overlay_enable, input_overlay_opacity 1.0). It is rewritten on every launch, so the panel/HDMI switch keeps working.
- If that file already exists without the marker, it belongs to the user and the hook leaves it untouched. Keep the existing append-config as well.
- Any failure (unknown core name, unwritable dir) leaves everything as before and never blocks the launch.
- `patch.restore` deletes every `*.cfg` under the RA config dir whose first line is `# SPKIT managed`, and removes any dir it emptied that did not exist before (or simply any empty dir whose only file was ours).

---

## Addendum 4 (2026-12-11): Knulli/Batocera-style ROM folder tree

The user disliked the generated folders: many systems were missing, including SNES and GBC. They want the default tree that ArkOS, dArkOS and Knulli ship.

### Task 13: Fixed CFW folder list + muOS assignment
- New `spkit/romtree.py` holds `CFW_FOLDERS`, an ordered list of `(folder, profile_key)` in the Batocera/Knulli short-name convention. It covers every system muOS can run on H700, for example: 3do, amiga, amstradcpc, arcade, atari2600, atari5200, atari7800, atari800, atarist, atomiswave, c64, colecovision, dos, dreamcast, easyrpg, fbneo, fds, gamegear, gb, gba, gbc, gw, intellivision, jaguar, lynx, mame, mastersystem, megadrive, msx1, msx2, n64, naomi, nds, neogeo, neogeocd, nes, ngp, ngpc, odyssey2, openbor, pce, pcecd, pcfx, pico8, pokemini, ports, psp, psx, saturn, scummvm, sega32x, segacd, sg1000, sgb, snes, supergrafx, tic80, vb, vectrex, wswan, wswanc, zxspectrum, plus others muOS supports (chip8, vic20, x68000, pc98, megaduck, supervision, arduboy, doom, quake, cavestory).
- `create_rom_folders` creates each missing folder (case-insensitive match against existing ones). It keeps the `Vertical` subfolders for arcade, fbneo, mame, wswan, wswanc and lynx. It never deletes or renames anything.
- Auto core assignment: for every created or existing folder whose name is not already a key in muOS's `assign.json`, add `folder → system` when exactly one muOS system (from `load_systems`) maps to the same profile key via `profile_for(system, "", "")`. Back up `assign.json` once into the app folder. `assign.json` lives at `/run/muos/storage/info/manifest/assign.json`; take the same fallback roots as `load_systems`. If the match is ambiguous or missing, skip it and report it.
- The result screen shows the number of folders created, the number auto-assigned and the number that need manual assignment (the first few names).

---

## Addendum 5 (2026-12-11): stop using custom viewport

Field test v0.4.0: the bezels appear on stock cores, which shows the content-dir override is loaded. The picture is still shifted right by the left band width and runs under the right bezel. So `custom_viewport_x` applies, but the width/height stay at full screen; muOS's `retroarch.resolution.cfg` (`custom_viewport_width/height` = screen) still wins for those keys. Rather than fight that file, drop custom viewport entirely.

### Task 14: Aspect-ratio + viewport-bias instead of custom viewport
- The hook's cfg (both the content-dir override and the append-config) no longer writes any `custom_viewport_*` key. It writes:
  - `aspect_ratio_index = "20"` (RetroArch "Config" mode)
  - `video_aspect_ratio = "<aspect_w/aspect_h, 6 decimals>"`
  - `video_scale_integer = "false"`
  - `video_viewport_bias_x = "0.500000"`
  - `video_viewport_bias_y` = `"0.000000"` for layout `top` (PSP on the panel: picture flush to the top), else `"0.500000"`
  - plus the overlay keys as now.
  RetroArch then sizes the picture itself to full height (or full width when wider than the screen) and centers it, which matches `viewport()`.
- Diagnostics: each launch the hook also writes `<rom mount>/MUOS/log/spkit_last_launch.txt` (rom mount from `GET_VAR device storage/rom/mount` when available, else `SPKIT_LOGDIR` in tests). It records the core file, the resolved core name, the content dir, the override path written (or why not), the output size, the HDMI state, the profile key and the full cfg text. Failure to write it is ignored.

---

## Addendum 6 (2026-12-11): bezels for Pickles (muxretro)

Field log (v0.5.0) proves the RetroArch path writes the right override for SNES: `snes9x_libretro.so`, core name `Snes9x`, override written to `/opt/muos/share/info/config/Snes9x/SFC.cfg`. muOS 2606 runs NES, every Sega system, N64 and PS1 through **Pickles** (`/opt/muos/frontend/muxretro`, launched by `script/launch/mu-general.sh`), so they never reach our RetroArch hook.
Facts verified in MustardOS/frontend tag 2606.0_Andromeda, `retro/`:
- Settings are INI files under `RETRO_SET_PATH` = `/run/muos/storage/pickles/settings/`. Tiers: `core/<core_name>.ini`, `directory/<crc32>.ini`, `content/<basename>.ini`, applied core > directory > content. Keys live in section `[settings]`. `core_name` comes from `core_get_name(core_path)`; check the source to see whether it is the `.so` stem without `_libretro`.
- `overlay_source`: 0 off (the default), 1 pattern, 2 catalogue, 3 downloaded. `overlay_opacity` is 0–100, default 100.
- With source 2, the image is `load_png_catalogue(catalogue_name, <content name>, <content name>, "default", mux_dim, "overlay/base")`. Effectively that is `/run/muos/storage/info/catalogue/<catalogue>/overlay/base/<W>x<H>/<content or default>.png`, where `<catalogue>` is the folder's assigned catalogue (line 3 of `/run/muos/storage/info/core/<folder>/core.cfg`, via `get_catalogue_name`) and `mux_dim` is `"<W>x<H>/"`.
- Default scaling is `video_scale_fit` with `aspect_ratio_auto`: the picture is aspect-correct and centered at full height. That matches our side layout.

### Task 15: Pickles bezels
- On install, for every muOS system found by `load_systems` (with its `catalogue` field when present, else the system name, the same rule Task 7 uses), write `catalogue/<catalogue>/overlay/base/720x480/default.png` = `<style>/lcd.png` and `.../1280x720/default.png` = `<style>/hdmi.png`. The style comes from `profile_for(system, "", "")`. Skip any profile whose lcd image is fully transparent (GBA on the panel). Back up a pre-existing file and restore it on restore, using the same manifest mechanism as Task 7.
- For every Pickles core that the core manifest assigns to any system (fields / launcher names containing `mu-` or the `muxretro` runtime; read `core.json` shape from a real 2606 `core.json` if one is committed, otherwise accept every libretro core id listed for the system), set `overlay_source=2` and `overlay_opacity=100` in `[settings]` of `/run/muos/storage/pickles/settings/core/<core_name>.ini`. Create the file if missing and keep every other key and section as is. Record the original value (or absence) in the manifest; restore puts it back exactly.
- The stage overlay (libmustage) also reads `.../overlay/base/<dim>/default.png` for RetroArch launches on the panel. It draws the same image at the same geometry, so this is accepted.
