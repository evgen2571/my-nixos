# Run: nix eval --impure --file lib/test-android-studio.nix
let
  flake = builtins.getFlake (toString ../.);
  inherit (flake.inputs.nixpkgs) lib;
  inherit (flake.nixosConfigurations) nixos-pc nixos-lp;
  home = host: host.config.home-manager.users.${host.config.my.primaryUser.name}.home;
  pc = home nixos-pc;
  sdk = "${pc.homeDirectory}/Android/Sdk";
  disabled = nixos-pc.extendModules {
    modules = [
      { my.primaryUser.home.settings.my.user.dev.androidStudio.enable = lib.mkForce false; }
    ];
  };
  packages = cfg: map lib.getName cfg.packages;
in
assert builtins.elem "android-studio" (packages pc);
assert builtins.elem "android-tools" (packages pc);
assert pc.sessionVariables.ANDROID_HOME == sdk;
assert builtins.elem "${sdk}/platform-tools" pc.sessionPath;
assert builtins.elem "${sdk}/emulator" pc.sessionPath;
assert builtins.all
  (cfg: !(cfg.sessionVariables ? ANDROID_HOME) && !(builtins.elem "android-studio" (packages cfg)))
  (
    map home [
      disabled
      nixos-lp
    ]
  );
"Android Studio and ADB use the PC SDK and Studio can be disabled"
