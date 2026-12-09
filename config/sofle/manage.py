import argparse
import hashlib
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from copy import copy, deepcopy
from datetime import datetime, timezone
from pathlib import Path
from struct import pack
from tempfile import NamedTemporaryFile
from types import SimpleNamespace


VIAL_REPORT = bytes.fromhex("06 60 ff 09 61 a1 01")
DYNAMIC_FIELDS = ("macro", "tap_dance", "combo", "key_override", "alt_repeat_key")
FIRMWARE_STORE = Path("/nix/store")
USB_DEVICES = Path("/sys/bus/usb/devices")
VOSKHOD_BOARD = "voskhod_kb/sofle/rev1:voskhod:rp2040_ce"
STOCK_UF2_SIDES = {
    "c3f11fb3e68c4a939d1d36b5bb61711de5607246623eef3ddcea8575d61cab54": "left",
    "07c40e67d7279c149dea53beb4172e044dc67e56b96e329f0389bd4aef5dbf60": "right",
}


def usb_parent(path):
    return next(
        (parent for parent in path.resolve().parents if (parent / "idVendor").is_file()),
        None,
    )


def usb_id(parent):
    return ":".join((parent / field).read_text().strip() for field in ("idVendor", "idProduct"))


def initialize_qmk_settings():
    from editor import qmk_settings

    resources = Path(qmk_settings.__file__).resolve().parents[2] / "resources/base"
    qmk_settings.QmkSettings.initialize(SimpleNamespace(get_resource=resources.joinpath))


@contextmanager
def keyboard():
    matches = []
    for node in Path("/sys/class/hidraw").glob("hidraw*"):
        parent = usb_parent(node)
        if parent is None or usb_id(parent) != "fc32:0287":
            continue
        serial = parent / "serial"
        if not serial.is_file() or "vial:f64c2b3c" not in serial.read_text():
            continue
        if VIAL_REPORT in (node / "device/report_descriptor").read_bytes():
            matches.append(Path("/dev") / node.name)
    if len(matches) != 1:
        raise ValueError(f"Expected one Sofle Vial interface (fc32:0287), found {len(matches)}")
    path = matches[0]
    if not os.access(path, os.R_OK | os.W_OK):
        raise PermissionError(
            f"Sofle fc32:0287 is present at {path}, but its Vial interface lacks read/write access. "
            "Check the Vial udev rule and active-seat ACL."
        )

    import hidraw
    from protocol.keyboard_comm import Keyboard, ProtocolError

    initialize_qmk_settings()
    device = hidraw.device()
    device.open_path(os.fsencode(path))
    try:
        kb = Keyboard(device)
        try:
            kb.reload()
        except ProtocolError as error:
            raise RuntimeError("The Sofle reported an unsupported Vial or VIA protocol") from error
        yield kb, path
    finally:
        device.close()


def checkout_path(explicit):
    configured = os.environ.get("MY_NIXOS_PRIVATE", "")
    local = Path(configured).expanduser() if configured else None
    choice = explicit or os.environ.get("MY_NIXOS_KEYBOARD_PRIVATE") or (
        local if local and local.is_dir() else "../my-nixos-private"
    )
    path = Path(choice).expanduser().resolve()
    if not path.is_dir() or path.is_relative_to("/nix/store"):
        raise ValueError("Provide a writable local checkout of my-nixos-private")
    root = subprocess.run(
        ["git", "-C", path, "rev-parse", "--show-toplevel"],
        text=True, capture_output=True, check=False,
    )
    if root.returncode or Path(root.stdout.strip()) != path or not (path / ".sops.yaml").is_file():
        raise ValueError("Provide the root of the local checkout with the private SOPS policy")
    return path


def save_new(target, data):
    # Publish only a complete encrypted snapshot, even if another backup picked the same name.
    with NamedTemporaryFile(dir=target.parent) as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, target)


def lighting_state(kb):
    lighting = {}
    if kb.lighting_vialrgb:
        lighting["vialrgb"] = [kb.rgb_mode, kb.rgb_speed, *kb.rgb_hsv]
    if kb.lighting_qmk_rgblight:
        lighting["underglow"] = [
            kb.underglow_brightness, kb.underglow_effect, kb.underglow_effect_speed,
            *kb.underglow_color,
        ]
    if kb.lighting_qmk_backlight:
        lighting["backlight"] = [kb.backlight_brightness, kb.backlight_effect]
    return lighting


def vial_capabilities(kb):
    definition = json.dumps(kb.definition, sort_keys=True, separators=(",", ":")).encode()
    return {
        "definition_sha256": hashlib.sha256(definition).hexdigest(),
        "macro_memory": kb.macro_memory,
        "vialrgb": {
            "protocol": kb.rgb_version,
            "brightness": kb.rgb_maximum_brightness,
            "effects": sorted(kb.rgb_supported_effects),
        } if kb.lighting_vialrgb else None,
    }


def snapshot(kb):
    state = json.loads(kb.save_layout())
    # Vial ignores extra top-level fields in its native layout format.
    state["sofle"] = {
        "lighting": lighting_state(kb),
        "unexported_settings": sorted(kb.supported_settings.difference(kb.settings)),
        "capabilities": vial_capabilities(kb),
    }
    return state


def save_backup(root, name, data):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    relative = Path("config/sofle") / name.format(stamp=stamp)
    target = root / relative
    if target.resolve() != target:
        raise ValueError("The private Sofle backup path must be inside the checkout without symlinks")
    encrypted = subprocess.run(
        ["sops", "--config", root / ".sops.yaml", "encrypt", "--input-type", "binary", "--output-type", "json",
         "--filename-override", relative, "/dev/stdin"],
        cwd=root, input=data, capture_output=True, check=True,
    ).stdout
    target.parent.mkdir(parents=True, exist_ok=True)
    save_new(target, encrypted)
    print(target, flush=True)
    if decrypt_backup(target) != data:
        raise ValueError("The decrypted Sofle backup differs from the captured bytes")
    print("Encrypted backup verified against the capture.", file=sys.stderr)


def decrypt_backup(path):
    try:
        return subprocess.run(
            ["sops", "decrypt", "--input-type", "json", "--output-type", "binary", path],
            capture_output=True, check=True,
        ).stdout
    except subprocess.CalledProcessError:
        raise ValueError("SOPS could not verify the snapshot. Check the admin age identity and file integrity.") from None


def read_backup(path):
    if not path.name.endswith(".vil.sops.json"):
        raise ValueError("Select an encrypted .vil.sops.json snapshot")
    return decrypt_backup(path)


def backup(checkout):
    root = checkout_path(checkout)
    with keyboard() as (kb, _):
        data = json.dumps(snapshot(kb)).encode()
    save_backup(root, "layout-{stamp}.vil.sops.json", data)


def bootloader_device():
    devices = [node for node in USB_DEVICES.iterdir()
               if (node / "idVendor").is_file() and usb_id(node) == "2e8a:0003"]
    if len(devices) != 1:
        raise ValueError(f"Connect one confirmed RP2040 half in BOOTSEL, found {len(devices)} RP2040 ROM devices")
    device, = devices
    bus, address = (int((device / field).read_text()) for field in ("busnum", "devnum"))
    node = Path(f"/dev/bus/usb/{bus:03d}/{address:03d}")
    if not os.access(node, os.R_OK | os.W_OK):
        raise PermissionError(f"RP2040 BOOTSEL USB access is unavailable at {node}. Check its active-seat ACL.")
    return ["--bus", str(bus), "--address", str(address), "--vid", "0x2e8a", "--pid", "0x0003"]


def bootloader_info(stock):
    if stock is None:
        # Device information (-d and -a) runs a flash-ID helper on the RP2040.
        selection = bootloader_device()
        subprocess.run(["picotool", "info", "-b", "-p", "-m", "-l", *selection], check=True)
        print("BOOTSEL selector:", " ".join(selection))
        return
    if stock.suffix != ".uf2" or not stock.is_file():
        raise ValueError("Select one of the pinned VOSKHOD v2 stock UF2s")
    data = stock.read_bytes()
    side = STOCK_UF2_SIDES.get(hashlib.sha256(data).hexdigest())
    if side is None:
        raise ValueError("Select one of the pinned VOSKHOD v2 stock UF2s")
    selection = bootloader_device()
    with NamedTemporaryFile(suffix=".uf2") as verified:
        verified.write(data)
        verified.flush()
        try:
            subprocess.run(
                ["picotool", "verify", verified.name, "-t", "uf2", *selection],
                capture_output=True, check=True,
            )
        except subprocess.CalledProcessError:
            raise ValueError("Picotool could not verify a match with the stock UF2") from None
    print(f"The selected BOOTSEL device matches the published VOSKHOD v2 {side} UF2.")
    print("BOOTSEL selector:", " ".join(selection))


def read_flash(selection):
    # picotool needs a seekable output file. Keep plaintext out of filesystem paths.
    with os.fdopen(os.memfd_create("sofle-original"), "rb") as capture:
        fd = capture.fileno()
        # Picotool diagnostics can include plaintext bytes on a mismatch.
        try:
            subprocess.run(
                ["picotool", "save", "-a", "-v", f"/proc/self/fd/{fd}", "-t", "bin", *selection],
                pass_fds=(fd,), capture_output=True, check=True,
            )
        except subprocess.CalledProcessError:
            raise ValueError("Picotool could not read and verify the full flash") from None
        return capture.read()


def flash_digest(data, expected=None):
    if len(data) not in (2 << 20, 4 << 20, 8 << 20, 16 << 20):
        raise ValueError("The flash dump length is outside the expected VOSKHOD RP2040 range")
    digest = hashlib.sha256(data).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("Flash capture SHA-256 differs from the recorded backup")
    return f"{len(data)} bytes, SHA-256 {digest}"


def backup_firmware(side, checkout):
    root = checkout_path(checkout)
    data = read_flash(bootloader_device())
    digest = flash_digest(data)
    save_backup(root, f"flash-{side}-{{stamp}}.bin.sops.json", data)
    print(f"Verified {side} flash capture, {digest}", file=sys.stderr)


def verify_firmware_backup(path, digest=None):
    if not path.name.endswith(".bin.sops.json"):
        raise ValueError("Select an encrypted .bin.sops.json flash dump")
    print(f"Verified flash backup, {flash_digest(decrypt_backup(path), digest)}")


def layout_shape(value):
    if isinstance(value, list):
        return [layout_shape(item) for item in value]
    return value == -1


def validate_layout(saved, current):
    mismatches = []
    for key in ("version", "uid", "via_protocol", "vial_protocol"):
        if saved.get(key) != current[key]:
            mismatches.append(f"{key} differs")
    for key in ("layout", "encoder_layout"):
        if layout_shape(saved.get(key)) != layout_shape(current[key]):
            mismatches.append(f"{key} geometry differs (firmware: {len(current[key])} layers)")
    for key in DYNAMIC_FIELDS:
        entries = saved.get(key, [])
        if not isinstance(entries, list) or len(entries) != len(current[key]):
            mismatches.append(f"{key} capacity differs (firmware: {len(current[key])})")
    options = saved.get("layout_options")
    if not isinstance(options, int) or (options == -1) != (current["layout_options"] == -1):
        mismatches.append("layout options differ")
    settings = saved.get("settings", {})
    if not isinstance(settings, dict) or settings.keys() != current["settings"].keys():
        mismatches.append(f"QMK settings differ (firmware: {len(current['settings'])})")
    if "sofle" in saved:
        metadata = saved["sofle"]
        if (not isinstance(metadata, dict) or not isinstance(metadata.get("lighting"), dict)
                or not isinstance(metadata.get("unexported_settings"), list)):
            raise ValueError("Malformed Sofle backup metadata")
        lighting = metadata["lighting"]
        firmware_metadata = current["sofle"]
        firmware_lighting = firmware_metadata["lighting"]
        if "capabilities" in metadata:
            if not isinstance(metadata["capabilities"], dict):
                raise ValueError("Malformed Sofle capability fingerprint")
            for name, value in firmware_metadata["capabilities"].items():
                if metadata["capabilities"].get(name) != value:
                    mismatches.append(f"{name} capability differs")
        if metadata["unexported_settings"] or firmware_metadata["unexported_settings"]:
            mismatches.append("Vial could not export all QMK settings")
        if lighting.keys() != firmware_lighting.keys():
            mismatches.append("lighting capabilities differ")
        else:
            for channel, values in lighting.items():
                limits = [255] * len(firmware_lighting[channel])
                if channel == "vialrgb":
                    limits[0] = 65535
                if (not isinstance(values, list) or len(values) != len(limits)
                        or any(type(value) is not int or not 0 <= value <= limit
                               for value, limit in zip(values, limits))):
                    mismatches.append("invalid lighting settings")
    if mismatches:
        raise ValueError("Backup incompatible with firmware\n  " + "\n  ".join(mismatches))


def preflight_restore(kb, data):
    preview = copy(kb)
    preview.__dict__ = deepcopy(kb.__dict__, {id(kb.dev): None})
    preview.dev = None
    # Simulate an unlocked keyboard while exercising Vial's packet serializers.
    preview.usb_send = lambda *_args, **_kwargs: b"\x01" * 32
    try:
        preview.restore_layout(data)
    except Exception as error:
        raise ValueError("Vial could not serialize this backup for the target firmware") from error


def candidate_supports_keycode(value, name, kb):
    # QMK's layer keycode families use three different layer bit fields.
    layer = 0
    if 0x4000 <= value < 0x5000:
        layer = (value >> 8) & 0xF
    elif 0x5000 <= value < 0x5200:
        layer = (value >> 5) & 0xF
    elif 0x5200 <= value < 0x5300 and not 0x52A0 <= value < 0x52C0:
        layer = value & 0x1F
    optional_feature = (0x5600 <= value < 0x5700 or 0x7100 <= value < 0x7500
                        or 0x7700 + kb.macro_count <= value < 0x7820
                        or 0x782F <= value <= 0x7834)
    missing_slot = layer >= kb.layers or 0x5700 + kb.tap_dance_count <= value < 0x5800
    firmware_specific = (value >= 0x7C00 and name not in ("QK_BOOT", "QK_REBOOT")
                         and not 0x7C10 <= value <= 0x7C16
                         and not 0x7C18 <= value <= 0x7C1E
                         and not 0x7C50 <= value <= 0x7C52
                         and not 0x7C5A <= value <= 0x7C5C)
    return not (name.startswith("0x") or optional_feature or missing_slot or firmware_specific)


def validate_restore(kb, data, candidate=False):
    from keycodes.keycodes import Keycode
    from macro.macro_action import ActionSequence
    from protocol.macro import tag_to_action

    saved = json.loads(data)
    validate_layout(saved, snapshot(kb))
    lighting = saved.get("sofle", {}).get("lighting", {})
    if "vialrgb" in lighting:
        mode, _, _, _, brightness = lighting["vialrgb"]
        if mode not in kb.rgb_supported_effects or brightness > kb.rgb_maximum_brightness:
            raise ValueError("Backup lighting mode or brightness is unsupported by the firmware")

    def check_keycode(keycode):
        value = Keycode.deserialize(keycode, reraise=True)
        if not 0 <= value <= 0xFFFF:
            raise ValueError("Keycode exceeds the firmware's 16-bit range")
        if candidate and not candidate_supports_keycode(value, Keycode.serialize(value), kb):
            raise ValueError("A binding uses a keycode outside the VOSKHOD candidate's supported set")

    try:
        for field in ("layout", "encoder_layout"):
            for layer in saved[field]:
                for row in layer:
                    for keycode in row:
                        if keycode != -1:
                            check_keycode(keycode)
        for entry in saved.get("tap_dance", []):
            for keycode in entry[:4]:
                check_keycode(keycode)
        for entry in saved.get("combo", []):
            for keycode in entry:
                check_keycode(keycode)
        for entry in saved.get("key_override", []):
            check_keycode(entry["trigger"])
            check_keycode(entry["replacement"])
        for entry in saved.get("alt_repeat_key", []):
            check_keycode(entry["keycode"])
            check_keycode(entry["alt_keycode"])
        macros = []
        saved_macros = saved.get("macro", [])
        for macro in saved_macros:
            actions = []
            for entry in macro:
                action = tag_to_action[entry[0]]()
                action.restore(entry)
                if isinstance(action, ActionSequence):
                    for keycode in action.sequence:
                        check_keycode(keycode)
                actions.append(action)
            macros.append(actions)
        wire_macros = kb.macros_serialize(macros) if kb.macro_count else b""
    except Exception as error:
        raise ValueError("Backup contains an invalid or unsupported keycode or macro") from error
    if len(wire_macros) > kb.macro_memory:
        raise ValueError(f"Backup macro payload is {len(wire_macros)} bytes, firmware supports {kb.macro_memory}")
    if wire_macros:
        round_trip = [[action.save() for action in macro] for macro in kb.macros_deserialize(wire_macros)]
        if round_trip != saved_macros:
            raise ValueError("Backup macros cannot round-trip through the target firmware's Vial encoding")
    preflight_restore(kb, data)
    return saved


def restore(path):
    data = read_backup(path)
    with keyboard() as (kb, _):
        saved = validate_restore(kb, data)
        if kb.get_unlock_status() != 1:
            raise ValueError("Unlock the Sofle in Vial, close Vial, and retry without unplugging")
        try:
            try:
                kb.restore_layout(data)
                restore_lighting(kb, saved.get("sofle", {}).get("lighting", {}))
                kb.reload()
                if "sofle" in saved:
                    restored = snapshot(kb)
                    if "capabilities" not in saved["sofle"]:
                        del restored["sofle"]["capabilities"]
                else:
                    restored = json.loads(kb.save_layout())
                if restored != saved:
                    raise RuntimeError("Read-back differs from the snapshot")
            finally:
                kb.lock()
        except Exception as error:
            raise RuntimeError("Restore failed after writes may have begun. Inspect the device and retry from backup.") from error
    print("Sofle layout restored and verified by reading it back.")


def restore_lighting(kb, lighting):
    current = lighting_state(kb)
    changed = {channel: values for channel, values in lighting.items() if values != current[channel]}
    if "vialrgb" in changed:
        kb.rgb_mode, kb.rgb_speed, *hsv = lighting["vialrgb"]
        kb.rgb_hsv = tuple(hsv)
        kb._vialrgb_set_mode()
    if "underglow" in changed:
        brightness, effect, speed, hue, saturation = lighting["underglow"]
        kb.set_qmk_rgblight_brightness(brightness)
        kb.set_qmk_rgblight_effect(effect)
        kb.set_qmk_rgblight_effect_speed(speed)
        kb.set_qmk_rgblight_color(hue, saturation, brightness)
    if "backlight" in changed:
        kb.set_qmk_backlight_brightness(lighting["backlight"][0])
        kb.set_qmk_backlight_effect(lighting["backlight"][1])
    if changed:
        kb.save_rgb()


def candidate_keyboard(caps):
    from protocol import constants as vial
    from protocol.keyboard_comm import Keyboard

    # Give the pinned Vial reader the candidate's metadata and an empty EEPROM.
    # All requests stay in-process, including the subsequent test serialization.
    def page(ids, offset, size):
        remaining = [entry for entry in ids if entry > offset][:size // 2]
        return b"".join(pack("<H", entry) for entry in remaining).ljust(size, b"\xff")

    def reply(_device, message, **_kwargs):
        command = message[0]
        if command == vial.CMD_VIA_GET_PROTOCOL_VERSION:
            return pack(">xH", caps["via_protocol"])
        if command == vial.CMD_VIA_GET_LAYER_COUNT:
            return bytes((0, caps["layers"]))
        if command == vial.CMD_VIA_MACRO_GET_COUNT:
            return bytes((0, caps["macro"]))
        if command == vial.CMD_VIA_MACRO_GET_BUFFER_SIZE:
            return pack(">xH", caps["macro_memory"])
        if command == vial.CMD_VIA_VIAL_PREFIX:
            if message[1] == vial.CMD_VIAL_QMK_SETTINGS_QUERY:
                return page(caps["qmk_settings"], int.from_bytes(message[2:4], "little"), 32)
            if message[1] == vial.CMD_VIAL_QMK_SETTINGS_GET:
                return bytes(32)
            if message[1:3] == bytes((vial.CMD_VIAL_DYNAMIC_ENTRY_OP, vial.DYNAMIC_VIAL_GET_NUMBER_OF_ENTRIES)):
                return bytes(caps[key] for key in DYNAMIC_FIELDS[1:]).ljust(32, b"\x00")
        if command == vial.CMD_VIA_LIGHTING_GET_VALUE:
            if message[1] == vial.VIALRGB_GET_INFO:
                return pack("<xxHB", caps["vialrgb"]["protocol"], caps["vialrgb"]["brightness"]).ljust(32, b"\x00")
            if message[1] == vial.VIALRGB_GET_SUPPORTED:
                return b"\x00\x00" + page(caps["vialrgb"]["effects"], int.from_bytes(message[2:4], "little"), 30)
        return bytes(32)

    kb = Keyboard(None, usb_send=reply)
    kb.keyboard_id = caps["uid"]
    kb.vial_protocol = caps["vial_protocol"]
    kb.reload(sideload_json=caps["definition"])
    if (kb.rows, kb.cols, kb.encoder_count) != (caps["rows"], caps["cols"], caps["encoders"]):
        raise ValueError("Candidate's Vial definition differs from its compiled geometry")
    if kb.custom_keycodes or not kb.lighting_vialrgb:
        raise ValueError("Candidate Vial definition differs from the reviewed VOSKHOD feature set")
    return kb


def check_firmware(firmware, backup_path=None, digest=None, match_live=False):
    if firmware.suffix != ".uf2":
        raise ValueError("Select the candidate VOSKHOD RP2040 UF2")
    firmware = firmware.resolve(strict=True)
    manifest = firmware.with_suffix(".uf2.json")
    if not firmware.is_relative_to(FIRMWARE_STORE) or manifest.resolve() != manifest:
        raise ValueError("Use the paired firmware and capabilities from just keyboard-build in the Nix store")
    if not manifest.is_file():
        raise ValueError("Candidate capabilities are missing. Run just keyboard-build.")
    image = firmware.read_bytes()
    actual = hashlib.sha256(image).hexdigest()
    if digest is not None and actual != digest:
        raise ValueError("Firmware SHA-256 differs from the reviewed image")
    caps = json.loads(manifest.read_text())
    if actual != caps.get("sha256"):
        raise ValueError("Candidate capabilities do not match the firmware SHA-256")
    side = caps.get("side")
    if (caps.get("board") != VOSKHOD_BOARD or side not in ("left", "right")
            or firmware.name != f"sofle-voskhod-{side}.uf2"):
        raise ValueError("Candidate lacks the VOSKHOD RP2040 board and half identity")
    flash = caps.get("flash")
    if not isinstance(flash, dict) or flash.keys() != {"application_end", "eeprom_start", "eeprom_end"}:
        raise ValueError("Candidate lacks the RP2040 flash range check. Run just keyboard-build.")

    saved = None
    if backup_path is not None:
        saved = json.loads(read_backup(backup_path))
        if not isinstance(saved, dict) or "sofle" not in saved:
            raise ValueError("Take a fresh backup with just keyboard-backup to include Sofle lighting and settings.")
    if saved is None or match_live:
        with keyboard() as (live, _):
            current = snapshot(live)
        if saved is not None and saved != current:
            raise ValueError("The encrypted backup differs from the live Sofle. Back up this half again before flashing.")
        saved = current
    if "capabilities" not in saved["sofle"]:
        raise ValueError("Take a fresh Vial backup to include the full firmware capability fingerprint")

    initialize_qmk_settings()
    kb = candidate_keyboard(caps)
    validate_restore(kb, json.dumps(saved).encode(), candidate=True)
    print(f"Vial snapshot is compatible with the {side} VOSKHOD candidate.")
    print(f"UF2 ends at {flash['application_end']:#010x}, before EEPROM at {flash['eeprom_start']:#010x}.")


def info():
    with keyboard() as (kb, path):
        snapshot = json.loads(kb.save_layout())
        print(f"JosefAdamcik Sofle fc32:0287 ({path}), Vial UID {kb.keyboard_id:016x}")
        print(f"VIA {kb.via_protocol}, Vial {kb.vial_protocol}, "
              f"matrix {kb.rows}x{kb.cols}, {kb.layers} layers, {kb.encoder_count} encoders")
        print(f"Macro buffer {kb.macro_memory} bytes, "
              + ", ".join(f"{key}: {len(snapshot[key])}" for key in DYNAMIC_FIELDS))
        print(f"QMK settings: {len(snapshot['settings'])} exportable of {len(kb.supported_settings)} reported")
        print(f"Layout options: {'available' if kb.layout_options != -1 else 'none'}, "
              f"custom keycodes: {len(kb.custom_keycodes or [])}, "
              f"lighting: {', '.join(lighting_state(kb)) or 'none'}")
        print(f"Vial definition SHA-256: {vial_capabilities(kb)['definition_sha256']}")
        print("Physical PCB, controller and bootloader require independent verification.")


def main():
    parser = argparse.ArgumentParser(description="Manage the Sofle Vial keyboard")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="read the USB/Vial identity and backup capacities")
    save = commands.add_parser("backup", help="save an encrypted Vial snapshot in the private checkout")
    save.add_argument("checkout", nargs="?")
    boot = commands.add_parser("bootloader-info", help="read RP2040 BOOTSEL metadata or compare a stock UF2")
    boot.add_argument("--stock-uf2", type=Path)
    dump = commands.add_parser("firmware-backup", help="read and encrypt one half's entire original RP2040 flash")
    dump.add_argument("side", choices=("left", "right"))
    dump.add_argument("checkout", nargs="?")
    verify = commands.add_parser("firmware-verify", help="authenticate a saved flash dump and print its digest")
    verify.add_argument("backup", type=Path)
    verify.add_argument("--sha256", help="require the SHA-256 recorded at capture")
    check = commands.add_parser("check", help="compare a live or backed-up layout to the candidate without writes")
    check.add_argument("firmware", type=Path)
    check.add_argument("backup", type=Path, nargs="?")
    check.add_argument("--sha256", help="SHA-256 of the reviewed UF2")
    check.add_argument("--match-live", action="store_true", help="require the backup to match the live keyboard")
    load = commands.add_parser("restore", help="write a previously saved snapshot")
    load.add_argument("backup", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "info":
            info()
        elif args.command == "backup":
            backup(args.checkout)
        elif args.command == "bootloader-info":
            bootloader_info(args.stock_uf2)
        elif args.command == "firmware-backup":
            backup_firmware(args.side, args.checkout)
        elif args.command == "firmware-verify":
            verify_firmware_backup(args.backup, args.sha256)
        elif args.command == "check":
            check_firmware(args.firmware, args.backup, args.sha256, args.match_live)
        else:
            restore(args.backup)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
