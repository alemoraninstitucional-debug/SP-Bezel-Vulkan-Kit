# SP Bezel Vulkan Kit

App para **muOS 2612** en consolas Anbernic H700. Se instala como un solo archivo `.muxapp` y en la consola aparece como **SP Kit**.

![Marcos en la pantalla de 720x480](docs/img/all_lcd.png)

## Qué hace

- **Marcos (bezels):** un marco por consola en RetroArch y en Pickles, en la pantalla y por HDMI. El juego no se tapa. Requiere una pantalla 3:2 (720x480).
- **Emuladores Vulkan:** N64, PlayStation, Dreamcast y PSP con el driver malisx2 para la Mali-G31. Para las 12 consolas H700 de muOS oficial.
- **PixelTether:** pone marco a sus cores y les ofrece el driver Vulkan ([más abajo](#pixeltether)).
- **Volver atrás:** guarda copia de lo que cambia y lo restaura desde la propia app.

No incluye juegos ni BIOS.

## PixelTether

[PixelTether](https://github.com/alemoraninstitucional-debug) es el proyecto hermano: cores de RetroArch con enlace entre consolas. Los dos funcionan por separado y se complementan:

- **Marcos:** SP Kit detecta los cores de PixelTether instalados y les pone el marco de su consola en RetroArch y en Pickles: Game Boy, Game Boy Color, GBA (sin marco en la pantalla 3:2, que llena entera), NES, SNES, Neo Geo, N64 y PlayStation.
- **Drivers Vulkan:** sus cores de N64 y PlayStation con Vulkan buscan el driver malisx2 0.8.1 que instala SP Kit, en `/opt/muos/share/emulator/vulkan/lib` (64 bits) y `lib32` (32 bits).
- **Código compartido:** el puente Vulkan de PixelTether (`ptvk`) sale de [`vkbridge`](vulkan/src/vkbridge.c), de este repositorio.

Orden recomendado: primero PixelTether y sus cores, después SP Kit.

## Instalar

1. Si usas PixelTether, instálalo o actualízalo primero.
2. Copia el `.muxapp` a la carpeta `ARCHIVE` de la tarjeta e instálalo desde el gestor de archivos de muOS.
3. Abre SP Kit en Aplicaciones y elige "Instalar marcos" o la parte Vulkan.

Después de actualizar PixelTether, pulsa otra vez "Instalar marcos".

## Construir

En Debian 13:

    apt install gcc-aarch64-linux-gnu python3-pil python3-pytest
    python3 vulkan/build.py
    python3 -c "from tools.build_package import build_package; print(build_package(run_overlays=False))"
    python3 -m pytest

`vulkan/build.py` descarga los binarios que faltan y comprueba su hash. Los marcos ya dibujados están en `build/overlays`; `tools/make_overlays.py` los dibuja de nuevo.

| Carpeta | Contenido |
|---|---|
| `spkit/` | La app y los marcos |
| `vkit/` | Instalación de la parte Vulkan |
| `vulkan/` | Código propio, binarios ajenos y licencias ([detalles](vulkan/LEEME.md)) |
| `device/` | Scripts que corren en la consola |
| `tools/`, `tests/` | Construcción y pruebas |

## Estado

La versión 1.1.1 está probada en simulación, no en una consola real. Los cambios de cada versión están en [CHANGELOG.md](CHANGELOG.md).

## Licencias

El origen y la licencia de cada parte Vulkan están en [vulkan/licencias/FUENTES.md](vulkan/licencias/FUENTES.md). El código Vulkan propio es GPL-2.0-or-later. El resto de la app todavía no tiene licencia elegida.

**Antes de distribuir el `.muxapp`:** incluye el core Mupen64Plus-pirry, cuyo autor lo declara GPL-2.0 pero no ha publicado el código. Hay que conseguir ese código o quitar el core.

Las marcas que aparecen en los marcos son de sus dueños. Este proyecto no tiene relación con ellos.
