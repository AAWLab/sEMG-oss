# AAWLAB-DONGLE Python Readers

Standalone Python examples for the current AAWLAB-DONGLE firmware. These scripts
do not require the unfinished `python/` SDK package to be installed.

## USB Serial

USB serial is the full-fidelity path. The dongle prints human-readable status
logs and mirrors raw binary `EMG2` v2 DATA/BATTERY packets at `115200` baud.

Install the only dependency:

```bash
python -m pip install pyserial
```

Run:

```bash
python read_dongle_serial.py --port /dev/ttyACM0
```

On Windows, the port may look like `COM5`.

The output includes status lines, battery events, and data batch summaries:

```text
15:19:26 STATUS [DONGLE] alive t=140s phone=0 slots=2
15:19:26 STATUS STAT state=paired slots=2/4 ... rx_5s=80 ...
15:19:29 BAT dev=1 3914mV 68% flags=0x06
15:19:30 DATA dev=2 seq=123 n=100 fs=1600Hz units=mV min=-42 max=57
```

Use `--show-samples` to print the full sample array for each batch.

## Bluetooth LE

BLE is the low-bandwidth path for live apps. The dongle advertises as
`AAWLAB-DONGLE` and uses Nordic UART Service (NUS):

```text
service: 6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX notify: 6e400003-b5a3-f393-e0a9-e50e24dcca9e
RX write:  6e400002-b5a3-f393-e0a9-e50e24dcca9e
```

Install the only dependency:

```bash
python -m pip install bleak
```

Run:

```bash
python read_dongle_ble.py --status
```

If multiple dongles are nearby, connect by address:

```bash
python read_dongle_ble.py --address 80:53:E0:B2:42:2A --status
```

BLE notification formats decoded by the example:

- `0x03` envelope: `device_id`, `sequence`, RMS mV, peak mV.
- `0x01` stats: received packets, lost packets, last sequence, BLE drops.
- `0x02` fragmented raw packet: currently used for battery/raw packets.

## Signal Quality Notes

For the cleanest EMG signal, prefer a differential measurement when your
hardware exposes VREF: `signal - VREF`. VREF is the analog front-end reference;
subtracting it removes the large DC offset and much of the slow drift.

Typical EMG post-processing:

- DC removal or high-pass around `10-20 Hz`.
- Notch at local mains frequency: `50 Hz` or `60 Hz`.
- Optional notch harmonics if lighting or power-supply interference is strong.
- Rectification plus a `3-10 Hz` low-pass if you want an activation envelope.

Filtering cannot recover clipped data. Check electrode contact, gain, power, and
raw waveform quality before adding more filters.
