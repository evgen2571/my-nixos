{ config, lib, ... }:

let
  cfg = config.my.hardware.kanata;
in
{
  options.my.hardware.kanata.enable = lib.mkEnableOption "Sofle symbols on the built-in AT keyboard";

  config = lib.mkIf cfg.enable {
    services.kanata = {
      enable = true;
      keyboards.laptop = {
        devices = [ "/dev/input/by-path/platform-i8042-serio-0-event-kbd" ];
        extraDefCfg = ''
          process-unmapped-keys no
          log-layer-changes no
        '';
        config = builtins.readFile ../../config/kanata/laptop.kbd;
      };
    };
  };
}
