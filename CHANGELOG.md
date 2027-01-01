# Registro de cambios

## 1.1.5 (2027-01-01)

- Al actualizar el driver Vulkan, rechaza los que no llevan identificador de compilacion. PixelTether lo usa para saber
  si dos consolas enlazadas en N64 tienen el mismo driver.

## 1.1.4 (2027-01-01)

- Ya no pide instalar antes los cores de PixelTether: las dos apps son independientes.
- Aviso "Hay cores nuevos: pulsa Instalar marcos" cuando PixelTether ha instalado cores despues de poner los marcos.
- Al borrar el driver Vulkan, solo nombra a PixelTether si sus cores Vulkan estan instalados y no tienen su propio
  driver (lo puede traer desde la 0.10.25).
- El driver Vulkan se puede actualizar solo, sin bajar toda la app: "Actualizar SP Kit" lee `drivers.json` del
  repositorio. Comprueba la descarga y que la consola puede abrir el driver antes de cambiarlo.
- `driver.json`, en la consola, dice que driver esta instalado. "Volver al driver anterior" repone el de la app.
- Los marcos, los emuladores y el driver no cambian: viniendo de la 1.1.3 no hay que volver a instalar nada.
- Probado en simulacion; en consola real, no.

## 1.1.3 (2027-01-01)

- "Instalar emuladores": lista con casillas para elegir N64, PSP, PS1 y Dreamcast. Antes se instalaban los cuatro.
- El driver Vulkan se instala solo si no hay ninguno. Si el propio muOS trae uno (`/usr/share/vulkan/icd.d`), se usa
  ese. Aun asi, la parte Vulkan sigue siendo solo para consolas H700.
- "Desinstalar": casillas con lo que esta instalado. Deshace lo que hizo cada emulador: sus archivos y ajustes, el
  emulador por defecto, los juegos y carpetas que lo tenian elegido, lo que N64 copia a la carpeta BIOS, sus registros y
  los ajustes de marco de su core. Las partidas no se tocan.
- El driver tambien se puede borrar, si lo instalo SP Kit. Al marcarlo se marcan todos los emuladores, que lo necesitan.
- Viniendo de una version anterior, los cuatro salen como instalados: "Reparar los instalados" los pone al dia.
- Un corte de corriente ya no deja archivos temporales a medias.
- Probado en simulacion, tambien sobre la imagen oficial de muOS 2612 para RG34XX-SP; en consola real, no. Los
  emuladores con el driver propio de un muOS no se han probado.

## 1.1.2 (2026-12-31)

- Marcos de Game Boy, Game Boy Color y Game Boy Advance en negro, con las letras GAME BOY y ADVANCE dibujadas como
  en el logo de la consola. Siguen teniendo la luz de encendido.
- Game Boy Advance por HDMI a 720x576: negro liso arriba y abajo, sin nombre ni luz.
- En la pantalla 3:2, Game Boy Advance sigue sin marco: el juego la llena entera.
- Nueva opcion "Actualizar SP Kit": busca la ultima version publicada en GitHub, la comprueba y la instala. Necesita
  WiFi. Si algo falla, se queda la version que habia.
- Los demas marcos y la parte Vulkan no cambian. Despues de actualizar, pulsa otra vez "Instalar marcos".
- Probado en simulacion; en consola real, no.

## 1.1.1 (2026-12-31)

- Marcos para los cores nuevos de PixelTether 0.10.23 (cores 1.5.0): N64 Vulkan y OpenGL, PS1 Vulkan y OpenGL.
  En RetroArch y en Pickles, en la consola y por HDMI. Los demas cores siguen igual.
- Los cores que PixelTether retira (N64 Mupen64Plus-Next y PS1 PCSX-ReARMed) conservan su marco donde sigan
  instalados. Si ya no estan, la app no avisa de archivos que faltan.
- Despues de actualizar PixelTether, pulsa otra vez "Instalar marcos".
- La parte de emuladores Vulkan no cambia.
- Probado en simulacion; en consola real, no.

## 1.1.0 (2026-12-30)

- Los emuladores Vulkan se instalan en las 12 consolas H700 de muOS oficial: RG SP, RG28XX, RG34XX, RG34XX-SP,
  RG35XX 2024, Plus, H, SP y Pro, RG40XX-H, RG40XX-V y RGCubeXX. En cualquier otra la app avisa y no cambia nada.
- Los marcos solo piden una pantalla 3:2 (720x480), sea cual sea el modelo. En las demas la app lo dice y no los pone.
- PSP y Dreamcast no ponen marco en pantallas que no son 3:2.
- RG28XX: su panel va montado de lado. El menu de la app, PSP y Dreamcast giran la imagen
  (`VKPOST_TURN` en libvkpost.so y libsdl3turn.so). N64 y PlayStation ya los gira muOS.
- El menu cabe en 640x480 y en 720x720.
- Probado en simulacion con los datos oficiales de cada consola; en consola real, solo versiones anteriores en la RG34XX-SP.

## 1.0.3 (2026-12-30)

- Driver Vulkan malisx2 0.8.1 para programas de 32 bits, en `share/emulator/vulkan/lib32`, con un programa de
  prueba (`vkprobe32`). Experimental: solo probado en simulacion. Los emuladores no lo usan y su driver no cambia.
  El port de God of War lo coge de ahi si esta instalado.

## 1.0.2 (2026-12-30)

- Los emuladores Vulkan solo se instalan en la RG34XX-SP. En otra consola la app avisa y no cambia nada.
- Si ya habia un core u otro archivo con el mismo nombre, se guarda una copia en
  `share/emulator/vulkan-originals` y "Quitar y volver al original" lo devuelve. Actualizar no pisa esa copia.
- El paquete entero se comprueba antes de escribir el primer archivo.
- Si se va la luz al instalar o quitar, la app dice "incompleto" y basta con repetir la accion.
- vkbridge: rechaza los formatos de imagen que no conoce y lo escribe en el registro.
- La parte Vulkan se construye desde una carpeta limpia (`vulkan/build.py`), con hashes y licencias.
- Fuera lo que ya no se usaba: `ext-n64-vulkan.sh`, `retroarch.vulkan.cfg` y las licencias de RetroArch y
  del cargador de Vulkan, que no van en el paquete.

## 1.0.1 (2026-12-30)

- N64 con Vulkan aparece una sola vez en la lista: el core, que se abre en Pickles o en RetroArch.
  La opcion "(externo)" se quita y las carpetas o juegos que la usaban pasan al core en Pickles.
- "Quitar y volver al original" devuelve tambien las elecciones guardadas por carpeta y por juego.

## 1.0.0 (2026-12-30)

- Una sola app: SP Kit incluye ahora lo que hacía Vulkan Kit. Menú con "Marcos (bezels)" y
  "Emuladores Vulkan". PixelTether sigue siendo una app aparte y sus cores reciben marco.
- Vulkan por HDMI: PSP y N64 ya no usan el ancho de línea ni los tiempos de la pantalla interna.
- N64 y PlayStation con Vulkan como cores: se abren en RetroArch y en Pickles
  (`mupen64plus_vulkan`, `swanstation_vulkan`).
- Dreamcast con Vulkan (Flycast 2.7), con marco y FSR1 opcional.

## 0.8.2 (2026-12-29)

- Pickles por HDMI: si el tema activo no trae la resolución de la tele, la imagen se salía de la
  pantalla y faltaba el marco. Mientras dura el juego, Pickles lee el tamaño de MustardOS. El tema
  guardado no cambia.
- Marcos de Pickles también para HDMI a 720x576.
- El estado detecta si una actualización de muOS quitó algún enganche, o si faltan los marcos en la
  tarjeta puesta. Entonces "Instalar parche" pasa a llamarse "Reparar parche de overlays".
- Si el arreglo ya estaba puesto a mano, SP Kit lo adopta sin duplicarlo. "Restaurar original" quita
  solo esos bloques y el script.

## 0.8.1 (2026-12-29)

- PPSSPP independiente en muOS 2612: bezel con el marco nativo de PPSSPP 2.0.2
  (`PSP/OVERLAYS/SPKit`). La 0.8.0 decía por error que no era posible.
- En HDMI el marco se apaga y vuelve al arrancar otra vez en la consola. Si eliges otro marco o lo
  quitas desde PPSSPP, SP Kit lo respeta.
- En `ppsspp.ini` solo cambia `[DisplayLayout.Landscape]`. "Restaurar original" devuelve los valores
  previos y borra solo `OVERLAYS/SPKit`.
- PPSSPP y N64 de Vulkan Kit: no se toca ningún archivo suyo.
- N64 con Vulkan (Mupen64Plus-pirry) recibe el bezel de N64.

## 0.8.0 (2026-12-29)

Compatible con muOS 2612 Supernova. Sigue funcionando en 2606 y anteriores.

- Orden de uso: **primero PixelTether** (instala los cores), **después SP Kit**. La app avisa si no
  encuentra los cores, pero deja continuar. Si se instalan más tarde, basta con repetir
  "Instalar parche de overlays".
- Rutas nuevas de 2612 (`/opt/muos/device/config`), con las antiguas como alternativa.
- Lectura de los sistemas en subcarpetas por marca (114 de 114).
- Consola o HDMI: manda el modo con el que arrancó muOS (`config/boot/device_mode`), no el cable.
  muOS solo cambia de pantalla al arrancar.
- PlayStation 2 ya no recibe el bezel de PlayStation.
- `lr-general.sh` y `ext-ppsspp.sh` se comprueban antes de tocarlos. La copia se renueva si muOS los
  actualizó, y nunca se restaura una copia antigua encima de una versión nueva.
- PPSSPP independiente: sin bezel en 2612 (corregido en 0.8.1). En RetroArch y Pickles sí hay.
- Al restaurar, en `ppsspp.ini` solo se devuelven las claves de imagen.
- No se tocan gobernadores, `info/content`, cores, `.info` ni los manifiestos de PixelTether.

## 0.7.0

- Cores PixelTether Link con sus nombres nuevos, incluidos PS1 y N64.

## 0.6.0

- Bezels en Pickles.
