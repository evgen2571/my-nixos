{ ... }:

{
  perSystem =
    { pkgs, ... }:
    {
      packages = {
        sofle-firmware = pkgs.callPackage ../config/sofle/firmware.nix { };
        sofle-tools = pkgs.callPackage ../config/sofle/tools.nix { };
      };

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
