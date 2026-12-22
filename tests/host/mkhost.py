"""Turn the Nebula device package into an ESPHome host-platform config.

Usage: mkhost.py <nebula_light_device.yaml> <output.yaml>

The device logic (lights, motor, scenes, scripts, button handling) is kept
as is. Only the hardware bindings are replaced:
- libretiny_pwm outputs -> template float outputs that log every write,
- the button LED gpio output -> template binary output,
- the gpio button -> template binary sensor driven by the "Test Fake Button"
  switch, so tests can press it over the native API.
"""

import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()

s, pwm = re.subn(
    r"  - platform: libretiny_pwm\n    id: (\w+)\n    pin: \w+\n(    inverted: true\n)?",
    lambda m: (
        "  - platform: template\n"
        f"    id: {m.group(1)}\n"
        "    type: float\n"
        "    write_action:\n"
        f"      - lambda: 'ESP_LOGD(\"out\", \"{m.group(1)}=%.3f\", state);'\n"
    ),
    s,
)

replacements = [
    (
        "  - platform: gpio\n"
        "    id: button_led0_gpio\n"
        "    pin: P1\n"
        "    inverted: true\n",
        "  - platform: template\n"
        "    id: button_led0_gpio\n"
        "    type: binary\n"
        "    write_action:\n"
        '      - lambda: "(void) state;"\n',
    ),
    (
        "  - platform: gpio\n"
        "    pin:\n"
        "      number: P14\n"
        "      mode: INPUT_PULLDOWN_16\n"
        "      inverted: true\n"
        '    name: "${device_name} Button"\n',
        "  - platform: template\n"
        '    name: "${device_name} Button"\n'
        '    lambda: "return id(test_fake_button).state;"\n',
    ),
    (
        "switch:\n",
        "switch:\n"
        "  - platform: template\n"
        '    name: "Test Fake Button"\n'
        "    id: test_fake_button\n"
        "    optimistic: true\n",
    ),
]
for old, new in replacements:
    if s.count(old) != 1:
        sys.exit(f"mkhost: expected exactly one occurrence of:\n{old}")
    s = s.replace(old, new)

# Fail loudly when the device file changed in a way this script does not know.
if pwm != 6 or "libretiny" in s or re.search(r"\bpin:", s):
    sys.exit(f"mkhost: unexpected hardware bindings left (replaced {pwm} PWM outputs)")

open(dst, "w", encoding="utf-8").write(s)
