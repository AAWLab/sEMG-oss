// AAW sEMG Flex ESP32 Web Serial Monitor example.
//
// Wiring:
//   sEMG Flex OUT -> ESP32 GPIO34
//   sEMG Flex GND -> ESP32 GND
//   sEMG Flex VCC -> ESP32 5V or other specified module supply
//
// Open the AAW console serial monitor at 921600 baud.

#ifndef SEMG_FLEX_ADC_PIN
#define SEMG_FLEX_ADC_PIN 34
#endif

#ifndef SEMG_FLEX_SAMPLE_RATE_HZ
#define SEMG_FLEX_SAMPLE_RATE_HZ 1000
#endif

#define SEMG_FLEX_BATCH_SAMPLES 50

static const uint32_t EMG_PACKET_MAGIC = 0x32474d45; // "EMG2" little-endian.
static const uint8_t EMG_PACKET_VERSION = 2;
static const uint8_t EMG_PACKET_DATA = 4;
static const uint8_t EMG_CHANNEL_COUNT = 1;
static const uint16_t EMG_DATA_FLAG_SAMPLE_MILLIVOLTS = 1 << 0;
static const uint32_t EMG_PACKET_UNSYNCED_DONGLE_US = 0xFFFFFF;

struct __attribute__((packed)) EmgDataPacket {
  uint32_t magic;
  uint8_t version;
  uint8_t type;
  uint8_t deviceId;
  uint8_t channelCount;
  uint32_t networkId;
  uint32_t sequence;
  uint32_t firstSampleIndex;
  uint16_t sampleCount;
  uint16_t sampleRateHz;
  uint16_t flags;
  uint8_t dongleUs[3];
  int16_t samples[SEMG_FLEX_BATCH_SAMPLES * EMG_CHANNEL_COUNT];
};

static uint32_t sequenceNumber = 0;
static uint32_t sampleIndex = 0;
static int16_t samples[SEMG_FLEX_BATCH_SAMPLES];
static uint8_t batchIndex = 0;
static uint32_t nextSampleAtUs = 0;

static int16_t readAdcMillivolts() {
  uint32_t mv = analogReadMilliVolts(SEMG_FLEX_ADC_PIN);
  if (mv > INT16_MAX) mv = INT16_MAX;
  return static_cast<int16_t>(mv);
}

static void sendBatch() {
  if (batchIndex == 0) return;

  EmgDataPacket packet = {
    EMG_PACKET_MAGIC,
    EMG_PACKET_VERSION,
    EMG_PACKET_DATA,
    1,
    EMG_CHANNEL_COUNT,
    1,
    sequenceNumber++,
    sampleIndex - batchIndex,
    batchIndex,
    SEMG_FLEX_SAMPLE_RATE_HZ,
    EMG_DATA_FLAG_SAMPLE_MILLIVOLTS,
    {
      static_cast<uint8_t>(EMG_PACKET_UNSYNCED_DONGLE_US & 0xFF),
      static_cast<uint8_t>((EMG_PACKET_UNSYNCED_DONGLE_US >> 8) & 0xFF),
      static_cast<uint8_t>((EMG_PACKET_UNSYNCED_DONGLE_US >> 16) & 0xFF),
    },
    {0},
  };

  memcpy(packet.samples, samples, batchIndex * sizeof(int16_t));
  size_t headerLen = sizeof(packet) - sizeof(packet.samples);
  Serial.write(reinterpret_cast<const uint8_t*>(&packet), headerLen + batchIndex * sizeof(int16_t));
  batchIndex = 0;
}

void setup() {
  Serial.begin(921600);
  delay(300);

  analogReadResolution(12);
  analogSetPinAttenuation(SEMG_FLEX_ADC_PIN, ADC_11db);
  nextSampleAtUs = micros();

  Serial.printf("AAW sEMG Flex ESP32 EMG2 v2 demo adc=GPIO%d fs=%d\n", SEMG_FLEX_ADC_PIN, SEMG_FLEX_SAMPLE_RATE_HZ);
}

void loop() {
  uint32_t now = micros();
  if (static_cast<int32_t>(now - nextSampleAtUs) < 0) return;

  nextSampleAtUs += 1000000UL / SEMG_FLEX_SAMPLE_RATE_HZ;
  samples[batchIndex++] = readAdcMillivolts();
  sampleIndex++;

  if (batchIndex >= SEMG_FLEX_BATCH_SAMPLES) sendBatch();
}
