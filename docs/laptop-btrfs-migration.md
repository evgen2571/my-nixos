# Reinstall nixos-lp on Btrfs

If the laptop already uses Btrfs with a separate `@drive`, follow the
[in-place drive migration](#fold-an-existing-btrfs-drive-into-home).

Use `feat/sofle` on the **laptop**. The first install erases the **entire
system disk**, including the current ext4 root, ext4 `~/drive`, EFI and any
other partitions. There is no in-place conversion or generation rollback
across a wipe. Keep the installer and a verified external backup. Never run
`switch` or `boot` with the new disk setting on the old installation.

## Clean install from the USB

Use this route if you have **verified your own backups** and will restore
personal files later. The [installer](../scripts/install-laptop.sh) erases
the whole laptop disk. It neither backs up nor restores your data. Unplug
backup drives before starting. The new system is **unencrypted**.

### Prepare the stick

Use an official x86_64 NixOS installer and an encrypted, writable Linux
data partition on the stick (or a second encrypted USB). The installer
ISO itself is read-only. Write the ISO **before** adding your files.
On a trusted machine, put these three siblings on that data partition.

```text
laptop/
├── my-nixos/                  public Git checkout, feat/sofle
│   └── scripts/install-laptop.sh
├── my-nixos-private/          matching private Git checkout
└── admin.agekey               admin age identity, mode 0600
```

Clone the public branch with
`git clone -b feat/sofle https://github.com/evgen2571/my-nixos.git`.
Clone your matching private branch as `my-nixos-private`. Use complete Git
clones with their intended commits checked out. Only committed files are
used. The private repo must include `secrets/bootstrap/laptop.yaml` and the
laptop host ciphertext. Keep the key outside **both** clones and protect
the USB like a master password. Do not copy a decrypted host file, put the
key in a flake or save Git credentials in a clone URL.

The existing ext4 private config works as-is if all three old UUIDs are
present on one internal NVMe or SATA disk. The script selects a whole-disk
ID and commits the Btrfs change in a temporary private clone. If you have
already set `my.laptop.systemDisk` as in section 2, it uses that ID directly.
Neither USB checkout is edited. No prebuilt system or archive is required.

### Boot and run

Plug in AC power, boot the installer in UEFI mode, connect to the internet,
unlock the data partition and mount it outside `/mnt`. From the directory
containing the two clones run

```bash
sudo bash my-nixos/scripts/install-laptop.sh
```

The script fetches its tools, evaluates the laptop, checks Disko's target
and verifies the recovered laptop identity against the encrypted secrets
**before erasing anything**. If your admin identity file is passphrase-encrypted,
enter its passphrase when SOPS prompts. Then set a strong independent root
recovery password using the live keyboard layout. Check the displayed disk ID,
model, capacity and partitions. Type `yes` at Disko's prompt only if the
entire disk can be erased. Otherwise cancel.

The script creates the layout below, provisions the laptop identity and
recovery hash, then uses the patched installer to download and build
directly into the new system's store. This step requires internet access
**after** formatting. Leave the USB connected until the success message.
Shut down, remove it and boot the laptop. Follow the first-boot checks in
section 6. Restore your files separately, keeping the game links intact.

The admin key stays on the USB. Both working copies are installed in
`~/dev`, with a local `.env` selecting the installed private commit.
The local copies have no Git remotes. Reconnect your trusted remotes before
pulling or publishing changes. Keep the generated private commit backed up.

### If the online build stops

After the script prints the resume command, you can reboot the installer,
reconnect the network and unlock the same USB. From the same directory
use the **exact ID printed earlier** in place of the placeholder.

```bash
sudo bash my-nixos/scripts/install-laptop.sh --resume /dev/disk/by-id/REPLACE-ME
```

Resume only mounts existing partitions. It checks the disk, mount layout,
interrupted-install marker, both original Git revisions, SOPS identity
and recovery file. Keep the original USB commits unchanged until the first
successful boot. If the marker is missing or the layout is incomplete,
stop and inspect the target from the live USB. Never repeat the wipe as
a repair step.

The numbered procedure below is the alternative manual migration with an
offline system archive and data restoration. **Do not run both procedures.**

## What changes

On the old layout, `/home` shares ext4 with `/`, except for a separately mounted `~/drive`.
The [laptop configuration](../hosts/laptop/disko.nix) keeps that layout until
you set the private disk ID. Then [Disko](../modules/core/desktop-btrfs.nix)
creates GPT with a 2 GiB FAT32 EFI partition at `/boot` and **one Btrfs
partition using the rest of the disk**. All seven subvolumes share free space.
`~/drive` is a regular directory in `@home`.

| Subvolume | Mount | Purpose |
| --- | --- | --- |
| `@root` | `/` | Replaceable system files |
| `@home` | `/home` | Profiles, projects and personal files |
| `@games` | `/games` | Steam libraries, Proton prefixes and Prism instances |
| `@nix` | `/nix` | Store and generations |
| `@var-lib` | `/var/lib` | Service state and early SOPS identity |
| `@swap` | `/swap` | 16 GiB swapfile, separate from snapshots |
| `@snapshots` | `/.snapshots` | Space for manual snapshots |

As on the PC, Home Manager links `~/games` to `/games`, Steam's
`steamapps` to `/games/steam/steamapps` and Prism's `instances` to
`/games/minecraft/instances`. The clients and settings stay in home.
The game-storage service prepares those directories only after the mount
is available. If you already built the installer without `@games`, rebuild
the archives in a fresh backup directory before wiping.

Mounts use Zstd compression and noatime. Weekly TRIM and monthly scrub match
the PC. There are no scheduled snapshots. A snapshot of `@home` includes
`~/drive`; snapshot `@games` separately. Snapshots cannot protect against disk failure.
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
such as projects outside home before proceeding. Check Steam's Storage
settings and Prism's instance folder. Back up the actual files behind any
links or custom libraries, including saves, mods and Proton prefixes.
The offline copy below preserves symlinks without following them.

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

Check each mount before writing data. Restore `drive` into the home mount.

```bash
findmnt -R /mnt
btrfs subvolume list /mnt
home=/mnt/home/$user
for path in /mnt /mnt/{boot,home,games,nix,var/lib,swap,.snapshots}; do
  mountpoint -q "$path"
done
test "$(findmnt -nro FSROOT -M /mnt/home)" = /@home
test "$(findmnt -nro FSROOT -M /mnt/games)" = /@games
test "$(findmnt -nro UUID -M /mnt/games)" = "$(findmnt -nro UUID -M /mnt)"
test "$(findmnt -nro FSTYPE -M /mnt/boot)" = vfat
```

## 5. Restore, unlock and install

Restore home, drive and games separately. Preserve numeric owners, ACLs, xattrs
and symlinks. Check the home and drive owners against your recorded UID/GID.
If the old ext4 drive root belonged to root, review its permissions before
expecting to write to it. Keep old backups and resolve Home Manager conflicts
individually, including any existing `.backup` files.

```bash
rsync -aHAX --numeric-ids --exclude="/$user/drive" --exclude="/$user/games" \
  --exclude="/$user/.local/share/Steam/steamapps" \
  --exclude="/$user/.local/share/PrismLauncher/instances" \
  "$B/home/" /mnt/home/
rsync -aHAX --numeric-ids "$B/drive/" "$home/drive/"
stat -c '%u:%g %a %n' "$home" "$home/drive"
```

For standard libraries, copy each existing directory into its new mount
before opening the launchers. Skip the corresponding copy for a fresh library.
If a source is a link or a custom path, use the verified backup of its real
contents instead. Keep Steam manifests, `compatdata` and `shadercache` together.

```bash
data="$B/home/$user/.local/share"
mountpoint -q /mnt/games
if [[ -d $data/Steam/steamapps && ! -L $data/Steam/steamapps ]]; then
  rsync -aHAX --numeric-ids --mkpath "$data/Steam/steamapps/" /mnt/games/steam/steamapps/
fi
if [[ -d $data/PrismLauncher/instances && ! -L $data/PrismLauncher/instances ]]; then
  rsync -aHAX --numeric-ids --mkpath "$data/PrismLauncher/instances/" /mnt/games/minecraft/instances/
fi
```

If `~/games` was a real directory, restore its contents to a separate
directory such as `/mnt/games/previous` from the backup. Reconcile duplicate
libraries before merging anything. Leave all three home link paths absent.
Resolve any legacy Steam root and reset a custom `InstanceDir` in the
restored Prism config to `instances` after copying the files. Home Manager
stops on conflicting paths and never moves game data for you.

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
for account in root "$user"; do
  LC_ALL=C chroot /mnt /nix/var/nix/profiles/system/sw/bin/passwd -S "$account" |
    awk '$2 == "P" { ok=1 } END { exit !ok }'
done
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
findmnt -T "$HOME/drive"
findmnt -M /games
readlink -e "$HOME/games" "$HOME/.local/share/Steam/steamapps" "$HOME/.local/share/PrismLauncher/instances"
swapon --show
systemctl --failed
systemctl status game-storage sops-install-secrets "home-manager-$USER"
systemctl list-timers 'fstrim*' 'btrfs-scrub*'
```

Expect `~/drive` on `@home`, `/games` on `@games`, zram and the 16 GiB
swapfile. Check the three links against the paths above, launch a
restored game and check a Prism world. Verify file access, networking,
VPN, Syncthing and browser profiles. Keep the public and matching private checkouts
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

## Fold an existing Btrfs drive into home

Use this procedure on a laptop with `~/drive` mounted from `@drive`. It
keeps that subvolume available for recovery and makes `~/drive` part of
`@home`. Both share the same space already. Reflinking the data shares its
existing file extents and lets later writes diverge.

With a verified external backup and the old boot generation available, record
the login name and confirm `/home` and `~/drive` have the same Btrfs UUID:

```bash
id -un
findmnt -no FSTYPE,FSROOT,UUID -M /home
findmnt -no FSTYPE,FSROOT,UUID -M "$HOME/drive"
```

From the laptop checkout containing the new layout, build with
`just build-lp --no-link` and prepare its next boot entry with `just boot nixos-lp`.
Shut down cleanly and boot the rescue USB before selecting the new generation.
Use a root Bash shell with `rsync` and set `device` and `user` from the values
above. The copy goes through a staging directory so `~/drive` appears only
after verification. If the underlying `~/drive` already contains files,
stop and reconcile those files separately before proceeding.

```bash
set -euo pipefail
device=/dev/disk/by-uuid/REPLACE-ME
user=REPLACE-ME
work=$(mktemp -d)
mkdir "$work/home" "$work/drive"
mount -t btrfs -o subvol=@home "$device" "$work/home"
mount -t btrfs -o ro,subvol=@drive "$device" "$work/drive"
test "$(findmnt -nro FSROOT -M "$work/home")" = /@home
test "$(findmnt -nro FSROOT -M "$work/drive")" = /@drive
[[ -d $work/home/$user && ! -L $work/home/$user ]]
target="$work/home/$user/drive"
test ! -L "$target"
if [[ -e $target ]]; then
  test -d "$target"
  test -z "$(ls -A -- "$target")"
fi
stage=$(mktemp -d "$work/home/.drive-migration.XXXXXX")
cp -a --reflink=always -- "$work/drive" "$stage/drive"
rsync -aHAXnc --numeric-ids --delete --itemize-changes "$work/drive/" "$stage/drive/" > "$work/drive.diff"
test ! -s "$work/drive.diff"
mv -T -- "$stage/drive" "$target"
rmdir "$stage"
sync
umount "$work/drive" "$work/home"
```

Boot the new generation and check `findmnt -nro FSROOT -T "$HOME/drive"`
reports `/@home`. Verify your files with the normal account before resuming
work. If you need to recover using the old generation, its mount will expose
the original `@drive` again. Keep both copies until you have verified the
cutover and backed up any files changed since the copy.
