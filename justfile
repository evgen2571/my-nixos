set positional-arguments
set shell := ["bash", "-uc"]
set dotenv-load

host := "nixos-pc"

default:
    @echo 'Use just --list to list recipes.'

fmt:
    nix fmt

check *flags:
    bash lib/nixos-command.sh check "$@"

build host=host *flags:
    bash lib/nixos-command.sh build "$@"

dry host=host *flags:
    bash lib/nixos-command.sh dry "$@"

switch host=host *flags:
    bash lib/nixos-command.sh switch "$@"

boot host=host *flags:
    bash lib/nixos-command.sh boot "$@"

build-pc *flags:
    bash lib/nixos-command.sh build nixos-pc "$@"

dry-pc *flags:
    bash lib/nixos-command.sh dry nixos-pc "$@"

switch-pc *flags:
    bash lib/nixos-command.sh switch nixos-pc "$@"

build-lp *flags:
    bash lib/nixos-command.sh build nixos-lp "$@"

dry-lp *flags:
    bash lib/nixos-command.sh dry nixos-lp "$@"

switch-lp *flags:
    bash lib/nixos-command.sh switch nixos-lp "$@"

build-server *flags:
    bash lib/nixos-command.sh build nixos-server "$@"

dry-server *flags:
    bash lib/nixos-command.sh dry nixos-server "$@"

switch-server *flags:
    bash lib/nixos-command.sh switch nixos-server "$@"

keyboard-info:
    nix run .#sofle-tools -- info

keyboard-backup *args:
    nix run .#sofle-tools -- backup "$@"

keyboard-restore backup:
    nix run .#sofle-tools -- restore "$@"

keyboard-build:
    nix build .#sofle-firmware --out-link result-sofle

keyboard-check firmware *args:
    nix run .#sofle-tools -- check "$@"

keyboard-bootloader-info *args:
    nix run .#sofle-tools -- bootloader-info "$@"

keyboard-firmware-backup side *args:
    nix run .#sofle-tools -- firmware-backup "$@"

keyboard-firmware-verify backup *args:
    nix run .#sofle-tools -- firmware-verify "$@"

update:
    @token="$(gh auth token)" && NIX_CONFIG="access-tokens = github.com=$token" nix flake update
