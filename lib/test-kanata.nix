# Run: nix eval --impure --file lib/test-kanata.nix
let
  flake = builtins.getFlake (toString ../.);
  inherit (flake.nixosConfigurations) nixos-lp nixos-pc;
  disabled = nixos-lp.extendModules {
    modules = [ { my.hardware.kanata.enable = flake.inputs.nixpkgs.lib.mkForce false; } ];
  };
  kanata = nixos-lp.config.services.kanata;
in
assert kanata.enable;
assert builtins.attrNames kanata.keyboards == [ "laptop" ];
assert kanata.keyboards.laptop.devices == [ "/dev/input/by-path/platform-i8042-serio-0-event-kbd" ];
assert nixos-lp.config.systemd.services ? kanata-laptop;
assert !(disabled.config.systemd.services ? kanata-laptop);
assert !nixos-pc.config.services.kanata.enable;
"Kanata targets only the internal laptop keyboard and can be disabled"
