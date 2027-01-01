#!/bin/sh
# HELP: Marcos y emuladores Vulkan. Usar despues de PixelTether
# ICON: retroarch

. /opt/muos/script/var/func.sh

SETUP_APP python3

APP_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$APP_DIR" || exit 1

exec /usr/bin/python3 -m spkit.ui
