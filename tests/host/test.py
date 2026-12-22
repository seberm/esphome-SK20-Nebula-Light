"""Drive the Nebula host build over the native API and check its behaviour.

Usage: test.py <program> <work dir> <expected.txt> [--update]

Runs a fixed scenario (buttons, scenes, turn off, restart), records the
entity states after every step and compares them with expected.txt. It also
fails when:
- a preference changes during the scenario (that would be a flash write on
  the device),
- the laser does not blink during a step that ends in the party scene,
- the motor output is not 0 after boot or after turning off,
- the firmware logs an error.
With --update, expected.txt is rewritten from this run instead.
"""

import asyncio
import os
import re
import subprocess
import sys

import aioesphomeapi as api

PROGRAM, WORK, EXPECTED = sys.argv[1], sys.argv[2], sys.argv[3]
UPDATE = "--update" in sys.argv[4:]
PORT = 16053
PREFDIR = os.path.join(WORK, "prefs")
SETTLE = 2.0  # seconds after each step; light transitions take 1 s
# Minimum laser on/off switches during a step that ends in the party scene.
# Party Blink switches every 0.5 s, so a step (>= SETTLE) has about 4.
MIN_PARTY_TOGGLES = 2

trace = []
failures = []


def read_prefs():
    path = os.path.join(PREFDIR, "nebulatest.prefs")
    try:
        raw = open(path, "rb").read()
    except FileNotFoundError:
        return {}
    data, i = {}, 0
    while i + 5 <= len(raw):
        key, n = int.from_bytes(raw[i : i + 4], "little"), raw[i + 4]
        data[key] = raw[i + 5 : i + 5 + n]
        i += 5 + n
    return data


class Session:
    def __init__(self, phase):
        self.phase = phase
        self.names = {}
        self.keys = {}
        self.states = {}
        self.prefs = None

    def on_state(self, state):
        self.states[state.key] = state

    def entity(self, name):
        return self.keys[name]

    def snapshot(self, step, log):
        """Record the entity states after a step; log is the firmware log
        written during the step."""
        prefs = read_prefs()
        if self.prefs is not None and prefs != self.prefs:
            failures.append(f"[{self.phase}] {step}: preferences changed (flash write)")
        self.prefs = prefs

        def fmt(name):
            s = self.states.get(self.keys.get(name))
            if isinstance(s, api.LightState):
                if not s.state:
                    return "off"
                return (
                    f"on b={s.brightness:.2f} "
                    f"rgb={s.red:.2f},{s.green:.2f},{s.blue:.2f} effect={s.effect}"
                )
            if isinstance(s, api.FanState):
                return f"on speed={s.speed_level}" if s.state else "off"
            return None if s is None else str(s.state)

        line = (
            f"[{self.phase}] {step}: switch={fmt('Nebula Main Switch')} "
            f"scene={fmt('Nebula Scene')} | light {fmt('Nebula Light')} "
            f"| laser {fmt('Nebula Laser')} | motor {fmt('Nebula Motor')}"
        )
        trace.append(line)
        print(line, flush=True)

        if fmt("Nebula Scene") == "Scene - Party" and fmt("Nebula Main Switch") == "True":
            toggles = laser_toggles(log)
            print(f"  laser on/off switches in this step: {toggles}", flush=True)
            if toggles < MIN_PARTY_TOGGLES:
                failures.append(f"[{self.phase}] {step}: laser switched on/off only {toggles} times (party scene)")

    def snapshot_log(self, step, log_path, start):
        with open(log_path, "rb") as f:
            f.seek(start)
            log = f.read()
        self.snapshot(step, log.decode(errors="replace").splitlines())
        return start + len(log)

    async def run(self, steps):
        log_path = os.path.join(WORK, f"run-{self.phase}.log")
        env = dict(os.environ, ESPHOME_PREFDIR=PREFDIR)
        with open(log_path, "w") as log:
            proc = subprocess.Popen([PROGRAM], env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            cli = api.APIClient("127.0.0.1", PORT, None)
            for _ in range(200):
                try:
                    await cli.connect(login=True, log_errors=False)
                    break
                except api.APIConnectionError as e:
                    last_error = e
                    await asyncio.sleep(0.1)
            else:
                raise RuntimeError(f"cannot connect to the host build: {last_error}")
            entities, _ = await cli.list_entities_services()
            for e in entities:
                name = e.name if e.name.startswith(("Nebula", "Test")) else f"Nebula {e.name}"
                self.keys[name] = e.key
            cli.subscribe_states(self.on_state)
            await asyncio.sleep(SETTLE)
            # The logger flushes every line, so the file size marks the
            # start of the next step in the log.
            pos = self.snapshot_log("boot", log_path, 0)
            for step, action in steps:
                await action(self, cli)
                await asyncio.sleep(SETTLE)
                if proc.poll() is not None:
                    raise RuntimeError(f"firmware exited during '{step}'")
                pos = self.snapshot_log(step, log_path, pos)
            await cli.disconnect()
        except BaseException:
            print(f"--- last lines of {log_path} ---", file=sys.stderr)
            lines = open(log_path, errors="replace").read().splitlines()
            print("\n".join(lines[-30:]), file=sys.stderr)
            raise
        finally:
            proc.send_signal(2)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        return log_path


async def click(s, cli):
    cli.button_command(s.entity("Nebula Button Click"))


async def device_button(s, cli, seconds):
    cli.switch_command(s.entity("Test Fake Button"), True)
    await asyncio.sleep(seconds)
    cli.switch_command(s.entity("Test Fake Button"), False)


async def device_click(s, cli):
    await device_button(s, cli, 0.15)


async def device_long_press(s, cli):
    await device_button(s, cli, 1.5)


async def turn_off(s, cli):
    cli.switch_command(s.entity("Nebula Main Switch"), False)


async def turn_off_then_click(s, cli):
    # The click lands during the 1 s fade-out: it must turn the device on
    # again with the same scene, not switch to the next one.
    cli.switch_command(s.entity("Nebula Main Switch"), False)
    await asyncio.sleep(0.2)
    cli.button_command(s.entity("Nebula Button Click"))


def select(option, hold=0.0):
    async def action(s, cli):
        cli.select_command(s.entity("Nebula Scene"), option)
        await asyncio.sleep(hold)

    return action


def laser_toggles(lines):
    """Number of laser on/off switches (0 <-> 1) written to the output."""
    values = []
    for line in lines:
        m = re.search(r"laser_pwm=([\d.]+)", line)
        if m and float(m.group(1)) in (0.0, 1.0):
            v = float(m.group(1))
            if not values or values[-1] != v:
                values.append(v)
    return len(values) - 1


def motor_writes(log_path):
    """Values written to the motor PWM output, in order."""
    return [
        float(m.group(1))
        for m in (re.search(r"motor_pwm=([\d.]+)", line) for line in open(log_path, errors="replace"))
        if m
    ]


def errors_in(log_path):
    plain = (re.sub(r"\x1b\[[0-9;]*m", "", line) for line in open(log_path, errors="replace"))
    return [line.strip() for line in plain if "][E][" in line]


async def main():
    os.makedirs(PREFDIR, exist_ok=True)
    log_a = await Session("A").run(
        [
            ("click turns on", click),
            *[(f"click {i}", click) for i in range(1, 6)],
            ("click wraps around", click),
            ("off then click during fade-out", turn_off_then_click),
            ("off", turn_off),
            ("device click turns on", device_click),
            ("device click", device_click),
            ("device long press turns off", device_long_press),
            ("select party while off", select("Scene - Party", hold=3.0)),
            ("select blue", select("Scene - Blue")),
            ("select party", select("Scene - Party")),
            ("off", turn_off),
        ]
    )
    log_b = await Session("B").run([("click after restart", click), ("off", turn_off)])
    for log in (log_a, log_b):
        failures.extend(f"firmware error: {e}" for e in errors_in(log))
        motor = motor_writes(log)
        # Each session boots with the motor off and ends with it turned off.
        if not motor or motor[0] != 0.0 or motor[-1] != 0.0:
            first, last = (motor[0], motor[-1]) if motor else (None, None)
            failures.append(
                f"{os.path.basename(log)}: motor output is not 0 when off (first {first}, last {last})"
            )

    text = "\n".join(trace) + "\n"
    if UPDATE:
        open(EXPECTED, "w").write(text)
        print(f"updated {EXPECTED}")
    else:
        expected = open(EXPECTED).read().splitlines()
        for i, (want, got) in enumerate(zip(expected, trace)):
            if want != got:
                failures.append(f"step {i}:\n  expected: {want}\n  got:      {got}")
        if len(expected) != len(trace):
            failures.append(f"expected {len(expected)} steps, got {len(trace)}")

    if failures:
        print("\nFAILED:\n" + "\n".join(failures), file=sys.stderr)
        sys.exit(1)
    print(f"\nOK: {len(trace)} steps")


asyncio.run(main())
