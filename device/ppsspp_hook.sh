# muOS SP Kit PPSSPP launch hook (sourced from ext-ppsspp.sh)
# Optional overrides: SPKIT_CONF (default /opt/muos/config), SPKIT_PPSSPP_INI
# Never calls exit in the caller shell; all work runs in a subshell and any
# failure is a no-op.
#
# With the native frame (PSP/OVERLAYS/SPKit, PPSSPP 2.0+) only the Overlay
# choice follows the screen: on for the console, off for HDMI. A frame the
# user picked, or turned off, inside PPSSPP is left alone.
# Without it (older muOS, Stage Overlay) the picture is moved to the top.

(
    set +e
    ini="${SPKIT_PPSSPP_INI:-/opt/muos/share/emulator/ppsspp/.config/ppsspp/PSP/SYSTEM/ppsspp.ini}"
    conf="${SPKIT_CONF:-/opt/muos/config}"

    [ -f "$ini" ] && [ -w "$ini" ] || exit 0

    dm=""
    if [ -r "$conf/boot/device_mode" ]; then
        IFS= read -r dm < "$conf/boot/device_mode" || :
    fi
    dm=$(printf '%s' "$dm" | tr -d ' \t\r\n')

    tab=$(printf '\t')
    ws="[ $tab]*"
    tmp="$ini.spkit.tmp"

    frame="${ini%/SYSTEM/*}/OVERLAYS/SPKit"
    if [ -f "$frame/overlay.ini" ] && [ -f "$frame/psp.png" ]; then
        # Present while the frame is off only because of HDMI
        off="$frame/.hdmi"
        was_off=0
        [ -e "$off" ] && was_off=1
        SPKIT_HDMI="$dm" SPKIT_OFF="$was_off" LC_ALL=C awk '
            function key_of(s,    p) {
                p = index(s, "=")
                if (!p) return ""
                s = substr(s, 1, p - 1)
                gsub(/^[ \t]+|[ \t]+$/, "", s)
                return s
            }
            function val_of(s) {
                s = substr(s, index(s, "=") + 1)
                gsub(/^[ \t]+|[ \t\r]+$/, "", s)
                return s
            }
            BEGIN {
                BINMODE = 3  # keep CRLF as it is on every awk
                n_set = split("Overlay DisplayStretch DisplayOffsetX DisplayOffsetY DisplayScale DisplayIntegerScale DisplayAspectRatio", names, " ")
                split("SPKit/PSP False 0.500000 0.500000 1.000000 False 1.000000", vals, " ")
                for (i = 1; i <= n_set; i++) want[names[i]] = vals[i]
                # Read from [Graphics] by PPSSPP while the section is missing
                n_old = split("BufferFiltering IgnoreScreenInsets InternalScreenRotation RotateControlsWithScreen EnableCardboardVR CardboardScreenSize CardboardXShift CardboardYShift ImmersiveMode", old, " ")
                for (i = 1; i <= n_old; i++) legacy[old[i]] = 1
            }
            {
                L[NR] = $0
                s = $0
                if (NR == 1) sub(/^\357\273\277/, "", s)
                if (NR == 1 && s ~ /\r$/) cr = "\r"
                gsub(/^[ \t]+|[ \t\r]+$/, "", s)
                if (s ~ /^\[.*\]$/) {
                    sec = s
                    if (s == "[DisplayLayout.Landscape]" && !first) first = NR
                } else if (first && sec == "[DisplayLayout.Landscape]") {
                    k = key_of(s)
                    if (k == "Overlay") { have = 1; cur = val_of(s) }
                    if (k != "") last = NR
                } else if (sec == "[Graphics]") {
                    k = key_of(s)
                    if (k in legacy) carry[++n_carry] = $0
                }
            }
            END {
                if (NR == 0) exit 1
                ours = (cur ~ /^SPKit\//)
                if (ENVIRON["SPKIT_HDMI"] == "1") {
                    if (!ours) exit 1
                    only = 1; want["Overlay"] = ""
                } else {
                    if (ours) exit 1
                    if (have && cur != "") exit 1
                    if (have && ENVIRON["SPKIT_OFF"] != "1") exit 1
                    only = have
                }
                if (last < first) last = first
                sec = ""
                for (i = 1; i <= NR; i++) {
                    s = L[i]
                    if (i == 1) sub(/^\357\273\277/, "", s)
                    gsub(/^[ \t]+|[ \t\r]+$/, "", s)
                    if (s ~ /^\[.*\]$/) sec = s
                    k = (first && sec == "[DisplayLayout.Landscape]" && i > first) ? key_of(s) : ""
                    if (k in want && (!only || k == "Overlay")) {
                        L[i] = k " = " want[k] cr
                        done[k] = 1
                    }
                    print L[i]
                    if (first && i == last) add_missing()
                }
                if (!first) {
                    print cr
                    print "[DisplayLayout.Landscape]" cr
                    for (i = 1; i <= n_carry; i++) print carry[i]
                    add_missing()
                }
            }
            function add_missing(    j) {
                for (j = 1; j <= n_set; j++)
                    if (!(names[j] in done) && (!only || names[j] == "Overlay"))
                        print names[j] " = " want[names[j]] cr
            }
        ' "$ini" > "$tmp"
        rc=$?
        if [ "$rc" = 0 ] && [ -s "$tmp" ]; then
            [ "$dm" = "1" ] && : > "$off"
            cat "$tmp" > "$ini"
        fi
        rm -f "$tmp"
        [ "$dm" = "1" ] || rm -f "$off"
        exit 0
    fi

    if [ "$dm" = "1" ]; then
        sed -e "s/^\\($ws\\)DisplayOffsetY$ws=.*/\\1DisplayOffsetY = 0.500000/" \
            "$ini" > "$tmp" || { rm -f "$tmp"; exit 0; }
    else
        sed -e "s/^\\($ws\\)DisplayOffsetY$ws=.*/\\1DisplayOffsetY = 0.421875/" \
            -e "s/^\\($ws\\)DisplayOffsetX$ws=.*/\\1DisplayOffsetX = 0.500000/" \
            -e "s/^\\($ws\\)DisplayScale$ws=.*/\\1DisplayScale = 1.000000/" \
            -e "s/^\\($ws\\)DisplayStretch$ws=.*/\\1DisplayStretch = False/" \
            "$ini" > "$tmp" || { rm -f "$tmp"; exit 0; }
    fi
    [ -s "$tmp" ] && cat "$tmp" > "$ini"
    rm -f "$tmp"
) >/dev/null 2>&1 || :
