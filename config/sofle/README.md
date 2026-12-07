# Sofle and Vial

The connected keyboard identifies as **JosefAdamcik Sofle** (`fc32:0287`,
`bcdDevice 0001`). Its USB serial contains Vial’s discovery marker and its
32-byte raw HID interface uses usage page `ff60`, usage `61`.

**The current keyboard is incompatible with the AVR candidate in this repo.**
The live macro buffer alone exceeds the ATmega32U4’s 1 KiB of EEPROM. The USB
identity and Vial UID match the [upstream Sofle target][sofle], and firmware can
reuse those identifiers on different hardware. Confirm both halves and identify
the manufacturer image before selecting a first-flash target.

## Detect and back up the keyboard

From the public checkout on the desktop, close Vial and run:

```sh
just keyboard-info
just keyboard-backup ../my-nixos-private
```

The info command reads the Vial UID, firmware protocols, matrix, layers,
encoders and dynamic capacities. The backup command uses Vial’s own
`.vil` serializer and stores a new dated `layout-*.vil.sops.json` in
`config/sofle/` in the private checkout with mode `0600`. It includes keys,
layers, encoder bindings, macros, layout options, dynamic entries, QMK settings
and an extension with the Vial lighting state. The command decrypts the saved
file and compares it byte for byte with the export in memory. If decryption
fails, the printed path still contains the encrypted snapshot. Verify it with
`sops decrypt --input-type json --output-type binary "$backup" >/dev/null`
once the admin identity is available.

The checkout can be passed explicitly or selected with
`MY_NIXOS_KEYBOARD_PRIVATE`. The command also accepts a local
`MY_NIXOS_PRIVATE` checkout and otherwise uses the sibling
`../my-nixos-private`. The private checkout needs the Sofle SOPS creation
rule. Encryption uses its admin recipient and restoration requires access to
that admin age identity. Set `SOPS_AGE_KEY_FILE` for the invocation if it is
outside SOPS’s standard key locations. Check that the checkout’s origin is
private and commit only the encrypted snapshot there. Keep plaintext layouts,
identities, and raw firmware dumps outside either checkout. Vial macros can
include personal text, and private flake sources enter the Nix store. Backups
and restores run on the desktop as your user.

### Linux access

The NixOS Vial module already registers the package’s `59-vial.rules`.
On the running desktop, the rule matched this Sofle and the active Wayland
session had a named user ACL whose mask was `---`. The normal input interface
still worked. Vial probes the separate raw HID interface with read/write access
and filters it out when opening it fails. The package override updates the
existing rule to mode `0660` with group `root`, so the active-seat ACL can
remain effective even when the device mode is reapplied.

After reconnecting, the desktop user could open the Sofle’s raw HID interface
read/write and had an effective `rw-` ACL. The active NixOS generation still
shipped the old rule. The packaged replacement passed `udevadm verify` for
both the HID and Caterina rules. Confirm that the replacement is active after a
normal update, then reconnect and check the ACL again.

After applying the normal NixOS update, unplug and reconnect the USB cable and
rerun `just keyboard-info`. If needed, use `getfacl /dev/hidrawN` on the
interface reported by the command. The effective desktop user permissions
should be `rw-`. A temporary repair is
`sudo setfacl -m "u:$(id -un):rw" /dev/hidrawN` after confirming the path is
the Sofle’s raw HID interface. Device numbering can change on reconnect.

### Configuration tools

[Vitaly][vitaly] can list VIA/Vial capabilities and read or change keys,
encoders, macros and dynamic entries from a terminal. Its device selector is
the product ID. The commands here use pinned Vial GUI protocol code and
Vial’s native serializer, with selection by USB vendor, product and raw HID
usage. Restore checks the backup against the connected UID, protocol versions,
matrix, encoders, dynamic capacities and lighting before it writes. The Vial
GUI remains available for editing the layout and unlocking the keyboard.

## Build and customize

```sh
just keyboard-build
sha256sum result-sofle/sofle_rev1_vial.hex
just keyboard-check result-sofle/sofle_rev1_vial.hex
just keyboard-check result-sofle/sofle_rev1_vial.hex "$backup"
```

[firmware.nix](firmware.nix) pins Vial-QMK and the LUFA revision it uses.
The public flake lock pins Nixpkgs, which supplies the QMK CLI and AVR
toolchain. The build reuses the upstream definition, UID, unlock chord and
fallback keymap. It saves a capability manifest next to the HEX using the
compiled geometry, slot counts and EEPROM limits. Use the Nix build output
through `result-sofle` so both files come from the same immutable directory.
`keyboard-check` compares the live layout or an encrypted snapshot against the
manifest and checks the Vial serialization in memory. `keyboard-flash` also
compares the encrypted backup to a fresh read of the connected half before
waiting for a bootloader.

| Capability | Live keyboard | AVR candidate |
| --- | ---: | ---: |
| VIA / Vial protocol | 9 / 6 | 9 / 6 |
| Matrix / encoders | 10×6 / 2 | 10×6 / 2 |
| Dynamic layers | 6 | 4 |
| Macro slots / buffer bytes | 16 / 2,612 | 16 / 391 |
| Tap Dance slots | 32 | 8 |
| Combo slots | 32 | 0 |
| Key Override / Alt Repeat Key slots | 0 / 0 | 0 / 0 |
| QMK settings | 21 | 0 |
| VialRGB | Yes | No |

The saved layout has empty macro, Tap Dance and Combo slots. The missing
layers, QMK settings and VialRGB still block the candidate. A replacement should
preserve these capabilities and use the exact controller and PCB pinout.

[oled.h](oled.h) selects the renderer, rotation, brightness (0–255) and idle
timeout (milliseconds, 0 to keep it on) independently per side. The default
left OLED shows the layer, words per minute and Caps Lock. The default right
OLED plays the animation in [oled.c](oled.c). To show status on the right, set
`SOFLE_RIGHT_CONTENT` to `render_status`. To customize animations, edit the
five-character frames in `render_animation` and set `SOFLE_FRAME_MS`. Add a
renderer in that file and assign it to either side. Text uses printable ASCII,
and portrait rotation fits five characters across on a 128×32 panel. WPM and
input activity are synchronized from the USB half. The timeout follows key and
encoder activity even when the animation is moving.

Run `just keyboard-build` after changing the OLED sources. QMK checks the
28,672-byte Caterina application limit during the build. The current candidate
uses 28,370 bytes, leaving 302. A build with `OPT=z` used 28,380 bytes.
`-mcall-prologues` left the size unchanged. Enabling Mouse Keys produced
29,670 bytes, 998 over the limit. Recompressing the Vial definition saved at
most eight bytes in the tested LZMA configurations. Treat the AVR budget as a
constraint of this candidate. Confirm the live controller before spending time
cutting features from an AVR build.

The two halves must run matching firmware because the split protocol carries
state for the displays.
The build pins Vial’s EEPROM ID so that OLED edits keep the stored layout.
The first flash from firmware with a different ID will initialize the layout
from upstream defaults. Bump the ID in `firmware.nix` when changing the
matrix or EEPROM layout, and plan to restore a compatible snapshot.

## Identify the hardware and recover the original image

1. Unplug USB before touching the TRRS cable. Read or photograph the PCB
   silkscreen and revision and the controller board and chip markings on
   **both halves**. Record any seller or kit name from the order or packaging.
   For an AVR controller, read the oscillator marking as well. If the
   markings are hidden, send photos of the accessible sides first.
2. Ask the seller for the shipped binary for that PCB, controller and both
   halves, or the exact source revision, target and build options. Ask how to
   enter its bootloader without clearing EEPROM. The generic Sofle releases
   and USB identifiers cannot identify a manufacturer image.
3. If both controllers are confirmed RP2040, use their documented physical
   BOOTSEL sequence with one half connected at a time. The RP2040 ROM normally
   shows up as `2e8a:0003` / `RPI-RP2`. `picotool info -a` can read build
   metadata. To copy an original, run
   `picotool save -a -v /protected/directory/sofle-left.bin` with `umask 077`,
   then repeat for the right half with its own filename. Keep the two SHA-256
   hashes and the protected copies. Full dumps can include the emulated EEPROM
   and personal layout data. If readback is unavailable, obtain a recovery image
   from the manufacturer before flashing. [Picotool documentation][picotool]

## Flash a compatible AVR Sofle only

For a confirmed 16 MHz ATmega32U4 board matching [`sofle/rev1`][board],
obtain the original image or use controller-supported flash readback
before the first write. Verify the supported Caterina ID `1b4f:9205`
using `udevadm monitor --property --subsystem-match=tty` during the
documented physical reset sequence. Avoid holding a Bootmagic key at plug-in
because it can clear EEPROM. The package grants active-seat serial access
to that bootloader after the NixOS update.

Connect one isolated half in normal Vial mode and make its own fresh encrypted
backup. Pass both live and backed-up compatibility checks. If either half
cannot be read in Vial on its own, stop and check its board documentation.
Prepare a second keyboard, the recovery image, and the reviewed candidate’s
SHA-256.

```sh
just keyboard-flash --confirmed-sofle-rev1 --sha256 "$reviewed_digest" \
  result-sofle/sofle_rev1_vial.hex "$backup" /dev/ttyACM0
```

Wait for the prompt, then enter Caterina on the selected half. The command
waits up to 30 seconds for the chosen port and uses AVRDUDE flash verification.
Repeat the backup and checks for the other half before starting its flash.
Disconnect USB before reconnecting TRRS, then use
USB on the left side with the upstream handedness convention. Check both OLEDs,
the encoders and keys before restoring anything.

## Restore and recover

If the live layout needs restoration, first back up the current state. In the
desktop Vial app, unlock the keyboard using the keys it highlights. Close
Vial without unplugging the keyboard and restore from the selected snapshot:

```sh
just keyboard-restore "$backup"
```

Restore reads the written layout and any captured lighting back and relocks
the keyboard. Use a fresh snapshot to restore lighting. An interrupted
write can leave a partly restored layout. Reconnect, inspect in Vial, and retry
with the saved snapshot after confirming compatibility. If the command reports
a UID, protocol, geometry or capacity mismatch, recover the matching firmware
before restoring.

If the firmware fails or only one half works, unplug USB, separate the halves
and check each one independently. Use the manufacturer’s documented flashing
procedure with the verified recovery images. The candidate flash recipe
requires the Nix-built compatibility manifest. Restore the matching Vial
snapshot once both halves work with their recovery images.
If the controller cannot enter its documented bootloader, consult that
controller’s recovery instructions before using a programmer. A NixOS rollback
only changes the host generation.

[sofle]: https://github.com/vial-kb/vial-qmk/blob/dd43959ae5c08d8a28d38a1acf7b04e86b14a344/keyboards/sofle/readme.md
[board]: https://github.com/vial-kb/vial-qmk/blob/dd43959ae5c08d8a28d38a1acf7b04e86b14a344/keyboards/sofle/rev1/keyboard.json
[vitaly]: https://github.com/bskaplou/vitaly
[picotool]: https://github.com/raspberrypi/picotool#save
