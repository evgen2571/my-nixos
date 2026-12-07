import unittest
from struct import pack
from pathlib import Path
from tempfile import TemporaryDirectory

from manage import checkout_path, preflight_restore, save_new, validate_layout


class ManagementTest(unittest.TestCase):
    def test_backup_cannot_replace_existing_file(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "backup.vil.sops.json"
            save_new(target, b"first")
            with self.assertRaises(FileExistsError):
                save_new(target, b"second")
            self.assertEqual(target.read_bytes(), b"first")
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_remote_input_is_not_a_writable_checkout(self):
        with self.assertRaisesRegex(ValueError, "local checkout"):
            checkout_path("git+ssh://git@github.com/example/private")

    def test_restore_checks_identity_and_capacities_before_writing(self):
        current = {
            "version": 1, "uid": 1, "via_protocol": 9, "vial_protocol": 6,
            "layout": [[["KC_A", -1]]], "encoder_layout": [[["KC_UP", "KC_DOWN"]]],
            "layout_options": -1, "macro": [[]], "combo": [], "tap_dance": [],
            "key_override": [], "alt_repeat_key": [], "settings": {},
        }
        validate_layout(dict(current, layout=[[["KC_B", -1]]]), current)
        for field, value in (("uid", 2), ("layout", [[["KC_B", "KC_A"]]]),
                             ("encoder_layout", [[]]), ("macro", []),
                             ("vial_protocol", 4), ("combo", [["KC_A"]])):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                validate_layout(dict(current, **{field: value}), current)

    def test_restore_serializes_dynamic_entries_without_touching_live_keyboard(self):
        class Keyboard:
            dev = object()

            def __init__(self):
                self.keys = {"first": 0}

            def usb_send(self, device, message):
                self.fail_if_written = message

            def restore_layout(self, data):
                self.usb_send(self.dev, b"write key")
                self.keys["first"] = 1
                self.usb_send(self.dev, pack("<H", data))

        keyboard = Keyboard()
        with self.assertRaisesRegex(ValueError, "serialize"):
            preflight_restore(keyboard, 65536)
        preflight_restore(keyboard, 65535)
        self.assertEqual(keyboard.keys, {"first": 0})
        self.assertFalse(hasattr(keyboard, "fail_if_written"))


if __name__ == "__main__":
    unittest.main()
