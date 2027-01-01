import json
from pathlib import Path

from spkit.patch import (
    ANCHOR_LINE,
    BLOCK_END,
    BLOCK_START,
    HOOK_LINE,
    Paths,
    install,
    restore,
    status,
)

LR_GENERAL_FIXTURE = (
    "#!/bin/sh\n"
    "\n"
    ". /opt/muos/script/var/func.sh\n"
    "\n"
    "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
    'retroarch -v -f $RA_ARGS -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
)


def _make_payload(tmp_path: Path) -> Path:
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "hook.sh").write_bytes(b"# fake hook\n")
    (payload / "snes").mkdir()
    (payload / "snes" / "lcd.cfg").write_bytes(b"overlays = 1\n")
    return payload


def _make_root(tmp_path: Path, lr_text: str = LR_GENERAL_FIXTURE) -> Paths:
    root = tmp_path / "device_root"
    paths = Paths(root)
    screen = paths.resolve("/opt/muos/device/config/screen/internal")
    screen.mkdir(parents=True, exist_ok=True)
    (screen / "width").write_text("720")
    (screen / "height").write_text("480")
    paths.lr_general.parent.mkdir(parents=True, exist_ok=True)
    paths.lr_general.write_bytes(lr_text.encode("utf-8"))
    return paths


def test_install_status_and_idempotent_double_install(tmp_path: Path):
    paths = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    original_bytes = paths.lr_general.read_bytes()

    assert status(paths) == "not_installed"

    res1 = install(paths, payload)
    assert res1.ok is True
    assert status(paths) == "installed"

    patched = paths.lr_general.read_text(encoding="utf-8")
    assert patched.count(BLOCK_START) == 1
    assert patched.count(BLOCK_END) == 1
    assert HOOK_LINE in patched
    assert patched.index(ANCHOR_LINE) < patched.index(BLOCK_START)
    assert paths.lr_general_backup.read_bytes() == original_bytes
    assert paths.hook_sh.is_file()
    assert paths.profiles_tsv.is_file()
    assert paths.manifest.is_file()
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert "hook.sh" in manifest["files"]
    assert "profiles.tsv" in manifest["files"]

    # Second install must not duplicate block or overwrite original backup
    res2 = install(paths, payload)
    assert res2.ok is True
    assert status(paths) == "installed"
    patched2 = paths.lr_general.read_text(encoding="utf-8")
    assert patched2.count(BLOCK_START) == 1
    assert patched2.count(BLOCK_END) == 1
    assert paths.lr_general_backup.read_bytes() == original_bytes
    manifest2 = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert "profiles.tsv" in manifest2["files"]


def test_install_refuses_when_anchor_missing(tmp_path: Path):
    no_anchor = (
        "#!/bin/sh\n"
        'retroarch -v -f -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
    )
    paths = _make_root(tmp_path, lr_text=no_anchor)
    payload = _make_payload(tmp_path)
    original_bytes = paths.lr_general.read_bytes()

    res = install(paths, payload)
    assert res.ok is False
    assert paths.lr_general.read_bytes() == original_bytes
    assert not paths.spkit_dir.exists()
    assert status(paths) == "not_installed"


def test_restore_byte_identical_and_removes_spkit_dir(tmp_path: Path):
    paths = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    original_bytes = paths.lr_general.read_bytes()

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"

    res = restore(paths)
    assert res.ok is True
    assert paths.lr_general.read_bytes() == original_bytes
    assert not paths.spkit_dir.exists()
    assert status(paths) == "not_installed"


def test_muos_update_hook_missing_reinstall_and_restore(tmp_path: Path):
    paths = _make_root(tmp_path)
    payload = _make_payload(tmp_path)

    assert install(paths, payload).ok is True
    assert status(paths) == "installed"

    # Simulate muOS update replacing lr-general.sh with a newer script
    updated_lr = (
        "#!/bin/sh\n"
        "# muOS 2508.9 updated launcher\n"
        "RA_ARGS=$(CONFIGURE_RETROARCH)\n"
        'retroarch -v -f $RA_ARGS -L "$MUOS_SHARE_DIR/core/$CORE" "$FILE"\n'
    )
    paths.lr_general.write_bytes(updated_lr.encode("utf-8"))

    assert status(paths) == "hook_missing"

    # Re-installing re-applies the hook onto the updated launcher
    assert install(paths, payload).ok is True
    assert status(paths) == "installed"

    # Restoring removes only our block and preserves the muOS update (does not revert to stale backup)
    assert restore(paths).ok is True
    assert paths.lr_general.read_bytes() == updated_lr.encode("utf-8")
    assert not paths.spkit_dir.exists()
    assert status(paths) == "not_installed"


# ---------------------------------------------------------------------------
# Task 7: standalone PSP + N64 overlays
# ---------------------------------------------------------------------------

EXT_PPSSPP_FIXTURE = (
    "#!/bin/sh\n"
    ". /opt/muos/script/var/func.sh\n"
    "SETUP_STAGE_OVERLAY\n"
    "  ./PPSSPP --fullscreen \"$FILE\"\n"
)
INI_FIXTURE = b"[Graphics]\r\nDisplayOffsetY = 0.5\r\nOther = 1\r\n"


def _make_payload7(tmp_path: Path) -> Path:
    payload = _make_payload(tmp_path)
    (payload / "ppsspp_hook.sh").write_bytes(b"# fake ppsspp hook\n")
    for style, color in (("psp", b"PSPPNG"), ("n64", b"N64PNG")):
        (payload / style).mkdir(exist_ok=True)
        (payload / style / "lcd.png").write_bytes(color)
    return payload


def _make_root7(tmp_path: Path, ext_text=EXT_PPSSPP_FIXTURE, with_ini=True) -> Paths:
    paths = _make_root(tmp_path)
    if ext_text is not None:
        paths.ext_ppsspp.write_bytes(ext_text.encode("utf-8"))
    if with_ini:
        paths.ppsspp_ini.parent.mkdir(parents=True, exist_ok=True)
        paths.ppsspp_ini.write_bytes(INI_FIXTURE)
    mdir = paths.resolve("/opt/muos/share/info/manifest/core")
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / "a.json").write_text(
        json.dumps(
            {
                "Sony PlayStation Portable": {
                    "friendly": ["PSP"],
                    "cores": {"x": "ext-ppsspp", "y": ["ext-ppsspp-full"]},
                },
                "Nintendo 64": {
                    "friendly": ["N64"],
                    "catalogue": "Nintendo N64",
                    "cores": ["ext-mupen64plus-rice", "ext-mupen64plus-full", "mupen64plus_next"],
                },
                "Nintendo SNES": {"friendly": ["SNES"], "core": "ext-nope"},
            }
        ),
        encoding="utf-8",
    )
    return paths


def _img(paths: Paths, system: str, core: str) -> Path:
    return paths.catalogue / system / "overlay" / "base" / "720x480" / (core + ".png")


def test_standalone_install_and_restore_exact(tmp_path: Path):
    paths = _make_root7(tmp_path)
    payload = _make_payload7(tmp_path)
    lr_orig = paths.lr_general.read_bytes()
    ext_orig = paths.ext_ppsspp.read_bytes()
    ini_orig = paths.ppsspp_ini.read_bytes()

    pre = _img(paths, "Sony PlayStation Portable", "ext-ppsspp")
    pre.parent.mkdir(parents=True)
    pre.write_bytes(b"USER-IMAGE")
    pre_dirs_existing = True

    assert install(paths, payload).ok is True
    assert install(paths, payload).ok is True  # idempotent

    ext = paths.ext_ppsspp.read_text(encoding="utf-8")
    assert ext.count(BLOCK_START) == 1 and ext.count(BLOCK_END) == 1
    assert ext.index(BLOCK_START) < ext.index("./PPSSPP")
    assert paths.lr_general.read_text(encoding="utf-8").count(BLOCK_START) == 1
    assert paths.ext_ppsspp_backup.read_bytes() == ext_orig
    assert paths.ppsspp_ini_backup.read_bytes() == ini_orig

    assert pre.read_bytes() == b"PSPPNG"
    assert _img(paths, "Sony PlayStation Portable", "ext-ppsspp").is_file()
    assert _img(paths, "Nintendo 64", "ext-mupen64plus-rice").read_bytes() == b"N64PNG"
    assert _img(paths, "Nintendo N64", "ext-mupen64plus-gliden64").read_bytes() == b"N64PNG"
    assert not list(paths.catalogue.rglob("*-full.png"))
    assert not list(paths.catalogue.rglob("*snes*"))

    paths.ppsspp_ini.write_bytes(
        b"[Graphics]\r\nDisplayOffsetY = 0.421875\r\nOther = 1\r\n"
    )
    assert restore(paths).ok is True
    assert paths.lr_general.read_bytes() == lr_orig
    assert paths.ext_ppsspp.read_bytes() == ext_orig
    assert paths.ppsspp_ini.read_bytes() == ini_orig
    assert pre.read_bytes() == b"USER-IMAGE"
    assert pre_dirs_existing
    assert not (paths.catalogue / "Nintendo 64").exists()
    assert not (paths.catalogue / "Nintendo N64").exists()
    assert not paths.spkit_dir.exists()


def test_standalone_missing_anchor_still_installs_rest(tmp_path: Path):
    paths = _make_root7(tmp_path, ext_text="#!/bin/sh\necho hi\n")
    payload = _make_payload7(tmp_path)
    ext_orig = paths.ext_ppsspp.read_bytes()

    res = install(paths, payload)
    assert res.ok is True
    assert "PPSSPP" in res.message
    assert paths.ext_ppsspp.read_bytes() == ext_orig
    assert paths.lr_general.read_text(encoding="utf-8").count(BLOCK_START) == 1
    assert _img(paths, "Nintendo 64", "ext-mupen64plus-rice").is_file()
    assert restore(paths).ok is True
    assert paths.ext_ppsspp.read_bytes() == ext_orig


def test_standalone_missing_ext_file_and_ini(tmp_path: Path):
    paths = _make_root7(tmp_path, ext_text=None, with_ini=False)
    res = install(paths, _make_payload7(tmp_path))
    assert res.ok is True
    assert "ext-ppsspp.sh" in res.message
    assert not paths.ext_ppsspp.exists()
    assert not paths.ppsspp_ini.exists()
    assert restore(paths).ok is True
    assert not paths.ppsspp_ini.exists()


# ---------------------------------------------------------------------------
# Task 8: system detection fallbacks (core.json, assign.json, tried paths)
# ---------------------------------------------------------------------------


def test_standalone_install_from_core_json_2606(tmp_path: Path):
    paths = _make_root(tmp_path)
    paths.ext_ppsspp.write_bytes(EXT_PPSSPP_FIXTURE.encode("utf-8"))
    paths.ppsspp_ini.parent.mkdir(parents=True, exist_ok=True)
    paths.ppsspp_ini.write_bytes(INI_FIXTURE)

    core_json = paths.resolve("/run/muos/storage/info/manifest/core.json")
    core_json.parent.mkdir(parents=True, exist_ok=True)
    core_json.write_text(
        json.dumps(
            {
                "Sony PlayStation Portable": {
                    "friendly": ["PSP"],
                    "cores": ["ext-ppsspp", "ext-ppsspp-full"],
                },
                "Nintendo 64": {
                    "friendly": ["N64"],
                    "catalogue": "Nintendo N64",
                    "cores": ["ext-mupen64plus-rice", "ext-mupen64plus-full"],
                },
                "Nintendo SNES": {"friendly": ["SNES"]},
            }
        ),
        encoding="utf-8",
    )

    res = install(paths, _make_payload7(tmp_path))
    assert res.ok is True
    assert _img(paths, "Sony PlayStation Portable", "ext-ppsspp").read_bytes() == b"PSPPNG"
    assert _img(paths, "Nintendo 64", "ext-mupen64plus-rice").read_bytes() == b"N64PNG"
    assert _img(paths, "Nintendo N64", "ext-mupen64plus-gliden64").read_bytes() == b"N64PNG"
    assert not list(paths.catalogue.rglob("*-full.png"))
    assert restore(paths).ok is True
    assert not paths.spkit_dir.exists()


def test_standalone_install_no_manifests_lists_tried_paths(tmp_path: Path):
    paths = _make_root(tmp_path)
    res = install(paths, _make_payload7(tmp_path))
    assert res.ok is True
    assert str(paths.resolve("/run/muos/storage/info/manifest/core.json")) in res.message
    assert str(paths.resolve("/opt/muos/share/info/manifest/core.json")) in res.message
    assert str(paths.resolve("/run/muos/storage/info/manifest/assign.json")) in res.message
    assert str(paths.resolve("/opt/muos/share/info/manifest/assign.json")) in res.message


# ---------------------------------------------------------------------------
# Task 10: restore cleans up SPKIT-managed RA content-directory overrides
# ---------------------------------------------------------------------------


def test_restore_deletes_only_spkit_managed_overrides_and_emptied_dirs(tmp_path: Path):
    paths = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    assert install(paths, payload).ok is True

    ra_cfg = paths.ra_config
    ra_cfg.mkdir(parents=True, exist_ok=True)

    # Stock RetroArch global cfg should stay untouched
    ra_global = ra_cfg / "retroarch.cfg"
    ra_global_bytes = b'config_save_on_exit = "false"\n'
    ra_global.write_bytes(ra_global_bytes)

    # Core dir with both a stock/user override and a SPKIT-managed override
    gambatte_dir = ra_cfg / "Gambatte"
    gambatte_dir.mkdir()
    user_core_cfg = gambatte_dir / "Gambatte.cfg"
    user_core_bytes = b'aspect_ratio_index = "22"\n'
    user_core_cfg.write_bytes(user_core_bytes)
    managed_gb = gambatte_dir / "GB.cfg"
    managed_gb.write_bytes(b'# SPKIT managed\naspect_ratio_index = "23"\n')

    # Core dir whose only file is SPKIT-managed -> both file and dir removed
    pt_dir = ra_cfg / "gpSP PixelTether"
    pt_dir.mkdir()
    managed_gba = pt_dir / "GBA.cfg"
    managed_gba.write_bytes(b'# SPKIT managed\r\naspect_ratio_index = "23"\r\n')

    # User override that mentions marker only on line 2 -> must stay untouched
    snes_dir = ra_cfg / "Snes9x"
    snes_dir.mkdir()
    user_snes = snes_dir / "SNES.cfg"
    user_snes_bytes = b'# user file\n# SPKIT managed\naspect_ratio_index = "22"\n'
    user_snes.write_bytes(user_snes_bytes)

    # Pre-existing empty dir with no managed files -> must stay untouched
    empty_user_dir = ra_cfg / "EmptyUserDir"
    empty_user_dir.mkdir()

    res = restore(paths)
    assert res.ok is True

    # Managed files removed
    assert not managed_gb.exists()
    assert not managed_gba.exists()
    # Emptied dir removed, non-empty and unrelated dirs preserved
    assert not pt_dir.exists()
    assert gambatte_dir.is_dir()
    assert snes_dir.is_dir()
    assert empty_user_dir.is_dir()
    assert ra_cfg.is_dir()
    # User files byte-identical
    assert ra_global.read_bytes() == ra_global_bytes
    assert user_core_cfg.read_bytes() == user_core_bytes
    assert user_snes.read_bytes() == user_snes_bytes


# ---- Task 15: Pickles bezels -------------------------------------------------

PICKLES_CORE_DIR = "/run/muos/storage/pickles/settings/core"


def _transparent_png() -> bytes:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (16, 8), (0, 0, 0, 0)).save(buf, "PNG")
    return buf.getvalue()


def _make_pickles_root(tmp_path: Path) -> Paths:
    paths = _make_root(tmp_path)
    payload = _make_payload(tmp_path)
    for style in ("nes", "snes", "gba"):
        (payload / style).mkdir(exist_ok=True)
        (payload / style / "lcd.png").write_bytes(
            _transparent_png() if style == "gba" else ("LCD-" + style).encode()
        )
        (payload / style / "hdmi.png").write_bytes(("HDMI-" + style).encode())
    core_json = paths.resolve("/run/muos/storage/info/manifest/core.json")
    core_json.parent.mkdir(parents=True, exist_ok=True)
    core_json.write_text(
        json.dumps(
            {
                "Nintendo NES": {
                    "catalogue": "Nintendo NES - Famicom",
                    "friendly": ["nes"],
                    "libretro": {
                        "fceumm": {"name": "FCEUmm", "core": "fceumm_libretro.so"},
                        "nestopia": {"name": "Nestopia", "core": "nestopia_libretro.so"},
                    },
                },
                "Nintendo SNES": {
                    "friendly": ["snes"],
                    "libretro": {"s": {"core": "snes9x_libretro.so"}},
                },
                "Nintendo Game Boy Advance": {
                    "friendly": ["gba"],
                    "libretro": {"g": {"core": "mgba_libretro.so"}},
                },
            }
        ),
        encoding="utf-8",
    )
    return paths


def _pk(paths: Paths, catalogue: str, dim: str) -> Path:
    return paths.catalogue / catalogue / "overlay" / "base" / dim / "default.png"


def _core_ini(paths: Paths, name: str) -> Path:
    return paths.resolve(PICKLES_CORE_DIR + "/" + name + ".ini")


def test_pickles_bezels_and_core_inis(tmp_path: Path):
    paths = _make_pickles_root(tmp_path)
    assert install(paths, tmp_path / "payload").ok is True
    assert _pk(paths, "Nintendo NES - Famicom", "720x480").read_bytes() == b"LCD-nes"
    assert _pk(paths, "Nintendo NES - Famicom", "1280x720").read_bytes() == b"HDMI-nes"
    assert _pk(paths, "Nintendo SNES", "720x480").read_bytes() == b"LCD-snes"
    assert _pk(paths, "Nintendo SNES", "1280x720").read_bytes() == b"HDMI-snes"
    # GBA lcd is fully transparent: skipped for the panel size
    assert not _pk(paths, "Nintendo Game Boy Advance", "720x480").exists()
    for core in ("fceumm", "nestopia", "snes9x", "mgba"):
        text = _core_ini(paths, core).read_text(encoding="utf-8")
        assert "[settings]" in text
        assert "overlay_source=2" in text
        assert "overlay_opacity=100" in text


def test_pickles_ini_merges_and_restores_exactly(tmp_path: Path):
    paths = _make_pickles_root(tmp_path)
    existing = (
        "[profile]\r\nversion=1\r\n\r\n[settings]\r\nfoo=7\r\n"
        "overlay_source=0\r\n\r\n[other]\r\nbar=1\r\n"
    ).encode()
    ini = _core_ini(paths, "fceumm")
    ini.parent.mkdir(parents=True)
    ini.write_bytes(existing)
    default_png = _pk(paths, "Nintendo SNES", "720x480")
    default_png.parent.mkdir(parents=True)
    default_png.write_bytes(b"ORIGINAL")

    assert install(paths, tmp_path / "payload").ok is True
    text = ini.read_text(encoding="utf-8")
    assert "foo=7" in text and "[profile]" in text and "[other]" in text and "bar=1" in text
    assert text.count("overlay_source") == 1 and "overlay_source=2" in text
    assert text.count("overlay_opacity=100") == 1
    assert text.index("overlay_opacity") < text.index("[other]")
    assert default_png.read_bytes() == b"LCD-snes"
    manifest = json.loads(paths.manifest.read_text(encoding="utf-8"))
    assert manifest["pickles"]["originals"][PICKLES_CORE_DIR + "/fceumm.ini"] == {
        "overlay_source": "0",
        "overlay_opacity": None,
    }

    assert restore(paths).ok is True
    assert ini.read_bytes() == existing
    assert default_png.read_bytes() == b"ORIGINAL"
    assert not _core_ini(paths, "nestopia").exists()
    assert not (paths.catalogue / "Nintendo NES - Famicom").exists()
    assert not paths.spkit_dir.exists()


def test_pickles_install_is_idempotent(tmp_path: Path):
    paths = _make_pickles_root(tmp_path)
    ini = _core_ini(paths, "snes9x")
    ini.parent.mkdir(parents=True)
    ini.write_bytes(b"[settings]\nfoo=1\n")
    assert install(paths, tmp_path / "payload").ok is True
    first = ini.read_bytes()
    assert install(paths, tmp_path / "payload").ok is True
    assert ini.read_bytes() == first
    assert restore(paths).ok is True
    assert ini.read_bytes() == b"[settings]\nfoo=1\n"
    assert not _core_ini(paths, "fceumm").exists()
