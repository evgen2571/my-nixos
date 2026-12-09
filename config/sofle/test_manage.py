import hashlib
import json
import os
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
from struct import pack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from manage import (
    VOSKHOD_BOARD, bootloader_device, bootloader_info, candidate_keyboard,
    candidate_supports_keycode, check_firmware, checkout_path, initialize_qmk_settings,
    preflight_restore, read_flash, restore_lighting, save_backup, save_new, snapshot, validate_layout,
    validate_restore, verify_firmware_backup,
)
from manifest import application_end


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

    def test_backup_stdout_is_only_the_saved_path(self):
        stdout, stderr = StringIO(), StringIO()
        with (
            TemporaryDirectory() as directory,
            patch("manage.subprocess.run", return_value=SimpleNamespace(stdout=b"encrypted")),
            patch("manage.decrypt_backup", return_value=b"capture"),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            save_backup(Path(directory), "layout-{stamp}.vil.sops.json", b"capture")
            path = Path(stdout.getvalue().strip())
            self.assertEqual(path.read_bytes(), b"encrypted")
            self.assertIn("verified", stderr.getvalue())

    def test_flash_verification_can_require_the_recorded_digest(self):
        data = bytes(2 << 20)
        digest = hashlib.sha256(data).hexdigest()
        with patch("manage.decrypt_backup", return_value=data), redirect_stdout(StringIO()):
            verify_firmware_backup(Path("flash-left.bin.sops.json"), digest)
            with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
                verify_firmware_backup(Path("flash-left.bin.sops.json"), "0" * 64)

    def test_uf2_requires_rp2040_pages_and_protects_the_eeprom_sector(self):
        def image(family):
            header = pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, 0x10000000, 256, 0, 1, family)
            return header.ljust(508, b"\0") + pack("<I", 0x0AB16F30)

        payload = image(0xE48BFF56)
        self.assertEqual(application_end(payload, 0x10001000), 0x10000100)
        with self.assertRaisesRegex(ValueError, "EEPROM"):
            application_end(payload, 0x10000000)
        for invalid in (b"", image(0), payload[:-1], payload + payload):
            with self.subTest(length=len(invalid)), self.assertRaisesRegex(ValueError, "UF2"):
                application_end(invalid, 0x10001000)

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

    def test_original_backup_reads_full_flash_with_verification(self):
        data = bytes(4096)

        def save(command, *, pass_fds, check, capture_output):
            self.assertEqual(command[:4], ["picotool", "save", "-a", "-v"])
            self.assertEqual(command[5:], ["-t", "bin", "--bus", "1", "--address", "2"])
            self.assertTrue(check)
            self.assertTrue(capture_output)
            self.assertEqual(command[4], f"/proc/self/fd/{pass_fds[0]}")
            Path(command[4]).write_bytes(data)

        with patch("manage.subprocess.run", side_effect=save):
            self.assertEqual(read_flash(["--bus", "1", "--address", "2"]), data)

    def test_original_backup_refuses_ambiguous_bootsel_devices(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("1-1", "1-2"):
                device = root / name
                device.mkdir()
                (device / "idVendor").write_text("2e8a")
                (device / "idProduct").write_text("0003")
            with patch("manage.USB_DEVICES", root):
                with self.assertRaisesRegex(ValueError, "found 2"):
                    bootloader_device()

    def test_stock_comparison_only_uses_picotool_verify(self):
        with TemporaryDirectory() as directory:
            image = Path(directory) / "stock.uf2"
            data = b"synthetic stock image"
            image.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()

            def verify(command, *, capture_output, check):
                self.assertEqual(command[:2], ["picotool", "verify"])
                self.assertEqual(command[3:], ["-t", "uf2", "--bus", "1"])
                self.assertEqual(Path(command[2]).read_bytes(), data)
                self.assertTrue(capture_output and check)

            with (
                patch("manage.bootloader_device", return_value=["--bus", "1"]),
                patch("manage.STOCK_UF2_SIDES", {digest: "left"}),
                patch("manage.subprocess.run", side_effect=verify) as run,
            ):
                bootloader_info(image)
                image.write_bytes(b"")
                with self.assertRaisesRegex(ValueError, "pinned VOSKHOD v2"):
                    bootloader_info(image)
                run.assert_called_once()

    @unittest.skipUnless(os.environ.get("SOFLE_TEST_FIRMWARE"), "requires the Nix-built firmware pair")
    def test_built_voskhod_halves_preserve_the_reported_vial_features(self):
        root = Path(os.environ["SOFLE_TEST_FIRMWARE"])
        initialize_qmk_settings()
        for side in ("left", "right"):
            image = root / f"sofle-voskhod-{side}.uf2"
            caps = json.loads(image.with_suffix(".uf2.json").read_text())
            self.assertEqual(caps["side"], side)
            self.assertEqual(caps["flash"]["eeprom_start"], 0x101FE000)
            self.assertEqual(caps["flash"]["eeprom_end"], 0x10200000)
            kb = candidate_keyboard(caps)
            saved = snapshot(kb)
            self.assertEqual(kb.macro_memory, 2612)
            self.assertEqual(len(saved["layout"]), 6)
            self.assertEqual(len(saved["settings"]), 21)
            self.assertEqual(len(saved["tap_dance"]), 32)
            self.assertEqual(len(saved["combo"]), 32)
            row, col = next(iter(kb.rowcol))
            saved["layout"][5][row][col] = "KC_A"
            saved["settings"]["7"] = 175
            saved["macro"][0] = [["text", "synthetic"]]
            saved["tap_dance"][31] = ["KC_A", "KC_NO", "KC_NO", "KC_NO", 200]
            saved["combo"][31] = ["KC_A", "KC_B", "KC_NO", "KC_NO", "KC_C"]
            saved["sofle"]["lighting"]["vialrgb"] = [2, 128, 50, 128, 150]
            with (
                patch("manage.keyboard") as keyboard,
                patch("manage.read_backup", side_effect=lambda _: json.dumps(saved).encode()),
            ):
                check_firmware(image, Path("synthetic.vil.sops.json"))
                saved["sofle"]["capabilities"]["vialrgb"]["effects"].pop()
                with self.assertRaisesRegex(ValueError, "vialrgb capability differs"):
                    check_firmware(image, Path("synthetic.vil.sops.json"))
                keyboard.assert_not_called()

    def test_check_rejects_stale_backup_before_simulating_firmware(self):
        with TemporaryDirectory() as directory:
            firmware = Path(directory) / "sofle-voskhod-left.uf2"
            firmware.write_bytes(b"candidate")
            digest = hashlib.sha256(firmware.read_bytes()).hexdigest()
            firmware.with_suffix(".uf2.json").write_text(json.dumps({
                "sha256": digest, "board": VOSKHOD_BOARD, "side": "left",
                "flash": {"application_end": 0x10000100, "eeprom_start": 0x101FE000, "eeprom_end": 0x10200000},
            }))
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
            firmware = Path(directory) / "candidate.uf2"
            firmware.write_bytes(b"candidate")
            firmware.with_suffix(".uf2.json").write_text('{"sha256": "wrong"}')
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
            (0x7C16, "QK_GRAVE_ESCAPE", True), (0x7C73, "QK_CAPS_WORD_TOGGLE", False),
            (0x7800, "QK_BACKLIGHT_ON", False), (0x7842, "QK_RGB_MATRIX_TOGGLE", True),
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
