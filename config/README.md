# App configs

My desktop and editor notes are in [Umbriel](umbriel/README.md), [Niri](niri/README.md),
[Noctalia](noctalia/README.md), [Neovim](nvim/README.md), and [Zen](zen/README.md).
The [modules](../modules/README.md) enable these configs for each host.

The [Sofle notes](sofle/README.md) cover Vial, display firmware and layout backups.

## Android in Orca

On the PC, `my.user.dev.androidStudio.enable` installs Android Studio and ADB.
Run Android Studio's setup wizard with the default `~/Android/Sdk` location.
Install Platform-Tools and Android Emulator in SDK Manager, then create and
start a virtual device in Device Manager.

Enable **Mobile Emulator** in Orca and attach the running device. For a physical
phone, enable USB debugging and accept the computer's prompt on the phone.
Use `adb devices` to check that the device is listed as `device`.

## Laptop keyboard

On the built-in keyboard, hold Left Alt for the [Sofle symbol layer](kanata/laptop.kbd).
Right Alt deletes backward, Caps Lock sends Escape, and Space stays Space.
The physical Backspace key acts as Left Alt, so use Backspace+Shift for EN/RU
and Backspace+Tab to switch windows.

`my.hardware.kanata.enable` applies these mappings system-wide, including at login.
Kanata waits for `/dev/input/by-path/platform-i8042-serio-0-event-kbd` and leaves
USB keyboards alone. Check `systemctl status kanata-laptop` if the keys stay unchanged.

## Terminal workflow

I use Kitty with Fish, tmux, and Neovim. In [Fish](fish/config.fish), `cd` uses
zoxide to jump to familiar directories. `l` lists files with eza, `ll` adds hidden
files, details, and Git status, and `lt` shows a two-level tree.

Atuin handles shell history, with automatic sync disabled. The
[toolchain module](../modules/dev/bundles/toolchains.home.nix) also installs `tldr`
(tealdeer) and `bat`. Fish loads direnv environments after you approve the project's
`.envrc` with `direnv allow`.

My [tmux prefix](../modules/dev/tmux/home.nix) is `Ctrl+Space`. `Ctrl+O` opens the
sesh picker without a prefix. It includes running sessions, configured sessions,
and project directories directly under `xdg.userDirs.projects` (`~/dev` on the PC),
even ones I haven't visited yet. Zoxide scores put familiar projects first.

New project sessions open `nvim .` in an `nvim` window and a second window named
`term`. Running plain `tmux` in Fish first tries to attach to an existing session;
if there isn't one, it uses sesh for the current directory. Project startup
commands live in [`sesh/sesh.toml`](sesh/sesh.toml).
