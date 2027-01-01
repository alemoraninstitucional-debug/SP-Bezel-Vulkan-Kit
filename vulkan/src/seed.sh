#!/bin/sh
# Per-game values and shader lists that the N64 core reads from the BIOS folder. Never replaces a file.
SEED="/opt/muos/share/emulator/vulkan/n64"
BIOS="/run/muos/storage/bios"
INI="$BIOS/Mupen64plus/mupen64plus-pirry.ini"
if [ ! -s "$INI" ] || ! grep -q "^CountPerOp" "$INI"; then
	mkdir -p "${INI%/*}" && cp "$SEED/mupen64plus-pirry.ini" "$INI"
fi
if [ ! -e "$BIOS/ParallelN64/shaders/.pirry" ]; then
	mkdir -p "$BIOS/ParallelN64/shaders"
	for F in "$SEED/shaders"/*; do
		[ -e "$BIOS/ParallelN64/shaders/${F##*/}" ] || cp "$F" "$BIOS/ParallelN64/shaders/"
	done
	: >"$BIOS/ParallelN64/shaders/.pirry"
fi
