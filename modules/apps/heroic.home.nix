{
  config,
  lib,
  osConfig ? { },
  pkgs,
  ...
}:

let
  cfg = config.my.user.apps.heroic;
  protonName = "GE-Proton-Nix";
  protonDir = "heroic/tools/proton/${protonName}";
  heroicConfig = lib.escapeShellArg "${config.xdg.configHome}/heroic/config.json";
  gameStorage = (osConfig.systemd.services or { }) ? game-storage;
  defaultInstallPath =
    if gameStorage then "/games/heroic/installed" else "${config.home.homeDirectory}/Games/Heroic";
  defaultWinePrefixDir =
    if gameStorage then "/games/heroic/prefixes" else "${defaultInstallPath}/Prefixes";
  defaults = (pkgs.formats.json { }).generate "heroic-config.json" {
    version = "v0";
    defaultSettings = {
      inherit defaultInstallPath defaultWinePrefixDir;
      defaultWinePrefix = defaultWinePrefixDir;
      winePrefix = "${defaultWinePrefixDir}/shared";
      wineVersion = {
        name = protonName;
        type = "proton";
        bin = "${config.xdg.configHome}/${protonDir}/proton";
      };
    };
  };
in
{
  options.my.user.apps.heroic.enable = lib.mkEnableOption "Heroic Games Launcher";

  config = lib.mkIf cfg.enable {
    home.packages = [ pkgs.heroic ];
    xdg.configFile.${protonDir}.source = pkgs.proton-ge-bin.steamcompattool;

    # Heroic rewrites its settings from the GUI, so only seed a missing file.
    home.activation.seedHeroicConfig = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
      if [ ! -e ${heroicConfig} ] && [ ! -L ${heroicConfig} ]; then
        run ${pkgs.coreutils}/bin/install -Dm600 ${defaults} ${heroicConfig}
      fi
    '';
  };
}
