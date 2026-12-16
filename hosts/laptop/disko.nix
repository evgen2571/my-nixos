{ config, lib, ... }:

let
  disk = config.my.laptop.systemDisk;
  drive = "/home/${config.my.primaryUser.name}/drive";
  partitions = config.disko.devices.disk.laptop.content.partitions;
in
{
  options.my.laptop.systemDisk = lib.mkOption {
    type = lib.types.nullOr (
      lib.types.addCheck (lib.types.strMatching "/dev/disk/by-id/[a-zA-Z0-9][a-zA-Z0-9._:+-]*") (
        path: builtins.match ".*-part[0-9]+" path == null && !lib.hasInfix "REPLACE-ME" path
      )
    );
    default = null;
    description = "Verified whole-disk by-id path for the clean Btrfs install. Null keeps the existing ext4 layout.";
  };

  config = lib.mkIf (disk != null) (
    lib.mkMerge [
      (import ../../modules/core/desktop-btrfs.nix {
        inherit lib;
        diskName = "laptop";
        device = disk;
        extraMounts = {
          "@swap" = "/swap";
          "@drive" = drive;
        };
      })
      {
        assertions = [
          {
            assertion =
              config.fileSystems."/".device == partitions.root.device
              && config.fileSystems.${drive}.device == partitions.root.device
              && config.fileSystems."/boot".device == partitions.ESP.device;
            message = "Remove the laptop's old private /, ~/drive and /boot device overrides before installing with Disko.";
          }
        ];
      }
    ]
  );
}
