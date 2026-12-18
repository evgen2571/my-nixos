{
  config,
  lib,
  pkgs,
  ...
}:
{
  home.file = {
    games.source = config.lib.file.mkOutOfStoreSymlink "/games";
    "${config.xdg.dataHome}/Steam/steamapps".source =
      config.lib.file.mkOutOfStoreSymlink "/games/steam/steamapps";
    "${config.xdg.dataHome}/PrismLauncher/instances".source =
      config.lib.file.mkOutOfStoreSymlink "/games/minecraft/instances";
  };

  home.activation.checkGameStorage = lib.hm.dag.entryBefore [ "checkLinkTargets" "writeBoundary" ] ''
    PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.util-linux
        pkgs.gawk
      ]
    }:$PATH \
      ${pkgs.bash}/bin/bash ${./check-games.sh} \
      ${lib.escapeShellArgs [
        config.home.homeDirectory
        config.xdg.dataHome
        "/games"
      ]}
  '';
}
