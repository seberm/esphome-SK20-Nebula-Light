#!/usr/bin/env bash
# Test the device logic without hardware: build nebula_light_device.yaml for
# the ESPHome host platform and drive it over the native API (tests/host/).
#
# Usage: tests/host-test.sh [--update] [nebula_light_device.yaml]
#
# Run from the repository root. Needs esphome, gcc, git and a Python with
# aioesphomeapi on PATH (`nix run .#host-test` provides them). --update
# rewrites tests/host/expected.txt from this run; review the diff.
set -euo pipefail

update=()
if [ "${1:-}" = "--update" ]; then
  update=(--update)
  shift
fi
device=${1:-nebula_light_device.yaml}

here=tests/host
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/build"

python3 -I "$here/mkhost.py" "$device" "$work/build/device.yaml"
cp "$here/host.yaml" "$work/build/host.yaml"
esphome compile "$work/build/host.yaml"
program=$work/build/.esphome/build/nebulatest/.pioenvs/nebulatest/program

python3 -I "$here/test.py" "$program" "$work" "$here/expected.txt" "${update[@]}"
