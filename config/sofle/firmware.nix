{
  stdenvNoCC,
  fetchFromGitHub,
  gcc-arm-embedded,
  nodejs,
  python3Packages,
  qmk,
}:

let
  qmkSource =
    repo: rev: hash:
    fetchFromGitHub {
      owner = "qmk";
      inherit repo rev hash;
    };
  chibios =
    qmkSource "ChibiOS" "be44b3305f9a9fe5f2f49a4e7b978db322dc463e"
      "sha256-e0K+zXbTbfh/kP7JbTS624gGhtrKSg56yOfkq2salA8=";
  chibiosContrib =
    qmkSource "ChibiOS-Contrib" "77cb0a4f7589f89e724f5e6ecb1d76d514dd1212"
      "sha256-DHizIK4XWe3wnYC/MaeoQu+idL2lXApu7BxzcbchdYY=";
  picoSdk =
    qmkSource "pico-sdk" "a3398d8d3a772f37fef44a74743a1de69770e9c2"
      "sha256-uaCtC4tAkOLDglEE5G0wZ4Z51J4FJvTvsP56ElBjJs0=";
  lufa =
    qmkSource "lufa" "549b97320d515bfca2f95c145a67bd13be968faa"
      "sha256-BCaLSOn9ksj0+gYNdiTkZqrgKbGEbWNxnxrh3TOpsOY=";
  printfSrc =
    qmkSource "printf" "c2e3b4e10d281e7f0f694d3ecbd9f320977288cc"
      "sha256-RgeQ1Hg1j9DF4C2N/0Qh6iGAFg8vAY1NdbxFMCcMoGQ=";
in
stdenvNoCC.mkDerivation {
  pname = "sofle-voskhod-firmware";
  version = "2026-08-15";

  src = fetchFromGitHub {
    owner = "Voskhod-keyboard";
    repo = "voskhod-vial-qmk";
    rev = "6e687c249466268f6e378925ae97438de376226b";
    hash = "sha256-JyW4u2bVv45FXrJZiumtM3ngBuhFZkaMS/39IG+ZkFY=";
  };

  nativeBuildInputs = [
    gcc-arm-embedded
    qmk
    python3Packages.appdirs
    python3Packages.argcomplete
    python3Packages.colorama
  ];
  strictDeps = true;

  postPatch = ''
    cp -R ${chibios}/. lib/chibios/
    cp -R ${chibiosContrib}/. lib/chibios-contrib/
    cp -R ${picoSdk}/. lib/pico-sdk/
    cp -R ${lufa}/. lib/lufa/
    cp -R ${printfSrc}/. lib/printf/
    # Vial validates EEPROM with this ID. Bump it if the storage layout changes.
    substituteInPlace util/build_id.py \
      --replace-fail 'random.randrange(0, 2 ** 24 - 1)' '0x534F02'
    keymap=keyboards/voskhod_kb/sofle/rev1/keymaps/voskhod
    (cd "$keymap" && ${nodejs}/bin/node ${./orbit.cjs})
    install -m 644 ${./oled.c} "$keymap/oled.c"
    cat ${./oled.h} >> "$keymap/config.h"
    cat ${./capabilities.c} >> quantum/dynamic_keymap.c
    patchShebangs --build util/uf2conv.py
  '';

  buildPhase = ''
    runHook preBuild
    export QMK_HOME="$PWD"
    for side in left right; do
      # The vendor make goals also deploy. Build only, with their handedness defines.
      make -j"$NIX_BUILD_CORES" voskhod_kb/sofle/rev1:voskhod CONVERT_TO=rp2040_ce \
        TARGET="sofle-voskhod-$side" SKIP_VERSION=yes \
        EXTRAFLAGS="-DINIT_EE_HANDS_${"$"}{side^^}" \
        EXTRALDFLAGS=-Wl,--undefined=sofle_capabilities
    done
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    for side in left right; do
      name="sofle-voskhod-$side"
      build=".build/''${name}_rp2040_ce"
      install -D -m 444 "$build.uf2" "$out/$name.uf2"
      arm-none-eabi-objcopy -O binary "$build.elf" "$build.bin"
      python3 ${./manifest.py} "$build" "$out/$name.uf2" \
        keyboards/voskhod_kb/sofle/rev1/keymaps/voskhod/vial.json "$side"
    done
    runHook postInstall
  '';
}
