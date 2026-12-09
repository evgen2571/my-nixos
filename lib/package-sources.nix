{ inputs, system }:

let
  # Match the upstream package set for packages that need no local configuration.
  upstream = inputs.nixpkgs-unstable.legacyPackages.${system};

  unstable = import inputs.nixpkgs-unstable {
    inherit system;
    config.allowUnfree = true;
  };

  # Keep these allowances local to Vesktop's dependencies.
  vesktopPackages = import inputs.nixpkgs-unstable {
    inherit system;

    config = {
      allowUnfree = true;

      permittedInsecurePackages = [
        "electron-39.8.10"
        "pnpm-10.29.2"
      ];
    };
  };

  # sesh needs this mockery pin with the current unstable revision.
  seshPackages = import inputs.nixpkgs-unstable {
    inherit system;
    config.allowUnfree = true;

    overlays = [
      (_: prev: {
        go-mockery = prev.go-mockery.overrideAttrs (_: rec {
          version = "3.8.1";

          src = prev.fetchFromGitHub {
            owner = "vektra";
            repo = "mockery";
            tag = "v${version}";
            hash = "sha256-HCbnifYWE/3CG85dt0FPWT9hLSQbgOXuOKTBJHO0S2U=";
          };

          vendorHash = "sha256-ksfAHdPdOd8ELS0CSBg+E7KPd5xX/uGeLPn9HiItjdI=";
        });
      })
    ];
  };

  agents = inputs.llm-agents.packages.${system};
in
{
  # Ordinary packages use stable pkgs. These are the exceptions.
  inherit (upstream) hydralauncher noctalia-greeter pdfcraft;
  vial = upstream.vial.overrideAttrs (old: {
    extraInstallCommands = old.extraInstallCommands + ''
      # The group mode bits are the ACL mask. Keep active-seat access effective.
      substituteInPlace "$out/etc/udev/rules.d/59-vial.rules" \
        --replace-fail 'MODE="0600"' 'GROUP="root", MODE="0660"'
      # RP2040 ROM access for picotool is separate from application HID access.
      cat >> "$out/etc/udev/rules.d/59-vial.rules" <<'EOF'
      SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="2e8a", ATTR{idProduct}=="0003", GROUP="root", MODE="0660", TAG+="uaccess"
      EOF
    '';
  });

  lan-mouse = upstream.lan-mouse.overrideAttrs (old: {
    buildInputs = (old.buildInputs or [ ]) ++ [ upstream.libgit2 ];
  });
  inherit (unstable) godot_4;
  inherit (seshPackages) sesh;
  inherit (vesktopPackages) vesktop;

  inherit (agents)
    antigravity-cli
    chatgpt
    claude-code
    codex
    orca
    ;
  bb = agents.bb-app;
  opencode = agents.opencode2;
  helium = inputs.helium.packages.${system}.helium;
  luciole = inputs.luciole.packages.${system}.default;
  noctalia = inputs.noctalia.packages.${system}.default;
  inherit (inputs.skillshare.packages.${system}) skillshare;
  skwd-wall = inputs.skwd-wall.packages.${system}.default;
  inherit (inputs.skwd-wall.packages.${system}) skwd-drawing-model;
  sonora = inputs.sonora.packages.${system}.default;
  voxtype = inputs.voxtype.packages.${system}.vulkan;
}
