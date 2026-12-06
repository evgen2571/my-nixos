# Run with xkbcli on PATH: python3 lib/test-colemak-dh-russian.py
import os
import re
import subprocess
import tomllib
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
keyboard = tomllib.loads((repo / "config/umbriel/config.toml").read_text())["input"]["keyboard"]
xkb_env = os.environ.copy()
xkb_env.pop("XKB_CONFIG_ROOT", None)
xkb_env["XKB_CONFIG_EXTRA_PATH"] = str(repo / "config/xkb")
keymap = subprocess.check_output(
    [
        "xkbcli", "compile-keymap", "--format", "2",
        "--layout", keyboard["layout"],
        "--variant", keyboard["variant"],
        "--options", keyboard["options"],
    ],
    env=xkb_env,
    text=True,
)

for key, latin, cyrillic in (
    ("AD03", "f", "ef"),
    ("AC06", "m", "em"),
    ("AB04", "d", "de"),
    ("AB07", "h", "ha"),
):
    symbols = re.search(rf"key <{key}>\s*\{{([^}}]+)}}", keymap)[1]
    assert re.search(rf"symbols\[1\]\s*=\s*\[\s*{latin},", symbols), symbols
    assert re.search(rf"symbols\[2\]\s*=\s*\[\s*Cyrillic_{cyrillic},", symbols), symbols
