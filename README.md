# AAW sEMG OSS

Beginner-friendly open-source examples and Python tools for reading AAW Lab surface EMG module output.

This repository is for education, research prototyping, electronics development, and non-diagnostic experiments. It is not a medical device project.

## What Is Included

- Basic Arduino analog-read example for Teleplot.
- Basic ESP32 analog-read example for Teleplot.
- Python SDK and CLI for AAW sEMG Wireless USB serial and BLE dongle streams.
- Minimal Web Serial decoder for binary `EMG2` packets.
- Wiring, electrode placement, protocol, and safety notes.
- Simple text and binary serial output examples that are easy to inspect and modify.
- 3D model archives for the sEMG flex and wireless hardware.

## Examples

| Example | Board | Output | Best for |
| --- | --- | --- | --- |
| [`arduino-analog-teleplot`](examples/arduino-analog-teleplot/) | Arduino Uno/Nano/Mega compatible boards | `>emg:512` | First analog-output test |
| [`esp32-analog-teleplot`](examples/esp32-analog-teleplot/) | ESP32 development boards | `>emg:2048` and `>emg_v:1.650` | Quick ESP32 validation |
| [`esp32-emg2-serial-monitor`](examples/esp32-emg2-serial-monitor/) | ESP32 development boards | Binary `EMG2` v2 packets | AAW web serial monitor |
| [`stm32f103-emg`](examples/stm32f103-emg/) | STM32F103 boards | Teleplot text or binary `EMG2` packets | Minimal STM32 ADC + DMA example |
| [`decoder-web`](examples/decoder-web/) | Browser with Web Serial | Decoded `EMG2` v2 packets | Reference decoder |
| [`aawlab-semg-wireless-python`](examples/aawlab-semg-wireless-python/) | Python on desktop/laptop | USB serial or BLE NUS | AAW sEMG Wireless dongle readers |
| [`aawlab-semg-core-ble-direct`](examples/aawlab-semg-core-ble-direct/) | Web Bluetooth or Python BLE | BLE Direct RAW/IMU/STATUS packets | AAW sEMG Core direct integration |
| [`emg-keyboard-bridge`](examples/emg-keyboard-bridge/) | Linux desktop + ESP32 serial | Keyboard key such as `Space` | EMG-controlled games and accessibility |

## Play Chrome Dino with EMG

The [`emg-keyboard-bridge`](examples/emg-keyboard-bridge/) example turns a muscle
contraction into a real keyboard key, so it can control existing games without
writing a custom game. Chrome's offline Dino runner is a quick end-to-end demo:
contract your muscle to jump.

Requirements: Linux, Python 3.12+, [`uv`](https://docs.astral.sh/uv/), an AAW EMG
board streaming `EMG2` packets over USB serial, and either `xdotool` (X11) or
`ydotool` (Wayland):

```bash
sudo apt install xdotool   # X11, easiest
# or
sudo apt install ydotool   # Wayland or system-level input injection
```

Steps:

```bash
git clone https://github.com/AAWLab/sEMG-oss.git
cd sEMG-oss/examples/emg-keyboard-bridge

# 1. Find your serial port. ESP32 boards usually show up as /dev/ttyUSB0 or /dev/ttyACM0.
uv run emg-keyboard-bridge --list-ports

# 2. Start the bridge. It sends Space when the muscle activates.
uv run emg-keyboard-bridge --port /dev/ttyUSB0 --key space
```

3. Keep the muscle relaxed during the 2 second baseline calibration.
4. Open Chrome and go to `chrome://dino` (or disconnect the network).
5. Click the game window to focus it, then contract the muscle to jump. Press
   `Space` on the keyboard to start or restart the run.

If triggering is too hard or too easy, adjust the thresholds. Lower values make
it more sensitive:

```bash
uv run emg-keyboard-bridge --port /dev/ttyUSB0 --key space --trigger-mv 160 --release-mv 80
```

Use `--dry-run` first to watch activation values without sending keys:

```bash
uv run emg-keyboard-bridge --port /dev/ttyUSB0 --dry-run
```

Notes:

- Only one program can open the serial port at a time. Close the AAW web serial
  monitor before starting the bridge.
- On X11, `xdotool` usually works without root. On Wayland, `ydotool` needs access
  to `/dev/uinput` or a running `ydotoold` daemon.
- The backend sends the key to the focused window. Focus the game before testing.
- Use a battery-powered or otherwise isolated sensor supply for human-connected
  experiments.

## Python SDK

The Python SDK lives in [`python/`](python/):

```python
from aawlab_emg import WirelessReader

with WirelessReader("/dev/tty.usbmodemXXX") as reader:
    for event in reader:
        if event.type == "batch":
            print(event.device_id, event.sample_rate_hz, event.samples)
```

CLI examples:

```bash
aaw-emg list
aaw-emg stream --port /dev/tty.usbmodemXXX
aaw-emg record --port /dev/tty.usbmodemXXX --duration 30 --csv trial.csv
```

See [`docs/python-sdk.md`](docs/python-sdk.md).

## Integration Paths

You can integrate AAW sEMG products at several levels:

- Analog output: read `OUT` with your own ADC using the Arduino, ESP32, or STM32 examples.
- `EMG2` serial packets: stream binary packets from your MCU and decode them in a browser or Python.
- AAW sEMG Wireless USB serial / BLE dongle: use the standalone Python examples.
- AAW sEMG Core BLE Direct: connect from Web Bluetooth and decode RAW/IMU/STATUS packets.

## AAW sEMG Wireless Notes

The AAW sEMG Wireless dongle exposes data in two ways:

- USB serial at `115200` baud: mixed human-readable `STAT` logs plus raw binary
  `EMG2` v2 DATA/BATTERY packets. This is the AAW sEMG Wireless full-rate
  capture path.
- Bluetooth LE NUS (`AAWLAB-DONGLE`): compact envelope notifications containing
  `device_id`, `sequence`, RMS mV, and peak mV, plus stats and battery updates.
  This is the AAW sEMG Wireless dongle low-bandwidth live path for dashboards
  and mobile apps.

See [`examples/aawlab-semg-wireless-python/`](examples/aawlab-semg-wireless-python/) for
standalone Python readers. These examples do not require the unfinished Python
SDK package to be installed.

For the cleanest EMG signal, measure the muscle output as `signal - VREF` rather
than using `signal` alone. VREF is the module's mid-supply reference; subtracting
it removes slow common-mode drift and makes the waveform centered around zero.
Keep the sensor and ADC battery-powered or otherwise isolated for human-connected
experiments.

Typical post-processing for raw EMG includes:

- DC removal or high-pass filtering around `10-20 Hz`.
- A mains notch at `50 Hz` or `60 Hz` depending on your country. Use `50 Hz` in
  most of Europe/Asia, `60 Hz` in North America and some other regions.
- Full-wave rectification and a low-pass envelope (`3-10 Hz`) when you want
  muscle activation intensity rather than the raw waveform.
- Optional additional notch harmonics (`100/150 Hz` or `120/180 Hz`) if your lab
  environment has strong lighting or power-supply interference.

Start by checking the raw waveform first. If it is clipping, has a large sawtooth,
or changes when a LED dimmer/power adapter moves, fix the analog setup before
adding more software filters.

## Quick Start

1. Connect the sEMG module output to an ADC-capable pin.
2. Power the module from a safe isolated supply. Battery power is recommended for first tests.
3. Upload one of the example sketches.
4. Open Teleplot for the analog Teleplot examples, or a Web Serial decoder for the `EMG2` example.
5. Relax your hand, then make a fist. The waveform should change with muscle contraction.

Read [`docs/quick-start.md`](docs/quick-start.md) before testing.

## Teleplot Format

The analog Teleplot examples print one sample per line:

```text
>emg:512
```

ESP32 example also prints an estimated voltage:

```text
>emg_v:1.650
```

See [`docs/teleplot.md`](docs/teleplot.md).

## 3D Models

The [`models/`](models/) directory contains zipped OBJ model assets:

- `sEMG-flex-v005.zip` includes `bottom.obj` and its material file.
- `sEMG-wireless-v0.1.4.zip` includes `top-board.obj` and its material file.

Unzip the archives before importing the OBJ files into CAD, 3D viewing, or rendering tools.

## Safety

AAW Lab sEMG modules and examples are for education, research prototyping, electronics development, and non-diagnostic experiments only.

Do not use them for medical diagnosis, treatment, vital-sign monitoring, or safety-critical control. Do not connect human-connected experiments to mains-referenced equipment.

Read [`docs/safety.md`](docs/safety.md).

## License

Code examples are released under the MIT License. Documentation is released under CC BY-NC-SA 4.0. See [`LICENSE`](LICENSE).
