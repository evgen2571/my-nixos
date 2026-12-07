import argparse
import hashlib
import json
import os
import re
import subprocess
import time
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


def snapshot(kb):
    state = json.loads(kb.save_layout())
    # Vial ignores extra top-level fields in its native layout format.
    state["sofle"] = {
        "lighting": lighting_state(kb),
        "unexported_settings": sorted(kb.supported_settings.difference(kb.settings)),
    }
    return state


def backup(checkout):
    root = checkout_path(checkout)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    relative = Path("config/sofle") / f"layout-{stamp}.vil.sops.json"
    target = root / relative
    if target.resolve() != target:
        raise ValueError("The private Sofle backup path must be inside the checkout without symlinks")
    with keyboard() as (kb, _):
        data = json.dumps(snapshot(kb)).encode()
    encrypted = subprocess.run(
        ["sops", "encrypt", "--input-type", "binary", "--output-type", "json",
         "--filename-override", relative, "/dev/stdin"],
        cwd=root, input=data, capture_output=True, check=True,
    ).stdout
    target.parent.mkdir(parents=True, exist_ok=True)
    save_new(target, encrypted)
    print(target, flush=True)
    if read_backup(target) != data:
        raise ValueError("The decrypted Sofle snapshot differs from the live export")
    print("Encrypted backup verified against the live export.")


def read_backup(path):
    if not path.name.endswith(".vil.sops.json"):
        raise ValueError("Select an encrypted .vil.sops.json snapshot")
    try:
        return subprocess.run(
            ["sops", "decrypt", "--input-type", "json", "--output-type", "binary", path],
            capture_output=True, check=True,
        ).stdout
    except subprocess.CalledProcessError:
        raise ValueError("SOPS could not verify the snapshot. Check the admin age identity and file integrity.") from None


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
    mouse_key = value < 0x5000 and 0xCD <= (value & 0xFF) <= 0xDF
    optional_feature = (0x5600 <= value < 0x5700 or 0x7100 <= value < 0x7500
                        or 0x7700 + kb.macro_count <= value < 0x7900)
    missing_slot = layer >= kb.layers or 0x5700 + kb.tap_dance_count <= value < 0x5800
    firmware_specific = value >= 0x7C00 and name not in ("QK_BOOT", "QK_REBOOT")
    return not (name.startswith("0x") or mouse_key or optional_feature or missing_slot or firmware_specific)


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
            raise ValueError("A binding uses a keycode outside the AVR candidate's supported set")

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
                restored = snapshot(kb) if "sofle" in saved else json.loads(kb.save_layout())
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
                return b"\xff" * 32
            if message[1:3] == bytes((vial.CMD_VIAL_DYNAMIC_ENTRY_OP, vial.DYNAMIC_VIAL_GET_NUMBER_OF_ENTRIES)):
                return bytes(caps[key] for key in DYNAMIC_FIELDS[1:]).ljust(32, b"\x00")
        return bytes(32)

    kb = Keyboard(None, usb_send=reply)
    kb.keyboard_id = caps["uid"]
    kb.vial_protocol = caps["vial_protocol"]
    kb.reload(sideload_json=caps["definition"])
    if (kb.rows, kb.cols, kb.encoder_count) != (caps["rows"], caps["cols"], caps["encoders"]):
        raise ValueError("Candidate's Vial definition differs from its compiled geometry")
    if kb.custom_keycodes or kb.lighting_qmk_backlight or kb.lighting_qmk_rgblight or kb.lighting_vialrgb:
        raise ValueError("Candidate uses features outside the reviewed AVR profile")
    if kb.combo_count or kb.key_override_count or kb.alt_repeat_key_count:
        raise ValueError("Candidate dynamic features require updating the keycode check")
    return kb


def check_firmware(firmware, backup_path=None, digest=None, match_live=False):
    if firmware.suffix != ".hex":
        raise ValueError("Select the candidate Intel HEX firmware")
    firmware = firmware.resolve(strict=True)
    manifest = firmware.with_suffix(".hex.json")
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

    initialize_qmk_settings()
    kb = candidate_keyboard(caps)
    validate_restore(kb, json.dumps(saved).encode(), candidate=True)
    print("Vial snapshot is compatible with this candidate. Confirm the hardware and recovery image separately.")
    return image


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
        print("Physical PCB, controller and bootloader require independent verification.")


def flash(args):
    port = args.port
    if not re.fullmatch(r"/dev/ttyACM[0-9]+", str(port)):
        raise ValueError("Select the confirmed controller's /dev/ttyACM port")
    image = check_firmware(args.firmware, args.backup, args.sha256, match_live=True)
    tty = Path("/sys/class/tty") / port.name
    if tty.exists():
        raise ValueError(f"{port} is already in use. Start with the selected half out of bootloader mode.")
    print(f"Waiting up to 30 seconds for the confirmed 1b4f:9205 Caterina bootloader at {port}. "
          "Use the controller's physical reset now.", flush=True)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        parent = usb_parent(tty) if tty.exists() else None
        if parent is not None:
            if usb_id(parent) != "1b4f:9205":
                raise ValueError(f"{port} belongs to a different USB device")
            if os.access(port, os.R_OK | os.W_OK):
                with NamedTemporaryFile(suffix=".hex") as verified:
                    verified.write(image)
                    verified.flush()
                    subprocess.run(
                        ["avrdude", "-p", "atmega32u4", "-c", "avr109", "-P", port,
                         "-U", f"flash:w:{verified.name}:i"], check=True,
                    )
                return
        time.sleep(0.1)
    raise ValueError("The selected Caterina port did not become available and writable")


def main():
    parser = argparse.ArgumentParser(description="Manage the Sofle Vial keyboard")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="read the USB/Vial identity and backup capacities")
    save = commands.add_parser("backup", help="save an encrypted Vial snapshot in the private checkout")
    save.add_argument("checkout", nargs="?")
    check = commands.add_parser("check", help="compare a live or backed-up layout to the candidate without writes")
    check.add_argument("firmware", type=Path)
    check.add_argument("backup", type=Path, nargs="?")
    load = commands.add_parser("restore", help="write a previously saved snapshot")
    load.add_argument("backup", type=Path)
    write = commands.add_parser("flash", help="program a physically verified Sofle rev1-compatible Pro Micro")
    write.add_argument("--confirmed-sofle-rev1", required=True, action="store_true")
    write.add_argument("--sha256", required=True, help="SHA-256 of the reviewed firmware")
    write.add_argument("firmware", type=Path)
    write.add_argument("backup", type=Path)
    write.add_argument("port", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "info":
            info()
        elif args.command == "backup":
            backup(args.checkout)
        elif args.command == "check":
            check_firmware(args.firmware, args.backup)
        elif args.command == "restore":
            restore(args.backup)
        else:
            flash(args)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
