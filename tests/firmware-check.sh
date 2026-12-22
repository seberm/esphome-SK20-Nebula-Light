#!/usr/bin/env bash
# Build the full device firmware and check that it can be updated over the
# air.
#
# Usage: tests/firmware-check.sh   (run from the repository root)
#
# - `esphome config` of recommended_base.yaml (the README example), with its
#   remote package (the fork's master) replaced by this checkout's files,
# - `esphome compile` of tests/firmware.yaml (this checkout's device files
#   with WiFi/OTA/API, as deployed). PlatformIO fails the build if the app
#   exceeds its flash partition.
# - OTA: the compressed OTA image is staged in the `download` partition, so it
#   must fit there. The partition size is read from LibreTiny's board files.
set -euo pipefail

# The copy stays in the repository root: !include and !secret resolve
# relative to it.
base=$(mktemp ./.recommended_base.XXXXXX.yaml)
trap 'rm -f "$base"' EXIT
python3 -I -c '
import sys
remote = """  remote_package:
    url: https://github.com/seberm/esphome-SK20-Nebula-Light.git
    ref: master
    files: [platform_bk72xx.yaml, nebula_light_device.yaml]
"""
local = """  platform: !include platform_bk72xx.yaml
  device: !include nebula_light_device.yaml
"""
s = open(sys.argv[1], encoding="utf-8").read()
if s.count(remote) != 1:
    sys.exit("firmware-check: remote package not found in " + sys.argv[1])
open(sys.argv[2], "w", encoding="utf-8").write(s.replace(remote, local))
' recommended_base.yaml "$base"
esphome config "$base" >/dev/null
esphome compile tests/firmware.yaml

out=tests/.esphome/build/nebula/.pioenvs/nebula
shopt -s nullglob
ota=("$out"/image_*_app.ota.rbl)
if [ ${#ota[@]} -ne 1 ]; then
  echo "expected one OTA image in $out, found ${#ota[@]}" >&2
  exit 1
fi

board=${PLATFORMIO_CORE_DIR:-$HOME/.platformio}/platforms/libretiny/boards/_base/beken-72xx.json
limit=$(python3 -I -c '
import json, sys
start, size = json.load(open(sys.argv[1]))["flash"]["download"].split("+")
print(int(size, 16))
' "$board")
size=$(stat -c %s "${ota[0]}")
echo "OTA image: $size of $limit bytes ($((100 * size / limit)) %)"
if [ "$size" -gt "$limit" ]; then
  echo "OTA image does not fit the download partition" >&2
  exit 1
fi
