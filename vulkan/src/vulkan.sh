#!/bin/sh
# Vulkan (malisx2) for one emulator. Sourced by ext-ppsspp-vulkan.sh and ext-flycast-vulkan.sh.
VK_DIR="/opt/muos/share/emulator/vulkan"

# VK_ENV ICD EXTRA_LIBS
VK_ENV() {
	# Without SP Kit's driver, the loader finds the one this muOS declares in /usr/share/vulkan/icd.d
	if [ -r "$VK_DIR/$1.json" ]; then
		VK_DRIVER_FILES="$VK_DIR/$1.json"
		VK_ICD_FILENAMES="$VK_DRIVER_FILES"
		export VK_DRIVER_FILES VK_ICD_FILENAMES
	fi
	SDL_VULKAN_LIBRARY="/usr/lib/libvulkan.so.1"
	LD_LIBRARY_PATH="$2$VK_DIR/lib:/usr/lib"
	export SDL_VULKAN_LIBRARY LD_LIBRARY_PATH
	if VK_ON_HDMI; then
		# The kernel keeps the console panel's row width and timings: see hdmifix.c
		LD_PRELOAD="$VK_DIR/lib/libhdmifix.so${LD_PRELOAD:+:$LD_PRELOAD}"
		export LD_PRELOAD
		cat /sys/class/graphics/fb0/virtual_size /sys/class/graphics/fb0/stride 2>/dev/null
		# Keep the log if the console is switched off with a bad picture
		(sleep 8; sync) >/dev/null 2>&1 &
	fi
}

VK_LOG_FILE() {
	READ_VAR VK_MOUNT "device" "storage/rom/mount"
	mkdir -p "$VK_MOUNT/MUOS/log" 2>/dev/null
	printf '%s/MUOS/log/vulkan_%s.txt' "$VK_MOUNT" "$1"
}

# VK_FAILED CODE START LOG: true when the emulator died by itself while starting
VK_FAILED() {
	VK_SECS=$(($(cut -d. -f1 /proc/uptime) - $2))
	printf 'exit code %s after %s s\n' "$1" "$VK_SECS" >>"$3"
	case "$1" in 0 | 64 | 130 | 137 | 143) return 1 ;; esac
	[ "$VK_SECS" -lt 15 ]
}

# RG28XX: its panel is mounted on its side, so libvkpost.so has to turn the picture
VK_TURNED() {
	VK_ON_HDMI && return 1
	READ_VAR VK_ORIENTATION "device" "screen/orientation"
	[ "${VK_ORIENTATION:-0}" = 90 ]
}

# The frames are drawn for the 720x480 (3:2) screen
VK_SCREEN_3X2() {
	READ_VAR VK_W "device" "screen/internal/width"
	READ_VAR VK_H "device" "screen/internal/height"
	[ "$VK_W" = 720 ] && [ "$VK_H" = 480 ]
}

# muOS picks the output at boot; the driver takes its size from /dev/fb0
VK_ON_HDMI() {
	READ_VAR VK_MODE "config" "boot/device_mode"
	[ "$VK_MODE" = 1 ]
}
