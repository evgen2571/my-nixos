{
  config,
  lib,
  packageSources,
  ...
}:

let
  cfg = config.my.system.apps.vial;
in
{
  options.my.system.apps.vial.enable = lib.mkEnableOption "Vial keyboard configurator";

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ packageSources.vial ];
    services.udev.packages = [ packageSources.vial ];
  };
}
