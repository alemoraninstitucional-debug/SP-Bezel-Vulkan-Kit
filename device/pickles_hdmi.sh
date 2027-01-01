#!/bin/sh
# Pickles draws games too big and drops the bezel when the active theme has no folder for the
# HDMI resolution. While a game runs, let it read a theme that has one. Nothing is saved:
# the bind mount ends with the game, or at the latest when the console restarts.

PICKLES_HDMI_NODE=/opt/muos/config/theme/active
PICKLES_HDMI_TMP="${MUOS_RUN_DIR:-/run/muos}/pickles_theme"

PICKLES_HDMI_OFF() {
	while grep -q " $PICKLES_HDMI_NODE " /proc/mounts; do
		umount "$PICKLES_HDMI_NODE" 2>/dev/null || umount -l "$PICKLES_HDMI_NODE" 2>/dev/null || break
	done
	rm -f "$PICKLES_HDMI_TMP"
}

PICKLES_HDMI_ON() {
	PICKLES_HDMI_OFF

	PH_MODE=0
	[ -r "${MUOS_RUN_DIR:-/run/muos}/hdmi_mode" ] && IFS= read -r PH_MODE <"${MUOS_RUN_DIR:-/run/muos}/hdmi_mode"
	[ "$PH_MODE" = 1 ] || return 0

	PH_W= PH_H= PH_THEME=
	IFS= read -r PH_W </opt/muos/device/config/screen/external/width
	IFS= read -r PH_H </opt/muos/device/config/screen/external/height
	IFS= read -r PH_THEME <"$PICKLES_HDMI_NODE"
	[ -n "$PH_W" ] && [ -n "$PH_H" ] || return 0

	[ -n "$PH_THEME" ] && [ -d "/run/muos/storage/theme/$PH_THEME/${PH_W}x${PH_H}" ] && return 0
	[ -d "/opt/muos/share/theme/MustardOS/${PH_W}x${PH_H}" ] || return 0

	printf '%s' MustardOS >"$PICKLES_HDMI_TMP" && mount --bind "$PICKLES_HDMI_TMP" "$PICKLES_HDMI_NODE"
	return 0
}
