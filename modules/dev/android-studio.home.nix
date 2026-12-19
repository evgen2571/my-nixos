{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.my.user.dev.androidStudio;
  sdk = "${config.home.homeDirectory}/Android/Sdk";
in
{
  options.my.user.dev.androidStudio.enable = lib.mkEnableOption "Android Studio and ADB";

  config = lib.mkIf cfg.enable {
    home.packages = with pkgs; [
      android-studio
      android-tools
    ];

    # Studio manages the writable SDK. Orca uses it to find ADB and virtual devices.
    home.sessionVariables.ANDROID_HOME = sdk;
    home.sessionPath = [
      "${sdk}/platform-tools"
      "${sdk}/emulator"
      "${sdk}/cmdline-tools/latest/bin"
    ];
  };
}
