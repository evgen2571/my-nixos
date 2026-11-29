{
  config,
  lib,
  pkgs,
  ...
}:

{
  options.my.server.ollama.enable = lib.mkEnableOption "CPU-only Ollama on the server";

  config = lib.mkIf config.my.server.ollama.enable {
    services.ollama = {
      enable = true;
      package = pkgs.ollama-cpu;
      host = "127.0.0.1";
      port = 11434;
      openFirewall = false;
      loadModels = [ "qwen3.5:2b-q4_K_M" ];
      environmentVariables = {
        OLLAMA_NO_CLOUD = "1";
        OLLAMA_NUM_PARALLEL = "1";
        OLLAMA_MAX_LOADED_MODELS = "1";
        OLLAMA_KEEP_ALIVE = "0";
      };
    };
  };
}
