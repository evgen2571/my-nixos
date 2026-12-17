#!/usr/bin/env bash
# Run from the trusted USB checkout on a UEFI NixOS installer.
set +x
set -euo pipefail

fail() { printf 'Laptop install stopped: %s\n' "$*" >&2; exit 1; }

# Only accept the existing laptop's three distinct partitions on one internal disk.
old_disk() {
    local part parent disk='' link
    [[ $# == 3 ]] || fail "Expected root, boot and drive."
    local -A seen=()
    for part in "$@"; do
        [[ $part == /dev/disk/by-uuid/* && -b $part ]] || fail "Old laptop UUID unavailable. Check the private revision."
        part=$(realpath -e "$part")
        [[ $(lsblk -dnro TYPE "$part") == part && ! ${seen[$part]+present} ]] || fail "Unexpected old partition layout."
        seen[$part]=1
        parent=$(lsblk -dnro PKNAME "$part")
        [[ -n $parent && ( -z $disk || $disk == "/dev/$parent" ) ]] || fail "Root, boot and drive must share one disk."
        disk=/dev/$parent
    done
    for link in /dev/disk/by-id/{nvme-eui.*,nvme-*,ata-*,wwn-*}; do
        if [[ $link -ef $disk ]]; then
            printf '%s\n' "$link"
            return
        fi
    done
    fail "No stable laptop disk ID found."
}

check_disk() {
    local disk=$1 mounts node nodes
    [[ $disk =~ ^/dev/disk/by-id/[a-zA-Z0-9][a-zA-Z0-9._:+-]*$ && -b $disk ]] || fail "Invalid disk ID."
    [[ $(lsblk -dnro TYPE "$disk") == disk && $(lsblk -dnro RM "$disk") == 0 ]] || fail "Expected a non-removable whole disk."
    case $(lsblk -dnro TRAN "$disk") in
        nvme|sata) ;;
        *) fail "Only an internal NVMe or SATA disk is supported." ;;
    esac
    mounts=$(lsblk -nro MOUNTPOINTS "$disk")
    [[ -z ${mounts//[[:space:]]/} ]] || fail "Target has mounted filesystems or active swap."
    nodes=$(lsblk -nro KNAME "$disk")
    for node in $nodes; do
        ! compgen -G "/sys/class/block/$node/holders/*" >/dev/null || fail "Target has active device mappings."
    done
    mounts=$(findmnt -rn -o TARGET)
    [[ ! $mounts =~ (^|[[:space:]])/mnt(/|[[:space:]]|$) ]] || fail "Unmount /mnt first."
    [[ ! -L /mnt && ( ! -e /mnt || ( -d /mnt && -z $(ls -A /mnt) ) ) ]] || fail "/mnt must be empty."
}

clone_sources() {
    local usb=$1 repo
    for repo in my-nixos my-nixos-private; do
        [[ -d $usb/$repo/.git ]] || fail "Expected USB checkout: $repo."
        git -c safe.directory="$usb/$repo/.git" clone -q --no-local --single-branch "$usb/$repo" "$work/$repo"
    done
}

# Convert only the scratch clone. Keep the original module in its Git history.
configure_disk() {
    local repo=$1 disk=$2
    [[ ! -e $repo/hosts/laptop-ext4.nix ]] || fail "Unexpected private module layout."
    git -C "$repo" mv hosts/laptop.nix hosts/laptop-ext4.nix
    cat > "$repo/hosts/laptop.nix" <<NIX
{ config, lib, ... }@args:
let
  old = import ./laptop-ext4.nix args;
in
{
  imports = [ (old // {
    fileSystems = builtins.removeAttrs old.fileSystems [ "/" "/boot" "/home/\${config.my.primaryUser.name}/drive" ];
  }) ];
  my.laptop.systemDisk = "$disk";
}
NIX
    git -C "$repo" add hosts/laptop.nix
    git -C "$repo" -c user.name='Laptop installer' -c user.email='installer@localhost' \
        commit -qm 'feat: select laptop btrfs system disk'
}

recover_identity() {
    local admin=$1 bootstrap=$2 root=$3 host_key host_id
    host_key=$root/var/lib/sops-nix/key.txt
    [[ -f $admin && ! -L $admin && -s $admin ]] || fail "Missing admin.agekey beside the two clones."
    [[ $(stat -c %a "$admin") =~ ^[46]00$ ]] || fail "Protect admin.agekey with mode 0400 or 0600."
    install -d -m 0700 "$root/var/lib/sops-nix"
    env -i PATH="$PATH" SOPS_AGE_KEY_FILE="$admin" \
        sops decrypt --extract '["age_identity"]' "$bootstrap" \
        > "$host_key" 2>/dev/null || fail "Could not recover the laptop identity."
    chmod 0600 "$host_key"
    host_id=$(age-keygen -y "$host_key" 2>/dev/null) || fail "Invalid laptop identity."
    [[ -n $host_id && $host_id != *$'\n'* ]] || fail "Expected one laptop identity."
    # SOPS can unlock an encrypted admin identity file that age-keygen cannot parse.
    if env -i PATH="$PATH" SOPS_AGE_KEY_FILE="$host_key" \
        sops decrypt --output /dev/null "$bootstrap" 2>/dev/null; then
        fail "The laptop identity can decrypt the admin-only recovery document."
    fi
}

check_partitions() {
    local disk=$1 part parent
    parent=$(realpath -e "$disk")
    for part in root ESP; do
        [[ $(lsblk -dnro PKNAME "/dev/disk/by-partlabel/disk-laptop-$part") == "${parent##*/}" ]] || fail "Laptop partition mismatch."
    done
}

verify_mounts() {
    local user=$1 name path
    local -A paths=([root]=/mnt [home]=/mnt/home [games]=/mnt/games
        [nix]=/mnt/nix [var-lib]=/mnt/var/lib [swap]=/mnt/swap [snapshots]=/mnt/.snapshots)
    for name in "${!paths[@]}"; do
        path=${paths[$name]}
        [[ $(findmnt -nro FSROOT -M "$path") == "/@$name" ]] || fail "Wrong subvolume at $path."
        [[ $(findmnt -nro SOURCE -M "$path" --nofsroot) -ef /dev/disk/by-partlabel/disk-laptop-root ]] || fail "Wrong filesystem at $path."
    done
    ! mountpoint -q "/mnt/home/$user/drive" || fail "Drive must be a directory in home."
    [[ $(findmnt -nro FSTYPE -M /mnt/boot) == vfat ]] || fail "EFI mount missing."
    [[ $(findmnt -nro SOURCE -M /mnt/boot --nofsroot) -ef /dev/disk/by-partlabel/disk-laptop-ESP ]] || fail "Wrong EFI partition."
}

verify_resume() {
    local hash=/mnt/var/lib/nixos/recovery-password
    [[ -f /mnt/.laptop-installing && ! -L /mnt/.laptop-installing ]] || fail "Missing installation marker."
    cmp -s "$work/target" /mnt/.laptop-installing || fail "No matching interrupted install."
    [[ -f $hash && -s $hash && ! -L $hash && $(stat -c %u:%a "$hash") == 0:600 ]] || fail "Missing or unsafe recovery hash."
}

verify_passwords() {
    local account
    # nixos-enter's temporary SOPS mounts disappear when its namespace exits.
    for account in root "$1"; do
        LC_ALL=C chroot /mnt /nix/var/nix/profiles/system/sw/bin/passwd -S "$account" |
            awk '$2 == "P" { ok=1 } END { exit !ok }' || fail "No usable password for $account."
    done
}

# Only install the committed scratch clones. Never copy USB credentials or Git config.
install_sources() {
    local user=$1 home=/mnt/home/$1 owner repo
    owner=$(awk -F: -v u="$user" '$1 == u && $3 >= 1000 { print $3 ":" $4 }' /mnt/etc/passwd)
    [[ $owner =~ ^[0-9]+:[0-9]+$ && ! -L $home/dev && ! -L $home/drive ]] || fail "Cannot identify installed home."
    mkdir -p "$home/drive"
    chown "$owner" "$home" "$home/drive"
    install -d -o "${owner%:*}" -g "${owner#*:}" "$home/dev"
    for repo in my-nixos-private my-nixos; do
        if [[ -e $home/dev/$repo || -L $home/dev/$repo ]]; then
            fail "Preserving existing $repo in target home. Finish setup manually."
        fi
        git -C "$work/$repo" remote remove origin
    done
    printf 'MY_NIXOS_PRIVATE=/home/%s/dev/my-nixos-private\n' "$user" > "$work/my-nixos/.env"
    chown -R "$owner" "$work/my-nixos" "$work/my-nixos-private"
    mv "$work/my-nixos-private" "$work/my-nixos" "$home/dev/"
}

main() {
    local mode=${1:-install} usb public private disk user cfg launcher tool launch revision
    local -a flags old
    [[ $# == 0 || ( $# == 2 && $mode == --resume ) ]] || fail "Usage: install-laptop.sh [--resume /dev/disk/by-id/...]"
    [[ $EUID == 0 && -t 0 ]] || fail "Use sudo bash from the installer console."
    [[ -d /sys/firmware/efi && $(findmnt -nro FSTYPE -M /nix/.ro-store) == squashfs && $(findmnt -nro FSTYPE -M /) == tmpfs ]] || fail "Boot the NixOS USB in UEFI mode."
    usb=$(realpath "$(dirname "${BASH_SOURCE[0]}")/../..")
    export NIX_CONFIG='experimental-features = nix-command flakes'
    for tool in git sops age-keygen mkpasswd jq; do
        if ! command -v "$tool" >/dev/null; then
            [[ -z ${IN_NIX_SHELL:-} ]] || fail "Missing installer tool: $tool."
            printf -v launch '%q ' bash "$0" "$@"
            exec nix-shell -p git sops age mkpasswd jq --run "exec $launch"
        fi
    done
    umask 077
    ulimit -c 0
    work=$(mktemp -d /run/laptop-install.XXXXXXXX)
    trap 'rm -r -- "$work"' EXIT
    public=$work/my-nixos
    private=$work/my-nixos-private
    clone_sources "$usb"
    cd "$public"
    cfg=.#nixosConfigurations.nixos-lp.config
    revision=$(git -C "$private" rev-parse HEAD)
    flags=(--no-write-lock-file --override-input private "git+file://$private?rev=$revision")
    # shellcheck disable=SC2016 # Nix interpolation
    nix eval --json "$cfg" "${flags[@]}" --apply 'c: let
      user = c.my.primaryUser.name;
    in {
      inherit user;
      disk = c.my.laptop.systemDisk;
      caches = c.nix.settings.substituters ++ c.nix.settings.extra-substituters;
      keys = c.nix.settings.trusted-public-keys ++ c.nix.settings.extra-trusted-public-keys;
      old = if c.my.laptop.systemDisk == null then
        map (path: c.fileSystems.${path}.device) [ "/" "/boot" "/home/${user}/drive" ]
      else [];
    }' > "$work/layout"
    NIX_CONFIG+=$'\n'"extra-substituters = $(jq -er '.caches | join(" ")' "$work/layout")"
    NIX_CONFIG+=$'\n'"extra-trusted-public-keys = $(jq -er '.keys | join(" ")' "$work/layout")"
    user=$(jq -er .user "$work/layout")
    [[ $user =~ ^[a-z_][a-z0-9_-]*$ ]] || fail "Invalid primary account."
    disk=$(jq -r '.disk // empty' "$work/layout")
    if [[ -z $disk ]]; then
        if [[ $mode == --resume ]]; then
            disk=$2
        else
            mapfile -t old < <(jq -r '.old[]' "$work/layout")
            disk=$(old_disk "${old[@]}")
        fi
        check_disk "$disk"
        configure_disk "$private" "$disk"
        flags=(--no-write-lock-file --override-input private "git+file://$private?rev=$(git -C "$private" rev-parse HEAD)")
    fi
    check_disk "$disk"
    printf 'Laptop target: %s\n' "$disk"
    lsblk -o NAME,SIZE,MODEL,TYPE,FSTYPE,MOUNTPOINTS "$disk"
    printf '%s\n' "$disk" "$(git rev-parse HEAD)" "$revision" > "$work/target"
    if [[ $mode == --resume ]]; then
        [[ $disk == "$2" ]] || fail "Resume disk differs from the private configuration."
        check_partitions "$disk"
        launcher=mount
    else
        [[ ! -e /dev/disk/by-partlabel/disk-laptop-root && ! -e /dev/disk/by-partlabel/disk-laptop-ESP ]] || fail "Laptop Btrfs partitions exist. Use --resume only for an interrupted installation."
        launcher=destroyFormatMount
    fi

    nix eval --json "$cfg.disko.devices.disk" "${flags[@]}" --apply 'builtins.mapAttrs (_: d: d.device)' > "$work/disks"
    jq -e --arg disk "$disk" '. == {laptop: $disk}' "$work/disks" >/dev/null || fail "Disko target mismatch."
    recover_identity "$usb/admin.agekey" "$private/secrets/bootstrap/laptop.yaml" "$work"
    nix eval --raw "$cfg.system.build.toplevel.drvPath" "${flags[@]}" >/dev/null
    for tool in deploymentPreflight nixos-install "$launcher"; do
        nix build "$cfg.system.build.$tool" "${flags[@]}" --out-link "$work/$tool"
    done
    "$work/deploymentPreflight/bin/deployment-preflight" "$work"
    if [[ $mode == install ]]; then
        printf 'Set the independent root recovery password (US keyboard on the ISO).\n'
        mkpasswd -m yescrypt > "$work/recovery"
        test -s "$work/recovery"
    fi
    check_disk "$disk"
    umask 022
    if [[ $mode == install ]]; then
        printf 'EVERY partition on %s will be erased. Confirm only after verifying external backups.\n' "$disk"
        "$work/destroyFormatMount/bin/disko-destroy-format-mount"
    else
        "$work/mount/bin/disko-mount"
    fi
    check_partitions "$disk"
    verify_mounts "$user"

    if [[ $mode == install ]]; then
        install -D -m 0600 "$work/recovery" /mnt/var/lib/nixos/recovery-password
        install -d -m 0700 /mnt/var/lib/sops-nix
        install -m 0600 "$work/var/lib/sops-nix/key.txt" /mnt/var/lib/sops-nix/key.txt
        install -m 0600 "$work/target" /mnt/.laptop-installing
        sync
    else
        verify_resume
    fi
    "$work/deploymentPreflight/bin/deployment-preflight" /mnt
    printf 'If interrupted, reboot the USB and rerun with --resume %s\n' "$disk"
    # Let nixos-install put build temporaries on the target, outside the live RAM disk.
    unset TMPDIR
    "$work/nixos-install/bin/nixos-install" --root /mnt --flake "$public#nixos-lp" \
        "${flags[@]}" --no-root-passwd --no-channel-copy
    verify_passwords "$user"
    compgen -G '/mnt/boot/loader/entries/*.conf' >/dev/null || fail "No boot entries installed."
    cd /
    install_sources "$user"
    rm /mnt/.laptop-installing
    sync
    umount -R /mnt
    printf 'Installed nixos-lp. Shut down and remove the USB.\n'
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    main "$@"
fi
