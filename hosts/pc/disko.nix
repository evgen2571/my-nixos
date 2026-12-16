{ lib, ... }:

import ../../modules/core/desktop-btrfs.nix {
  inherit lib;
  diskName = "nvme";
  device = lib.mkDefault "/dev/disk/by-id/REPLACE-ME-WD_BLACK_SN850X_1000GB";
  extraMounts."@games" = "/games";
}
