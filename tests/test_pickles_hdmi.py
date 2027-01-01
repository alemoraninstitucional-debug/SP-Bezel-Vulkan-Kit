import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from typing import Dict, Optional, Tuple

import pytest

from spkit.patch import (
    PICKLES_BLOCK_BEGIN,
    PICKLES_BLOCK_END,
    PICKLES_CALL_PREFIX,
    PICKLES_LAUNCHERS,
    Paths,
    install,
    restore,
    status,
)
from spkit.ui import MENU_ITEMS, REPAIR_LABEL, menu_label
from tests.test_hook import REPO_ROOT, _sh_bin
from tests.test_muos2612 import (
    _make_payload_2612,
    _snapshot_protected,
    _snapshot_tree,
    make_fake_2612_root,
)

# Real muOS 2612 Pickles launchers (embedded copies from .agy/pk/mu-*.sh).
REAL_LAUNCHERS: Dict[str, str] = {
    "mu-general.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "# The fbdev blitter synchronises scanout to the panel.  Disabling it exposes\n"
        "# uneven application submission cadence as visible repeats/flicker.\n"
        "SETUP_SDL_ENVIRONMENT skip_blitter\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        '# FreeJ2ME starts its Java side with a bare "java", so the runtime has to be on the path\n'
        'case "$CORE" in\n'
        "\t*j2me*)\n"
        '\t\texport JAVA_HOME="$MUOS_SHARE_DIR/emulator/zulu"\n'
        "\t\tPATH=$JAVA_HOME/bin:$PATH\n"
        "\t\texport PATH\n"
        "\n"
        "\t\t# Pickles stops Java outright while paused, so FreeJ2ME must not pause the game itself on resume\n"
        "\t\tFREEJ2ME_NO_AUTOPAUSE=1\n"
        "\t\texport FREEJ2ME_NO_AUTOPAUSE\n"
        "\n"
        "\t\t# FreeJ2ME keeps a copy of its options per game and prefers it over the core options, so a\n"
        "\t\t# changed resolution would never apply. Game saves live in rms and are left alone.\n"
        '\t\tfind "$MUOS_STORE_DIR/pickles/sram/freej2me/freej2me/config" -type f -name game.conf -exec rm -f {} + 2>/dev/null\n'
        "\t\t;;\n"
        "esac\n"
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/$CORE" "$FILE" $FRESH_ARG\n'
    ),
    "mu-easyrpg.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "SETUP_SDL_ENVIRONMENT\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        'if [ "$(echo "$FILE" | awk -F. \'{print $NF}\')" = "zip" ]; then\n'
        '\tLAUNCH_PATH="$FILE"\n'
        '\trm -Rf "$FILE.save"\n'
        "else\n"
        '\tF_PATH=$(dirname "$FILE")\n'
        "\tERPC=$(sed <\"$FILE.cfg\" 's/[[:space:]]*$//')\n"
        "\n"
        '\tSUB_FOLDER="$NAME"\n'
        '\t[ -d "$F_PATH/.$NAME" ] && SUB_FOLDER=".$NAME"\n'
        "\n"
        '\tLAUNCH_PATH="$F_PATH/$SUB_FOLDER/$ERPC"\n'
        "fi\n"
        "\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/easyrpg_libretro.so" "$LAUNCH_PATH" $FRESH_ARG\n'
    ),
    "mu-ecwolf.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/boot.sh\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "SETUP_SDL_ENVIRONMENT\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        'READ_VAR ROM_MOUNT "device" "storage/rom/mount"\n'
        'LOGPATH="$ROM_MOUNT/MUOS/log/ecwolf.log"\n'
        'mkdir -p "$(dirname "$LOGPATH")"\n'
        'printf "Starting Wolfenstein 3D (Pickles)\\n" >"$LOGPATH"\n'
        "\n"
        'SHOW_MESSAGE 50 "Loading Wolfenstein Content"\n'
        "\n"
        'if ! WOLF_EXE=$(/opt/muos/script/launch/wolf-provision.sh "$(dirname "$FILE")" "$NAME" "$LOGPATH" 2>&1); then\n'
        '\tSHOW_MESSAGE 100 "Error Loading Wolfenstein Content\\n\\n$WOLF_EXE"\n'
        "\n"
        "\tMESSAGE stop\n"
        "\tsleep 3\n"
        "\n"
        "\texit 1\n"
        "fi\n"
        "\n"
        "MESSAGE stop\n"
        "\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/ecwolf_libretro.so" "$WOLF_EXE" $FRESH_ARG\n'
    ),
    "mu-nxengine.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "SETUP_SDL_ENVIRONMENT\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        'READ_VAR ROM_MOUNT "device" "storage/rom/mount"\n'
        'LOGPATH="$ROM_MOUNT/MUOS/log/nxengine.log"\n'
        "\n"
        'printf "Starting Cave Story (Pickles)\\n" >"$LOGPATH"\n'
        'DOUK_BIOS="$MUOS_STORE_DIR/bios/nxengine/Doukutsu.exe"\n'
        "\n"
        "GREENLIGHT=0\n"
        'if /opt/muos/script/launch/nxengine-provision.sh "$LOGPATH"; then\n'
        "\tGREENLIGHT=1\n"
        "else\n"
        '\tprintf "Cave Story data is unavailable\\n" >>"$LOGPATH"\n'
        "fi\n"
        "\n"
        'if [ "$GREENLIGHT" -eq 1 ]; then\n'
        '\tprintf "Launching Cave Story\\n" >>"$LOGPATH"\n'
        "\n"
        '\t/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/nxengine_libretro.so" "$DOUK_BIOS" $FRESH_ARG\n'
        "fi\n"
    ),
    "mu-prboom.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/boot.sh\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "SETUP_SDL_ENVIRONMENT\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        'READ_VAR ROM_MOUNT "device" "storage/rom/mount"\n'
        'LOGPATH="$ROM_MOUNT/MUOS/log/prboom.log"\n'
        'mkdir -p "$(dirname "$LOGPATH")"\n'
        'printf "Starting DOOM (Pickles)\\n" >"$LOGPATH"\n'
        "\n"
        'SHOW_MESSAGE 50 "Loading DOOM Content"\n'
        "\n"
        'if ! PRBW=$(/opt/muos/script/launch/doom-provision.sh "$(dirname "$FILE")" "$NAME" "$LOGPATH" 2>&1); then\n'
        '\tSHOW_MESSAGE 100 "Error Loading DOOM Content\\n\\n$PRBW"\n'
        "\n"
        "\tMESSAGE stop\n"
        "\tsleep 3\n"
        "\n"
        "\texit 1\n"
        "fi\n"
        "\n"
        "MESSAGE stop\n"
        "\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/prboom_libretro.so" "$PRBW" $FRESH_ARG\n'
    ),
    "mu-scummvm.sh": (
        "#!/bin/sh\n"
        "\n"
        ". /opt/muos/script/var/display.sh\n"
        ". /opt/muos/script/var/launch.sh\n"
        "\n"
        "SETUP_SDL_ENVIRONMENT\n"
        "\n"
        'SET_VAR "system" "foreground_process" "muxretro"\n'
        "\n"
        'FRESH_ARG=""\n'
        '[ -e "/tmp/ra_no_load" ] && FRESH_ARG="--fresh"\n'
        "\n"
        'SUBFOLDER="$NAME"\n'
        'F_PATH=$(dirname "$FILE")\n'
        '[ -d "$F_PATH/.$NAME" ] && SUBFOLDER=".$NAME"\n'
        "\n"
        "# The core wants the gameid file sitting beside the game data, not above it.\n"
        'SCVM="$F_PATH/$SUBFOLDER/$NAME.scummvm"\n'
        'cp "$F_PATH/$NAME.scummvm" "$SCVM"\n'
        "\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/scummvm_libretro.so" "$SCVM" $FRESH_ARG\n'
    ),
}

# Exact block output emitted by the user's manual .agy/pk/hook.py script.
HOOK_PY_BEFORE = (
    "# PICKLES-HDMI BEGIN",
    "[ -r /opt/muos/script/var/pickles_hdmi.sh ] && . /opt/muos/script/var/pickles_hdmi.sh && PICKLES_HDMI_ON",
    "# PICKLES-HDMI END",
)
HOOK_PY_AFTER = (
    "# PICKLES-HDMI BEGIN",
    "RC=$?",
    "command -v PICKLES_HDMI_OFF >/dev/null 2>&1 && PICKLES_HDMI_OFF",
    'exit "$RC"',
    "# PICKLES-HDMI END",
)

THEME_ACTIVE_BYTES = b"MyCustomTheme"
GAMBATTE_SHADER_INI = b"[settings]\ncolour_shader=gba_lcd\ncolour_shader_strength=80\n"


def _apply_hook_py(text: str) -> str:
    """Apply the exact transformation of .agy/pk/hook.py."""
    out = []
    for line in text.splitlines():
        if line.strip().startswith("/opt/muos/frontend/module/muxretro "):
            indent = line[: len(line) - len(line.lstrip())]
            out.extend(indent + row for row in HOOK_PY_BEFORE)
            out.append(line)
            out.extend(indent + row for row in HOOK_PY_AFTER)
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def _make_payload(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    payload = _make_payload_2612(tmp_path)
    (payload / "pickles_hdmi.sh").write_bytes(
        (REPO_ROOT / "device" / "pickles_hdmi.sh").read_bytes()
    )
    for style in ("gba", "gb", "snes", "sfc", "n64", "psp", "generic"):
        (payload / style / "hdmi576.png").write_bytes(
            ("HDMI576-" + style).encode("utf-8")
        )
    return payload


def _make_root(
    tmp_path: Path,
    launchers: Optional[Dict[str, str]] = None,
    modes: Optional[Dict[str, int]] = None,
) -> Tuple[Paths, Path]:
    paths, _ = make_fake_2612_root(tmp_path)
    launch_dir = paths.resolve("/opt/muos/script/launch")
    src_map = REAL_LAUNCHERS if launchers is None else launchers
    for name, text in src_map.items():
        p = launch_dir / name
        p.write_bytes(text.encode("utf-8"))
        mode = (modes or {}).get(name, 0o755)
        try:
            os.chmod(str(p), mode)
        except OSError:
            pass

    theme_active = paths.resolve("/opt/muos/config/theme/active")
    theme_active.parent.mkdir(parents=True, exist_ok=True)
    theme_active.write_bytes(THEME_ACTIVE_BYTES)

    paths.pickles_core_dir.mkdir(parents=True, exist_ok=True)
    (paths.pickles_core_dir / "gambatte.ini").write_bytes(GAMBATTE_SHADER_INI)
    return paths, theme_active


def _assert_immutables(paths: Paths, protected_before: Dict[str, str]) -> None:
    assert _snapshot_protected(paths.root) == protected_before
    assert paths.resolve("/opt/muos/config/theme/active").read_bytes() == THEME_ACTIVE_BYTES
    gambatte = (paths.pickles_core_dir / "gambatte.ini").read_text(encoding="utf-8")
    assert "colour_shader=gba_lcd" in gambatte
    assert "colour_shader_strength=80" in gambatte


def test_install_patches_six_launchers_syntax_indent_and_mode(tmp_path: Path):
    modes = {name: 0o755 for name in PICKLES_LAUNCHERS}
    modes["mu-nxengine.sh"] = 0o750
    paths, _ = _make_root(tmp_path, modes=modes)
    payload = _make_payload(tmp_path)
    protected_before = _snapshot_protected(paths.root)

    res = install(paths, payload)
    assert res.ok is True
    assert status(paths) == "installed"
    _assert_immutables(paths, protected_before)

    expected_script = (REPO_ROOT / "device" / "pickles_hdmi.sh").read_bytes()
    assert paths.pickles_hdmi_sh.read_bytes() == expected_script
    if os.name != "nt":
        assert stat.S_IMODE(paths.pickles_hdmi_sh.stat().st_mode) == 0o755

    for name in PICKLES_LAUNCHERS:
        target = paths.resolve("/opt/muos/script/launch/" + name)
        patched = target.read_text(encoding="utf-8")
        assert patched.count(PICKLES_BLOCK_BEGIN) == 2
        assert patched.count(PICKLES_BLOCK_END) == 2

        orig_calls = [
            ln
            for ln in REAL_LAUNCHERS[name].splitlines()
            if ln.lstrip(" \t").startswith(PICKLES_CALL_PREFIX)
        ]
        assert len(orig_calls) == 1
        call_line = orig_calls[0]
        indent = call_line[: len(call_line) - len(call_line.lstrip(" \t"))]
        if name == "mu-nxengine.sh":
            assert indent == "\t"

        lines = patched.splitlines()
        call_idx = lines.index(call_line)
        assert lines[call_idx - 1] == indent + PICKLES_BLOCK_END
        assert lines[call_idx + 1] == indent + PICKLES_BLOCK_BEGIN
        # Both blocks share the exact indentation of the call line.
        b1_start = lines.index(indent + PICKLES_BLOCK_BEGIN)
        b2_end = len(lines) - 1 - lines[::-1].index(indent + PICKLES_BLOCK_END)
        for ln in lines[b1_start : b2_end + 1]:
            assert ln.startswith(indent)
            assert not ln[len(indent) :].startswith((" ", "\t"))

        # Every patched launcher passes POSIX sh syntax check.
        chk = subprocess.run(
            [_sh_bin(), "-n", str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert chk.returncode == 0, "%s: %s" % (name, chk.stderr)

        if os.name != "nt":
            assert stat.S_IMODE(target.stat().st_mode) == modes[name]


@pytest.mark.parametrize("variant", ["lf", "no_final_nl", "crlf"])
def test_install_twice_idempotent_and_restore_exact(tmp_path: Path, variant: str):
    launchers = dict(REAL_LAUNCHERS)
    if variant == "no_final_nl":
        launchers = {k: v.rstrip("\n") for k, v in launchers.items()}
    elif variant == "crlf":
        launchers = {k: v.replace("\n", "\r\n") for k, v in launchers.items()}

    paths, _ = _make_root(tmp_path, launchers=launchers)
    payload = _make_payload(tmp_path)
    protected_before = _snapshot_protected(paths.root)
    tree_before = _snapshot_tree(paths.root)
    orig_bytes = {
        name: paths.resolve("/opt/muos/script/launch/" + name).read_bytes()
        for name in PICKLES_LAUNCHERS
    }

    assert install(paths, payload).ok is True
    tree_after1 = _snapshot_tree(paths.root)
    if variant == "crlf":
        for name in PICKLES_LAUNCHERS:
            raw = paths.resolve("/opt/muos/script/launch/" + name).read_bytes()
            assert b"\r\n" in raw
            assert b"\n" not in raw.replace(b"\r\n", b"")

    assert install(paths, payload).ok is True
    assert _snapshot_tree(paths.root) == tree_after1
    _assert_immutables(paths, protected_before)

    assert restore(paths).ok is True
    assert status(paths) == "not_installed"
    assert not paths.pickles_hdmi_sh.exists()
    for name in PICKLES_LAUNCHERS:
        assert (
            paths.resolve("/opt/muos/script/launch/" + name).read_bytes()
            == orig_bytes[name]
        )
    assert _snapshot_tree(paths.root) == tree_before
    _assert_immutables(paths, protected_before)


def test_adopt_hook_py_and_replace_older_block_body(tmp_path: Path):
    # Part 1: already patched by manual hook.py + script present.
    prepatched = {name: _apply_hook_py(text) for name, text in REAL_LAUNCHERS.items()}
    paths, _ = _make_root(tmp_path / "adopt", launchers=prepatched)
    payload = _make_payload(tmp_path / "adopt_p")
    device_script = (REPO_ROOT / "device" / "pickles_hdmi.sh").read_bytes()
    paths.pickles_hdmi_sh.write_bytes(device_script)
    pre_bytes = {
        name: paths.resolve("/opt/muos/script/launch/" + name).read_bytes()
        for name in PICKLES_LAUNCHERS
    }

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    for name in PICKLES_LAUNCHERS:
        target = paths.resolve("/opt/muos/script/launch/" + name)
        assert target.read_bytes() == pre_bytes[name]
        txt = target.read_text(encoding="utf-8")
        assert txt.count(PICKLES_BLOCK_BEGIN) == 2
        assert txt.count(PICKLES_BLOCK_END) == 2

    assert restore(paths).ok is True
    assert not paths.pickles_hdmi_sh.exists()
    for name in PICKLES_LAUNCHERS:
        assert (
            paths.resolve("/opt/muos/script/launch/" + name).read_bytes()
            == REAL_LAUNCHERS[name].encode("utf-8")
        )

    # Part 2: older/different body inside the same markers is replaced.
    older = dict(REAL_LAUNCHERS)
    call = '\t/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/nxengine_libretro.so" "$DOUK_BIOS" $FRESH_ARG\n'
    old_wrapped = (
        "\t# PICKLES-HDMI BEGIN\n"
        "\techo old_on\n"
        "\t# PICKLES-HDMI END\n"
        + call
        + "\t# PICKLES-HDMI BEGIN\n"
        "\techo old_off\n"
        "\t# PICKLES-HDMI END\n"
    )
    older["mu-nxengine.sh"] = REAL_LAUNCHERS["mu-nxengine.sh"].replace(call, old_wrapped, 1)
    paths2, _ = _make_root(tmp_path / "older", launchers=older)
    paths2.pickles_hdmi_sh.write_bytes(b"#!/bin/sh\n# old script\n")

    assert install(paths2, payload).ok is True
    nx_after = paths2.resolve("/opt/muos/script/launch/mu-nxengine.sh").read_text(encoding="utf-8")
    assert "old_on" not in nx_after and "old_off" not in nx_after
    assert nx_after == _apply_hook_py(REAL_LAUNCHERS["mu-nxengine.sh"])
    assert paths2.pickles_hdmi_sh.read_bytes() == device_script

    assert restore(paths2).ok is True
    assert (
        paths2.resolve("/opt/muos/script/launch/mu-nxengine.sh").read_bytes()
        == REAL_LAUNCHERS["mu-nxengine.sh"].encode("utf-8")
    )


def test_muos_launcher_update_and_deleted_script_repair(tmp_path: Path):
    paths, _ = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    assert install(paths, payload).ok is True
    assert status(paths) == "installed"

    # Case 1: muOS updates a launcher (different text, no blocks).
    updated = (
        "#!/bin/sh\n"
        "# muOS 2612.2 updated mu-general\n"
        '/opt/muos/frontend/module/muxretro "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
    ).encode("utf-8")
    gen = paths.resolve("/opt/muos/script/launch/mu-general.sh")
    gen.write_bytes(updated)
    assert status(paths) == "hook_missing"

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    assert restore(paths).ok is True
    assert gen.read_bytes() == updated

    # Case 2: only /opt/muos/script/var/pickles_hdmi.sh is deleted.
    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    paths.pickles_hdmi_sh.unlink()
    assert status(paths) == "hook_missing"

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    assert paths.pickles_hdmi_sh.is_file()
    assert restore(paths).ok is True
    assert not paths.pickles_hdmi_sh.exists()


@pytest.mark.parametrize(
    "weird_text",
    [
        "#!/bin/sh\necho no muxretro call here\n",
        (
            "#!/bin/sh\n"
            '/opt/muos/frontend/module/muxretro a "$FILE"\n'
            '/opt/muos/frontend/module/muxretro b "$FILE"\n'
        ),
        (
            "#!/bin/sh\n"
            "# PICKLES-HDMI BEGIN\n"
            '/opt/muos/frontend/module/muxretro "$CORE" "$FILE"\n'
        ),
        (
            "#!/bin/sh\n"
            "# PICKLES-HDMI END\n"
            '/opt/muos/frontend/module/muxretro "$CORE" "$FILE"\n'
        ),
    ],
)
def test_unpatchable_launcher_skipped_with_note_and_status_installed(
    tmp_path: Path, weird_text: str
):
    launchers = dict(REAL_LAUNCHERS)
    launchers["mu-scummvm.sh"] = weird_text
    paths, _ = _make_root(tmp_path, launchers=launchers)
    payload = _make_payload(tmp_path)
    scumm = paths.resolve("/opt/muos/script/launch/mu-scummvm.sh")

    res = install(paths, payload)
    assert res.ok is True
    assert "mu-scummvm.sh" in res.message
    assert scumm.read_bytes() == weird_text.encode("utf-8")
    assert status(paths) == "installed"

    assert restore(paths).ok is True
    assert scumm.read_bytes() == weird_text.encode("utf-8")


@pytest.mark.parametrize("rc", [0, 7])
def test_patched_launcher_preserves_exit_code_and_runs_off(tmp_path: Path, rc: int):
    paths, _ = _make_root(tmp_path / "inst")
    payload = _make_payload(tmp_path / "inst_p")
    assert install(paths, payload).ok is True

    run_root = tmp_path / "run"
    var_dir = run_root / "opt" / "muos" / "script" / "var"
    mod_dir = run_root / "opt" / "muos" / "frontend" / "module"
    var_dir.mkdir(parents=True)
    mod_dir.mkdir(parents=True)

    (var_dir / "display.sh").write_bytes(b"SETUP_SDL_ENVIRONMENT() { :; }\n")
    (var_dir / "launch.sh").write_bytes(b"SET_VAR() { :; }\n")
    (var_dir / "pickles_hdmi.sh").write_bytes(
        b'PICKLES_HDMI_ON() { printf "ON\\n" >>"$EVENT_LOG"; }\n'
        b'PICKLES_HDMI_OFF() { printf "OFF\\n" >>"$EVENT_LOG"; }\n'
    )
    muxretro = mod_dir / "muxretro"
    muxretro.write_bytes(
        b"#!/bin/sh\n"
        b'printf "MUXRETRO\\n" >>"$EVENT_LOG"\n'
        b'exit "$FAKE_RC"\n'
    )
    try:
        os.chmod(str(muxretro), 0o755)
    except OSError:
        pass

    patched = paths.resolve("/opt/muos/script/launch/mu-general.sh").read_text(
        encoding="utf-8"
    )
    temp_launcher = run_root / "mu-general.sh"
    temp_launcher.write_bytes(
        patched.replace("/opt/muos", run_root.as_posix() + "/opt/muos").encode("utf-8")
    )

    event_log = run_root / "events.log"
    env = dict(
        os.environ,
        EVENT_LOG=event_log.as_posix(),
        FAKE_RC=str(rc),
        CORE="snes9x_libretro.so",
        FILE="game.sfc",
        MUOS_SHARE_DIR=(run_root / "share").as_posix(),
    )
    proc = subprocess.run(
        [_sh_bin(), temp_launcher.as_posix()],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == rc, proc.stderr
    assert event_log.read_text(encoding="utf-8").splitlines() == [
        "ON",
        "MUXRETRO",
        "OFF",
    ]


@pytest.mark.parametrize(
    "hdmi_mode,theme_has_dim,mustard_has_dim,expect_mount",
    [
        ("0", False, True, False),
        (None, False, True, False),
        ("1", False, True, True),
        ("1", True, True, False),
        ("1", False, False, False),
    ],
)
def test_pickles_hdmi_script_mount_logic(
    tmp_path: Path,
    hdmi_mode: Optional[str],
    theme_has_dim: bool,
    mustard_has_dim: bool,
    expect_mount: bool,
):
    fake = tmp_path / "fake"
    run_dir = fake / "run" / "muos"
    run_dir.mkdir(parents=True)
    if hdmi_mode is not None:
        (run_dir / "hdmi_mode").write_bytes((hdmi_mode + "\n").encode("utf-8"))

    ext_dir = fake / "opt" / "muos" / "device" / "config" / "screen" / "external"
    ext_dir.mkdir(parents=True)
    (ext_dir / "width").write_bytes(b"1280\n")
    (ext_dir / "height").write_bytes(b"720\n")

    active_file = fake / "opt" / "muos" / "config" / "theme" / "active"
    active_file.parent.mkdir(parents=True)
    active_file.write_bytes(THEME_ACTIVE_BYTES)

    if theme_has_dim:
        (fake / "run" / "muos" / "storage" / "theme" / "MyCustomTheme" / "1280x720").mkdir(
            parents=True
        )
    if mustard_has_dim:
        (fake / "opt" / "muos" / "share" / "theme" / "MustardOS" / "1280x720").mkdir(
            parents=True
        )

    fake_mounts = fake / "proc_mounts"
    fake_mounts.write_bytes(b"")
    mount_log = fake / "mount.log"
    mount_log.write_bytes(b"")

    script_text = (REPO_ROOT / "device" / "pickles_hdmi.sh").read_text(encoding="utf-8")
    temp_script = fake / "pickles_hdmi.sh"
    temp_script.write_bytes(
        script_text.replace("/opt/muos", fake.as_posix() + "/opt/muos")
        .replace("/run/muos", fake.as_posix() + "/run/muos")
        .replace("/proc/mounts", fake_mounts.as_posix())
        .encode("utf-8")
    )

    harness = (
        'mount() {\n'
        '  printf "MOUNT %s\\n" "$*" >>"$MOUNT_LOG"\n'
        '  printf "tmp %s tmp rw 0 0\\n" "$3" >>"$FAKE_MOUNTS"\n'
        '}\n'
        'umount() {\n'
        '  printf "UMOUNT %s\\n" "$*" >>"$MOUNT_LOG"\n'
        '  : >"$FAKE_MOUNTS"\n'
        '}\n'
        '. "$SCRIPT"\n'
        'PICKLES_HDMI_ON\n'
        '[ -f "$MUOS_RUN_DIR/pickles_theme" ] && printf "TMP %s\\n" "$(cat "$MUOS_RUN_DIR/pickles_theme")" >>"$MOUNT_LOG"\n'
        'printf "AFTER_ON\\n" >>"$MOUNT_LOG"\n'
        'PICKLES_HDMI_OFF\n'
    )
    env = dict(
        os.environ,
        MUOS_RUN_DIR=run_dir.as_posix(),
        SCRIPT=temp_script.as_posix(),
        MOUNT_LOG=mount_log.as_posix(),
        FAKE_MOUNTS=fake_mounts.as_posix(),
    )
    proc = subprocess.run(
        [_sh_bin(), "-c", harness],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    log_lines = mount_log.read_text(encoding="utf-8").splitlines()
    mounts = [ln for ln in log_lines if ln.startswith("MOUNT ")]
    umounts = [ln for ln in log_lines if ln.startswith("UMOUNT ")]
    if expect_mount:
        assert len(mounts) == 1
        assert "--bind" in mounts[0]
        assert active_file.as_posix() in mounts[0]
        assert "TMP MustardOS" in log_lines
        assert len(umounts) == 1
        assert log_lines.index(mounts[0]) < log_lines.index("AFTER_ON") < log_lines.index(umounts[0])
    else:
        assert mounts == []
        assert umounts == []

    # Saved theme file is never modified and temp file is cleaned up.
    assert active_file.read_bytes() == THEME_ACTIVE_BYTES
    assert not (run_dir / "pickles_theme").exists()


def test_catalogue_576_card_swap_user_files_and_missing_catalogue_restore(
    tmp_path: Path,
):
    paths, _ = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    protected_before = _snapshot_protected(paths.root)

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    _assert_immutables(paths, protected_before)

    snes_576 = (
        paths.catalogue
        / "Nintendo SNES - SFC"
        / "overlay"
        / "base"
        / "720x576"
        / "default.png"
    )
    gba_576 = (
        paths.catalogue
        / "Nintendo Game Boy Advance"
        / "overlay"
        / "base"
        / "720x576"
        / "default.png"
    )
    assert snes_576.read_bytes() == b"HDMI576-snes"
    assert gba_576.read_bytes() == b"HDMI576-gba"

    # Card swapped: catalogue files gone -> files_missing -> install restores them.
    shutil.rmtree(str(paths.catalogue))
    assert status(paths) == "files_missing"
    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    assert snes_576.read_bytes() == b"HDMI576-snes"
    assert gba_576.read_bytes() == b"HDMI576-gba"

    # Missing pickles core ini -> files_missing -> install restores it.
    snes_ini = paths.pickles_core_dir / "snes9x.ini"
    snes_ini.unlink()
    assert status(paths) == "files_missing"
    assert install(paths, payload).ok is True
    assert status(paths) == "installed"
    assert "overlay_source=2" in snes_ini.read_text(encoding="utf-8")

    # New card with DIFFERENT user default.png in a path we had created -> backed up & restored.
    user_png = b"USER-NEW-CARD-BEZEL"
    snes_576.write_bytes(user_png)
    # New card with user's ini without our keys -> backed up & restored byte-identical.
    user_ini = b"[settings]\r\ncolour_shader=sharp_shimmerless\r\ninteger_scale=1\r\n"
    snes_ini.write_bytes(user_ini)

    assert install(paths, payload).ok is True
    assert snes_576.read_bytes() == b"HDMI576-snes"
    snes_ini_text = snes_ini.read_text(encoding="utf-8")
    assert "colour_shader=sharp_shimmerless" in snes_ini_text
    assert "overlay_source=2" in snes_ini_text
    assert "overlay_opacity=100" in snes_ini_text

    assert restore(paths).ok is True
    assert snes_576.read_bytes() == user_png
    assert snes_ini.read_bytes() == user_ini
    _assert_immutables(paths, protected_before)

    # Restore works (ok True) when the whole catalogue folder is missing.
    assert install(paths, payload).ok is True
    shutil.rmtree(str(paths.catalogue))
    res = restore(paths)
    assert res.ok is True
    assert status(paths) == "not_installed"
    assert not paths.catalogue.exists()
    _assert_immutables(paths, protected_before)


def test_old_manifest_created_entry_no_longer_placed_not_files_missing(tmp_path: Path):
    paths, _ = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    assert install(paths, payload).ok is True

    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    stale_ov = "/run/muos/storage/info/catalogue/OldSystem/overlay/base/720x480/ext-ppsspp.png"
    stale_pk = "/run/muos/storage/pickles/settings/core/old_removed_core.ini"
    manifest["overlays"]["created"].append(stale_ov)
    manifest["pickles"]["created"].append(stale_pk)
    paths.manifest.write_bytes(
        (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    )

    assert status(paths) == "installed"
    assert install(paths, payload).ok is True
    updated = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert stale_ov in updated["overlays"]["created"]
    assert stale_ov not in updated["overlays"]["placed"]
    assert stale_pk in updated["pickles"]["created"]
    assert stale_pk not in updated["pickles"]["placed"]
    assert not paths.resolve(stale_ov).exists()
    assert not paths.resolve(stale_pk).exists()
    assert status(paths) == "installed"


@pytest.mark.parametrize("key,label", MENU_ITEMS)
@pytest.mark.parametrize(
    "patch_state", ["not_installed", "installed", "hook_missing", "files_missing"]
)
def test_menu_label_repair_only_for_install_when_missing(
    key: str, label: str, patch_state: str
):
    got = menu_label(key, label, patch_state)
    if key == "install" and patch_state in ("hook_missing", "files_missing"):
        assert got == REPAIR_LABEL == "Reparar marcos"
    else:
        assert got == label
        assert got != REPAIR_LABEL
