import os
from pathlib import Path
import shutil
import subprocess

HOOK = Path(__file__).resolve().parent.parent / "device" / "ppsspp_hook.sh"

INI = (
    "[General]\nDisplayOffsetY = 0.1\n[Graphics]\nDisplayOffsetX = 0.2\n"
    "DisplayOffsetY = 0.3\nDisplayScale = 2.0\nDisplayStretch = True\nKeep = 7\n"
)


def _run(tmp_path: Path, device_mode, ini_exists=True):
    ini = tmp_path / "ppsspp.ini"
    if ini_exists:
        ini.write_bytes(INI.encode())
    conf = tmp_path / "conf"
    (conf / "boot").mkdir(parents=True)
    if device_mode is not None:
        (conf / "boot" / "device_mode").write_text(device_mode + "\n")
    env = dict(os.environ, SPKIT_CONF=str(conf), SPKIT_PPSSPP_INI=str(ini))
    proc = subprocess.run(
        [shutil.which("sh"), "-c", '. "$1"; echo parent-alive', "sh", str(HOOK)],
        env=env, capture_output=True, text=True,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == "parent-alive"
    return ini


def test_lcd_values(tmp_path: Path):
    ini = _run(tmp_path, "0")
    text = ini.read_text()
    assert text.count("DisplayOffsetY = 0.421875") == 2
    assert "DisplayOffsetX = 0.500000" in text
    assert "DisplayScale = 1.000000" in text
    assert "DisplayStretch = False" in text
    assert "Keep = 7" in text


def test_hdmi_values(tmp_path: Path):
    ini = _run(tmp_path, "1")
    text = ini.read_text()
    assert text.count("DisplayOffsetY = 0.500000") == 2
    assert "DisplayOffsetX = 0.2" in text
    assert "DisplayScale = 2.0" in text
    assert "DisplayStretch = True" in text


def test_missing_device_mode_defaults_to_lcd(tmp_path: Path):
    assert "DisplayOffsetY = 0.421875" in _run(tmp_path, None).read_text()


def test_missing_ini_is_noop(tmp_path: Path):
    ini = _run(tmp_path, "0", ini_exists=False)
    assert not ini.exists()
    assert not list(tmp_path.glob("*.tmp"))
