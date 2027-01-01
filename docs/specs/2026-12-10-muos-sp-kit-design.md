# muOS SP Kit — diseño

Fecha: 2026-12-10 · Consola objetivo: Anbernic RG34XXSP (720×480, 3:2) con muOS 2508.x

## Intención
Una app de muOS (menú Aplicaciones) que deja la consola lista en dos pasos:
1. **Crear carpetas de ROMs** con los nombres exactos que muOS reconoce, para que asigne el núcleo solo.
2. **Parche de overlays**: cada sistema usa toda la altura de la pantalla, con un marco decorativo en las franjas libres (laterales; en PSP, una barra abajo). Con HDMI se usan automáticamente overlays 16:9. Se puede **restaurar** todo como estaba.

## Objetivos
- Opción 1 y opción 2 separadas en el menú, más "Restaurar overlays originales".
- El overlay nunca tapa la imagen del juego: cada sistema tiene un viewport fijo y el overlay solo dibuja fuera de él.
- Cambio pantalla/HDMI automático en cada lanzamiento de juego (enfoque A, elegido por el usuario).
- Restaurar deja RetroArch y los scripts de muOS byte a byte como antes del parche.

## No-objetivos
- No toca ROMs, BIOS, partidas guardadas ni el `retroarch.cfg` global.
- No incluye logos ni arte con marca (Nintendo, Sony, etc.): arte original genérico.
- No soporta otras consolas en la v1 (la resolución 720×480 va fija).

## Anti-objetivos (sería un fracaso aunque "funcione")
- Que tras restaurar quede algún archivo del parche o un script de muOS modificado.
- Que el parche rompa el arranque de juegos si muOS se actualiza (el enganche debe fallar de forma segura: si no está, los juegos arrancan normal).

## Restricciones encontradas
- muOS asigna núcleo según el nombre de carpeta, comparado con `MUOS/info/assign.json` → la lista de carpetas se lee de ese archivo en la consola, no se escribe a mano.
- Desde 2508.1 la configuración de RetroArch vive en almacenamiento interno; se usan **archivos de override por núcleo** (`<núcleo>/<núcleo>.cfg`), no el cfg global.
- muOS solo detecta HDMI al encender → la decisión se toma en cada lanzamiento de juego.
- Pantalla 3:2: GBA ocupa la pantalla completa (sin overlay).

## Enfoques considerados
- **A (elegido)**: enganche en el script de muOS que lanza RetroArch; en cada juego detecta HDMI y activa el juego de overlays correcto. Automático; una actualización de muOS puede quitar el enganche (se vuelve a aplicar el parche).
- B: botón manual "modo TV / modo portátil". Descartado: el usuario quiere que sea automático.

## Diseño
**Forma de la app**: carpeta `MUOS/application/SP Kit/` con `mux_launch.sh` (lanzador estándar de muOS) y una UI simple en Python + SDL2 (mismo enfoque probado en PixelTether). Tres entradas: Crear carpetas · Instalar parche de overlays · Restaurar original.

**Carpetas**: lee `assign.json`, crea en `ROMS/` una carpeta por sistema (nombre principal de cada entrada). Si existe SD2 con `ROMS/`, usa SD2; si no, SD1. No borra ni renombra nada existente. Muestra cuántas creó.

**Overlays** (PNG generados en PC por un script, incluidos en el paquete):

| Sistema (ejemplos) | Pantalla 720×480 | HDMI 1280×720 |
|---|---|---|
| NES, SNES, MD, PS1, etc. (4:3) | juego 640×480 en x=40, marcos laterales 40 px | 960×720 en x=160 |
| GB/GBC (10:9) | 533×480 en x=93 | 800×720 en x=240 |
| GBA (3:2) | 720×480 completo, sin overlay | 1080×720 en x=100 |
| PSP (16:9) | 720×405 arriba, barra estilo portátil abajo (75 px) | 1280×720 completo |

Cada override por núcleo fija `aspect_ratio_index` = custom, `custom_viewport_*`, `input_overlay` apuntando a la ruta "activa" y `input_overlay_enable = true`. La tabla final cubre todos los núcleos que trae muOS (el constructor la completa a partir de la lista de núcleos).

**Cambio automático HDMI**: hay dos juegos de overrides (`lcd/` y `hdmi/`) guardados en la carpeta de la app. El enganche, al lanzar un juego, consulta el estado HDMI y copia el juego correspondiente a la carpeta de overrides de RetroArch (solo si cambió). Si algo falla, no hace nada y el juego arranca igual.

**Restaurar**: antes de instalar, la app guarda una copia de cada archivo que va a modificar y un manifiesto de todo lo que crea. Restaurar devuelve las copias, borra lo creado y quita el enganche.

**Cobertura (pedido del usuario)**: overlays para **todos** los sistemas que muOS corre en la RG34XXSP, incluidos los verticales (arcade TATE, WonderSwan vertical, Lynx girado, etc.: juego 3:4 de 360×480 centrado con franjas de 180 px; en HDMI 540×720).

**Estilo (pedido del usuario)**: no "bonitos" genéricos sino que evoquen la consola original: el color de la carcasa, el marco de la pantalla, la forma y disposición de botones/cruceta, rejillas de altavoz, la barra de la PSP. Sin logos, nombres ni marcas registradas (siluetas y colores evocativos, dibujados por script).

## Lo que queda al constructor
- Ruta exacta del script de lanzamiento de RetroArch y de la carpeta de overrides en 2508.x (verificar leyendo el sistema de archivos de muOS).
- Cómo leer el estado HDMI en el H700 (archivo en `/run/muos/` o `/sys/class/drm`).
- Diseño visual de los marcos (original, por sistema, colores sobrios); entregar vistas previas PNG para aprobación.

## Llamadas mías (corregibles)
- Nombre "SP Kit"; SD2 primero para ROMs; GBA sin overlay; PSP en HDMI a pantalla completa; arte generado por script.
- Pruebas: solo vistas previas en PC y una prueba en la consola por el usuario (sin baterías largas, para ahorrar cuota).
