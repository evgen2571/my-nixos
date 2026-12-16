# Reinstall nixos-lp on Btrfs

Use `feat/sofle` on the **laptop**. The first install erases the **entire
system disk**, including the current ext4 root, ext4 `~/drive`, EFI and any
other partitions. There is no in-place conversion or generation rollback
across a wipe. Keep the installer and a verified external backup. Never run
`switch` or `boot` with the new disk setting on the old installation.

## What changes

Today `/home` shares ext4 with `/`, except for a separately mounted `~/drive`.
The [laptop configuration](../hosts/laptop/disko.nix) keeps that layout until
you set the private disk ID. Then [Disko](../modules/core/desktop-btrfs.nix)
creates GPT with a 2 GiB FAT32 EFI partition at `/boot` and **one Btrfs
partition using the rest of the disk**. All seven subvolumes share free space.

| Subvolume | Mount | Purpose |
| --- | --- | --- |
| `@root` | `/` | Replaceable system files |
| `@home` | `/home` | Profiles, projects, games and personal files |
| `@drive` | `~/drive` | Former ext4 data, same path, no fixed size |
| `@nix` | `/nix` | Store and generations |
| `@var-lib` | `/var/lib` | Service state and early SOPS identity |
| `@swap` | `/swap` | 16 GiB swapfile, separate from snapshots |
| `@snapshots` | `/.snapshots` | Space for manual snapshots |

Mounts use Zstd compression and noatime. Weekly TRIM and monthly scrub match
the PC. There are no scheduled snapshots. Snapshot `@drive` separately from
`@home` even though the path is nested. Neither protects against disk failure.
Zram stays enabled. NixOS creates `/swap/swapfile` on boot. There is no
hibernation setup or disk encryption. If you need encryption, stop before
formatting and redesign the layout first.

The PC and laptop already use **Colemak-DH Ortholinear** in Umbriel, Niri and
the Noctalia greeter. Alt+Shift toggles Russian phonetic. The installed TTY
uses US QWERTY. Check the live ISO's map with harmless text before entering
passwords. No Sofle firmware change is needed.

## 1. Identify the disk on the old laptop

Use Bash for the commands below. Plug in AC power. Have a UEFI NixOS USB and
a separate, trusted, encrypted Linux backup filesystem with room for your
data and roughly 35 GiB more for the prebuilt system. Mount it at
`/media/backup` outside `/mnt`. Keep personal IDs and archives private.

```bash
set -euo pipefail
test "$(hostname)" = nixos-lp
lsblk -o NAME,PKNAME,TYPE,SIZE,MODEL,FSTYPE,MOUNTPOINTS
for path in / /boot "$HOME/drive"; do findmnt -M "$path"; done
ls -l /dev/disk/by-id/
id
df -h / "$HOME/drive" /media/backup
```

Confirm all three mounts are partitions on the **same** physical disk.
Record its model, capacity and whole-disk by-id link without a `-partN`
suffix. The repo cannot tell you the physical partition order. If `drive`
is on another disk, stop. A single-disk format cannot add that disk's space.
Account for other OSes, recovery partitions, nested mounts and symlink targets
such as projects outside home before proceeding.

## 2. Select the new layout and build before erasing anything

In the matching **private** checkout, save the old commit for recovery. In
`hosts/laptop.nix`, remove all three old `fileSystems.*.device` overrides
(`/`, `/boot`, and the user's `drive`). Add the following with the actual
whole-disk link and the existing numeric UID from `id -u` in place of 1000.
Use the existing account name and keep its group, identities and both 25.11
state versions. Leave other hosts alone.

```nix
my.laptop.systemDisk = "/dev/disk/by-id/REPLACE-ME";
users.users.${config.my.primaryUser.name}.uid = 1000;
```

Include `config` in the module arguments if needed. Commit the reviewed
private change separately. From the clean public checkout with that private
checkout beside it, use a fresh backup directory owned by your user.

```bash
mountpoint -q /media/backup
umask 077
B=/media/backup/laptop-install
mkdir "$B"
test "$(git branch --show-current)" = feat/sofle
test -z "$(git status --porcelain)"
test -z "$(git -C ../my-nixos-private status --porcelain)"
REV=$(git -C ../my-nixos-private rev-parse HEAD)
PRIVATE="git+file://$(realpath ../my-nixos-private)?rev=$REV"
flags=(--override-input private "$PRIVATE" --no-write-lock-file)
cfg=.#nixosConfigurations.nixos-lp.config
disk=$(nix eval --raw "$cfg.disko.devices.disk.laptop.device" "${flags[@]}")
user=$(nix eval --raw "$cfg.my.primaryUser.name" "${flags[@]}")
test "$user" = "$(id -un)"
test "$(nix eval --json "$cfg.users.users.$user.uid" "${flags[@]}")" = "$(id -u)"
test "$(lsblk -dnro TYPE "$disk")" = disk
for path in / /boot "$HOME/drive"; do
  part=$(findmnt -nro SOURCE -M "$path")
  test "$(lsblk -dnro PKNAME "$part")" = "$(basename "$(realpath "$disk")")"
  findmnt -nro UUID -M "$path"
done > "$B/uuids"
printf '%s\n' "$disk" "$user" > "$B/target"
just check --no-build --override-input private "$PRIVATE"
just build nixos-lp --override-input private "$PRIVATE" --out-link result-lp
sudo ./result-lp/bin/deployment-preflight
for tool in destroyFormatMount mount nixos-install; do
  nix build "$cfg.system.build.$tool" "${flags[@]}" --out-link "result-$tool"
done
realpath result-lp result-destroyFormatMount result-mount result-nixos-install > "$B/paths"
nix-store -qR result-lp > "$B/system-paths"
nix-store -qR result-destroyFormatMount result-mount result-nixos-install > "$B/tool-paths"
mapfile -t system_paths < "$B/system-paths"
mapfile -t tool_paths < "$B/tool-paths"
nix-store --export "${system_paths[@]}" > "$B/system.nar"
nix-store --export "${tool_paths[@]}" > "$B/tools.nar"
(cd "$B" && sha256sum target uuids paths system.nar tools.nar > SHA256SUMS)
sync
```

Keep a separate copy of the checksums you trust. Archive both committed
repositories, including the private revision, local changes elsewhere and
the local rebuild settings. Make application-consistent backups of databases,
VMs and containers. Have an independently recoverable copy of the laptop's
original `/var/lib/sops-nix/key.txt` outside both repos. A new identity cannot
decrypt your login password. Keep a full external disk image if you want to
restore the exact old installation.

## 3. Boot the USB and back up both ext4 filesystems offline

Shut down cleanly. Boot in UEFI mode, mount the same encrypted backup at
`/media/backup`, and open a root Bash shell with `sudo -i`. If needed, use
`nix-shell -p rsync btrfs-progs mkpasswd` first in that root shell. Run the
remaining installer blocks in order in that shell. Stop on any failure.
Only import Nix archives you created and kept secure. Check the checksum
list against your independent copy.

```bash
set -euo pipefail
umask 077
test -d /sys/firmware/efi
mountpoint -q /media/backup
B=/media/backup/laptop-install
(cd "$B" && sha256sum -c SHA256SUMS)
mapfile -t target < "$B/target"
disk=${target[0]}
user=${target[1]}
mapfile -t uuids < "$B/uuids"
mapfile -t paths < "$B/paths"
system=${paths[0]}
wipe=${paths[1]}/bin/disko-destroy-format-mount
installer=${paths[3]}/bin/nixos-install
nix-store --import < "$B/tools.nar" > /dev/null
test -x "$wipe"
test -x "$installer"
for cmd in rsync btrfs mkpasswd nixos-enter; do command -v "$cmd"; done
lsblk -o NAME,TYPE,SIZE,MODEL,FSTYPE,MOUNTPOINTS
test "$(lsblk -dnro TYPE "$disk")" = disk
test "${#uuids[@]}" = 3
for uuid in "${uuids[@]}"; do
  test -n "$uuid"
  test "$(lsblk -dnro PKNAME "/dev/disk/by-uuid/$uuid")" = "$(basename "$(realpath "$disk")")"
done
mkdir /old-root /old-drive
mount -t ext4 -o ro,noload "/dev/disk/by-uuid/${uuids[0]}" /old-root
mount -t ext4 -o ro,noload "/dev/disk/by-uuid/${uuids[2]}" /old-drive
mkdir "$B/home" "$B/drive" "$B/var-lib" "$B/etc"
for dir in home drive var-lib etc; do
  case "$dir" in
    drive) src=/old-drive ;;
    var-lib) src=/old-root/var/lib ;;
    *) src=/old-root/$dir ;;
  esac
  rsync -aHAXx --numeric-ids "$src/" "$B/$dir/"
  rsync -aHAXxnc --numeric-ids --itemize-changes "$src/" "$B/$dir/" > "$B/$dir.diff"
  test ! -s "$B/$dir.diff"
done
test -s "$B/var-lib/sops-nix/key.txt"
test -d "$B/home/$user"
sync
```

Verify sample restores from **both** `home` and `drive`. The unmounted
`home/<user>/drive` directory may contain hidden files under the old mount.
Keep those separate from `$B/drive`. Save anything else you need on root
(e.g. `/root`, `/srv`, `/var/backups`), EFI or other partitions now. Check
that the backup is physically independent and will survive the wipe.

## 4. Erase the old disk once

```bash
umount /old-drive /old-root
lsblk -o NAME,MODEL,SIZE,TYPE,FSTYPE,MOUNTPOINTS "$disk"
swapon --show
test -z "$(lsblk -nr -o MOUNTPOINTS "$disk" | tr -d '[:space:]')"
mounts=$(findmnt -rn -o TARGET)
[[ ! $mounts =~ (^|[[:space:]])/mnt(/|[[:space:]]|$) ]]
test ! -e /dev/disk/by-partlabel/disk-laptop-ESP
test ! -e /dev/disk/by-partlabel/disk-laptop-root
grep -F "for dev in $disk;" "$wipe"
```

Check the model and size against your original notes. Inspect the generated
script with `less "$wipe"`. Require an empty, unused `/mnt`, no active target
swap or mounts, and no existing `disk-laptop-ESP` or `disk-laptop-root`
partition labels anywhere. Disconnect unrelated disks if possible.

**Point of no return.** The following command destroys every partition on
the selected disk. Confirm Disko's prompt only if the single listed device
matches the verified laptop ID and all backups have passed.

```bash
umask 022
"$wipe"
```

Check each mount before writing data. In particular, restoring to an
unmounted `drive` would hide the restored data on the next boot.

```bash
findmnt -R /mnt
btrfs subvolume list /mnt
home=/mnt/home/$user
for path in /mnt /mnt/{boot,home,nix,var/lib,swap,.snapshots} "$home/drive"; do
  mountpoint -q "$path"
done
test "$(findmnt -nro FSROOT -M "$home/drive")" = /@drive
test "$(findmnt -nro UUID -M "$home/drive")" = "$(findmnt -nro UUID -M /mnt)"
test "$(findmnt -nro FSTYPE -M /mnt/boot)" = vfat
```

## 5. Restore, unlock and install

Restore home and drive separately. Preserve numeric owners, ACLs, xattrs
and symlinks. Check the home and drive owners against your recorded UID/GID.
If the old ext4 drive root belonged to root, review its permissions before
expecting to write to it. Keep old backups and resolve Home Manager conflicts
individually, including any existing `.backup` files.

```bash
rsync -aHAX --numeric-ids --exclude="/$user/drive" "$B/home/" /mnt/home/
rsync -aHAX --numeric-ids "$B/drive/" "$home/drive/"
stat -c '%u:%g %a %n' "$home" "$home/drive"
```

Before first boot restore the service data you use. Review `$B/var-lib` for
Tailscale, fingerprint enrollment, Waydroid, libvirt and container volumes.
Preserve existing service UID/GID mappings where required. Use application
backups for databases and Docker data, especially across storage drivers.
Preserve SSH host identities and needed NetworkManager profiles from the
protected `etc` backup with their original permissions. Keep Syncthing's
config and database together with its folders. Keep sync peers offline until
the full data tree is in place. Don't copy old boot files, swap, all of
`/etc` or the whole old `/var/lib` over the target.

Restore the **laptop's** age identity last. Set an independent strong root
console password at the prompt and record it securely. The immutable account
uses this hash file on every activation. Never put it in a checkout.

```bash
install -d -m 0700 /mnt/var/lib/sops-nix
install -m 0600 "$B/var-lib/sops-nix/key.txt" /mnt/var/lib/sops-nix/key.txt
mkdir -p /mnt/var/lib/nixos
recovery=/mnt/var/lib/nixos/recovery-password
test ! -e "$recovery"
(umask 077 && mkpasswd -m yescrypt > "$recovery")
chmod 0600 "$recovery"
test -s "$recovery"
nix-store --store 'local?root=/mnt' --import < "$B/system.nar" > /dev/null
test -x "/mnt$system/bin/deployment-preflight"
chroot /mnt "$system/bin/deployment-preflight"
"$installer" --root /mnt --system "$system" --no-root-passwd
test -s /mnt/run/secrets-for-users/user-password
ls /mnt/boot/EFI/systemd /mnt/boot/loader/entries
sync
```

This imports the prebuilt closure straight into the target. The patched
installer repeats the SOPS preflight before selecting a generation.
`--no-root-passwd` relies on the recovery hash just created. If any step
fails, keep the target mounted and fix that step. Never rerun the wipe.
Save the recovery file securely with your identity backup. After success,
unmount `/mnt` recursively, safely unmount the backup and reboot without
the USB.

## 6. Check the first boot

Test root on a TTY, then the normal user, sudo, the greeter and both
keyboard groups. In Bash as the primary user run

```bash
findmnt -t btrfs,vfat
findmnt -M "$HOME/drive"
swapon --show
systemctl --failed
systemctl status sops-install-secrets "home-manager-$USER"
systemctl list-timers 'fstrim*' 'btrfs-scrub*'
```

Expect `@drive` and `@home` on the same filesystem, zram and the 16 GiB
swapfile. Check files and write access in both, networking, VPN, Syncthing,
browser profiles and games. Keep the public and matching private checkouts
available. Set the public checkout's local `MY_NIXOS_PRIVATE` in `.env` to
the absolute path of the clean private checkout with the new setting.
Run `just build nixos-lp` before any future switch. Never revert to the old
ext4 overrides on this disk.

**Recovery after formatting.** If the console is unavailable, boot the USB,
mount the backup, repeat only section 3 through the tool import, set `umask 022` and use
`"${paths[2]}/bin/disko-mount"` to mount the existing layout. Verify the
mounts from section 4. Repair the identity or restore missing data and
reuse the protected recovery hash. Skip hash generation when it exists.
For an ordinary reinstall keep these subvolumes mounted and reuse the
installer with a reviewed closure. Never use a format or destroy command
to repair the system. Keep backups until login and data checks succeed.
