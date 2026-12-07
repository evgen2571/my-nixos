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
from tempfile import NamedTemporaryFile


SOFLE_UID = 0xB2DEDFF48A9FCD05
VIAL_REPORT = bytes.fromhex("06 60 ff 09 61 a1 01")
DYNAMIC_FIELDS = ("macro", "tap_dance", "combo", "key_override", "alt_repeat_key")


def usb_parent(path):
    return next(
        (parent for parent in path.resolve().parents if (parent / "idVendor").is_file()),
        None,
    )


def usb_id(parent):
    return ":".join((parent / field).read_text().strip() for field in ("idVendor", "idProduct"))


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


def backup(checkout):
    root = checkout_path(checkout)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    relative = Path("config/sofle") / f"layout-{stamp}.vil.sops.json"
    target = root / relative
    if target.resolve() != target:
        raise ValueError("The private Sofle backup path must be inside the checkout without symlinks")
    with keyboard() as (kb, _):
        data = kb.save_layout()
    encrypted = subprocess.run(
        ["sops", "encrypt", "--input-type", "binary", "--output-type", "json",
         "--filename-override", relative, "/dev/stdin"],
        cwd=root, input=data, capture_output=True, check=True,
    ).stdout
    target.parent.mkdir(parents=True, exist_ok=True)
    save_new(target, encrypted)
    print(target)


def read_backup(path):
    if not path.name.endswith(".vil.sops.json"):
        raise ValueError("Select an encrypted .vil.sops.json snapshot")
    return subprocess.run(
        ["sops", "decrypt", "--input-type", "json", "--output-type", "binary", path],
        capture_output=True, check=True,
    ).stdout


def layout_shape(value):
    if isinstance(value, list):
        return [layout_shape(item) for item in value]
    return value == -1


def validate_layout(saved, current):
    for key in ("version", "uid", "via_protocol", "vial_protocol"):
        if saved.get(key) != current[key]:
            raise ValueError(f"Backup {key} differs from the connected firmware")
    for key in ("layout", "encoder_layout"):
        if layout_shape(saved.get(key)) != layout_shape(current[key]):
            raise ValueError(f"Backup {key} geometry differs from the connected firmware")
    for key in DYNAMIC_FIELDS:
        entries = saved.get(key, [])
        if not isinstance(entries, list) or len(entries) != len(current[key]):
            raise ValueError(f"Backup {key} capacity differs from the connected firmware")
    options = saved.get("layout_options")
    if not isinstance(options, int) or (options == -1) != (current["layout_options"] == -1):
        raise ValueError("Backup layout options differ from the connected firmware")
    if saved.get("settings", {}).keys() != current["settings"].keys():
        raise ValueError("Backup settings differ from the connected firmware")


def preflight_restore(kb, data):
    preview = copy(kb)
    preview.__dict__ = deepcopy(kb.__dict__, {id(kb.dev): None})
    preview.dev = None
    # Simulate an unlocked keyboard while exercising Vial's packet serializers.
    preview.usb_send = lambda *_args, **_kwargs: b"\x01" * 32
    try:
        preview.restore_layout(data)
    except Exception as error:
        raise ValueError("Vial could not serialize this backup for the connected firmware") from error


def restore(path):
    from keycodes.keycodes import Keycode
    from protocol.macro import tag_to_action

    data = read_backup(path)
    saved = json.loads(data)
    with keyboard() as (kb, _):
        validate_layout(saved, json.loads(kb.save_layout()))
        if kb.get_unlock_status() != 1:
            raise ValueError("Unlock the Sofle in Vial, close Vial, and retry without unplugging")
        for field in ("layout", "encoder_layout"):
            for layer in saved[field]:
                for row in layer:
                    for keycode in row:
                        Keycode.deserialize(keycode, reraise=True)
        macros = []
        for macro in saved.get("macro", []):
            actions = []
            for entry in macro:
                action = tag_to_action[entry[0]]()
                action.restore(entry)
                actions.append(action)
            macros.append(actions)
        if kb.macro_count and len(kb.macros_serialize(macros)) > kb.macro_memory:
            raise ValueError("Backup macro buffer exceeds the connected firmware capacity")

        preflight_restore(kb, data)
        try:
            try:
                kb.restore_layout(data)
                kb.reload()
                if json.loads(kb.save_layout()) != saved:
                    raise RuntimeError("Read-back differs from the snapshot")
            finally:
                kb.lock()
        except Exception as error:
            raise RuntimeError("Restore failed after writes may have begun. Inspect the device and retry from backup.") from error
    print("Sofle layout restored and verified by reading it back.")


def info():
    with keyboard() as (kb, path):
        snapshot = json.loads(kb.save_layout())
        print(f"JosefAdamcik Sofle fc32:0287 ({path}), Vial UID {kb.keyboard_id:016x}")
        print(f"VIA {kb.via_protocol}, Vial {kb.vial_protocol}, "
              f"matrix {kb.rows}x{kb.cols}, {kb.layers} layers, {kb.encoder_count} encoders")
        print(f"Macro buffer {kb.macro_memory} bytes, "
              + ", ".join(f"{key}: {len(snapshot[key])}" for key in DYNAMIC_FIELDS))
        print(f"QMK settings: {len(snapshot['settings'])}")
        print("Physical PCB, controller and bootloader require independent verification.")


def flash(args):
    port = args.port
    if not re.fullmatch(r"/dev/ttyACM[0-9]+", str(port)):
        raise ValueError("Select the confirmed controller's /dev/ttyACM port")
    if args.firmware.suffix != ".hex":
        raise ValueError("Select an Intel HEX firmware file")
    image = args.firmware.read_bytes()
    if hashlib.sha256(image).hexdigest() != args.sha256:
        raise ValueError("Firmware SHA-256 differs from the reviewed image")
    snapshot = json.loads(read_backup(args.backup))
    if snapshot.get("uid") != SOFLE_UID or not snapshot.get("layout"):
        raise ValueError("The encrypted backup must belong to the upstream Sofle Vial UID")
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
        elif args.command == "restore":
            restore(args.backup)
        else:
            flash(args)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
