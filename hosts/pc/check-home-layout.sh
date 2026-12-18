# Read-only: refuse migration conflicts before Home Manager can back them up.
set -euo pipefail
home=$1
pictures=$2
fail() { echo "PC home layout: $*. See docs/pc-btrfs-migration.md before activation." >&2; exit 1; }
for path in "$home/dev" "$home/downloads" "$pictures" "$pictures/wallpapers"; do
    [[ ! -L $path && ( ! -e $path || -d $path ) ]] || fail "expected a real directory at $path; preserve and relocate existing data manually"
done
if [[ -d $home/dev ]]; then
    ! mountpoint -q "$home/dev" || fail "dev must be a directory inside @home"
    ! btrfs subvolume show "$home/dev" >/dev/null 2>&1 || fail "dev must not be a subvolume"
fi
# Regular wallpapers and local additions are safe. The wallpaper module
# only replaces its own managed files during activation.
