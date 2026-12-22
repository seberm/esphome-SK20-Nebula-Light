# ESPHome for Tuya SK20 WiFi Nebula Light

This repository contains an esphome configuration file for flashing esphome to Tuya SK20 nebula lights.
Thanks to the amazing work of a lot of other people no disassembly or soldering is required.
You can simply jailbreak the device using your laptop and flash ESPhome (or any other LibreTiny / WB3S-compatible firmware).

## References

The following repositories, projects and tools helped a lot in jailbreaking my nebula light:
- teardown, research and pictures: https://github.com/kireque/esphome_nebula_light
- basic/unfinished esphome config for included uC: https://github.com/fonix232/esphome_nebula_light
- exploit to flash tuya devices without disassembly: https://github.com/tuya-cloudcutter/tuya-cloudcutter
- esphome support for BK7231T devices: https://docs.libretiny.eu/
- tutorial on flashing esphome: https://docs.libretiny.eu/docs/flashing/tools/cloudcutter/
- discussion regarding the esphome configuration for this nebula device: https://github.com/kireque/esphome_nebula_light/issues/8

## Pictures

![](images/device-image.jpg)

![](images/esphome-screenshot.png)

## Basic instructions
This guide assumes you have a Linux computer and some basic terminal knowledge.
The used tools also have some prerequisites like `python`, `docker` and `plattform.io`
Make sure you have [the esphome CLI](https://esphome.io/guides/getting_started_command_line) installed

Configure your secrets by creating the following `secrets.yaml` file:
```yaml
wifi_ssid: "<your SSID>"
wifi_password: "<your wifi password>"
wifi_fallback_password: "<some random password>"
ota_password: "<some random password>"
api_encryption_key: "<32 random bytes, base64: openssl rand -base64 32>"
```

Then, build and flash the image using the following commands:
```bash
$ wget https://raw.githubusercontent.com/seberm/esphome-SK20-Nebula-Light/master/recommended_base.yaml
$ esphome compile recommended_base.yaml
$ git clone https://github.com/tuya-cloudcutter/tuya-cloudcutter
$ cp ./.esphome/build/nebula/.pioenvs/nebula/image_bk7231t_app.ota.ug.bin tuya-cloudcutter/custom-firmware/star_nebula_bk7231t.ota.ug.bin
$ sudo ./tuya-cloudcutter.sh
```

The last program will guide you through the jailbreaking procedure, asking you for the following information. You will also have to long press the device button for a few seconds twice until it is slow blinking (WiFi AP mode):
- (2) Flash 3rd Party Firmware
- By manufacturer/device name
- Tuya Generic
- SK20 Smart Star Projector
- 1.1.2 - BK7231T / oem_bk7231t_light3_laser_nanxin
- `star_nebula_bk7231t.ota.ug.bin`

The nebula light should now connect to your Wifi and/or host its own fallback AP.

## Usage

- Short press of the device button: turn the device on with the last used
  scene, or switch to the next scene when it is already on.
- Long press (1 s): turn the device off.
- The device turns itself off after 90 minutes.
- The last used scene is kept in RAM only: it survives turning the device
  off, but after a reboot or power loss the device starts with the first
  scene. Nothing is written to flash on scene changes or on turning on/off.
- The device always starts off.

Scenes: Red, Blue, Green, Dimmed, Full and Party (color changes twice per
second, blinking laser, faster rotation).

To control the device from a remote button (e.g. a Zigbee button in Home
Assistant), press the `<device_name> Button Click` button entity, which behaves
like a short press of the device button, and turn off the
`<device_name> Main Switch` for a long press. Do not use `select.select_next` on
the scene select for that: selecting a scene always turns the device on, so it
would come up with the next scene instead of the last one.

```yaml
# Home Assistant automation actions (entity ids depend on your device name)
- action: button.press
  target:
    entity_id: button.nebula_button_click
- action: switch.turn_off
  target:
    entity_id: switch.nebula_main_switch
```

## Testing

The toolchain (ESPHome, linters) is pinned by `flake.lock`. Run the checks
locally with Nix, the same way CI (GitHub Actions) runs them on every pull
request:

```bash
nix flake check            # yamllint + nixfmt
nix run .#host-test        # device logic on the ESPHome host platform
nix run .#firmware-check   # full BK72xx firmware build + OTA size check
```

- `host-test` (`tests/host-test.sh`, `tests/host/`) builds `nebula_light_device.yaml`
  for the ESPHome host platform, with the hardware (PWM outputs, button)
  replaced by template entities, and drives it over the native API: clicks
  through all scenes, turning off, the device button (click and long press),
  selecting scenes while off and a restart. It fails when an entity state
  differs from `tests/host/expected.txt`, when anything is written to flash
  (preferences), when the laser does not blink in the party scene, when the
  motor output is not 0 while off, or when the firmware logs an error. After
  an intended behaviour change, run `nix run .#host-test -- --update`
  and review the diff of `expected.txt`.
- `firmware-check` (`tests/firmware-check.sh`) validates `recommended_base.yaml`
  (with its remote package replaced by this checkout's device files),
  compiles `tests/firmware.yaml` (this checkout's device files with WiFi, OTA,
  API and web server, dummy `tests/secrets.yaml`) and checks that the OTA image
  fits the flash partition that OTA updates are staged in.

Neither test runs on the real chip: pins, PWM polarity and timing are only
verified on the device.
