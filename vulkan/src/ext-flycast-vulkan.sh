#!/bin/sh
# Dreamcast: standalone Flycast with Vulkan. Own settings; memory cards are shared with muOS's Flycast.
# If it cannot start, the game opens in muOS's own Flycast.

. /opt/muos/script/var/display.sh
. /opt/muos/script/var/launch.sh
. /opt/muos/share/emulator/vulkan/vulkan.sh

LOG=$(VK_LOG_FILE dreamcast)
APP_DIR="$VK_DIR/flycast"
STOCK_DIR="$MUOS_SHARE_DIR/emulator/flycast"
CFG="$APP_DIR/config/flycast/emu-v2.7.cfg"

SETUP_SDL_ENVIRONMENT
SET_VAR "system" "foreground_process" "flycast"

mkdir -p "${CFG%/*}" "$STOCK_DIR/.local/share/flycast"
[ -s "$CFG" ] || cp "$APP_DIR/emu.cfg" "$CFG"
# The renderer stays Vulkan: this build has no other way to the screen
sed -i 's/^pvr\.rend = .*/pvr.rend = 4/' "$CFG"

# FSR 1 and SP Kit's frame are drawn by libvkpost.so
W="" H=""
if VK_ON_HDMI; then
	READ_VAR W "device" "screen/external/width"
	READ_VAR H "device" "screen/external/height"
else
	READ_VAR W "device" "screen/width"
	READ_VAR H "device" "screen/height"
fi
VKPOST_FSR=1
[ -e "$APP_DIR/no-fsr" ] && VKPOST_FSR=0
VKPOST_FRAME=""
VKPOST_TURN=0
VK_TURNED && VKPOST_TURN=1
FRAME="$APP_DIR/frames/${W}x$H.gz"
if VK_SCREEN_3X2 && [ -r "$FRAME" ] && [ -r "$MUOS_SHARE_DIR/emulator/retroarch/overlays/SPKit/profiles.tsv" ]; then
	gzip -dc "$FRAME" >/tmp/flycast-frame.bin && VKPOST_FRAME=/tmp/flycast-frame.bin
fi

START=$(cut -d. -f1 /proc/uptime)
cd "$APP_DIR" || exit 1
(
	HOME="$APP_DIR"
	XDG_CONFIG_HOME="$APP_DIR/config"
	XDG_DATA_HOME="$STOCK_DIR/.local/share"
	FLYCAST_BIOS_PATH="$MUOS_STORE_DIR/bios/dc/"
	VK_LAYER_PATH="$APP_DIR/layer"
	VK_INSTANCE_LAYERS="VK_LAYER_VKIT_post"
	export HOME XDG_CONFIG_HOME XDG_DATA_HOME FLYCAST_BIOS_PATH VK_LAYER_PATH VK_INSTANCE_LAYERS VKPOST_FSR VKPOST_FRAME VKPOST_TURN
	LD_PRELOAD="$APP_DIR/lib/libsdl2vk.so${LD_PRELOAD:+:$LD_PRELOAD}"
	export LD_PRELOAD
	VK_ENV malisx2-0.8.1 "$APP_DIR/lib:"
	exec ./flycast "$FILE"
) >"$LOG" 2>&1
RC=$?
rm -f /tmp/flycast-frame.bin

if VK_FAILED "$RC" "$START" "$LOG"; then
	printf 'Vulkan did not start: opening the original Flycast\n' >>"$LOG"
	exec /opt/muos/script/launch/ext-flycast.sh "$NAME" "ext-flycast" "$FILE"
fi

exit "$RC"
