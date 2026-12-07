"""Extract the pinned VOSKHOD firmware's capabilities from the linked image."""

import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path


def main():
    build, image, definition, side = sys.argv[1:]
    image = Path(image)
    binary = Path(build + ".bin").read_bytes()
    symbols = subprocess.check_output(
        ["arm-none-eabi-nm", "-S", "--defined-only", build + ".elf"], text=True
    )

    def symbol(name):
        (entry,) = [line.split() for line in symbols.splitlines() if line.split()[-1] == name]
        address, size = (int(value, 16) for value in entry[:2])
        start = address - 0x10000000
        assert 0 <= start < start + size <= len(binary), name
        return binary[start:start + size]

    fields = ("uid via_protocol vial_protocol rows cols layers encoders macro macro_memory "
              "tap_dance combo key_override settings_stride rgb_version rgb_brightness left").split()
    raw = symbol("sofle_capabilities")
    caps = dict(zip(fields, struct.unpack_from("<Q15H", raw), strict=True))
    assert caps.pop("left") == (side == "left")
    stride = caps.pop("settings_stride")
    settings = symbol("protos")
    assert len(settings) % stride == 0
    caps["qmk_settings"] = [struct.unpack_from("<H", settings, i)[0] for i in range(0, len(settings), stride)]
    caps["vialrgb"] = {
        "protocol": caps.pop("rgb_version"),
        "brightness": caps.pop("rgb_brightness"),
        "effects": [effect for effect, _ in struct.iter_unpack("<HH", symbol("supported_modes"))],
    }
    caps.update(
        board="voskhod_kb/sofle/rev1:voskhod:rp2040_ce",
        side=side,
        alt_repeat_key=0,
        definition=json.loads(Path(definition).read_text()),
        sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
    )
    image.with_suffix(".uf2.json").write_text(json.dumps(caps, indent=2) + "\n")


if __name__ == "__main__":
    main()
