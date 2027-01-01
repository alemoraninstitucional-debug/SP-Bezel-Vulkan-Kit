# Parte Vulkan de SP Kit

`python3 vulkan/build.py` crea `build/vulkan/` usando solo esta carpeta. En Debian 13:

    apt install gcc-aarch64-linux-gnu python3-pil
    python3 tools/make_overlays.py     # los marcos, una vez
    python3 vulkan/build.py
    python3 tools/build_package.py     # el .muxapp

- `externos.tsv`: cada binario ajeno con versión, licencia, hash y dirección. Si falta uno con dirección se descarga.
- `src/`: lo propio, que se compila siempre. `include/`: cabeceras de libretro y Vulkan de RetroArch 1.22.2.
- `licencias/FUENTES.md`: de dónde sale el código de cada binario.

Cinco archivos no tienen descarga directa y hay que conservarlos en `externos/`:
`PPSSPPSDL.xz` (compilado para SP Kit con el parche de `licencias/`), y `flycast.xz` y
`liblua.so.5.4.8.xz` (sacados de la imagen de MustardOS-R36S-port 1.3.4.2).
`malisx2-0.8.1-sp-armhf.xz` y `vkprobe32` son el driver de 32 bits y su prueba, ver abajo.

## Driver de 32 bits

malisx2 solo se publica en 64 bits y los ports armhf (God of War) no pueden cargarlo. Se compila así, en Debian 13:

    git clone --recursive https://github.com/bmdhacks/malisx2 && cd malisx2 && git checkout 62af14b8
    git apply malisx2-0.8.1-sp.patch     # la parte de mesa/ se aplica igual si es un submódulo: git -C mesa apply -p2
    meson setup b32 --cross-file malisx2-armhf.ini -Dbuildtype=release -Dpoly=disabled
    ninja -C b32 src/libvulkan_malisx2.so

El parche: zona de direcciones y vaciado de caché para procesos de 32 bits, memoria alineada a 16 bytes, no escribir
fuera de la tabla de vértices, y leer los índices que el programa copia en la misma orden que dibuja (Dawn, usado por
Twilight Princess; esto último sirve también en 64 bits). `vkprobe32 DRIVER.so` dibuja un triángulo y comprueba el
resultado: 0 bien, 2 no carga, 3 falla una llamada, 4 imagen incorrecta.

## Por qué hay dos versiones de malisx2

PPSSPP usa la 0.7.1 porque es la que su adaptación al H700 (ppsspp-xmb-h700 0.3-beta) publicó y probó en
consolas con este chip, y la que se confirmó en la RG34XX-SP. N64, PlayStation y Dreamcast usan la 0.8.1.
Según las notas de malisx2, de 0.7.2 a 0.8.1 hay mejoras para la Mali-G31 (menos procesador al dibujar con
índices, más memoria libre), así que unificar podría convenir. No se ha hecho: falta medirlo en la consola.

Para probarlo, en `ext-ppsspp-vulkan.sh` se cambia `VK_ENV malisx2-0.7.1` por `VK_ENV malisx2-0.8.1` y se
comparan los mismos juegos. Si gana la 0.8.1, sobra un archivo de 15 MB.

## Consolas

La lista esta en `vkit/core.py` (`BOARDS`): las 12 placas H700 de muOS oficial. Comparten chip grafico (Mali-G31),
kernel y orden de botones. Cambia la pantalla: 720x480 (RG SP, RG34XX, RG34XX-SP), 640x480, 720x720 (RGCubeXX) y la
RG28XX, de 640x480 con el panel de lado (`screen/orientation` = 90, /dev/fb0 de 480x640).

En la RG28XX, `VKPOST_TURN=1` hace que libvkpost.so muestre al emulador una pantalla de 640x480 y gire el resultado un
cuarto a la izquierda. PPSSPP mide ademas la ventana con SDL3: libsdl3turn.so le da el tamano ya girado.
