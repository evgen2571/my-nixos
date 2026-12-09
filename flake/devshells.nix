{ ... }:

{
  perSystem =
    { config, pkgs, ... }:
    {
      packages = {
        sofle-firmware = pkgs.callPackage ../config/sofle/firmware.nix { };
        sofle-tools = pkgs.callPackage ../config/sofle/tools.nix {
          firmware = config.packages.sofle-firmware;
        };
      };

      checks.sofle-tools = config.packages.sofle-tools.tests;

      devShells.default = pkgs.mkShell {
        packages = with pkgs; [
          deadnix
          git
          nil
          nixd
          nixfmt
          statix
        ];
      };
    };
}
