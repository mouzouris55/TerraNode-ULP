# TerraNode-ULP

**Ultra-Low-Power Environmental & Seismic Event Monitoring Node (STM32U575 + Semtech SX1262)**

TerraNode-ULP V1 is a battery-powered outdoor monitoring node built around four focused, thoroughly documented components:

- **MCU:** **STM32U575** (Arm® Cortex®-M33, internal SMPS, Stop 2 ultra-low-power mode, FPU + CMSIS-DSP)
- **Radio:** **Semtech SX1262** (LoRa 868 MHz EU ISM, DC-DC, 600 nA warm sleep, 4.6 mA RX)
- **Seismic / Vibration Sensor:** **ST LIS3DH** (4-wire SPI + hardware `INT1`/`INT2` interrupts + 32-level `Stream-to-FIFO`)
- **Environmental Sensor:** **Bosch BME280** (Temperature, Relative Humidity, Atmospheric Pressure on isolated I²C)

> **Design principle:** Start clean, verify every datasheet detail, measure real power on the **Nordic PPK2**, and validate seismic detection rigorously before adding complexity.

---

## Engineering Documentation & Simulations

| Document | Contents |
|---|---|
| [`docs/architecture/system_architecture.md`](docs/architecture/system_architecture.md) | Block diagram, NUCLEO-U575ZI-Q pinout, 3.3 V power states, SX1262 EU868 config, binary telemetry packet |
| [`docs/architecture/seismic_architecture.md`](docs/architecture/seismic_architecture.md) | Deep dive into earthquake physics, LIS3DH datasheet pitfalls, exact register sequences, Cortex-M33 DSP classifier & 500-trial simulation results |
| [`docs/architecture/time_sync_architecture.md`](docs/architecture/time_sync_architecture.md) | Gateway RX1-window time sync, LoRa air-time compensation, and STM32U575 `RTC_CALR` drift calibration |
| [`docs/design_decisions.md`](docs/design_decisions.md) | Concise Architecture Decision Records (`ADR-001` to `ADR-005`) |
| [`docs/datasheets/DATASHEET_INDEX.md`](docs/datasheets/DATASHEET_INDEX.md) | Index of official PDFs (`STM32U575`, `NUCLEO-U575ZI-Q`, `SX1262`, `LIS3DH`+`AN3308`, `BME280`) and silicon errata checklist |
| [`measurements/simulations/power/theoretical_power_budget.md`](measurements/simulations/power/theoretical_power_budget.md) | Detailed datasheet power budget, interval & SF sweeps, battery autonomy range ([`power_budget_calc.py`](measurements/simulations/power/power_budget_calc.py)) |
| [`measurements/simulations/seismic/seismic_detector_sim.py`](measurements/simulations/seismic/seismic_detector_sim.py) | Physics-based LIS3DH + Cortex-M33 seismic detection simulator (10 scenarios, 500 Monte Carlo trials) |
| [`docs/development_log.md`](docs/development_log.md) | Chronological engineering log |

---

## V1 System Overview

```text
                    ┌───────────────────────────────────┐
                    │           TerraNode V1            │
                    │                                   │
                    │   STM32U575 (Cortex-M33 + SMPS)   │
                    │      Stop 2 · LSE RTC · DSP       │
                    │     ┌──────────┼──────────┐       │
                    │     │          │          │       │
                    │   SPI3        I2C2       SPI1     │
                    │ (+INT1/2)  (Isolated)  (+DIO1/    │
                    │     │          │         BUSY)    │
                    │  LIS3DH     BME280      SX1262    │
                    │ (On-PCB    (External    LoRa      │
                    │  Seismic)   Env Pod)   868 MHz    │
                    │     └──────────┼──────────┘       │
                    │                │                  │
                    │       Single 3.3 V ULP Rail       │
                    │                │                  │
                    │          1S2P Li-Ion              │
                    └───────────────────────────────────┘
```

### How V1 Works
1. **Armed Sleep (`Stop 2`, ~19–22 µA theoretical baseline):**
   - `STM32U575` sleeps in **Stop 2** (SMPS + 32.768 kHz LSE RTC), `SX1262` in **Warm Sleep** (600 nA), `BME280` in **Sleep** (0.1 µA).
   - `LIS3DH` stays awake at **50 Hz Normal Mode (11 µA)** with its internal **0.5 Hz High-Pass Filter** cancelling gravity/tilt and **`Stream-to-FIFO`** buffering 0.60 s of pre-trigger history.
2. **Periodic Environmental Wake (RTC Timer):**
   - MCU wakes in **~20 µs** at **MSIS 16 MHz (Range 4, ~312 µA)** without locking the 160 MHz PLL.
   - Reads `BME280` in **Forced Mode** (~8 ms) + MOSFET-gated `VBAT`, transmits a compact binary packet via `SX1262` (+14 dBm PA Optimal Settings: **45 mA**), and returns to Stop 2.
3. **Seismic Event Wake (`LIS3DH INT1` → `EXTI14`):**
   - On motion > 16 mg, MCU wakes in ~20 µs, drains the 32 pre-trigger FIFO samples over `SPI3`, switches `LIS3DH` to **200 Hz 12-bit High-Resolution Bypass (38 µA)**, and runs local **Cortex-M33 DSP** (0.7–12 Hz Butterworth bandpass, Frozen-LTA STA/LTA, 512-pt RFFT, duration, Crest Factor, Pseudo-Arias Intensity).
   - Rejects knocks, door slams, footsteps, wind sway, and passing vehicles locally; sends a priority LoRa alert only for verified seismic events.

---

## Development Roadmap

- **Phase 1 — Architecture & Seismic Design *(Done)*:** STM32U575 + SX1262 architecture, official datasheets & errata review, LIS3DH interrupt/FIFO design, 500-trial seismic DSP simulation.
- **Phase 2 — Bench Bring-Up (STM32CubeIDE):** Modular C drivers for `LIS3DH` (SPI3 + `EXTI14` + Stream-to-FIFO), `SX1262` (SPI1 P2P 868 MHz), `BME280` (I2C2 Forced Mode), Stop 2 state machine, and CMSIS-DSP seismic classifier.
- **Phase 3 — Bench Measurements (PPK2):** Per-state current profiling on **NUCLEO-U575ZI-Q (`JP5`)**, LIS3DH real noise floor & vibration capture calibration, LoRa range/PER tests.
- **Phase 4 — Custom KiCad PCB:** `STM32U575RIT6Q/CIT6Q`, SX1262 50 Ω RF layout, rigid seismic mounting, external I²C pod connector.
- **Phase 5 — Enclosure & Field Validation:** Weatherproof enclosure, rigid ground/baseplate coupling, multi-week outdoor stability & false-alarm testing.

### Future V2 Directions (Not in V1)
Anemometer (`LPTIM1`), tipping-bucket rain gauge (`LPTIM3`), wind vane, optical particle sensing, lower-noise seismic MEMS upgrade (`LIS2DW12` / `ADXL355`), and solar charging.

---

**Platform:** STM32U575 (Cortex-M33) · Semtech SX1262 (868 MHz) · LIS3DH (SPI + Interrupts) · BME280 (I²C) · C / STM32CubeIDE · KiCad
