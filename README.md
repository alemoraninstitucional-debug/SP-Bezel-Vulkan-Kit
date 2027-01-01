# SP Bezel Vulkan Kit

Bezels and Vulkan emulators for **muOS 2612** on Anbernic H700 handhelds. It installs as a single `.muxapp` file and shows up on the console as **SP Kit**.

**Which consoles is it for?**

- **Vulkan emulators: every H700 console supported by official muOS.** That means the RG SP, RG28XX, RG34XX, RG34XX-SP, RG35XX 2024, RG35XX Plus, RG35XX-H, RG35XX-SP, RG35XX Pro, RG40XX-H, RG40XX-V and RG CubeXX. They share the same Mali-G31 graphics chip, so they use the same driver.
- **Bezels: made for the RG34XX and RG34XX-SP.** They are drawn for a 3:2 screen (720x480), so they also fit the RG SP. On the other consoles the app skips them and the emulators still install.

So far the only real console it has run on is an RG34XX-SP, with version 1.0.0. On the others, compatibility has only been checked in simulation.

**[Español más abajo](#español)**

![Bezels on the 720x480 screen](docs/img/all_lcd.png)

## What it does

- **Bezels:** one bezel per system in RetroArch and Pickles, on the built-in screen and over HDMI. They never cover the game. They need a 3:2 screen (720x480).
- **Vulkan emulators:** N64, PSP, PlayStation and Dreamcast through malisx2, an open-source Vulkan driver, on the Mali-G31. For the 12 H700 consoles supported by official muOS.
- **PixelTether support:** gives its cores a bezel and works with its Vulkan cores ([details](#pixeltether)).
- **ROM folders:** creates the folder names muOS recognises.
- **Undo:** backs up what it changes and restores it from the app itself.

No games or BIOS files are included. The app's menus are in Spanish; the steps below give the exact labels.

## Install

1. Download the `.muxapp` from the [latest release](https://github.com/alemoraninstitucional-debug/SP-Bezel-Vulkan-Kit/releases/latest), copy it to the `ARCHIVE` folder of your SD card and install it from muOS.
2. Open **SP Kit** under Applications:
   - Bezels: `Marcos (bezels)` → `Instalar marcos`
   - Vulkan: `Emuladores Vulkan` → `Instalar emuladores`, then tick the ones you want

PlayStation and Dreamcast need one more step: see [Vulkan drivers, cores and emulators](#vulkan-drivers-cores-and-emulators).

To undo: `Quitar marcos` removes the bezels, and `Emuladores Vulkan` → `Desinstalar` lets you tick which Vulkan emulators to remove, and the driver too.

If you use [PixelTether](#pixeltether), install its cores before the bezels. When it adds cores later, SP Kit tells you to run `Instalar marcos` again.

**Updating.** From 1.1.2 on, `Actualizar SP Kit` in the main menu downloads the newest published release over Wi-Fi, checks its SHA-256 and installs it. Then run `Instalar marcos` again, and `Instalar emuladores` → `Reparar los instalados`, if you use them. From 1.1.4 on, when the app is already the newest it also looks in [`drivers.json`](drivers.json) for a newer Vulkan driver and downloads only that. `Emuladores Vulkan` → `Volver al driver anterior` undoes it.

## Vulkan drivers, cores and emulators

**What a driver is for here.** Vulkan is a way for an emulator to talk to the graphics chip. It needs a driver written for that chip, and SP Kit installs one for the H700's Mali-G31: [malisx2](https://github.com/bmdhacks/malisx2). It is installed only when there is none: if your muOS already declares its own Vulkan driver in `/usr/share/vulkan/icd.d`, the emulators use that one (this case has not been tested with real games). You don't have to download or configure anything else.

**What gets installed.** The driver alone doesn't change any game, so SP Kit also installs emulators and cores that use it:

| System | What you get | Opens in | Driver | After installing |
|---|---|---|---|---|
| N64 | Mupen64Plus Vulkan (Mupen64Plus-pirry core) | Pickles or RetroArch | malisx2 0.8.1 | Default, in Pickles |
| PSP | PPSSPP Vulkan (2.0.2) | Standalone | malisx2 0.7.1 | Default |
| PlayStation | SwanStation Vulkan (uses muOS's own SwanStation core) | Pickles or RetroArch | malisx2 0.8.1 | Choose it in the core list |
| Dreamcast | Flycast Vulkan (2.7) | Standalone | malisx2 0.8.1 | Choose it in the core list |

PSP uses 0.7.1 because that is the version its H700 build was published and tested with.

**How to install it**

1. In SP Kit, open `Emuladores Vulkan` → `Instalar emuladores`, tick the emulators you want and press `Instalar`. All four need about 190 MB free on the system card. The app checks the console, the free space and its own files before it changes anything.
2. If you chose them, N64 and PSP games now open with Vulkan. If you had picked another emulator for a folder or game, that choice stays until you change it.
3. For PlayStation and Dreamcast, open the core list for the folder or game and pick **SwanStation Vulkan** or **Flycast Vulkan**.

**What happens to the stock emulators.** They stay installed, and you can choose them again in the core list. The driver lives in its own folder and isn't set system-wide: only programs that ask for it use it. If the Vulkan version of PSP or Dreamcast crashes while starting, the stock emulator opens instead.

**Where the files go**

| Path under `/opt/muos/share` | Contents |
|---|---|
| `emulator/vulkan/lib` | 64-bit malisx2 0.7.1 and 0.8.1 |
| `emulator/vulkan/lib32` | 32-bit malisx2 0.8.1, for ports and 32-bit cores (experimental) |
| `emulator/vulkan/flycast`, `emulator/ppsspp-vulkan` | Flycast and PPSSPP |
| `core` | The N64 and PlayStation cores |

muOS's RetroArch and Pickles don't draw with Vulkan themselves. For N64 and PlayStation, a small bridge ([`vkbridge`](vulkan/src/vkbridge.c)) runs the core's Vulkan renderer and hands the finished picture to them.

**How to remove it.** `Desinstalar` lists what is installed. For each emulator you tick, SP Kit undoes what it did: files and settings, the default emulator, folders and games set to it, what N64 copies to the BIOS folder, and its bezel settings. Saves are kept. The driver is a separate checkbox, shown only if SP Kit installed it; ticking it ticks every emulator, because none of them works without it. God of War uses that driver too, and so do PixelTether's Vulkan cores unless they have their own.

## PixelTether

[PixelTether](https://github.com/alemoraninstitucional-debug/pixeltether) is the sister project: RetroArch cores with console-to-console link play. Each works on its own, and they complement each other:

- **Bezels:** SP Kit detects the installed PixelTether cores and gives them their system's bezel in RetroArch and Pickles: Game Boy, Game Boy Color, NES, SNES, Neo Geo, N64 and PlayStation. GBA fills the 3:2 screen, so it has no bezel there.
- **Vulkan driver:** neither app needs the other. Since 0.10.25 PixelTether can install its own driver; if SP Kit's is there, it uses that one. Each app removes only what it installed.
- **Shared code:** PixelTether's Vulkan bridge (`ptvk`) comes from [`vkbridge`](vulkan/src/vkbridge.c) in this repository.

The order only matters for the bezels: put them after installing the cores.

## Build

On Debian 13:

    apt install gcc-aarch64-linux-gnu python3-pil python3-pytest
    python3 vulkan/build.py
    python3 -c "from tools.build_package import build_package; print(build_package(run_overlays=False))"
    python3 -m pytest

`vulkan/build.py` downloads the missing binaries and checks their hashes. The finished bezels are in `build/overlays`; `tools/make_overlays.py` draws them again.

| Folder | Contents |
|---|---|
| `spkit/` | The app and the bezels |
| `vkit/` | Installer for the Vulkan part |
| `vulkan/` | Our own code, third-party binaries and licences ([details, in Spanish](vulkan/LEEME.md)) |
| `device/` | Scripts that run on the console |
| `tools/`, `tests/` | Build and tests |

## Status

Version 1.1.4 has been tested in simulation, including the official muOS 2612 image for the RG34XX-SP, but not on a real console. Version 1.0.0 was confirmed working on an RG34XX-SP. Changes are listed in [CHANGELOG.md](CHANGELOG.md) (in Spanish).

## Credits

SP Kit stands on other people's work. Thank you to everyone below and to all their contributors. Listing them here doesn't mean they endorse this project.

| Part | Project and people | Licence |
|---|---|---|
| System | [MustardOS (muOS)](https://muos.dev), by the [MustardOS team](https://github.com/MustardOS) and its [community](https://community.muos.dev) | See the project |
| Vulkan driver | [malisx2](https://github.com/bmdhacks/malisx2), by [bmdhacks](https://github.com/bmdhacks) and [ARMSX2](https://github.com/ARMSX2/ARMSX2) | MIT |
| Base of the driver | [Mesa](https://www.mesa3d.org) ([source](https://gitlab.freedesktop.org/mesa/mesa)) | MIT and others |
| N64 core | [Mupen64Plus-pirry](https://github.com/pirrypirrypirry/Mupen64Plus-pirry-release), by [pirrypirrypirry](https://github.com/pirrypirrypirry) | GPL-2.0 |
| Base of the N64 core | [mupen64plus-pow2](https://github.com/beebono/mupen64plus-pow2) by [beebono](https://github.com/beebono), [Mupen64Plus](https://github.com/mupen64plus), [GLideN64](https://github.com/gonetz/GLideN64) by [gonetz](https://github.com/gonetz), and the Vulkan layer of [parallel-n64](https://github.com/libretro/parallel-n64) | See each project |
| PSP emulator | [PPSSPP](https://www.ppsspp.org) ([source](https://github.com/hrydgard/ppsspp)), by [Henrik Rydgård](https://github.com/hrydgard) and contributors, including code from [PSPSDK](https://github.com/pspdev/pspsdk) | GPL-2.0 or later |
| PPSSPP on the H700 | [ppsspp-xmb-h700](https://github.com/jerson1000/ppsspp-xmb-h700), by [jerson1000](https://github.com/jerson1000): SDL3 patch, libraries and assets | GPL-2.0 or later |
| PlayStation core | [SwanStation](https://github.com/libretro/swanstation), by [libretro](https://github.com/libretro), from [DuckStation](https://github.com/stenzek/duckstation) by [stenzek](https://github.com/stenzek). SP Kit uses the copy that comes with muOS | See each project |
| Dreamcast emulator | [Flycast](https://github.com/flyinghead/flycast), by [flyinghead](https://github.com/flyinghead) and contributors | GPL-2.0 |
| Flycast build | [3326_cores_builds](https://github.com/lcdyk0517/3326_cores_builds) by [lcdyk0517](https://github.com/lcdyk0517), [jokubasver](https://github.com/jokubasver), and [MustardOS-R36S-port](https://github.com/laurorual/MustardOS-R36S-port) by [laurorual](https://github.com/laurorual) | GPL-2.0 |
| Audio in Flycast | [SoundTouch](https://www.surina.net/soundtouch/) by Olli Parviainen, in [stenzek's version](https://github.com/stenzek/soundtouch) | LGPL-2.1 |
| Frontend and headers | [RetroArch](https://www.retroarch.com) ([source](https://github.com/libretro/RetroArch)) and the libretro API, by the [libretro team](https://github.com/libretro) | Headers: MIT |
| Vulkan headers | [Khronos Group](https://github.com/KhronosGroup/Vulkan-Headers), Valve and LunarG | Apache-2.0 |
| Upscaling | [FidelityFX Super Resolution 1](https://github.com/GPUOpen-Effects/FidelityFX-FSR) by [AMD](https://gpuopen.com/fidelityfx-superresolution/), through [this Shadertoy port](https://www.shadertoy.com/view/stXSWB) | MIT |
| Libraries | [SDL](https://github.com/libsdl-org/SDL) and [SDL_ttf](https://github.com/libsdl-org/SDL_ttf) by [Sam Lantinga](https://github.com/slouken) and contributors (Zlib); [Lua](https://www.lua.org) by PUC-Rio (MIT) | Zlib, MIT |
| Bezel drawing | [Pillow](https://python-pillow.org) ([source](https://github.com/python-pillow/Pillow)), used on the PC to generate the images | See the project |

Exact versions, commits and patches are in [FUENTES.md](vulkan/licencias/FUENTES.md). If your work is missing or credited incorrectly, please open an issue and it will be fixed.

## Licences

The origin and licence of each Vulkan component are in [vulkan/licencias/FUENTES.md](vulkan/licencias/FUENTES.md) (in Spanish). Our own Vulkan code is GPL-2.0-or-later. No licence has been chosen yet for the rest of the app.

**N64 core:** Mupen64Plus-pirry is the work of [pirrypirrypirry](https://github.com/pirrypirrypirry), not ours. SP Kit includes the binary of its [1.5.1 release](https://github.com/pirrypirrypirry/Mupen64Plus-pirry-release) unmodified. It is GPL-2.0, and we have not found its source code published, so we cannot offer it here.

Trademarks shown on the bezels belong to their owners. This project is not affiliated with them.

## Español

App para **muOS 2612** en consolas Anbernic H700. En la consola aparece como **SP Kit**.

**¿Para qué consolas es?**

- **Emuladores Vulkan: todas las consolas H700 de muOS oficial.** Son la RG SP, RG28XX, RG34XX, RG34XX-SP, RG35XX 2024, RG35XX Plus, RG35XX-H, RG35XX-SP, RG35XX Pro, RG40XX-H, RG40XX-V y RG CubeXX. Comparten el chip gráfico Mali-G31, así que usan el mismo driver.
- **Marcos: pensados para la RG34XX y la RG34XX-SP.** Están dibujados para una pantalla 3:2 (720x480), así que también sirven en la RG SP. En las demás consolas la app no los pone, pero los emuladores sí se instalan.

La única consola real en la que ha funcionado hasta ahora es una RG34XX-SP, con la versión 1.0.0. En las demás, la compatibilidad solo está comprobada en simulación.

- **Marcos (bezels):** uno por sistema en RetroArch y Pickles, en la pantalla y por HDMI, sin tapar el juego. Solo para pantallas 3:2 (720x480).
- **Emuladores Vulkan:** N64, PSP, PlayStation y Dreamcast con el driver malisx2, en las 12 consolas H700 de muOS oficial.
- **PixelTether:** pone marco a sus cores. Para Vulkan, las dos apps son independientes: PixelTether puede instalar su propio driver y, si está el de SP Kit, usa ese.
- **Volver atrás:** guarda copia de lo que cambia y lo restaura desde la app.

**Instalar:**

1. Descarga el `.muxapp` de la [última versión](https://github.com/alemoraninstitucional-debug/SP-Bezel-Vulkan-Kit/releases/latest), cópialo a la carpeta `ARCHIVE` de la tarjeta e instálalo desde muOS.
2. Abre SP Kit en Aplicaciones y elige `Marcos (bezels)` → `Instalar marcos`, o `Emuladores Vulkan` → `Instalar emuladores` y marca los que quieras.

Si usas PixelTether, instala sus cores antes de poner los marcos. Si añade cores más tarde, SP Kit te avisa para que pulses otra vez `Instalar marcos`.

**Actualizar:** desde la 1.1.2, `Actualizar SP Kit` descarga por WiFi la última versión publicada, la comprueba y la instala. Después repite `Instalar marcos`, e `Instalar emuladores` → `Reparar los instalados`, si los usas. Desde la 1.1.4, si la app ya es la última, mira también en [`drivers.json`](drivers.json) si hay un driver Vulkan nuevo y baja solo eso. `Emuladores Vulkan` → `Volver al driver anterior` lo deshace.

### Drivers, cores y emuladores Vulkan

Vulkan es la forma en que un emulador se comunica con el chip gráfico, y necesita un driver hecho para ese chip. SP Kit instala el de la Mali-G31 de las H700, **malisx2**, junto con los emuladores que elijas. Si tu muOS ya trae uno en `/usr/share/vulkan/icd.d`, usa ese (caso sin probar con juegos reales). No hay que descargar ni configurar nada más.

| Sistema | Qué instala | Dónde se abre | Driver | Después de instalar |
|---|---|---|---|---|
| N64 | Mupen64Plus Vulkan | Pickles o RetroArch | malisx2 0.8.1 | Por defecto, en Pickles |
| PSP | PPSSPP Vulkan 2.0.2 | Emulador aparte | malisx2 0.7.1 | Por defecto |
| PlayStation | SwanStation Vulkan | Pickles o RetroArch | malisx2 0.8.1 | Elígelo en la lista de cores |
| Dreamcast | Flycast Vulkan 2.7 | Emulador aparte | malisx2 0.8.1 | Elígelo en la lista de cores |

Se instala con `Emuladores Vulkan` → `Instalar emuladores`, marcando los que quieras. Los cuatro necesitan unos 190 MB libres en la tarjeta del sistema. Los emuladores de muOS siguen ahí y puedes volver a elegirlos. El driver queda en su propia carpeta: solo lo usan los programas que lo piden. `Desinstalar` muestra casillas con lo instalado, deshace los cambios de cada emulador que marques y conserva tus partidas. El driver tiene su propia casilla si lo instaló SP Kit; al marcarla se marcan todos los emuladores, porque lo necesitan. God of War también lo usa, y los cores Vulkan de PixelTether si no tienen el suyo.

No incluye juegos ni BIOS. La 1.1.4 está probada en simulación, también sobre la imagen oficial de muOS 2612 para la RG34XX-SP, pero no en una consola real.

### Créditos

SP Kit se apoya en el trabajo de otras personas. Gracias al equipo de MustardOS y a los autores y colaboradores de malisx2, Mesa, [Mupen64Plus-pirry](https://github.com/pirrypirrypirry/Mupen64Plus-pirry-release) (el core de N64, de [pirrypirrypirry](https://github.com/pirrypirrypirry)), mupen64plus-pow2, Mupen64Plus, GLideN64, parallel-n64, PPSSPP, ppsspp-xmb-h700, SwanStation, DuckStation, Flycast, RetroArch, SDL, Lua y FSR. La lista completa, con enlaces y licencias, está en [Credits](#credits). Si falta alguien o hay un error, abre un issue y lo corregimos.
