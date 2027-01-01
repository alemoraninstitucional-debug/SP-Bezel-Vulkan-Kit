# Publicar un driver Vulkan nuevo sin sacar otra versión de la app

Desde la 1.1.4, `Actualizar SP Kit` mira primero si hay una app nueva y, si no la hay, lee [`drivers.json`](../drivers.json)
de la rama `main`. Si su `rev` es mayor que la instalada, baja solo los archivos que cambian.

1. Prueba el driver en una consola con N64, PSP, PS1, Dreamcast y God of War.
2. Sube el `.so` a este repositorio: a otra rama, o a un release que **no** sea el "latest" (ese es el de la app).
   Tiene que llevar identificador de compilación (`readelf -n` muestra "Build ID"; se enlaza con `-Wl,--build-id`). Sin
   él SP Kit lo rechaza: PixelTether distingue los drivers por ese dato, y dos consolas enlazadas en N64 podrían separarse.
3. En `drivers.json` sube `rev` en 1, cambia `name` y, en cada archivo que cambie, `version`, `size`, `sha256` y `url`.

`file` no cambia nunca, aunque la versión sea otra: los lanzadores, los cores, PixelTether y los ports buscan el driver
por ese nombre. `url` tiene que ser `https` y de este repositorio. `min_app` es la versión de SP Kit más antigua que
puede usarlo.

La consola guarda lo que tiene en `/opt/muos/share/emulator/vulkan/driver.json`. Al jugador le queda
`Emuladores Vulkan` → `Volver al driver anterior`, que repone el de la app y no vuelve a ofrecer esa `rev`.

Cuando la app traiga ya ese driver, iguala `DRIVER_REV` y `DRIVER_NAME` de `vkit/core.py` a los de `drivers.json`.
