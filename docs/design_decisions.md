# TerraNode-ULP V1 — Architecture Decision Records (ADRs)

Concise engineering rationale for the **STM32U575 + SX1262 + LIS3DH + BME280** V1 design.

---

## ADR-001: STM32U575 (Cortex-M33) Replaces ESP32-C6
- **Decision:** Move from ESP32-C6 to **STM32U575** (prototyping on **NUCLEO-U575ZI-Q**, custom PCB on `STM32U575RIT6Q/CIT6Q`).
- **Why:** Stop 2 + LSE RTC draws **4.3–8.2 µA** with **~20 µs wake-up** and full RAM retention (no cold reboot like ESP32 deep sleep), Run mode draws **19.5 µA/MHz** on internal SMPS, Cortex-M33 FPU+DSP handles local seismic FFT cleanly, no unused 2.4 GHz radio silicon, and direct continuity with our STM32CubeIDE + PPK2 workflow.

## ADR-002: Semtech SX1262 (868 MHz) for LoRa Telemetry
- **Decision:** Use **SX1262** with internal DC-DC enabled and EU868 +14 dBm PA Optimal Settings (`Table 13-21`).
- **Why:** Cuts LoRa RX to **4.6 mA** (vs ~11 mA on SX1276), Warm Sleep to **600 nA**, and +14 dBm TX from **90 mA → 45 mA**. Requires `BUSY` pin polling and Section 15 errata workarounds.

## ADR-003: Isolated Buses — `SPI1` (SX1262), `SPI3` (LIS3DH), `I2C2` (BME280)
- **Decision:** Never share the external environmental I²C bus with the internal seismic accelerometer or radio.
- **Why:** `SPI3` drains the LIS3DH FIFO ~25× faster than I²C with zero pull-up resistors, and isolating `BME280` on `I2C2` (`PF0/PF1`) ensures an outdoor cable fault/moisture cannot lock up seismic detection or LoRa.

## ADR-004: Two-Stage LIS3DH Seismic Sensing (Stream-to-FIFO Sleep → 12-Bit Bypass Capture)
- **Decision:** Keep `LIS3DH` in **50 Hz Normal Mode (`BW = 25 Hz`, 11 µA)** with **0.5 Hz HPF** + latched **`INT1`** (`16 mg`, `INT1_DURATION = 0`) + **`Stream-to-FIFO`** during Stop 2. On wake, drain the 32 pre-trigger samples (0.64 s) and switch to **200 Hz 12-bit HR Bypass (`BW = 22.2 Hz`, 38 µA)** for Cortex-M33 DSP verification.
- **Why:** Solves two LIS3DH datasheet limits — (1) FIFO is 10-bit only, and (2) HR mode has `BW = ODR/9` — while preserving the P-wave onset during wake-up and rejecting non-seismic vibrations locally before using LoRa TX energy.

## ADR-005: Focused V1 Sensor Scope (`LIS3DH` + `BME280`)
- **Decision:** Keep V1 strictly focused on **LIS3DH** (seismic/vibration) + **BME280** (temp/humidity/pressure) + **VBAT** monitoring on a single clean **3.3 V** rail.
- **Why:** Validates the hardest engineering problems first (ultra-low-power Stop 2, interrupt-driven seismic detection, SX1262 LoRa reliability, PPK2 power profiling) without 5 V boost converters or mechanical weather-station complexity. Anemometer, rain gauge, dust sensing, and lower-noise seismic upgrades (`LIS2DW12` / `ADXL355`) are deferred cleanly to V2.
