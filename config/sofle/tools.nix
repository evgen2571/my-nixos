{
  avrdude,
  fetchFromGitHub,
  git,
  python3,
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
in
writeShellApplication {
  name = "sofle-tools";
  runtimeInputs = [
    avrdude
    git
    sops
  ];
  text = ''
    export PYTHONPATH=${vialGui}/src/main/python
    exec ${python}/bin/python3 ${./manage.py} "$@"
  '';
}
