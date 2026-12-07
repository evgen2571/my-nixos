{
  stdenvNoCC,
  fetchFromGitHub,
  qmk,
}:

let
  lufa = fetchFromGitHub {
    owner = "qmk";
    repo = "lufa";
    rev = "549b97320d515bfca2f95c145a67bd13be968faa";
    hash = "sha256-BCaLSOn9ksj0+gYNdiTkZqrgKbGEbWNxnxrh3TOpsOY=";
  };
in
stdenvNoCC.mkDerivation {
  pname = "sofle-vial-firmware";
  version = "2026-07-26";

  src = fetchFromGitHub {
    owner = "vial-kb";
    repo = "vial-qmk";
    rev = "dd43959ae5c08d8a28d38a1acf7b04e86b14a344";
    hash = "sha256-CFsxsPx9fVK3lsHPUbEOne7KO3SOOtWiXSXUJf4g/8I=";
  };

  nativeBuildInputs = [ qmk ];
  strictDeps = true;

  postPatch = ''
    cp -R ${lufa}/. lib/lufa/
    # Vial uses this ID to validate EEPROM. Bump it when the storage layout changes.
    substituteInPlace util/build_id.py \
      --replace-fail 'random.randrange(0, 2 ** 24 - 1)' '0x534F01'
    keymap=keyboards/sofle/rev1/keymaps/vial
    install -m 644 ${./oled.c} "$keymap/oled.c"
    cat ${./oled.h} >> "$keymap/config.h"
    cat ${./rules.mk} >> "$keymap/rules.mk"
    cat ${./capabilities.c} >> quantum/nvm/eeprom/nvm_dynamic_keymap.c

    # Keep QMK's printable ASCII glyphs and drop the unused logo glyphs.
    python3 - <<'PY'
    import re
    from pathlib import Path

    path = Path("drivers/oled/glcdfont.c")
    header, glyphs = path.read_text().split("PROGMEM = {", 1)
    data = re.findall(r"0x[0-9a-fA-F]{2}", glyphs)
    assert len(data) == 224 * 6
    lines = [", ".join(data[n:n + 6]) for n in range(32 * 6, 127 * 6, 6)]
    path.write_text(header + "PROGMEM = {\n    " + ",\n    ".join(lines) + "\n};\n")
    PY
  '';

  buildPhase = ''
    runHook preBuild
    export QMK_HOME="$PWD"
    make -j"$NIX_BUILD_CORES" sofle/rev1:vial SKIP_VERSION=yes \
      EXTRALDFLAGS=-Wl,--undefined=sofle_capabilities
    runHook postBuild
  '';

  installPhase = ''
    runHook preInstall
    install -D -m 444 sofle_rev1_vial.hex "$out/sofle_rev1_vial.hex"
    avr-objcopy --dump-section .eeprom=sofle-capabilities.bin .build/sofle_rev1_vial.elf
    python3 - "$out/sofle_rev1_vial.hex" <<'PY'
    import hashlib
    import json
    import struct
    import sys
    from pathlib import Path

    fields = ("uid via_protocol vial_protocol rows cols layers encoders "
              "macro macro_memory tap_dance combo key_override alt_repeat_key").split()
    values = struct.unpack("<Q12H", Path("sofle-capabilities.bin").read_bytes())
    capabilities = dict(zip(fields, values, strict=True))
    capabilities["definition"] = json.loads(
        Path("keyboards/sofle/rev1/keymaps/vial/vial.json").read_text()
    )
    image = Path(sys.argv[1])
    capabilities["sha256"] = hashlib.sha256(image.read_bytes()).hexdigest()
    image.with_suffix(".hex.json").write_text(json.dumps(capabilities, indent=2) + "\n")
    PY
    runHook postInstall
  '';
}
