# Sofle and Vial

The connected keyboard identifies as **JosefAdamcik Sofle** (`fc32:0287`,
`bcdDevice 0001`). Its USB serial contains Vial’s discovery marker and its
32-byte raw HID interface uses usage page `ff60`, usage `61`.

The [upstream Sofle documentation][sofle] maps this USB ID to `sofle/rev1`.
That target covers Sofle v1, v2 and non-Keyhive RGB PCBs. It defaults to a
16 MHz ATmega32U4 Pro Micro with the Caterina bootloader. The connected boards’
physical revision, controllers, clocks and bootloaders still need verification
on **both** halves. These descriptors are supplied by the running firmware.
Sofle Choc, Keyhive, RP2040, 8 MHz AVR and other bootloader variants need their
own targets or settings.

## Detect and back up the keyboard

From the public checkout on the desktop, close Vial and run:

```sh
just keyboard-info
just keyboard-backup ../my-nixos-private
```

The info command reads the Vial UID, firmware protocols, matrix, layers,
encoders and dynamic capacities. The backup command uses Vial’s own
`.vil` serializer and stores a new dated `layout-*.vil.sops.json` in
`config/sofle/` in the private checkout. The encrypted payload includes keys,
layers, encoder bindings, macros, layout options and supported dynamic features.
Commit snapshots in the private checkout. Vial macros can include personal
text, and private flake sources enter the Nix store.

The checkout can be passed explicitly or selected with
`MY_NIXOS_KEYBOARD_PRIVATE`. The command also accepts a local
`MY_NIXOS_PRIVATE` checkout and otherwise uses the sibling
`../my-nixos-private`. The private checkout needs the Sofle SOPS creation
rule. Encryption uses its admin recipient and restoration requires access to
that admin age identity. Set `SOPS_AGE_KEY_FILE` if it is outside SOPS’s
standard key locations. Backups and restores run on the desktop as your user.

### Linux access

The NixOS Vial module already registers the package’s `59-vial.rules`.
On the running desktop, the rule matched this Sofle and the active Wayland
session had a named user ACL whose mask was `---`. The normal input interface
still worked. Vial probes the separate raw HID interface with read/write access
and filters it out when opening it fails. The package override updates the
existing rule to mode `0660` with group `root`, so the active-seat ACL can
remain effective even when the device mode is reapplied.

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
matrix, encoders and dynamic capacities before it writes. The Vial GUI remains
available for editing the layout and unlocking the keyboard.

## Build and customize

```sh
just keyboard-build
sha256sum result-sofle/sofle_rev1_vial.hex
```

[firmware.nix](firmware.nix) pins Vial-QMK and the LUFA revision it uses.
The public flake lock pins Nixpkgs, which supplies the QMK CLI and AVR
toolchain for that build. The build reuses the upstream Vial definition,
UID, unlock chord and generic fallback keymap. Vial runs over VIA protocol 9
and Vial protocol 6, with a 10×6 matrix, four layers, two encoders, 16 macro
slots sharing 391 bytes, and eight Tap Dance entries. The ATmega32U4 candidate
omits QMK Mouse Keys to fit the Caterina application area. The inherited
upstream target omits RGB, Vial Combo, Key Override and QMK Settings. Verify
that your layout fits these capabilities.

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
28,672-byte Caterina application limit during the build. The two halves must
run matching firmware because the split protocol carries state for the displays.
The build pins Vial’s EEPROM ID so that OLED edits keep the stored layout.
The first flash from firmware with a different ID will initialize the layout
from upstream defaults. Bump the ID in `firmware.nix` when changing the
matrix or EEPROM layout, and plan to restore a compatible snapshot.

## Flash only after hardware verification

1. Make a fresh encrypted layout backup and confirm you can decrypt it. Keep a
   known-good firmware image or its exact build inputs for recovery. Compare
   `just keyboard-info` with the candidate’s capabilities above and check the
   current layout for features the candidate omits.
2. Read the PCB silkscreen and controller markings on each half. Confirm that
   their pinout matches [`sofle/rev1`][board], that the controllers are 16 MHz
   ATmega32U4 Pro Micros and that the OLEDs suit the target. For a bootloader
   check, unplug USB before disconnecting the TRRS cable. Connect one half at
   a time and watch `udevadm monitor --property --subsystem-match=tty`
   while using the controller’s physical reset button. A Pro Micro may need
   a quick double press. Avoid holding a
   Bootmagic key at plug-in because that can clear EEPROM.
3. This recipe accepts the 5 V/16 MHz Caterina ID `1b4f:9205` and the selected
   `/dev/ttyACM*` port. The Vial module’s package grants active-seat access
   to this Caterina serial device after the NixOS update.
   The command requires the reviewed image’s SHA-256 and the encrypted backup.
   Prepare a second keyboard for this step.

```sh
just keyboard-flash --confirmed-sofle-rev1 --sha256 "$reviewed_digest" \
  result-sofle/sofle_rev1_vial.hex "$backup" /dev/ttyACM0
```

Wait for the prompt, then enter Caterina on the selected half. The command
waits up to 30 seconds for the chosen port and uses AVRDUDE flash verification.
Repeat for the other half. Disconnect USB before reconnecting TRRS, then use
USB on the left side with the upstream handedness convention. Check both OLEDs,
the encoders and keys before restoring anything.

## Restore and recover

If the live layout needs restoration, first back up the current state. In the
desktop Vial app, unlock the keyboard using the keys it highlights. Close
Vial without unplugging the keyboard and restore from the selected snapshot:

```sh
just keyboard-restore "$backup"
```

Restore reads the written layout back and relocks the keyboard. An interrupted
write can leave a partly restored layout. Reconnect, inspect in Vial, and retry
with the saved snapshot after confirming compatibility. If the command reports
a UID, protocol, geometry or capacity mismatch, recover the matching firmware
before restoring.

If the firmware fails or only one half works, unplug USB, separate the halves
and check each one independently. For a confirmed Caterina controller that
still enumerates in bootloader mode, repeat the flash procedure with the
verified known-good image for both halves, then restore its matching backup.
If the controller cannot enter its documented bootloader, consult that
controller’s recovery instructions before using a programmer. A NixOS rollback
only changes the host generation.

[sofle]: https://github.com/vial-kb/vial-qmk/blob/dd43959ae5c08d8a28d38a1acf7b04e86b14a344/keyboards/sofle/readme.md
[board]: https://github.com/vial-kb/vial-qmk/blob/dd43959ae5c08d8a28d38a1acf7b04e86b14a344/keyboards/sofle/rev1/keyboard.json
[vitaly]: https://github.com/bskaplou/vitaly
