# AAW sEMG Wireless Python 示例

当前 **AAW sEMG Wireless** dongle 固件的独立读取示例，不需要安装未完成的 Python SDK。

## USB 串口

AAW sEMG Wireless 全量数据通道：`115200` 波特率，里面混有文本 `STAT` 日志和二进制
`EMG2` v2 DATA/BATTERY 包。

```bash
python -m pip install pyserial
python read_dongle_serial.py --port /dev/ttyACM0
```

Windows 串口通常类似 `COM5`。加 `--show-samples` 可以打印每个 batch 的完整采样数组。

USB 输出格式：

- 文本日志：例如 `[DONGLE] alive ...` 和 `STAT state=paired ...`。
- 二进制包：同一个串口流里混有 raw `EMG2` v2 packet。
- DATA 包：29 字节 header，后面是 `sample_count` 个小端 `int16` 采样。当前 dongle
  通常每包 100 点，采样率 1600 Hz。
- BATTERY 包：28 字节，包含设备 id、电量百分比、ADC/raw、电池 mV、power mode、flags。

EMG2 v2 packet 结构：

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

## 蓝牙 BLE

AAW sEMG Wireless dongle 低带宽实时通道：dongle 广播名是 `AAWLAB-DONGLE`，使用 Nordic UART Service (NUS)。

```bash
python -m pip install bleak
python read_dongle_ble.py --status
```

如果附近有多个 dongle，用地址连接：

```bash
python read_dongle_ble.py --address 80:53:E0:B2:42:2A --status
```

示例会解析这些 BLE 通知：

- `0x03` envelope：设备 id、序号、RMS mV、peak mV。
- `0x01` stats：接收包数、丢包数、最后序号、BLE drops。
- `0x02` 分片 raw packet：电池/原始包。

BLE 数据格式：

- Envelope：`[0x03][devId][seq u32 LE][rms u16 LE][peak u16 LE]`，共 10 字节。
- Stats：`[0x01][devId][rx u32 LE][lost u32 LE][lastSeq u32 LE][bleDrops u32 LE]`，共 18 字节。
- Fragment：`[0x02][fragIndex][fragTotal][payload...]`，按 `fragIndex` 顺序拼起来。

对应的 C 风格 BLE payload 定义：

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

NUS UUID：

```text
service   6e400001-b5a3-f393-e0a9-e50e24dcca9e
TX notify 6e400003-b5a3-f393-e0a9-e50e24dcca9e
RX write  6e400002-b5a3-f393-e0a9-e50e24dcca9e
```

## 信号建议

软件端建议按当地电网频率做 notch：`50 Hz` 或 `60 Hz`。
