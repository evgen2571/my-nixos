"""Extract the pinned VOSKHOD firmware's capabilities from the linked image."""

import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path


XIP_BASE = 0x10000000
FLASH_SECTOR = 4096


def application_end(uf2, eeprom_start):
    blocks, remainder = divmod(len(uf2), 512)
    if not blocks or remainder:
        raise ValueError("Invalid RP2040 UF2 block count")
    for index in range(blocks):
        offset = index * 512
        expected = (0x0A324655, 0x9E5D5157, 0x2000, XIP_BASE + index * 256, 256, index, blocks, 0xE48BFF56)
        if (struct.unpack_from("<8I", uf2, offset) != expected
                or struct.unpack_from("<I", uf2, offset + 508)[0] != 0x0AB16F30):
            raise ValueError("Expected contiguous RP2040 application UF2 pages at the XIP base")
    end = XIP_BASE + blocks * 256
    erase_end = (end + FLASH_SECTOR - 1) & -FLASH_SECTOR
    if erase_end > eeprom_start:
        raise ValueError("UF2 application erase sectors overlap the emulated EEPROM")
    return end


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
        start = address - XIP_BASE
        assert 0 <= start < start + size <= len(binary), name
        return binary[start:start + size]

    fields = ("uid via_protocol vial_protocol rows cols layers encoders macro macro_memory "
              "tap_dance combo key_override settings_stride rgb_version rgb_brightness left "
              "eeprom_start_sector eeprom_sectors").split()
    raw = symbol("sofle_capabilities")
    caps = dict(zip(fields, struct.unpack_from("<Q17H", raw), strict=True))
    assert caps.pop("left") == (side == "left")
    uf2 = image.read_bytes()
    eeprom_start = XIP_BASE + caps.pop("eeprom_start_sector") * FLASH_SECTOR
    eeprom_end = eeprom_start + caps.pop("eeprom_sectors") * FLASH_SECTOR
    caps["flash"] = {
        "application_end": application_end(uf2, eeprom_start),
        "eeprom_start": eeprom_start,
        "eeprom_end": eeprom_end,
    }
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
        sha256=hashlib.sha256(uf2).hexdigest(),
    )
    image.with_suffix(".uf2.json").write_text(json.dumps(caps, indent=2) + "\n")


if __name__ == "__main__":
    main()
