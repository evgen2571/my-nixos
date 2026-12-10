{ ... }:

{
  perSystem =
    {
      config,
      inputs',
      pkgs,
      ...
    }:
    {
      packages = {
        sofle-firmware = pkgs.callPackage ../config/sofle/firmware.nix { };
        sofle-tools = pkgs.callPackage ../config/sofle/tools.nix {
          firmware = config.packages.sofle-firmware;
        };
      };

      checks.sofle-tools = config.packages.sofle-tools.tests;
      checks.umbriel-config =
        pkgs.runCommand "umbriel-config-check" { XKB_CONFIG_EXTRA_PATH = ../config/xkb; }
          ''
            cp ${../config/umbriel}/{config,binds,rules}.toml .
            substitute ${../config/umbriel/scratchpads.toml} scratchpads.toml \
              --replace-fail '@musicPlayer@' sonora
            for profile in ${../config/umbriel/profiles}/*.toml; do
              ln -sfn "$profile" profile.toml
              echo "Validating Umbriel profile: $(basename "$profile")"
              ${inputs'.umbriel.packages.default}/bin/umbriel config validate -c config.toml
            done
            touch "$out"
          '';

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
