import hashlib
import json
import unittest
from contextlib import nullcontext
from struct import pack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from manage import (
    candidate_supports_keycode, check_firmware, checkout_path, flash, initialize_qmk_settings, preflight_restore,
    restore_lighting, save_new, validate_layout, validate_restore,
)


class ManagementTest(unittest.TestCase):
    def test_headless_qmk_settings_use_vials_own_definitions(self):
        from editor.qmk_settings import QmkSettings

        initialize_qmk_settings()
        self.assertTrue(QmkSettings.qsid_fields)
        qsid = next(iter(QmkSettings.qsid_fields))
        self.assertEqual(QmkSettings.qsid_deserialize(qsid, QmkSettings.qsid_serialize(qsid, 1)), 1)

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

    def test_incompatible_backup_stops_flash_before_prompt_or_bootloader(self):
        args = SimpleNamespace(
            firmware=Path("candidate.hex"), backup=Path("layout.vil.sops.json"),
            port=Path("/dev/ttyACM0"), sha256=None,
        )
        with patch("manage.check_firmware", side_effect=ValueError("Backup settings differ")) as check:
            with self.assertRaisesRegex(ValueError, "Backup settings differ"):
                flash(args)
            check.assert_called_once_with(args.firmware, args.backup, args.sha256, match_live=True)

    def test_flash_check_rejects_stale_backup_before_simulating_firmware(self):
        with TemporaryDirectory() as directory:
            firmware = Path(directory) / "candidate.hex"
            firmware.write_bytes(b"candidate")
            digest = hashlib.sha256(firmware.read_bytes()).hexdigest()
            firmware.with_suffix(".hex.json").write_text(json.dumps({"sha256": digest}))
            with (
                patch("manage.FIRMWARE_STORE", Path(directory)),
                patch("manage.read_backup", return_value=b'{"sofle": {}, "layout": []}'),
                patch("manage.keyboard", return_value=nullcontext((None, None))),
                patch("manage.snapshot", return_value={"sofle": {}, "layout": [[[0]]]}),
                patch("manage.candidate_keyboard") as candidate,
            ):
                with self.assertRaisesRegex(ValueError, "differs from the live Sofle"):
                    check_firmware(firmware, Path("layout.vil.sops.json"), digest, match_live=True)
                candidate.assert_not_called()

    def test_candidate_metadata_must_match_image_before_hid_is_opened(self):
        with TemporaryDirectory() as directory:
            firmware = Path(directory) / "candidate.hex"
            firmware.write_bytes(b"candidate")
            firmware.with_suffix(".hex.json").write_text('{"sha256": "wrong"}')
            with patch("manage.FIRMWARE_STORE", Path(directory)), patch("manage.keyboard") as keyboard:
                with self.assertRaisesRegex(ValueError, "capabilities do not match"):
                    check_firmware(firmware)
                keyboard.assert_not_called()

    def test_candidate_rejects_references_to_missing_layer_or_tap_dance(self):
        kb = SimpleNamespace(layers=4, macro_count=16, tap_dance_count=8)
        for value, name, supported in (
            (0x5707, "TD(7)", True), (0x5708, "TD(8)", False),
            (0x5223, "MO(3)", True), (0x5224, "MO(4)", False),
            (0x4404, "LT4(KC_A)", False), (0x5081, "LM(4,MOD_LCTL)", False),
        ):
            with self.subTest(name=name):
                self.assertEqual(candidate_supports_keycode(value, name, kb), supported)

    def test_restore_rejects_macros_that_vial_cannot_round_trip(self):
        from protocol.keyboard_comm import Keyboard

        kb = Keyboard(None)
        kb.vial_protocol, kb.macro_count, kb.macro_memory = 6, 1, 100
        layout = {
            "version": 1, "uid": 1, "via_protocol": 9, "vial_protocol": 6,
            "layout": [], "encoder_layout": [], "layout_options": -1, "settings": {},
            "macro": [[]], "tap_dance": [], "combo": [], "key_override": [], "alt_repeat_key": [],
        }
        with patch("manage.snapshot", return_value=layout), patch("manage.preflight_restore") as preview:
            for text in ("é", "A\u0000B"):
                with self.subTest(text=text), self.assertRaisesRegex(ValueError, "cannot round-trip"):
                    validate_restore(kb, json.dumps(dict(layout, macro=[[["text", text]]])).encode())
            preview.assert_not_called()
            validate_restore(kb, json.dumps(dict(layout, macro=[[["text", "Hello"]]])).encode())
            preview.assert_called_once()

    def test_vialrgb_restore_emits_one_update_for_a_changed_mode(self):
        kb = SimpleNamespace(
            lighting_vialrgb=True, lighting_qmk_rgblight=False, lighting_qmk_backlight=False,
            rgb_mode=1, rgb_speed=128, rgb_hsv=(1, 2, 3),
            _vialrgb_set_mode=Mock(), save_rgb=Mock(),
        )
        restore_lighting(kb, {"vialrgb": [1, 128, 1, 2, 3]})
        kb._vialrgb_set_mode.assert_not_called()
        kb.save_rgb.assert_not_called()
        restore_lighting(kb, {"vialrgb": [2, 128, 1, 2, 3]})
        self.assertEqual(kb.rgb_mode, 2)
        kb._vialrgb_set_mode.assert_called_once()
        kb.save_rgb.assert_called_once()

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
