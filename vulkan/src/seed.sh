#!/bin/sh
# Per-game values and shader lists that the N64 core reads from the BIOS folder.
# A settings file without what the core needs is kept next to ours; SP Kit gives it back when the core is removed.
SEED="/opt/muos/share/emulator/vulkan/n64"
BIOS="/run/muos/storage/bios"
INI="$BIOS/Mupen64plus/mupen64plus-pirry.ini"
if [ ! -s "$INI" ] || ! grep -q "^CountPerOp" "$INI"; then
	[ -s "$INI" ] && [ ! -e "$INI.before-vulkan" ] && cp "$INI" "$INI.before-vulkan"
	mkdir -p "${INI%/*}" && cp "$SEED/mupen64plus-pirry.ini" "$INI"
fi
if [ ! -e "$BIOS/ParallelN64/shaders/.pirry" ]; then
	mkdir -p "$BIOS/ParallelN64/shaders"
	for F in "$SEED/shaders"/*; do
		[ -e "$BIOS/ParallelN64/shaders/${F##*/}" ] || cp "$F" "$BIOS/ParallelN64/shaders/"
	done
	: >"$BIOS/ParallelN64/shaders/.pirry"
fi
