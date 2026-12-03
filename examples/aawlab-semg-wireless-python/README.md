# AAW sEMG Wireless Python Examples

Standalone readers for the current **AAW sEMG Wireless** dongle firmware. No SDK install is
required. Chinese version: [README.zh-CN.md](README.zh-CN.md).

## USB Serial

AAW sEMG Wireless full-rate path: text `STAT` logs plus raw binary `EMG2` v2 DATA/BATTERY packets
at `115200` baud.

```bash
python -m pip install pyserial
python read_dongle_serial.py --port /dev/ttyACM0
```

Windows ports look like `COM5`. Add `--show-samples` to print every sample.

USB output format:

- Text logs: lines such as `[DONGLE] alive ...` and `STAT state=paired ...`.
- Binary packets: raw `EMG2` v2 packets mixed into the same serial stream.
- DATA packet header is 29 bytes, followed by `sample_count` little-endian
  `int16` samples. Current dongle packets normally contain 100 samples at 1600 Hz.
- BATTERY packet is 28 bytes and includes device id, percent, ADC/raw values,
  battery mV, power mode, and power flags.

EMG2 v2 packet layout:

```c
#define EMG2_MAGIC 0x32474d45u  // "EMG2", little-endian
#define EMG2_VERSION 2
#define EMG2_TYPE_DATA 4
#define EMG2_TYPE_BATTERY 5
#define EMG2_TIME_UNSYNCED 0xFFFFFFu

typedef struct __attribute__((packed)) {
    uint32_t magic;
    uint8_t  version;
    uint8_t  type;
    uint8_t  device_id;
    uint8_t  channel_count;
    uint32_t network_id;
    uint32_t sequence;
    uint32_t first_sample_index;
    uint16_t sample_count;
    uint16_t sample_rate_hz;
    uint16_t flags;              // bit0: samples are millivolts
    uint8_t  dongle_time_us[3];  // low 24-bit LE, 0xFFFFFF = unsynced
    int16_t  samples[];          // sample_count * channel_count values
} Emg2DataPacket;

typedef struct __attribute__((packed)) {
    uint32_t magic;
    uint8_t  version;
    uint8_t  type;
    uint8_t  device_id;
    uint8_t  battery_percent;
    uint32_t network_id;
    uint32_t sequence;
    uint32_t uptime_ms;
    uint16_t raw;
    uint16_t adc_mv;
    uint16_t battery_mv;
    uint8_t  power_mode;
    uint8_t  power_flags;
} Emg2BatteryPacket;
```

## Bluetooth LE

AAW sEMG Wireless dongle low-bandwidth live path: the dongle advertises as `AAWLAB-DONGLE` and uses
Nordic UART Service (NUS).

```bash
python -m pip install bleak
python read_dongle_ble.py --status
```

If multiple dongles are nearby:

```bash
python read_dongle_ble.py --address 80:53:E0:B2:42:2A --status
```

BLE notifications decoded here:

- `0x03` envelope: device id, sequence, RMS mV, peak mV.
- `0x01` stats: rx/lost/last sequence/BLE drops.
- `0x02` fragmented raw packet: battery/raw packet.

BLE packet layouts:

- Envelope: `[0x03][devId][seq u32 LE][rms u16 LE][peak u16 LE]` = 10 bytes.
- Stats: `[0x01][devId][rx u32 LE][lost u32 LE][lastSeq u32 LE][bleDrops u32 LE]` = 18 bytes.
- Fragment: `[0x02][fragIndex][fragTotal][payload...]`; join fragments in index order.

Equivalent C-style BLE payload definitions:

```c
typedef struct __attribute__((packed)) {
    uint8_t  type;       // 0x03
    uint8_t  device_id;
    uint32_t sequence;
    uint16_t rms_mv;
    uint16_t peak_mv;
} BleEnvelope;

typedef struct __attribute__((packed)) {
    uint8_t  type;       // 0x01
    uint8_t  device_id;
    uint32_t rx_packets;
    uint32_t lost_packets;
    uint32_t last_sequence;
    uint32_t ble_drops;
} BleStats;

typedef struct __attribute__((packed)) {
    uint8_t type;        // 0x02
    uint8_t frag_index;
    uint8_t frag_total;
    uint8_t payload[];
} BleFragment;
```

NUS UUIDs:

```text
service   6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX notify 6e400003-b5a3-f393-e0a9-e50e24dcca9e
RX write  6e400002-b5a3-f393-e0a9-e50e24dcca9e
```

## Signal Notes

For software cleanup, apply a mains notch at your local power frequency:
`50 Hz` or `60 Hz`.
