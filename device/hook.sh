# muOS SP Kit RetroArch launch hook (sourced from lr-general.sh)
# Inputs: CORE, FILE, RA_ARGS
# Optional overrides: SPKIT_DIR, SPKIT_DEV, SPKIT_CONF, SPKIT_OUT, SPKIT_RAINFO, SPKIT_RACFG, SPKIT_LOGDIR
# Never calls exit in the caller shell; all work runs in a subshell.

if (
    set +e
    dir="${SPKIT_DIR:-/opt/muos/share/emulator/retroarch/overlays/SPKit}"
    dir="${dir%/}"
    dev="${SPKIT_DEV:-/opt/muos/device/config}"
    # muOS before 2612 kept the device values here
    [ -n "${SPKIT_DEV:-}" ] || [ -d "$dev/screen" ] || dev=/run/muos/device
    conf="${SPKIT_CONF:-}"
    [ -n "$conf" ] || [ -n "${SPKIT_DEV:-}" ] || conf=/opt/muos/config
    out="${SPKIT_OUT:-/tmp/spkit.cfg}"
    tsv="$dir/profiles.tsv"

    [ -r "$tsv" ] || exit 1

    _cr=$(printf '\r')
    _read_val() {
        _v=""
        if [ -r "$1" ]; then
            IFS= read -r _v < "$1" || :
        fi
        _v="${_v%"$_cr"}"
        _t="${_v%%[! 	]*}"
        _v="${_v#"$_t"}"
        _t="${_v##*[! 	]}"
        _v="${_v%"$_t"}"
    }

    _is_pos_int() {
        case "$1" in
            ''|*[!0-9]*) return 1 ;;
            *) [ "$1" -gt 0 ] ;;
        esac
    }

    hdmi=0
    _read_val "$dev/screen/hdmi"
    hdmi_node="$_v"
    if [ -n "$hdmi_node" ] && [ -r "$hdmi_node" ]; then
        _read_val "$hdmi_node"
        if [ "$_v" = "1" ]; then
            hdmi=1
        fi
    fi
    # muOS picks the display once, at boot: a cable plugged or pulled later
    # does not move the picture, so its own mode wins over the cable state.
    if [ -n "$conf" ]; then
        _read_val "$conf/boot/device_mode"
        case "$_v" in
            0|1) hdmi="$_v" ;;
        esac
    fi

    mode="lcd"
    out_w=""
    out_h=""
    if [ "$hdmi" = "1" ]; then
        _read_val "$dev/screen/external/width"
        ext_w="$_v"
        _read_val "$dev/screen/external/height"
        ext_h="$_v"
        if _is_pos_int "$ext_w" && _is_pos_int "$ext_h"; then
            mode="hdmi"
            out_w="$ext_w"
            out_h="$ext_h"
        fi
    fi

    if [ "$mode" = "lcd" ]; then
        _read_val "$dev/screen/width"
        lcd_w="$_v"
        _read_val "$dev/screen/height"
        lcd_h="$_v"
        if _is_pos_int "$lcd_w" && _is_pos_int "$lcd_h"; then
            out_w="$lcd_w"
            out_h="$lcd_h"
        else
            out_w=720
            out_h=480
        fi
    fi

    awk_out=$(
        LC_NUMERIC=C \
        SPKIT_FILE="${FILE:-}" \
        SPKIT_CORE="${CORE:-}" \
        SPKIT_DIR_VAL="$dir" \
        SPKIT_MODE="$mode" \
        SPKIT_OUT_W="$out_w" \
        SPKIT_OUT_H="$out_h" \
        awk '
            function normalize(s) {
                s = tolower(s)
                gsub(/[^a-z0-9]+/, " ", s)
                sub(/^ +/, "", s)
                sub(/ +$/, "", s)
                return s
            }

            function round_div(num, den,    q, r, twice_r) {
                q = int(num / den)
                r = num % den
                twice_r = 2 * r
                if (twice_r > den) return q + 1
                if (twice_r < den) return q
                return (q % 2 == 0) ? q : q + 1
            }

            function match_keywords(text,    norm, padded, k, kw, l, best_len, best_idx) {
                norm = normalize(text)
                if (norm == "") return 0
                padded = " " norm " "
                best_len = 0
                best_idx = 0
                for (k = 1; k <= n_kw; k++) {
                    kw = kw_str[k]
                    l = length(kw)
                    if (l > best_len && index(padded, " " kw " ") > 0) {
                        best_len = l
                        best_idx = kw_prof[k]
                    }
                }
                return best_idx
            }

            BEGIN {
                FS = "\t"
                n_prof = 0
                n_kw = 0
                n_core = 0
            }

            {
                sub(/\r$/, "")
                if (NF < 5) next
                n_prof++
                p_key[n_prof] = $1
                p_aw[n_prof] = $2 + 0
                p_ah[n_prof] = $3 + 0
                p_layout[n_prof] = $4
                p_style[n_prof] = $5
                prof_by_key[$1] = n_prof

                if ($6 != "") {
                    nk = split($6, tmp_k, ",")
                    for (i = 1; i <= nk; i++) {
                        kw = normalize(tmp_k[i])
                        if (kw != "") {
                            n_kw++
                            kw_str[n_kw] = kw
                            kw_prof[n_kw] = n_prof
                        }
                    }
                }
                if ($7 != "") {
                    nc = split($7, tmp_c, ",")
                    for (i = 1; i <= nc; i++) {
                        cp = tolower(tmp_c[i])
                        if (cp != "") {
                            n_core++
                            core_str[n_core] = cp
                            core_prof[n_core] = n_prof
                        }
                    }
                }
            }

            END {
                if (n_prof == 0) exit 1

                rom_path = ENVIRON["SPKIT_FILE"]
                core_file = ENVIRON["SPKIT_CORE"]
                spkit_dir = ENVIRON["SPKIT_DIR_VAL"]
                mode = ENVIRON["SPKIT_MODE"]
                out_w = ENVIRON["SPKIT_OUT_W"] + 0
                out_h = ENVIRON["SPKIT_OUT_H"] + 0

                if (out_w <= 0 || out_h <= 0) {
                    out_w = 720
                    out_h = 480
                    mode = "lcd"
                }

                # Directory segments excluding the ROM filename
                p = rom_path
                gsub(/\\/, "/", p)
                n_parts = split(p, parts, "/")
                n_dir = 0
                for (i = 1; i < n_parts; i++) {
                    if (parts[i] != "") {
                        n_dir++
                        dir_segs[n_dir] = parts[i]
                    }
                }

                matched = 0

                # 1. /Vertical/ or /TATE/ path segment (case-insensitive)
                for (i = 1; i <= n_dir; i++) {
                    ls = tolower(dir_segs[i])
                    if (ls == "vertical" || ls == "tate") {
                        matched = prof_by_key["vertical"] + 0
                        break
                    }
                }

                # 2. Keyword match against ROM parent folder names (walk up to folder right below ROMS)
                if (matched == 0 && n_dir > 0) {
                    roms_idx = 0
                    for (i = 1; i <= n_dir; i++) {
                        if (tolower(dir_segs[i]) == "roms") {
                            roms_idx = i
                        }
                    }
                    n_cand = 0
                    if (roms_idx > 0) {
                        if (roms_idx < n_dir) {
                            n_cand++
                            cands[n_cand] = dir_segs[roms_idx + 1]
                            for (i = n_dir; i >= roms_idx + 2; i--) {
                                n_cand++
                                cands[n_cand] = dir_segs[i]
                            }
                        }
                    } else {
                        n_cand++
                        cands[n_cand] = dir_segs[n_dir]
                    }
                    for (i = 1; i <= n_cand; i++) {
                        matched = match_keywords(cands[i])
                        if (matched > 0) break
                    }
                }

                # 3. Core filename prefix match
                if (matched == 0 && core_file != "") {
                    base = core_file
                    gsub(/\\/, "/", base)
                    sub(/^.*\//, "", base)
                    base = tolower(base)
                    if (base != "") {
                        best_len = 0
                        best_idx = 0
                        for (c = 1; c <= n_core; c++) {
                            cp = core_str[c]
                            l = length(cp)
                            if (l > best_len && substr(base, 1, l) == cp) {
                                best_len = l
                                best_idx = core_prof[c]
                            }
                        }
                        matched = best_idx
                    }
                }

                # 4. Fallback to generic
                if (matched == 0) {
                    matched = prof_by_key["generic"] + 0
                }
                if (matched == 0) exit 1

                aw = p_aw[matched]
                ah = p_ah[matched]
                layout = p_layout[matched]
                style = p_style[matched]
                if (aw <= 0 || ah <= 0) exit 1

                # Replicate spkit.profiles.viewport() size to check whether overlay bands exist
                vw = out_w; vh = out_h
                done_vp = 0
                if (layout == "top") {
                    h = round_div(out_w * ah, aw)
                    if (h < out_h) {
                        vw = out_w
                        vh = h
                        done_vp = 1
                    }
                }
                if (!done_vp) {
                    w = round_div(out_h * aw, ah)
                    if (w > out_w) {
                        h = round_div(out_w * ah, aw)
                        vw = out_w
                        vh = h
                    } else {
                        vw = w
                        vh = out_h
                    }
                }

                if (layout == "top" && mode == "lcd" && vh < out_h) {
                    bias_y = "0.000000"
                } else {
                    bias_y = "0.500000"
                }

                printf "%s\n", p_key[matched]
                printf "aspect_ratio_index = \"20\"\n"
                printf "video_aspect_ratio = \"%.6f\"\n", aw / ah
                printf "video_scale_integer = \"false\"\n"
                printf "video_viewport_bias_x = \"0.500000\"\n"
                printf "video_viewport_bias_y = \"%s\"\n", bias_y
                if (vw < out_w || vh < out_h) {
                    printf "input_overlay_enable = \"true\"\n"
                    printf "input_overlay_opacity = \"1.000000\"\n"
                    printf "input_overlay = \"%s/%s/%s.cfg\"\n", spkit_dir, style, mode
                } else {
                    printf "input_overlay_enable = \"false\"\n"
                }
            }
        ' "$tsv"
    ) || exit 1

    [ -n "$awk_out" ] || exit 1
    _nl=$(printf '\n_')
    _nl="${_nl%_}"
    prof_key="${awk_out%%"$_nl"*}"
    cfg="${awk_out#*"$_nl"}"
    [ -n "$prof_key" ] && [ -n "$cfg" ] && [ "$cfg" != "$awk_out" ] || exit 1
    printf '%s\n' "$cfg" > "$out" || exit 1

    (
        rainfo="${SPKIT_RAINFO:-/opt/muos/share/emulator/retroarch/info}"
        rainfo="${rainfo%/}"
        racfg="${SPKIT_RACFG:-/opt/muos/share/info/config}"
        racfg="${racfg%/}"

        core_base="${CORE:-}"
        core_base="${core_base##*/}"
        core_stem="${core_base%.so}"
        core_key="${core_stem%_libretro}"

        _read_info_corename() {
            _info_res=""
            case "$core_stem" in
                ""|"."|".."|*/*) ;;
                *)
                    _info_file="$rainfo/${core_stem}.info"
                    if [ -r "$_info_file" ]; then
                        _info_res=$(
                            awk '
                                {
                                    sub(/\r$/, "")
                                    if ($0 ~ /^[ \t]*corename[ \t]*=[ \t]*"[^"]*"/) {
                                        s = $0
                                        sub(/^[ \t]*corename[ \t]*=[ \t]*"/, "", s)
                                        sub(/".*$/, "", s)
                                        print s
                                        exit
                                    }
                                }
                            ' "$_info_file"
                        )
                    fi
                    ;;
            esac
        }

        core_name=""
        extra_core_name=""
        case "$core_key" in
            *_pixeltether_stock)
                ;;
            gpsp_pixeltether)
                core_name="PixelTether Link (gpSP)"
                ;;
            gambatte_pixeltether)
                core_name="PixelTether Link (Gambatte)"
                ;;
            nes_pixeltether)
                core_name="PixelTether Link (FCEUmm)"
                ;;
            snes_pixeltether)
                core_name="PixelTether Link (Snes9x)"
                ;;
            neogeo_pixeltether)
                core_name="PixelTether Link (FBNeo)"
                ;;
            psx_pixeltether)
                core_name="PixelTether Link (PCSX-ReARMed)"
                ;;
            n64_pixeltether)
                core_name="PixelTether Link (Mupen64Plus-Next)"
                ;;
            # These four report another name than the corename of their .info
            n64vk_pixeltether)
                core_name="PixelTether Link (Parallel N64 Vulkan)"
                ;;
            n64gl_pixeltether)
                core_name="PixelTether Link (Parallel N64 OpenGL)"
                ;;
            psxvk_pixeltether)
                core_name="PixelTether Link (SwanStation Vulkan)"
                ;;
            psxgl_pixeltether)
                core_name="PixelTether Link (SwanStation OpenGL)"
                ;;
            mupen64plus_pirry)
                # Vulkan Kit, started from ext-n64-vulkan.sh
                core_name="Mupen64Plus-pirry"
                ;;
            gpsp)
                _read_info_corename
                core_name="$_info_res"
                extra_core_name="PixelTether Link (gpSP)"
                if [ -z "$core_name" ] || [ "$core_name" = "$extra_core_name" ]; then
                    core_name="gpSP"
                fi
                ;;
            gambatte)
                _read_info_corename
                core_name="$_info_res"
                extra_core_name="PixelTether Link (Gambatte)"
                if [ -z "$core_name" ] || [ "$core_name" = "$extra_core_name" ]; then
                    core_name="Gambatte"
                fi
                ;;
            *)
                _read_info_corename
                core_name="$_info_res"
                ;;
        esac

        rom_dir="${FILE:-}"
        case "$rom_dir" in
            */*)
                rom_dir="${rom_dir%/*}"
                while [ "${rom_dir%/}" != "$rom_dir" ]; do
                    rom_dir="${rom_dir%/}"
                done
                rom_dir="${rom_dir##*/}"
                ;;
            *)
                rom_dir=""
                ;;
        esac

        ovr_status=""
        _write_override() {
            _cname="$1"
            _st=""
            case "$_cname" in
                ""|"."|".."|*/*)
                    _st="skipped: unknown or invalid core name"
                    ;;
                *)
                    _ovr_dir="$racfg/$_cname"
                    _ovr_file="$_ovr_dir/$rom_dir.cfg"
                    _can_write=1
                    if [ -e "$_ovr_file" ] || [ -L "$_ovr_file" ]; then
                        if [ -L "$_ovr_file" ] || [ ! -f "$_ovr_file" ] || [ ! -r "$_ovr_file" ]; then
                            _can_write=0
                            _st="skipped: existing override is not a readable regular file ($_ovr_file)"
                        else
                            _first=""
                            IFS= read -r _first < "$_ovr_file" || :
                            _first="${_first%"$_cr"}"
                            if [ "$_first" != "# SPKIT managed" ]; then
                                _can_write=0
                                _st="skipped: user-managed override exists ($_ovr_file)"
                            fi
                        fi
                    fi
                    if [ "$_can_write" = "1" ]; then
                        if mkdir -p "$_ovr_dir"; then
                            if printf '# SPKIT managed\n%s\n' "$cfg" > "$_ovr_file"; then
                                _st="written: $_ovr_file"
                            else
                                _st="failed: could not write override ($_ovr_file)"
                            fi
                        else
                            _st="failed: could not create override dir ($_ovr_dir)"
                        fi
                    fi
                    ;;
            esac
            if [ -n "$ovr_status" ]; then
                ovr_status="$ovr_status; $_st"
            else
                ovr_status="$_st"
            fi
        }

        if [ -z "$core_name" ] && [ -z "$extra_core_name" ]; then
            ovr_status="skipped: unknown or invalid core name"
        else
            case "$rom_dir" in
                ""|"."|".."|*/*)
                    ovr_status="skipped: invalid content dir"
                    ;;
                *)
                    if [ -n "$core_name" ]; then
                        _write_override "$core_name"
                    fi
                    if [ -n "$extra_core_name" ]; then
                        _write_override "$extra_core_name"
                    fi
                    ;;
            esac
        fi

        core_name_log="$core_name"
        if [ -n "$extra_core_name" ]; then
            if [ -n "$core_name_log" ]; then
                core_name_log="$core_name_log, $extra_core_name"
            else
                core_name_log="$extra_core_name"
            fi
        fi

        log_dir=""
        if [ -n "${SPKIT_LOGDIR:-}" ]; then
            log_dir="$SPKIT_LOGDIR"
        else
            rom_mount=""
            if command -v GET_VAR >/dev/null 2>&1; then
                rom_mount=$(GET_VAR device storage/rom/mount 2>/dev/null || :)
                rom_mount="${rom_mount%"$_cr"}"
                _t="${rom_mount%%[! 	]*}"
                rom_mount="${rom_mount#"$_t"}"
                _t="${rom_mount##*[! 	]}"
                rom_mount="${rom_mount%"$_t"}"
            fi
            if [ -z "$rom_mount" ]; then
                _read_val "$dev/storage/rom/mount"
                rom_mount="$_v"
            fi
            if [ -n "$rom_mount" ]; then
                log_dir="${rom_mount%/}/MUOS/log"
            fi
        fi

        if [ -n "$log_dir" ]; then
            if mkdir -p "$log_dir"; then
                printf 'core_file=%s\ncore_name=%s\ncontent_dir=%s\noverride=%s\noutput_size=%sx%s\nhdmi=%s (%s)\nprofile=%s\n--- cfg ---\n%s\n' \
                    "${CORE:-}" \
                    "$core_name_log" \
                    "$rom_dir" \
                    "$ovr_status" \
                    "$out_w" "$out_h" \
                    "$hdmi" "$mode" \
                    "$prof_key" \
                    "$cfg" > "${log_dir%/}/spkit_last_launch.txt"
            fi
        fi
    ) 2>/dev/null || :
); then
    if [ -n "${RA_ARGS:-}" ]; then
        RA_ARGS="${RA_ARGS}|${SPKIT_OUT:-/tmp/spkit.cfg}"
    else
        RA_ARGS="--appendconfig=${SPKIT_OUT:-/tmp/spkit.cfg}"
    fi
fi
