{
  description = "ESPHome configuration for the Tuya SK20 Nebula light";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs =
    {
      self,
      nixpkgs,
      flake-utils,
    }:
    flake-utils.lib.eachDefaultSystem (
      system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        python = pkgs.python3.withPackages (p: [ p.aioesphomeapi ]);
      in
      {
        devShells.default = pkgs.mkShell {
          packages = [
            pkgs.esphome
            pkgs.gcc
            pkgs.git
            pkgs.yamllint
            python
          ];
        };

        # `nix run .#host-test [--update] [nebula_light_device.yaml]`
        #
        # The device logic on the ESPHome host platform, driven over the
        # native API (tests/host-test.sh).
        packages = {
          host-test = pkgs.writeShellApplication {
            name = "host-test";
            runtimeInputs = [
              pkgs.esphome
              pkgs.coreutils
              pkgs.gcc
              pkgs.git
              pkgs.gnugrep
              pkgs.gnused
              python
            ];
            text = ''exec bash tests/host-test.sh "$@"'';
          };
        }
        # buildFHSEnv only exists on Linux.
        // pkgs.lib.optionalAttrs pkgs.stdenv.hostPlatform.isLinux {
          # `nix run .#firmware-check`
          #
          # Full BK72xx firmware build + OTA size check (tests/firmware-check.sh).
          # ESPHome downloads prebuilt (glibc) toolchains, so the build runs in
          # an FHS env.
          firmware-check = pkgs.buildFHSEnv {
            name = "firmware-check";
            runScript = pkgs.lib.getExe (
              pkgs.writeShellApplication {
                name = "firmware-check";
                runtimeInputs = [
                  pkgs.esphome
                  pkgs.coreutils
                  pkgs.git
                  pkgs.python3
                ];
                text = ''exec bash tests/firmware-check.sh "$@"'';
              }
            );
          };
        };

        formatter = pkgs.nixfmt;

        checks = {
          yamllint = pkgs.runCommand "yamllint" { nativeBuildInputs = [ pkgs.yamllint ]; } ''
            cd ${self}
            yamllint --strict .
            touch $out
          '';

          nixfmt = pkgs.runCommand "nixfmt" { nativeBuildInputs = [ pkgs.nixfmt ]; } ''
            nixfmt --check ${self}/flake.nix
            touch $out
          '';
        };
      }
    );
}
