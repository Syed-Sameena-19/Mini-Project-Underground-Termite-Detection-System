# Underground Termite Detection System

A low-cost vibration-monitoring prototype that listens for faint mechanical activity in soil or wood. A **piezoelectric disc** senses vibration, an **Arduino Uno** samples it at 8 kHz, and a **Python application** filters the noise, plays the sound live, plots the waveform and FFT spectrum, and logs events.

> This system flags vibration anomalies. It does not identify termites by itself, and any detection must be validated against real termite recordings.

## How it works

```
Piezo disc -> Arduino Uno (8 kHz sampling, baseline removal) -> USB serial -> Python
          -> band-pass (100-2000 Hz) + 50/100/150 Hz notch + noise gate
          -> live audio, waveform, FFT, CSV event log, WAV recordings
```

## Hardware

Piezo disc, Arduino Uno, 1 MΩ resistor (across the piezo), 10 kΩ resistor (in series), and an LED on pin 13.

Wiring: piezo (+) through the 10 kΩ resistor to **A0**, piezo (−) to **GND**, 1 MΩ between **A0 and GND**.

## Run it

1. Upload `firmware/piezosensor/piezosensor.ino` to the Arduino, then close the Serial Monitor.
2. Install the libraries: `pip install pyserial sounddevice numpy scipy matplotlib`
3. Set `PORT` in `software/piezo_audio_final.py`, then run: `python software/piezo_audio_final.py`

Keep the sensor still for the first 2 seconds, then tap the surface. Keys: **Up/Down** volume, **H** filter on/off, **S** save snapshot. Closing the window saves the raw and filtered WAV files, the graph image and the events CSV.

## Limitations and future work

Sensitivity to very faint signals is limited because there is no amplifier. Future work includes an op-amp pre-amplifier stage, standalone field logging, and machine-learning classification.

## Team

Spoorthi Nesarkar, Syed Sameena, Tarani Shreya S
Guide: Prof. Dr. Eisha Akanksha, Dept. of ECE, CMR Institute of Technology, Bengaluru
