# Run: nix eval --impure --file lib/test-laptop-disko.nix
let
  flake = builtins.getFlake (toString ../.);
  inherit (flake.nixosConfigurations) nixos-lp nixos-pc;
  old = nixos-lp.config;
  disk = "/dev/disk/by-id/nvme-test-laptop";
  withDisk =
    device:
    (nixos-lp.extendModules {
      modules = [ { my.laptop.systemDisk = device; } ];
    }).config;
  new = withDisk disk;
  drive = "/home/${old.my.primaryUser.name}/drive";
  mounts = {
    "/" = "@root";
    "/home" = "@home";
    "/games" = "@games";
    "/nix" = "@nix";
    "/var/lib" = "@var-lib";
    "/.snapshots" = "@snapshots";
    "/swap" = "@swap";
  };
  home = cfg: cfg.home-manager.users.${cfg.my.primaryUser.name};
  hasGameLinks =
    cfg:
    let
      hm = home cfg;
      links = {
        games = "/games";
        "${hm.xdg.dataHome}/Steam/steamapps" = "/games/steam/steamapps";
        "${hm.xdg.dataHome}/PrismLauncher/instances" = "/games/minecraft/instances";
      };
    in
    lib.all (
      name:
      toString hm.home.file.${name}.source == toString (hm.lib.file.mkOutOfStoreSymlink links.${name})
    ) (builtins.attrNames links);
  inherit (flake.inputs.nixpkgs) lib;
in
assert !(builtins.tryEval (withDisk "${disk}-part1").my.laptop.systemDisk).success;
assert old.fileSystems."/".fsType == "ext4";
assert old.disko.devices.disk == { };
assert !(old.fileSystems ? "/games");
assert !(old.systemd.services ? game-storage);
assert !((home old).home.file ? games);
assert (map (s: s.device) old.swapDevices) == [ "/swapfile" ];
assert builtins.attrNames new.disko.devices.disk == [ "laptop" ];
assert new.disko.devices.disk.laptop.device == disk;
assert new.fileSystems."/boot".fsType == "vfat";
assert new.fileSystems."/boot".device == "/dev/disk/by-partlabel/disk-laptop-ESP";
assert lib.all (
  path:
  let
    fs = new.fileSystems.${path};
  in
  fs.fsType == "btrfs"
  && fs.device == "/dev/disk/by-partlabel/disk-laptop-root"
  && builtins.elem "subvol=${mounts.${path}}" fs.options
) (builtins.attrNames mounts);
assert new.fileSystems."/var/lib".neededForBoot;
assert old.fileSystems.${drive}.fsType == "ext4";
assert !(new.fileSystems ? ${drive});
assert (map (s: s.device) new.swapDevices) == [ "/swap/swapfile" ];
assert new.zramSwap.enable;
assert new.systemd.services.game-storage.unitConfig.RequiresMountsFor == [ "/games" ];
assert new.systemd.services.game-storage.unitConfig.ConditionPathIsMountPoint == "/games";
assert hasGameLinks new && hasGameLinks nixos-pc.config;
assert new.users.users.root.hashedPasswordFile == "/var/lib/nixos/recovery-password";
assert
  new.services.displayManager.noctalia-greeter.settings.keyboard
  == nixos-pc.config.services.displayManager.noctalia-greeter.settings.keyboard;
assert nixos-pc.config.fileSystems."/games".device == "/dev/disk/by-partlabel/disk-nvme-root";
"Laptop ext4 and Btrfs mounts, game links, swap, recovery and desktop keyboard checked"
