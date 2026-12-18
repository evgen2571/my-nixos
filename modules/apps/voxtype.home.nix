{
  config,
  lib,
  inputs,
  packageSources,
  pkgs,
  ...
}:

let
  cfg = config.my.user.apps.voxtype;
  mirror = "https://models.voxtype.io/parakeet";
  ultra = pkgs.fetchurl {
    url = "${mirror}/parakeet-ultra-q8_0-a1539be1b849ea7463b88343e5277b373d0c4ea9/parakeet-ultra-Q8_0.gguf";
    hash = "sha256-AHpZdh6SWHefGJ3zlrUNErg7tbeeZt9LlVwjDS8qClk=";
  };
  int8 = pkgs.linkFarm "parakeet-tdt-0.6b-v3-int8" (
    lib.mapAttrs
      (
        name: hash:
        pkgs.fetchurl {
          url = "${mirror}/parakeet-tdt-0.6b-v3-int8/${name}";
          inherit hash;
        }
      )
      {
        "encoder-model.int8.onnx" = "sha256-YTnS+n4bCGCXsnfHFJcl7bq4nMfHrmSyPHQb5AVa/wk=";
        "decoder_joint-model.int8.onnx" = "sha256-7qdIPuPRowN12u3I7YPjlgyRsJiBISeg2Z0ciXdmenA=";
        "vocab.txt" = "sha256-1YVEZ56kvGrFY9H1Ret9R0vWz6Rn8KbiwdwcfTfjw10=";
        "config.json" = "sha256-ZmkDx2uXmMrywhCv1PbNYLCKjb+YAOyNejvA0hSKxGY=";
      }
  );
  shellLine = builtins.fromTOML (
    builtins.readFile (inputs.voxtype + "/examples/osd-recipes/shell-line.toml")
  );
  osd = pkgs.applyPatches {
    name = "voxtype-quickshell";
    src = inputs.voxtype + "/quickshell";
    patches = [ ../../config/voxtype/quickshell.patch ];
  };
in
{
  imports = [
    inputs.voxtype.homeManagerModules.default
  ];

  options.my.user.apps.voxtype = {
    enable = lib.mkEnableOption "Voxtype";
    backend = lib.mkOption {
      type = lib.types.enum [
        "vulkan"
        "onnx"
      ];
      default = "vulkan";
      description = "Use Parakeet Ultra Q8 on Vulkan or Parakeet TDT v3 INT8 on the CPU.";
    };
  };

  config = lib.mkIf cfg.enable {
    home.packages = [ pkgs.quickshell ];

    systemd.user.services.voxtype.Service = {
      # The launcher searches user data and /usr/share by default.
      Environment = [ "VOXTYPE_OSD_QML_PATH=${osd}" ];
      # Voxtype only starts watching existing Omarchy theme directories.
      ExecStartPre = lib.mkIf config.my.user.desktop.noctalia.enable "${pkgs.coreutils}/bin/mkdir -p %h/.config/omarchy/current/theme";
    };

    programs.voxtype = {
      enable = true;
      package = packageSources.voxtype.${cfg.backend};
      engine = "parakeet";
      model.path = if cfg.backend == "vulkan" then ultra else int8;

      service.enable = true;

      settings = {
        # The compositor handles Mod+R without giving Voxtype access to /dev/input.
        hotkey.enabled = false;
        history.enabled = false;
        osd = shellLine.osd // {
          top_margin = 0.92;
        };
        audio = {
          max_duration_secs = 120;
          keep_failed_recordings = false;
        };
        parakeet = {
          gguf_backend = lib.mkIf (cfg.backend == "vulkan") "vulkan";
          model_type = lib.mkIf (cfg.backend == "onnx") "tdt";
          on_demand_loading = false;
          streaming = false;
        };

        output = {
          mode = "type";
          fallback_to_clipboard = true;
          keep_undelivered_text = false;
          notification = {
            on_transcription = false;
            on_no_speech = false;
          };
          type_delay_ms = 0;
        };

        text = {
          spoken_punctuation = true;

          replacements = {
            "next OS" = "NixOS";
            "way land" = "Wayland";
            "vox type" = "Voxtype";
          };
        };
      };
    };
  };
}
