{
  lib,
  diskName,
  device,
  extraMounts ? { },
}:

{
  # The age identity is needed by SOPS before user/password activation.
  fileSystems."/var/lib".neededForBoot = true;

  services.fstrim.enable = true;
  services.fstrim.interval = "weekly";
  services.btrfs.autoScrub = {
    enable = true;
    interval = "monthly";
    fileSystems = [ "/" ];
  };

  # Provision outside Git before installation so console login survives SOPS failure.
  users.users.root.hashedPasswordFile = "/var/lib/nixos/recovery-password";

  disko.devices.disk.${diskName} = {
    type = "disk";
    inherit device;
    content = {
      type = "gpt";
      partitions = {
        ESP = {
          size = "2G";
          type = "EF00";
          content = {
            type = "filesystem";
            format = "vfat";
            extraArgs = [
              "-F"
              "32"
            ];
            mountpoint = "/boot";
            mountOptions = [ "umask=0077" ];
          };
        };
        root = {
          size = "100%";
          content = {
            type = "btrfs";
            subvolumes =
              lib.mapAttrs
                (_: mountpoint: {
                  inherit mountpoint;
                  mountOptions = [
                    "compress=zstd"
                    "noatime"
                  ];
                })
                (
                  {
                    "@root" = "/";
                    "@home" = "/home";
                    "@games" = "/games";
                    "@nix" = "/nix";
                    "@var-lib" = "/var/lib";
                    "@snapshots" = "/.snapshots";
                  }
                  // extraMounts
                );
          };
        };
      };
    };
  };
}
