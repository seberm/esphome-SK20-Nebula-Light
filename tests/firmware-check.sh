#!/usr/bin/env bash
# Build the full device firmware and check that it can be updated over the
# air.
#
# Usage: tests/firmware-check.sh   (run from the repository root)
#
# - `esphome config` of recommended_base.yaml (the README example),
# - `esphome compile` of tests/firmware.yaml (this checkout's device files
#   with WiFi/OTA/API, as deployed). PlatformIO fails the build if the app
#   exceeds its flash partition.
# - OTA: the compressed OTA image is staged in the `download` partition, so it
#   must fit there. The partition size is read from LibreTiny's board files.
set -euo pipefail

esphome config recommended_base.yaml >/dev/null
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
