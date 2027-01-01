#!/bin/sh
# PSP: PPSSPP 2.0.2 with Vulkan. Own settings; saves and states are shared with muOS's PPSSPP.
# If it cannot start, the game opens in muOS's own PPSSPP.

. /opt/muos/script/var/display.sh
. /opt/muos/script/var/launch.sh
. /opt/muos/share/emulator/vulkan/vulkan.sh

LOG=$(VK_LOG_FILE psp)
STOCK_DIR="$MUOS_SHARE_DIR/emulator/ppsspp"
APP_DIR="$MUOS_SHARE_DIR/emulator/ppsspp-vulkan"
PSP_DIR="$APP_DIR/.config/ppsspp/PSP"
SYS_DIR="$PSP_DIR/SYSTEM"
ORIG_FILE="$FILE"

SETUP_SDL_ENVIRONMENT
MUOS_PAD=$SDL_GAMECONTROLLERCONFIG
MUOS_PAD_FILE=$SDL_GAMECONTROLLERCONFIG_FILE
for D in SAVEDATA GAME PPSSPP_STATE Cheats TEXTURES SCREENSHOT; do
	mkdir -p "$STOCK_DIR/.config/ppsspp/PSP/$D"
done

# A failed attempt must not switch this build to OpenGL for good
rm -f "$SYS_DIR/FailedGraphicsBackends.txt"
sed -i -e '/^FailedGraphicsBackends/d' -e '/^DisabledGraphicsBackend/d' -e '/^GraphicsBackend/d' \
	-e 's/^\[Graphics\].*/[Graphics]\nGraphicsBackend = 3 (VULKAN)/' "$SYS_DIR/ppsspp.ini"

# The PSP frame is drawn for the 720x480 screen: off on HDMI and on other screens, back on that one.
# Only our own frame is touched; .hdmi lists the files where it was turned off.
PSP_FRAME() {
	PF_OFF="$PSP_DIR/OVERLAYS/VulkanKit/.hdmi"
	PF_SEC='/^\[DisplayLayout\.Landscape\]/,/^\[/'
	if VK_ON_HDMI || ! VK_SCREEN_3X2; then
		for PF_INI in "$SYS_DIR"/*ppsspp.ini; do
			grep -q '^Overlay = VulkanKit/PSP' "$PF_INI" 2>/dev/null || continue
			grep -qxF "${PF_INI##*/}" "$PF_OFF" 2>/dev/null || printf '%s\n' "${PF_INI##*/}" >>"$PF_OFF"
			sed -i "${PF_SEC}s#^Overlay = VulkanKit/PSP#Overlay = #" "$PF_INI"
		done
	elif [ -e "$PF_OFF" ]; then
		while IFS= read -r PF_INI; do
			[ -f "$SYS_DIR/$PF_INI" ] && sed -i "${PF_SEC}s#^Overlay = *\(\r*\)\$#Overlay = VulkanKit/PSP\1#" "$SYS_DIR/$PF_INI"
		done <"$PF_OFF"
		rm -f "$PF_OFF"
	fi
}
PSP_FRAME

case "$FILE" in
	*.psp)
		GAME=$(basename "$FILE" .psp)
		if [ -e "$STOCK_DIR/.config/ppsspp/PSP/GAME/$GAME/EBOOT.PBP" ]; then
			FILE="$STOCK_DIR/.config/ppsspp/PSP/GAME/$GAME/EBOOT.PBP"
		else
			SUB=$(find "$(dirname "$FILE")" -maxdepth 2 -type d \( -iname "$GAME" -o -iname ".$GAME" \) | head -n 1)
			[ -n "$SUB" ] && [ -e "$SUB/EBOOT.PBP" ] && FILE="$SUB/EBOOT.PBP"
		fi
		;;
esac

# muOS's own SDL numbers the two volume keys first (b0, b1); the SDL used here numbers them last.
# Without this every button is two places off (R3 opened the menu, A and B did nothing).
PAD_MAP() {
	awk '/volumedown:b0,/ && /volumeup:b1,/ {
		n = split($0, f, ","); out = f[1]
		for (i = 2; i <= n; i++) {
			if (f[i] ~ /^volume(down|up):/) continue
			if (f[i] ~ /:b[0-9]+$/) {
				p = index(f[i], ":b")
				f[i] = substr(f[i], 1, p + 1) (substr(f[i], p + 2) - 2)
			}
			out = out "," f[i]
		}
		print out; next
	} { print }'
}
if [ -n "$SDL_GAMECONTROLLERCONFIG" ]; then
	SDL_GAMECONTROLLERCONFIG=$(printf '%s\n' "$SDL_GAMECONTROLLERCONFIG" | PAD_MAP)
fi
if [ -r "$SDL_GAMECONTROLLERCONFIG_FILE" ]; then
	PAD_MAP <"$SDL_GAMECONTROLLERCONFIG_FILE" >/tmp/ppsspp-vulkan-pads.txt &&
		SDL_GAMECONTROLLERCONFIG_FILE=/tmp/ppsspp-vulkan-pads.txt
fi
export SDL_GAMECONTROLLERCONFIG SDL_GAMECONTROLLERCONFIG_FILE

SET_VAR "system" "foreground_process" "PPSSPP"
cd "$APP_DIR" || exit 1

START=$(cut -d. -f1 /proc/uptime)
(
	HOME="$APP_DIR"
	XDG_CONFIG_HOME="$HOME/.config"
	SDL_VIDEO_DRIVER="mali"
	SDL_VIDEODRIVER="mali"
	export HOME XDG_CONFIG_HOME SDL_VIDEO_DRIVER SDL_VIDEODRIVER
	if VK_TURNED; then
		SDL_ROTATION=0
		VKPOST_TURN=1
		VKPOST_FSR=0
		VK_LAYER_PATH="$VK_DIR/flycast/layer"
		VK_INSTANCE_LAYERS="VK_LAYER_VKIT_post"
		LD_PRELOAD="$VK_DIR/lib/libsdl3turn.so${LD_PRELOAD:+:$LD_PRELOAD}"
		export SDL_ROTATION VKPOST_TURN VKPOST_FSR VK_LAYER_PATH VK_INSTANCE_LAYERS LD_PRELOAD
	fi
	VK_ENV malisx2-0.7.1 "$APP_DIR/lib:"
	exec ./PPSSPP --fullscreen --pause-menu-exit "$FILE"
) >"$LOG" 2>&1
RC=$?

if VK_FAILED "$RC" "$START" "$LOG"; then
	printf 'Vulkan did not start: opening the original PPSSPP\n' >>"$LOG"
	SDL_GAMECONTROLLERCONFIG=$MUOS_PAD
	SDL_GAMECONTROLLERCONFIG_FILE=$MUOS_PAD_FILE
	exec /opt/muos/script/launch/ext-ppsspp.sh "$NAME" "ext-ppsspp" "$ORIG_FILE"
fi

exit "$RC"
