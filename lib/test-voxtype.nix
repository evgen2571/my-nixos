# Run: nix eval --impure --file lib/test-voxtype.nix
let
  flake = builtins.getFlake (toString ../.);
  inherit (flake.inputs.nixpkgs) lib;
  inherit (flake.nixosConfigurations) nixos-pc nixos-lp;
  home = host: host.config.home-manager.users.${host.config.my.primaryUser.name};
  check =
    host: backend: model:
    let
      hm = home host;
      vox = hm.programs.voxtype;
      settings = vox.settings;
      micFilter = hm.programs.noctalia.settings.shell.privacy.mic_filter_regex;
    in
    assert vox.enable && vox.service.enable && vox.engine == "parakeet";
    assert lib.getName vox.package == "voxtype-${backend}-wrapped";
    assert vox.model.path.name == model;
    assert settings.osd.frontend == "quickshell" && settings.osd.layout == "shell";
    assert settings.osd.top_margin == 0.92;
    assert builtins.match micFilter "PipeWire ALSA [voxtype]" != null;
    assert builtins.match micFilter "PipeWire ALSA [firefox]" == null;
    assert builtins.elem "quickshell" (map lib.getName hm.home.packages);
    assert hm.programs.noctalia.settings.theme.templates.user.voxtype.enabled;
    assert !settings.hotkey.enabled && !settings.history.enabled;
    assert !settings.audio.keep_failed_recordings && !settings.output.keep_undelivered_text;
    assert !settings.output.notification.on_transcription;
    assert !settings.output.notification.on_no_speech;
    true;
  disabled = home (
    nixos-pc.extendModules {
      modules = [ { my.primaryUser.home.settings.my.user.apps.voxtype.enable = lib.mkForce false; } ];
    }
  );
in
assert check nixos-pc "vulkan" "parakeet-ultra-Q8_0.gguf";
assert check nixos-lp "onnx" "parakeet-tdt-0.6b-v3-int8";
assert !(disabled.programs.noctalia.settings.theme.templates.user ? voxtype);
assert (disabled.programs.noctalia.settings.shell.privacy.mic_filter_regex or "") == "";
assert !(disabled.systemd.user.services ? voxtype);
true
