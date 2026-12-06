{
  config,
  lib,
  pkgs,
  ...
}:

{
  boot.loader = {
    systemd-boot = {
      enable = true;
      configurationLimit = 10;
    };

    efi.canTouchEfiVariables = true;
  };

  networking.networkmanager.enable = true;

  networking.networkmanager.plugins = with pkgs; [
    networkmanager-openvpn
  ];

  time.timeZone = lib.mkDefault "UTC";
  i18n.defaultLocale = "en_US.UTF-8";

  # libxkbcommon searches /etc/xkb even when the shell lacks XKB_CONFIG_ROOT.
  environment.etc."xkb/symbols/ru_colemak_dh_ortho".source =
    config.services.xserver.xkb.extraLayouts.ru_colemak_dh_ortho.symbolsFile;

  services.xserver = {
    enable = true;

    xkb = {
      layout = "us,ru_colemak_dh_ortho";
      variant = "colemak_dh_ortho,";

      extraLayouts.ru_colemak_dh_ortho = {
        description = "Russian (Colemak-DH Matrix phonetic)";
        languages = [ "rus" ];
        symbolsFile = ../../config/xkb/symbols/ru_colemak_dh_ortho;
      };
    };
  };

  security.rtkit.enable = true;

  services.pipewire = {
    enable = true;
    # Backport the X11 bell crash fix from PipeWire 1.6.10.
    package = lib.mkIf (lib.versionOlder pkgs.pipewire.version "1.6.10") (
      pkgs.pipewire.overrideAttrs (old: {
        patches = old.patches ++ [
          (pkgs.fetchurl {
            url = "https://github.com/PipeWire/pipewire/commit/dc117ab7ea0711334b5fe4c3f7db409b3a962985.patch";
            hash = "sha256-R3FuQULUKBBvPO9PO0ZBpR3XGyvZyiHdWILAVmlowPM=";
          })
        ];
      })
    );
    pulse.enable = true;
    alsa.enable = true;
    alsa.support32Bit = true;
    wireplumber.enable = true;
  };

  nixpkgs.config = {
    allowUnfree = true;

    permittedInsecurePackages = [
      "electron-39.8.10"
    ];
  };

  programs.nix-ld.enable = true;

  zramSwap = {
    enable = true;
    algorithm = "zstd";
    memoryPercent = 100;
  };

  environment.systemPackages = with pkgs; [
    microfetch
    xwayland
    wget
    nixd
    nil
    nix
    starship
    nodejs_24
    tree
  ];

  fonts.enableDefaultPackages = true;

  fonts.packages = with pkgs; [
    noto-fonts
    noto-fonts-cjk-sans
    noto-fonts-cjk-serif
    noto-fonts-color-emoji
    liberation_ttf
    dejavu_fonts
    unifont
    nerd-fonts.jetbrains-mono
    nerd-fonts.hurmit
    nerd-fonts.symbols-only
  ];

  nix.settings = {
    max-jobs = "auto";
    cores = 0;
    eval-cache = true;
    min-free = 5368709120;
    max-free = 10737418240;
    keep-outputs = false;
    keep-derivations = false;

    substituters = [
      "https://cache.nixos.org"
      "https://cache.numtide.com"
    ];

    experimental-features = [
      "nix-command"
      "flakes"
    ];

    trusted-public-keys = [
      "cache.nixos.org-1:6NCHdD59X431o0gWypbMrAURkbJ16ZPMQFGspcDShjY="
      "niks3.numtide.com-1:DTx8wZduET09hRmMtKdQDxNNthLQETkc/yaX7M4qK0g="
    ];

    extra-substituters = [
      "https://noctalia.cachix.org"
      "https://ezkea.cachix.org"
    ];

    extra-trusted-public-keys = [
      "noctalia.cachix.org-1:pCOR47nnMEo5thcxNDtzWpOxNFQsBRglJzxWPp3dkU4="
      "ezkea.cachix.org-1:ioBmUbJTZIKsHmWWXPe1FSFbeVe+afhfgqgTSNd34eI="
    ];
  };

  nix.gc = {
    automatic = true;
    dates = "weekly";
    options = "--delete-older-than 7d";
  };

  nix.optimise = {
    automatic = true;
    dates = [ "03:45" ];
  };
}
