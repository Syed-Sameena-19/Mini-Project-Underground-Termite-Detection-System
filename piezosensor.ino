const int PIEZO_PIN = A0;
const int LED_PIN = 13;
const int THRESHOLD = 25;                 // LED trigger level
const int GAIN = 4;                       // raise for faint vibrations
const unsigned long SAMPLE_US = 125;      // 8000 samples per second

int baseline = 0;
unsigned long ledOffTime = 0;
unsigned long nextSample = 0;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);

  ADCSRA = (ADCSRA & 0xF8) | 0x04;        // faster ADC

  // Measure quiet baseline (keep sensor still)
  long sum = 0;
  for (int i = 0; i < 200; i++) {
    sum += analogRead(PIEZO_PIN);
    delay(2);
  }
  baseline = sum / 200;
  nextSample = micros();
}

void loop() {
  if ((long)(micros() - nextSample) >= 0) {
    nextSample += SAMPLE_US;

    int signedVib = analogRead(PIEZO_PIN) - baseline;

    // One byte per sample, centered at 128
    Serial.write((byte)constrain(128 + signedVib * GAIN, 0, 255));

    if (abs(signedVib) > THRESHOLD) {
      digitalWrite(LED_PIN, HIGH);
      ledOffTime = millis() + 100;
    }
  }
  if (millis() > ledOffTime) digitalWrite(LED_PIN, LOW);
}