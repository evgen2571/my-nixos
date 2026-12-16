{
  config,
  lib,
  pkgs,
  ...
}:
let
  home = config.home.homeDirectory;
in
{
  xdg.userDirs = {
    enable = true;
    createDirectories = true;
    setSessionVariables = true;
    download = "${home}/downloads";
    pictures = "${home}/pictures";
    projects = "${home}/dev";
    videos = "${home}/videos";
    # XDG disables an unused directory by pointing it at the home itself.
    desktop = home;
    documents = home;
    music = home;
    publicShare = home;
    templates = home;
  };

  home.activation.checkPcHomeLayout = lib.hm.dag.entryBefore [ "checkLinkTargets" "writeBoundary" ] ''
    PATH=${
      lib.makeBinPath [
        pkgs.coreutils
        pkgs.util-linux
        pkgs.btrfs-progs
      ]
    }:$PATH \
      ${pkgs.bash}/bin/bash ${./check-home-layout.sh} \
      ${lib.escapeShellArgs [
        home
        config.xdg.userDirs.pictures
      ]}
  '';
}
