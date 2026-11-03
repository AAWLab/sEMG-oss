# EMG Keyboard Bridge

Linux demo bridge for AAW EMG serial packets. It reads fixed-format `EMG2` packets (v1 and v2 headers) from the ESP32 serial port, computes filtered RMS activation, and sends a real keyboard key such as `Space` to the focused window.

This lets EMG control existing games such as Chrome Dino or Flappy Bird without writing a custom game.

## Quick Start

Install one Linux keyboard backend. On X11, `xdotool` is the easiest option and does not need root for the bridge process:

```bash
sudo apt install xdotool
```

On Wayland or when X11 injection is not enough, use `ydotool`:

```bash
sudo apt install ydotool
```

Then run:

```bash
uv run emg-keyboard-bridge --port /dev/ttyUSB0
```

Dry-run mode prints activation but does not press keys:

```bash
uv run emg-keyboard-bridge --port /dev/ttyUSB0 --dry-run
```

List serial ports:

```bash
uv run emg-keyboard-bridge --list-ports
```

## Demo Flow

1. Plug in the ESP32 EMG serial device.
2. Start the bridge.
3. Keep muscle relaxed during the 2 second baseline calibration.
4. Focus the target game/window.
5. Contract muscle to send `Space`.

The serial port cannot be opened by the web monitor and this bridge at the same time.

## Defaults

The defaults are tuned for observed activation around `10-350mV`, mostly near `250mV`:

```text
key: Space
baseline: 2.0s
RMS window: 250ms
notch: 50Hz, Q=30
trigger: 220mV above baseline
release: 120mV above baseline
full scale display: 350mV
cooldown: 250ms
```

Use lower thresholds if it is hard to trigger:

```bash
uv run emg-keyboard-bridge --trigger-mv 160 --release-mv 80
```

Use a different key:

```bash
uv run emg-keyboard-bridge --key up
```

## Keyboard Backends

`--backend auto` prefers `xdotool` on X11, then `ydotool`, then `xdotool`.

`xdotool` is easy on X11 and usually does not require root, but does not work reliably on Wayland.

`ydotool` is more system-level and works better across Linux sessions, but it requires `/dev/uinput` access or a working `ydotoold` daemon. If it fails with `failed to open uinput device`, do not sudo the whole bridge first; either use `xdotool` on X11 or fix `ydotoold`/`uinput` permissions.

For this laptop, X11 was detected, so try:

```bash
sudo apt install xdotool
uv run emg-keyboard-bridge --port /dev/ttyACM0 --backend xdotool
```

## Example Output

```text
Opening /dev/ttyUSB0 at 921600 baud. Keyboard backend: dry-run.
Calibrating rest baseline for 2.0s. Keep muscle relaxed.
ready activation=0.18 activity=64.0mV rms=114.2mV baseline=50.2mV packets=82 samples=4100 drops=0
activation=0.73 rms=306.1mV baseline=50.2mV -> SPACE
```
