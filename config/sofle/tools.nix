{
  fetchFromGitHub,
  firmware,
  git,
  picotool,
  python3,
  runCommand,
  sops,
  writeShellApplication,
}:

let
  vialGui = fetchFromGitHub {
    owner = "vial-kb";
    repo = "vial-gui";
    rev = "aef8222a2d0429a183b2ed692d5f9efcfd383f08";
    hash = "sha256-fq7Flw8VcmrNjQHkfVr2OdZPM1UQrmSuUUA8udbslW4=";
  };
  python = python3.withPackages (ps: [
    ps.hidapi
    ps.pyqt5
    ps.simpleeval
  ]);
  vialPythonPath = "${vialGui}/src/main/python";
in
writeShellApplication {
  name = "sofle-tools";
  runtimeInputs = [
    git
    picotool
    sops
  ];
  text = ''
    export PYTHONPATH=${vialPythonPath}
    exec ${python}/bin/python3 ${./manage.py} "$@"
  '';
  passthru.tests =
    runCommand "sofle-tools-tests"
      {
        PYTHONPATH = vialPythonPath;
        SOFLE_TEST_FIRMWARE = firmware;
      }
      ''
        cp ${./manage.py} manage.py
        cp ${./manifest.py} manifest.py
        cp ${./test_manage.py} test_manage.py
        ${python}/bin/python3 -B -m unittest test_manage test.test_macro test.test_keycode test.test_keyboard
        touch "$out"
      '';
}
