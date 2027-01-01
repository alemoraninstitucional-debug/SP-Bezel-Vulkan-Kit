# Licencias y código fuente de lo que instala la parte Vulkan de SP Kit

| Parte | Licencia | Código fuente exacto |
|---|---|---|
| vkbridge, vkpost, sdl2vk, hdmifix, gbm (propios) | GPL-2.0-or-later | En `src/`, junto a este archivo |
| Mupen64Plus-pirry 1.5.1 | GPL-2.0 | **No publicado**, ver abajo |
| Flycast 2.7 (compilación de MustardOS-R36S-port 1.3.4.2) | GPL-2.0 | flyinghead/flycast `5aa091fde632fb332c8d8c34e280d62dc951954c`; parches de lcdyk0517/3326_cores_builds `17ad21027563e70241680686f916829ec00498bd` (`patch/flycast-v2.7*`); `port/patches/flycast-jk` y `port/scripts/build-flycast-jk.sh` de laurorual/MustardOS-R36S-port `v1.3.4.2`. Todo junto en los dos `source-*.zip` de esa versión |
| SoundTouch, dentro de Flycast | LGPL-2.1 | stenzek/soundtouch `b281fda49645c158c2085e1f2e0c3b82c84379ac` |
| PPSSPP 2.0.2 (compilado para SP Kit) | GPL-2.0-or-later | hrydgard/ppsspp `facf1f401c5fe1cf56c66463352c80ec1f2f7419` (v2.0.2, con submódulos) más `ppsspp-2.0.2-vulkan-kit-1.0.2.patch`; opciones en `ppsspp-build.sh` |
| SDL3 y SDL3_ttf | Zlib | libsdl-org/SDL 3.4.22 con `patches/sdl3-3.4.22-mali-fbdev-and-gamepad.patch` de jerson1000/ppsspp-xmb-h700 `82d2fc59aef2e5f285bc6cbdf5e9893ceb249c07` |
| malisx2 0.7.1 y 0.8.1 | MIT | bmdhacks/malisx2, etiquetas `v0.7.1` y `v0.8.1` |
| malisx2 0.8.1 de 32 bits | MIT | bmdhacks/malisx2 `62af14b8` más `malisx2-0.8.1-sp.patch` (en `src/`), incluido el cambio de su copia de Mesa |
| Lua 5.4.8 | MIT | https://www.lua.org/ftp/lua-5.4.8.tar.gz |
| FSR 1 | MIT (AMD) | Los propios shaders instalados |

El texto de la GPL-2.0 está en `GPL-2.0.txt`, y el de la LGPL-2.1 en `SoundTouch-LGPL-2.1.txt`.

## Mupen64Plus-pirry

Su autor lo declara GPL-2.0, pero a fecha 2026-12-30 su repositorio
(pirrypirrypirry/Mupen64Plus-pirry-release) solo contiene el binario, sin código ni enlace a él.
Para uso propio no hay problema. **Quien quiera distribuir SP Kit debe obtener antes ese código**, o
quitar el core del paquete: la GPL obliga a ofrecer la fuente junto con el binario.
