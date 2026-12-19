# VOSKHOD Sofle Aluminium

The VOSKHOD manual for Ozon item `3159254243` specifies RP2040, 128×32 OLEDs,
VIA/Vial, six layers, a TRRS split, and 5 V USB at up to 150 mA. The live
application identifies as JosefAdamcik Sofle (`fc32:0287`). VOSKHOD's v2 source
and both published v2 images share the same 10×6 Vial definition with VialRGB.
Both original applications matched their corresponding v2 UF2 in BOOTSEL.
The exact PCB silkscreen revision remains unverified.
[Product][product] · [VOSKHOD firmware and instructions][stock]

## Board and firmware identification

[The pinned VOSKHOD source][source] builds
`voskhod_kb/sofle/rev1:voskhod` with `CONVERT_TO=rp2040_ce`. The two
images use the same keyboard definition and correct the local `EE_HANDS`
byte on boot when it disagrees with that image. Either half can be the USB
master, and each reads Vial state from its own flash. The published source
resolves to this wiring for both halves:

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
   `just keyboard-firmware-verify /path/to/snapshot.bin.sops.json --sha256 "$capture_sha256"`.
   Use the SHA-256 printed at capture for that half, then commit both
   encrypted files in the private checkout.

The backup command requires exactly one RP2040 ROM device. It uses
`picotool save -a -v` for full-flash readback and device verification. Plaintext
is held in an anonymous memory file, then SOPS encrypts the bytes and verifies
the published ciphertext through decryption. Full flash images capture
the emulated EEPROM and can contain layout and macro data. The commands
use BOOTSEL as entered by the operator. [Picotool documentation][picotool]

You supply the side label when capturing. Compare the label with the side
reported by the pinned stock UF2 comparison before committing. A capture
smaller than the VOSKHOD firmware's configured 2 MiB is an error.

### Capture size and physical flash

The RP2040 maps external flash into a 16 MiB XIP window
(`0x10000000` through `0x10ffffff`). Picotool 2.2.0-a4 guesses the
capture range by comparing the first 512 bytes with copies at descending
power-of-two offsets. A difference at +8 MiB gives a 16 MiB capture.
Both verified originals contain the stock app and non-erased data in the
configured EEPROM region `0x101fe000`–`0x101fffff`. All 14 MiB beyond the
first 2 MiB read as `0xff`. The same result is possible with a larger erased
chip or an out-of-range read on a smaller chip.

Confirm physical capacity with VOSKHOD's part specification, a visible chip
marking and its datasheet, or a read-only JEDEC density/SFDP query with
vendor-approved tooling. Picotool's flash ID is a unique identifier.
Keep the original authenticated captures as read, and use the stock UF2
recovery below while the chip capacity is unknown. [RP2040 datasheet][rp2040]
· [Picotool size heuristic][size-guess]

### Linux access

The Vial package sets the application HID rule to group `root` and mode
`0660` so the active-seat ACL stays effective when the mode is reapplied.
It also grants active-seat access to the RP2040 ROM USB node. After applying
the NixOS update, reconnect normally and run `just keyboard-info` as the
active local user. Repeat with one isolated half in BOOTSEL and run
`just keyboard-bootloader-info`. Both should work without sudo or a
temporary ACL. The HID node path is reported by `just keyboard-info`.
If necessary, inspect
`getfacl /dev/hidrawN` or the BOOTSEL `/dev/bus/usb/BBB/DDD` path shown by
the command. When a system update is pending, the desktop user can use
`sudo setfacl -m "u:$(id -un):rw" <confirmed-device-node>` on that exact node.
The ACL is temporary and the device node number can change on reconnect.

## Prepare the first custom flash

```sh
just keyboard-build
firmware_dir=$(realpath result-sofle)
sha256sum "$firmware_dir"/*.uf2
```

[firmware.nix](firmware.nix) pins the VOSKHOD fork and its required
submodules. It builds separate left and right UF2s without running the
manufacturer’s deployment goals. Each UF2 has a SHA-256-bound manifest
derived from the linked image. The build validates the RP2040 UF2 family,
the contiguous application pages, and the 4 KiB erase boundary before
emulated EEPROM. Use both sides from the same immutable output.

Complete these checks before any writes.

1. Authenticate both archived flash captures against their recorded SHA-256.
   Keep both pinned stock UF2s, verify them against their respective original
   half in BOOTSEL, and record their local hashes for recovery.
2. With both halves joined over TRRS and running stock, take a fresh encrypted
   layout snapshot from each side as USB master. Power off before moving USB
   to the other half. Label the two snapshot paths and commit them privately.
   Run this for each master before moving USB. Set `side` to `left` or
   `right` and `candidate_sha256` to that image's reviewed hash.

   ```sh
   layout_backup=$(just keyboard-backup ../my-nixos-private) &&
     just keyboard-check "$firmware_dir/sofle-voskhod-$side.uf2" \
       "$layout_backup" --match-live --sha256 "$candidate_sha256"
   ```

3. Stop if either check fails or any side, image hash, or backup is uncertain.
   Keep the image paths and hashes fixed through the rest of the procedure.

The checks compare the Vial UID, protocols, matrix, key and encoder layout,
dynamic capacities, QMK setting IDs, Vial definition fingerprint, macro
buffer, and VialRGB protocol, brightness and effects. The compiled halves
provide VIA 9, Vial 6, six layers, two encoders, 16 macro slots sharing 2,612
bytes, 32 Tap Dance slots, 32 Combo slots, 21 QMK settings and VialRGB.
The command also checks key and macro serialization in memory. Omit
`"$layout_backup" --match-live` to check just the live keyboard. Use a fresh
encrypted snapshot alone for an offline check.

Vial initializes its dynamic storage when the stored build ID differs from
the running image's ID. Treat the first custom boot and the first stock boot
after recovery as resets, even though the UF2 loader avoids the EEPROM sectors.
Subsequent OLED-only builds keep the pinned ID. Changes to Vial EEPROM
layout require a new build ID and a fresh backup and compatibility check.

## Flash the reviewed pair

Use this section only when the final OLED build is ready and flashing is
authorized. Isolate one physical half using the BOOTSEL procedure above.
Verify it against its stock UF2 immediately before writing, and copy the USB
bus and address printed by that check. Keep the same device connected until
readback completes. Set `candidate` to that half's reviewed Nix store UF2
and `stock_image` to its pinned stock UF2.

```sh
just keyboard-bootloader-info --stock-uf2 "$stock_image"
```

Continue only if the stock match reports the expected side. Set `bus` and
`address` to the values from that successful check.

```sh
nix shell --inputs-from . nixpkgs#picotool -c picotool load -v "$candidate" -t uf2 \
  --bus "$bus" --address "$address" --vid 0x2e8a --pid 0x0003
```

`load -v` programs and reads back the application sectors, leaving the half
in BOOTSEL. On failure, stop. Keep the halves apart, re-identify the affected
half and use recovery below if a write may have begun. Power off after each
success. Reconnect TRRS with USB unplugged only after both halves have passed
verification on the same pair of builds.

Boot with one side as USB master. Check `just keyboard-info`, both matrices
and encoders, both OLEDs, and lighting. Restore that master's matching
snapshot as described below. Keep TRRS connected and move USB to the other
side, then repeat the checks and restore. Vial's physical unlock keys are
on the left matrix, so keep both halves connected when restoring with the
right acting as master.

### OLED customization

[oled.h](oled.h) selects the renderer, rotation, brightness (0–255), and idle
timeout (milliseconds, 0 to keep it on) for each side. Both displays use
32×128 portrait orientation and sleep after 60 seconds without input.

The left shows a pixel version of the [NixOS snowflake](https://github.com/NixOS/nixos-artwork)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), WPM, the desktop
language and the highest active Vial layer (0–5). The USB half synchronizes
these readings and input activity with its partner.

[Umbriel](../umbriel/config.toml) and [Niri](../niri/sub/input.kdl) use the
XKB option `grp_led:scroll` to send the layout through the Scroll Lock LED.
After applying the desktop config, press Alt+Shift twice and check that
the OLED goes from EN (LED off) to RU (on) and back. This changes the
Scroll Lock light on other keyboards in the session too. On hosts without
that mapping, the label follows the LED and may show the wrong language.

[Noctalia](../noctalia/config.toml) groups Scroll Lock, Caps Lock and Num Lock
popups together. We disable all three so Alt+Shift shows only the layout popup.

The right plays Saturn at 12 FPS in a three-second loop. Nix runs
[orbit.cjs](orbit.cjs) to generate and check the 36 frames before compiling
[oled.c](oled.c). Run `node /path/to/config/sofle/orbit.cjs` in a scratch
directory for the SVG preview and C header. Rebuild both firmware images
after editing the display sources.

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

## Recover the original firmware

Recheck the retained stock UF2 hashes from preflight. With USB power off,
disconnect TRRS. For each physically identified half, enter BOOTSEL and run
`just keyboard-bootloader-info` to verify that there is exactly one ROM
device. Use the printed USB bus and
address with the same `picotool load -v` command, substituting the pinned
stock UF2 for that side. Then run
`just keyboard-bootloader-info --stock-uf2 "$stock_image"` to verify the
restored stock application before unplugging. Rejoin the unpowered halves
after both verify and restore each USB master's matching pre-flash Vial
snapshot.

Stock plus Vial restores the original application and exported settings.
For raw recovery of additional persistent data, authenticate the same half's
archived capture against its recorded hash and confirm the physical flash
size and the safe restore range with VOSKHOD first. Avoid whole-chip erase,
flash-nuke images, and writing the complete 16 MiB capture. [Vendor support][vendor-support]

[product]: https://ozon.by/product/3159254243/
[stock]: https://github.com/Voskhod-keyboard/Voskhod-keyboards/tree/6eb6030ea6ab3531634830813c98ae5611fe683a/%D0%9F%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BA%D0%B8/Sofle
[source]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/blob/6e687c249466268f6e378925ae97438de376226b/README.md
[board]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/tree/6e687c249466268f6e378925ae97438de376226b/keyboards/voskhod_kb/sofle
[pins]: https://github.com/Voskhod-keyboard/voskhod-vial-qmk/tree/6e687c249466268f6e378925ae97438de376226b/platforms/chibios/converters/promicro_to_rp2040_ce
[picotool]: https://github.com/raspberrypi/picotool#save
[size-guess]: https://github.com/raspberrypi/picotool/blob/2.2.0-a4/main.cpp#L2840
[rp2040]: https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf
[vendor-support]: https://github.com/Voskhod-keyboard/Voskhod-keyboards#поддержка
