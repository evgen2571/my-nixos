{
  config,
  lib,
  pkgs,
  ...
}:

let
  cfg = config.my.user.dev.zed;
  settingsPath = lib.escapeShellArg "${config.xdg.configHome}/zed/settings.json";
  defaults = (pkgs.formats.json { }).generate "zed-settings.json" {
    theme = {
      mode = "system";
      dark = "Noctalia Dark";
      light = "Noctalia Light";
    };
  };
in
{
  options.my.user.dev.zed.enable = lib.mkEnableOption "Zed editor";

  config = lib.mkIf cfg.enable {
    home.packages = with pkgs; [
      zed-editor
    ];

    home.activation.seedZedSettings = lib.mkIf (config.my.user.desktop.noctalia.enable or false) (
      lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        if [ ! -e ${settingsPath} ] && [ ! -L ${settingsPath} ]; then
          run ${pkgs.coreutils}/bin/install -Dm600 ${defaults} ${settingsPath}
        fi
      ''
    );
  };
}
