# VOSKHOD Sofle Aluminium

The VOSKHOD manual for Ozon item `3159254243` specifies RP2040, 128×32 OLEDs,
VIA/Vial, six layers, a TRRS split, and 5 V USB at up to 150 mA. The live
application identifies as JosefAdamcik Sofle (`fc32:0287`). VOSKHOD's v2 source
and both published v2 images share the same 10×6 Vial definition with VialRGB.
The installed program and PCB silkscreen revision still need confirmation.
[Product][product] · [VOSKHOD firmware and instructions][stock]

## Board and firmware identification

[The pinned VOSKHOD source][source] builds
`voskhod_kb/sofle/rev1:voskhod` with `CONVERT_TO=rp2040_ce`. The two
images use the same keyboard definition and initialize opposite `EE_HANDS`
values. Either half can be the USB master. The published source resolves to
this wiring for both halves:

| Subsystem | VOSKHOD v2 source |
| --- | --- |
| Matrix | COL2ROW. Rows GP5, GP6, GP7, GP8, GP9. Columns GP27, GP26, GP22, GP20, GP23, GP21 |
| Encoders | Left A/B GP28/GP29, right A/B GP29/GP28 |
| OLED | I²C1 with SDA GP2 and SCL GP3. Both displays are 128×32 |
| TRRS data | GP1, one-wire half-duplex serial via RP2040 PIO |
| Lighting | WS2812 data on GP0, 36 RGB matrix positions per half |
| USB detection and bootloader | GP19 VBUS sense, RP2040 ROM BOOTSEL, physical double RESET |
| Persistent storage | 4 KiB logical EEPROM in an 8 KiB wear-leveling region of flash |

The model name and USB IDs don’t identify the installed program or every PCB
revision. Test each half against the corresponding published UF2 with the
read-only comparison below. A match identifies the shipped application
without opening the case. If the stock image differs, keep the full backups
and ask VOSKHOD to identify the installed revision from the order details and
externally visible markings. Picotool can print pin and build metadata when a
program includes it. The published stock UF2 did not provide that metadata.
[Board and keymap source][board] · [RP2040 CE pin conversion][pins]

## Back up the current Vial layout

Close Vial and run these in normal keyboard mode:

```sh
just keyboard-info
just keyboard-backup ../my-nixos-private
```

The backup includes keys, layers, encoders, macros, Tap Dance, Combo, all
exportable QMK settings, VialRGB state, and the reported firmware capabilities.
Use a fresh backup for the full RP2040 compatibility check. Older layout
snapshots can still be restored against matching firmware.

Backups use administrator-only SOPS rules in a local private checkout.
The command decrypts the saved ciphertext and compares the bytes in memory.
If verification fails, the printed path still contains ciphertext.
Use the administrator’s age identity with SOPS. Set `SOPS_AGE_KEY_FILE` for the
invocation when the identity is stored separately. Confirm the checkout is
private before committing. Keep plaintext layouts, flash dumps, and identities
outside both checkouts. Private flake sources can enter the Nix store.

## Verify and back up the original firmware

1. Download VOSKHOD’s published `sofle_voskhod_left_v2.uf2` and
   `sofle_voskhod_right_v2.uf2`. Keep the stock files separate from the
   custom build. [Pinned vendor firmware and RESET instructions][stock]
2. Unplug USB **before** disconnecting TRRS. Connect only the left half over
   USB. Use the vendor’s double-press sequence on the physical **RESET**
   button under the protective window. If RESET is inaccessible without
   opening the case, ask VOSKHOD how to reach it for this revision.
   Avoid holding any keyboard key while connecting USB so Bootmagic cannot
   clear the layout. The ROM should enumerate as `2e8a:0003` and show
   `RPI-RP2`. Leave the drive alone.
3. Read and save the original, then compare its application with the vendor
   image. The comparison can fail independently of a successful backup.

```sh
just keyboard-bootloader-info
just keyboard-firmware-backup left ../my-nixos-private
just keyboard-bootloader-info --stock-uf2 /path/to/sofle_voskhod_left_v2.uf2
```

4. Unplug the left half. Repeat with the right half, using the `right` argument
   and the right stock UF2. Unplug USB before reconnecting TRRS.
5. Authenticate each saved `flash-left-*.bin.sops.json` and
   `flash-right-*.bin.sops.json` with
   `just keyboard-firmware-verify /path/to/snapshot.bin.sops.json`.
   Confirm the byte count and SHA-256 printed at capture, then commit both
   encrypted files in the private checkout.

The backup command requires exactly one RP2040 ROM device. It uses
`picotool save -a -v` for full-flash readback and device verification. Plaintext
is held in an anonymous memory file, then SOPS encrypts the bytes and verifies
the published ciphertext through decryption. Full flash images capture
the emulated EEPROM and can contain layout and macro data. The commands
use BOOTSEL as entered by the operator. [Picotool documentation][picotool]

You supply the side label when capturing. Compare the label with the side
reported by the pinned stock UF2 comparison before committing. A capture
smaller than the VOSKHOD target’s 2 MiB flash is an error.

### Linux access

The Vial package sets the application HID rule to group `root` and mode
`0660` so the active-seat ACL stays effective when the mode is reapplied.
It also grants active-seat access to the RP2040 ROM USB node. After applying
the NixOS update, unplug and reconnect before testing. The HID node path is
reported by `just keyboard-info` when access fails. If necessary, inspect
`getfacl /dev/hidrawN` or the BOOTSEL `/dev/bus/usb/BBB/DDD` path shown by
the command. When a system update is pending, the desktop user can use
`sudo setfacl -m "u:$(id -un):rw" <confirmed-device-node>` on that exact node.
The ACL is temporary and the device node number can change on reconnect.

## Build and check the custom pair

```sh
just keyboard-build
sha256sum result-sofle/*.uf2
just keyboard-check result-sofle/sofle-voskhod-left.uf2 "$layout_backup" --match-live
```

[firmware.nix](firmware.nix) pins the VOSKHOD fork and its required
submodules. It builds separate left and right UF2s without running the
manufacturer’s deployment goals. Each UF2 has a manifest derived from
the linked firmware and tied to the image by SHA-256. Use both files from
the immutable `result-sofle` build output.

The checks compare the Vial UID, protocols, matrix, key and encoder layout,
dynamic capacities, QMK setting IDs, Vial definition fingerprint, macro
buffer, and VialRGB protocol, brightness and effects. The compiled halves
provide VIA 9, Vial 6, six layers, two encoders, 16 macro slots sharing 2,612
bytes, 32 Tap Dance slots, 32 Combo slots, 21 QMK settings and VialRGB.
The command also checks key and macro serialization in memory. Omit
`"$layout_backup" --match-live` to check just the live keyboard. Use a fresh
encrypted snapshot alone for an offline check.

The check establishes Vial compatibility. Confirm the installed program or
PCB and keep both verified original flash dumps before any future flash.
Vial initializes its storage on boot when the stored build ID differs from
the image’s ID. Treat the first custom boot as a layout and settings reset.
Subsequent OLED-only builds keep the pinned ID. Both halves must run the same
revision of the custom split protocol. This workflow prepares and checks
images with read-only hardware commands. It has no firmware deployment command.

### OLED customization

[oled.h](oled.h) selects the renderer, rotation, brightness (0–255), and idle
timeout (milliseconds, 0 to keep it on) for each side. Both displays use the
manufacturer’s portrait orientation by default. The left renders layer,
words per minute, and Caps Lock. The right plays the animation in
[oled.c](oled.c). To show status on the right, set `SOFLE_RIGHT_CONTENT` to
`render_status`. Edit the five-character frames and `SOFLE_FRAME_MS` to
customize the animation. WPM and activity are synchronized from the USB
half. Rebuild both images after editing the OLED sources.

## Restore a Vial snapshot

Use the following only after both halves run matching firmware and Vial
compatibility has been checked. Unlock the keyboard from the Vial GUI, then
close Vial without unplugging it.

```sh
just keyboard-restore "$layout_backup"
```

Restore checks the snapshot before writing, verifies the readback and relocks
the keyboard. If the write is interrupted, reconnect, inspect the layout in
Vial and retry with the saved snapshot after confirming compatibility.
For original firmware recovery, retain each full flash dump for its own half
and follow the vendor’s controller-specific recovery instructions.
[Vendor support][vendor-support]

[product]: https://ozon.by/product/3159254243/
[stock]: https://github.com/Voskhod-keyboard/Voskhod-keyboards/tree/6eb6030ea6ab3531634830813c98ae5611fe683a/%D0%9F%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BA%D0%B8/Sofle
[source]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/blob/6e687c249466268f6e378925ae97438de376226b/README.md
[board]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/tree/6e687c249466268f6e378925ae97438de376226b/keyboards/voskhod_kb/sofle
[pins]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/tree/6e687c249466268f6e378925ae97438de376226b/platforms/chibios/converters/promicro_to_rp2040_ce
[picotool]: https://github.com/raspberrypi/picotool#save
[vendor-support]: https://github.com/Voskhod-keyboard/Voskhod-keyboards#поддержка
