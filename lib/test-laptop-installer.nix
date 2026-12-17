# Run: nix build --impure --file lib/test-laptop-installer.nix --no-link
let
  flake = builtins.getFlake (toString ../.);
  pkgs = flake.inputs.nixpkgs.legacyPackages.x86_64-linux;
  disk = "/dev/disk/by-id/nvme-QEMU_NVMe_Ctrl_laptop";
  lp =
    (flake.nixosConfigurations.nixos-lp.extendModules {
      modules = [ { my.laptop.systemDisk = disk; } ];
    }).config;
  inherit (lp.system.build) destroyFormatMount mount;
  script = builtins.path { path = ../scripts/install-laptop.sh; };
  enterPassphrase = pkgs.writeText "enter-test-passphrase.expect" ''
    set timeout 20
    log_user 0
    spawn {*}$argv
    expect {
      -re {(?i)(enter|confirm) passphrase[^:]*:} {
        send -- "disposable test passphrase\r"
        exp_continue
      }
      eof { exit [lindex [wait] 3] }
      timeout { exit 1 }
    }
  '';
  empty = pkgs.runCommand "laptop.qcow2" { } ''
    ${pkgs.qemu-utils}/bin/qemu-img create -f qcow2 "$out" 8G
  '';
in
pkgs.testers.runNixOSTest {
  name = "laptop-usb-install";
  nodes.machine = {
    virtualisation.qemu.options = [
      "-drive"
      "id=testdisk,if=none,format=qcow2,snapshot=on,file=${empty}"
      "-device"
      "nvme,serial=laptop,drive=testdisk"
    ];
    boot.supportedFilesystems = [
      "btrfs"
      "vfat"
    ];
    environment.systemPackages = with pkgs; [
      age
      sops
      git
      mkpasswd
      jq
      gptfdisk
      dosfstools
      e2fsprogs
      expect
    ];
    system.extraDependencies = [
      destroyFormatMount
      mount
      script
      enterPassphrase
    ];
  };
  testScript = ''
    machine.wait_for_unit("multi-user.target")
    setup = "source ${script}; "
    machine.fail("bash ${script}")
    machine.succeed("sgdisk -n 1:0:+512M -n 2:0:+2G -n 3:0:0 /dev/nvme0n1 && udevadm settle && mkfs.vfat /dev/nvme0n1p1 && mkfs.ext4 /dev/nvme0n1p2 && mkfs.ext4 /dev/nvme0n1p3 && udevadm settle")
    machine.succeed(setup + "check_disk ${disk}")
    machine.fail(setup + "check_disk ${disk}-part1")
    machine.succeed(setup + "old_disk /dev/disk/by-uuid/$(lsblk -dnro UUID /dev/nvme0n1p2) /dev/disk/by-uuid/$(lsblk -dnro UUID /dev/nvme0n1p1) /dev/disk/by-uuid/$(lsblk -dnro UUID /dev/nvme0n1p3)")
    machine.succeed("mount --mkdir /dev/nvme0n1p2 /opt")
    machine.fail(setup + "check_disk ${disk}")
    machine.succeed("umount /opt")
    machine.succeed("echo yes | ${destroyFormatMount}/bin/disko-destroy-format-mount")
    machine.succeed(setup + "check_partitions ${disk}; verify_mounts operator")
    machine.succeed("umount /mnt/games")
    machine.fail(setup + "verify_mounts operator")
    machine.succeed("umount -R /mnt && ${mount}/bin/disko-mount")
    machine.succeed(setup + "verify_mounts operator")
    machine.succeed("mount --mkdir --bind /mnt/games /mnt/home/operator/drive")
    machine.fail(setup + "verify_mounts operator")
    machine.succeed("umount /mnt/home/operator/drive && rmdir /mnt/home/operator/drive")
    setup += "work=/run/stage; "
    machine.succeed(setup + "mkdir /run/stage && echo fixture > /run/stage/target && cp /run/stage/target /mnt/.laptop-installing && install -Dm600 /run/stage/target /mnt/var/lib/nixos/recovery-password && verify_resume")
    machine.fail(setup + "echo changed > /run/stage/target; verify_resume")
    machine.succeed("mkdir /run/usb; for repo in my-nixos my-nixos-private; do git init -q /run/usb/$repo; git -C /run/usb/$repo -c user.email=test@example.com -c user.name=test commit -qm fixture --allow-empty; done; chown -R 1000:100 /run/usb")
    machine.succeed(setup + "clone_sources /run/usb")
    machine.succeed("mkdir -p /mnt/etc; echo operator:x:1000:100::/home/operator:/bin/sh > /mnt/etc/passwd")
    machine.succeed("echo root:x:0:0::/root:/bin/sh >> /mnt/etc/passwd && mount --mkdir --bind /nix/store /mnt/nix/store && mkdir -p /mnt/nix/var/nix/profiles && ln -s $(realpath /run/current-system) /mnt/nix/var/nix/profiles/system")
    machine.succeed("umask 077; for u in root operator; do echo $u:$(head -c 32 /dev/urandom | base64 | mkpasswd -m yescrypt --stdin):20000:0:99999:7:::; done > /mnt/etc/shadow")
    machine.succeed(setup + "verify_passwords operator")
    machine.fail(setup + "verify_passwords absent")
    machine.succeed("umount /mnt/nix/store")
    machine.succeed(setup + "install_sources operator")
    machine.succeed("test $(stat -c %u /mnt/home/operator/drive) = 1000 && test -d /mnt/home/operator/dev/my-nixos-private/.git && grep -qx MY_NIXOS_PRIVATE=/home/operator/dev/my-nixos-private /mnt/home/operator/dev/my-nixos/.env")
    machine.succeed("test $(findmnt -nro FSROOT -T /mnt/home/operator/drive) = /@home")
    machine.succeed("umask 077; age-keygen -o /run/admin.agekey 2>/dev/null && age-keygen -o /run/host 2>/dev/null")
    machine.succeed("jq -n --rawfile age_identity /run/host '{age_identity: $age_identity}' | sops encrypt --age $(age-keygen -y /run/admin.agekey) --input-type json --output-type yaml /dev/stdin > /run/bootstrap.yaml")
    machine.fail(setup + "recover_identity /run/host /run/bootstrap.yaml /run/bad")
    machine.succeed(setup + "recover_identity /run/admin.agekey /run/bootstrap.yaml /run/test; cmp -s /run/host /run/test/var/lib/sops-nix/key.txt")
    machine.succeed("umask 077; expect ${enterPassphrase} age -a -p -o /run/admin-wrapped.agekey /run/admin.agekey")
    machine.succeed("expect ${enterPassphrase} bash -c '" + setup + "recover_identity /run/admin-wrapped.agekey /run/bootstrap.yaml /run/wrapped'")
    machine.succeed("cmp -s /run/host /run/wrapped/var/lib/sops-nix/key.txt")
    machine.succeed("jq -n --rawfile age_identity /run/admin.agekey '{age_identity: $age_identity}' | sops encrypt --age $(age-keygen -y /run/admin.agekey) --input-type json --output-type yaml /dev/stdin > /run/shared-bootstrap.yaml")
    machine.fail(setup + "recover_identity /run/admin.agekey /run/shared-bootstrap.yaml /run/shared")
  '';
}
