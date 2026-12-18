# Noctalia

Noctalia is the shell I use with Umbriel and Niri: bar, launcher, notifications, clipboard, and lock screen.

Enable `my.user.desktop.noctalia.enable` for the shared setup. [`config.toml`](config.toml) keeps my appearance and behavior choices; everything else uses Noctalia's defaults. Battery and brightness widgets hide when their hardware is unavailable.

Override any setting through `programs.noctalia.settings`, including individual widgets and `bar.default.start`, `center`, and `end`. `my.user.desktop.noctalia.configFile` can replace the shared TOML. The old optional `profile` setting still accepts `pc` and `laptop` for compatibility.

Noctalia uses pixel centers for desktop and lockscreen widgets and supports resolution remapping. An empty `output` selects the first available monitor. Only the PC includes [`widgets-pc.toml`](widgets-pc.toml) through `programs.noctalia.settings.include.files` for its desktop widgets and login-box placement. The laptop disables desktop widgets and starts with an empty widget order. Its lock screen uses Noctalia's defaults.

Screenshots and wallpapers default to `screenshots` and `wallpapers` under `xdg.userDirs.pictures`. Each host chooses its pictures directory; the PC uses `~/pictures`. Override either default through `programs.noctalia.settings.shell.screenshot.directory` or `programs.noctalia.settings.wallpaper.directory`; my wallpaper flake uses the latter too. Hurmit is installed with the shell. The custom Niri and Neovim theme templates run when their corresponding modules are enabled.

Both desktop hosts use [Skwd-wall](../umbriel/README.md) for wallpaper selection
and rendering, with the same directory. Its module supplies the wallpaper action
using the current package path.

Theme colors are generated, including the files Niri, Kitty, Luciole, and Neovim read. The built-in Luciole template writes `~/.config/luciole/colors.toml`, which Luciole reloads automatically.

On both desktops, **Mod+R** toggles local Voxtype dictation in Umbriel and Niri.
The PC uses Parakeet Ultra Q8 on Vulkan and the laptop uses Parakeet TDT v3
INT8 on the CPU. A waveform and timer near the bottom of the focused screen
indicate recording. Noctalia excludes Voxtype's microphone stream from its
privacy popups and widgets. Other microphone clients keep their indicators.
When Voxtype is enabled, Noctalia writes its palette to
`~/.config/omarchy/current/theme/colors.toml`, the file Voxtype watches for
live color changes. Omarchy itself is not required.

The Zed community template writes `~/.config/zed/themes/noctalia.json`. Home
Manager sets `Noctalia Dark` and `Noctalia Light` as the defaults for new Zed
profiles, following the system appearance. In an existing profile, select a
Noctalia theme from Zed's theme selector after Noctalia generates the file.

Settings changed in the GUI stay in `~/.local/state/noctalia/settings.toml` and override repo defaults. I keep that state writable. Activation removes obsolete GUI overrides, including the unsupported timer desktop widget, after backing up the settings. The Sonora community theme needs the app to be launched once before Noctalia can apply it.

In Niri, `Mod+Space` opens the launcher, `Mod+S` the control center, and `Mod+Comma` the settings.
