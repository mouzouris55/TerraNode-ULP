# TerraNode-ULP

**Ultra-Low-Power Environmental & Seismic Event Monitoring Node**

TerraNode-ULP is an embedded outdoor monitoring platform built around an ultra-low-power **STM32U575 (Arm® Cortex®-M33)** microcontroller, **Semtech SX1262** 868 MHz LoRa telemetry, isolated environmental sensing, and interrupt-driven seismic event detection.

The V1 design is intentionally focused on a disciplined, validated sensor set rather than maximizing component count. The project is developed as a complete engineering system: requirements, datasheet verification, bench power profiling (PPK2), modular STM32 firmware, custom PCB, mechanical integration, and field validation.

> **Design principle:** measured behaviour and documented test results take priority over theoretical or marketing claims.

---

## Documentation Map (Phase 1 Engineering Package)

- **System Architecture & Pinout:** [`hardware/architecture/system_architecture.md`](hardware/architecture/system_architecture.md)
- **Seismic Detection Deep Dive:** [`docs/seismic_architecture.md`](docs/seismic_architecture.md)
- **Architecture Decision Records (ADRs):** [`docs/design_decisions.md`](docs/design_decisions.md)
- **Official Datasheets & Silicon Errata Index:** [`hardware/datasheets/DATASHEET_INDEX.md`](hardware/datasheets/DATASHEET_INDEX.md)
- **Development Log:** [`docs/development_log.md`](docs/development_log.md)
- **Seismic Detection Simulator (500-Trial Benchmark):** [`tests/seismic_sim/seismic_detector_sim.py`](tests/seismic_sim/seismic_detector_sim.py)

---

## V1 Objective

The first TerraNode version is a battery-powered outdoor field node with a design target of long autonomous operation.

The current design target is approximately **12–18 months of operation from a ~6000–6500 mAh 1S2P 18650 battery pack**. This is a design target, not a validated runtime claim. The actual energy budget will be derived from measured sleep, sensor, processing, and LoRa current profiles on the **Nordic Power Profiler Kit II (PPK2)**.

V1 focuses on:

- Temperature, relative humidity, and atmospheric pressure (**BME280**, modular I²C for **SHTC3** comparison)
- Ultra-low-power interrupt-driven vibration / seismic event detection (**LIS3DH** over SPI + `INT1`/`INT2` + **Cortex-M33 DSP**)
- Long-range **LoRa 868 MHz** telemetry (**Semtech SX1262**, ETSI EN 300 220 compliant)
- Hardware background pulse counting in Stop 2 (**`LPTIM1`** anemometer wind speed, **`LPTIM3`** tipping-bucket rain gauge)
- Power-gated wind direction ADC and battery voltage monitoring
- Optional gated optical smoke/particle module (**GP2Y1010AU0F**, isolated 5 V pulse rail)
- Outdoor mechanical integration (rigid seismic baseplate + decoupled Stevenson-screen environmental pod)
- Measurement-based power, seismic, and RF validation

---

## System Architecture

```text
                    ┌───────────────────────────────────┐
                    │           TerraNode V1            │
                    │                                   │
                    │   STM32U575 (Cortex-M33 + SMPS)   │
                    │    Stop 2 · LSE RTC · LPTIM1/3    │
                    │         FPU + CMSIS-DSP           │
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
                    │      Power Management (3.3 V)     │
                    │                │                  │
                    │          1S2P Li-Ion              │
                    └───────────────────────────────────┘
```

Key architectural properties (detailed in [`docs/design_decisions.md`](docs/design_decisions.md)):

- **Zero Unused RF Domains:** Unlike Wi-Fi/BLE SoCs, the STM32U575 carries no idle 2.4 GHz radio; **SX1262 (868 MHz)** is the sole wireless interface.
- **Deterministic Stop 2 Operation:** STM32U575 achieves **4.30 µA typ** in Stop 2 with LSE RTC and SRAM2 retention (`DS13737`) and wakes in **~20 µs** with full RAM and peripheral state intact (no cold reboot on every wake-up).
- **Fault-Isolated Buses:** `SPI1` (SX1262), `SPI3` (LIS3DH, Stop 2 LPBAM-capable), and `I2C2` (external environmental pod) are physically separated so outdoor cable faults or moisture on the environmental pod cannot hang the seismic sensor or radio.

---

## Sensor & Radio Set — V1

### LIS3DH (Seismic / Vibration Event Sensor — SPI3 + `INT1`/`INT2`)

The LIS3DH is the V1 ultra-low-power 3-axis MEMS accelerometer (`220 µg/√Hz`, ±2 g FS).

Primary functions (full analysis in [`docs/seismic_architecture.md`](docs/seismic_architecture.md)):

- **Armed Sleep (MCU in Stop 2):** Runs at **50 Hz Normal Mode (`BW = 25 Hz`, 11 µA)** with internal **0.5 Hz High-Pass Filter** (auto-removes 1 g gravity and arbitrary tilt via `REFERENCE` dummy read), latched **`INT1`** (`16 mg` threshold, `INT1_DURATION = 0`), and **32-level `Stream-to-FIFO`** capturing **0.60 s of pre-trigger waveform** automatically.
- **Active Verification (MCU woken in ~20 µs):** Drains the 32 pre-trigger samples over 8 MHz SPI3, then switches to **Bypass + 200 Hz High-Resolution 12-bit (`1 mg/LSB`, `BW = 22.2 Hz`, 38 µA)** — avoiding the LIS3DH's 10-bit FIFO truncation trap (`DS Sec 3.6`) — for local Cortex-M33 DSP verification.
- **Honest Physical Envelope:** The LIS3DH is **not claimed as a scientific seismograph**. Because of its `220 µg/√Hz` noise floor and `16 mg/LSB` hardware `INT1_THS` quantization, V1 reliably targets felt earthquakes from **~MMI IV–V (~30 mg PGA) upward**, while rejecting knocks, door slams, footsteps, wind pole sway, and heavy traffic locally before transmitting over LoRa.
- **Evaluated Upgrade Candidates:** Datasheets for **LIS2DW12** (90 µg/√Hz), **ADXL362** (1 mg/LSB wake threshold, 512-sample FIFO), and **ADXL355** (22.5 µg/√Hz, 20-bit seismic-grade) are benchmarked in [`docs/seismic_architecture.md`](docs/seismic_architecture.md).

### BME280 (Environmental — Isolated `I2C2`)

Measures temperature, relative humidity, and atmospheric pressure in **Forced Mode** (~8 ms active conversion, automatically returns to **0.1 µA** sleep).

The `I2C2` environmental driver layer is kept modular so **SHTC3** (already profiled on STM32U575 in `STM32-POWER-PROFILING` for tighter ±0.2 °C / ±2 %RH accuracy) can be compared or paired cleanly.

### Semtech SX1262 (LoRa 868 MHz — `SPI1`)

- Internal **DC-DC converter** enabled (**4.6 mA** LoRa 125 kHz RX vs ~10–12 mA on legacy SX1276).
- **Warm Sleep** retains configuration at **600 nA typ**.
- EU868 **+14 dBm** operation uses Semtech `Table 13-21` **PA Optimal Settings** (`paDutyCycle = 0x02, hpMax = 0x02`), cutting TX current from **90 mA → 45 mA** (capable of up to +22 dBm / 118 mA where permitted).
- Driver enforces strict `BUSY` pin handshaking, 863–870 MHz image calibration, and all four silicon errata workarounds (`DS Rev 2.2 Section 15`).

### Wind Speed & Rain Gauge (`LPTIM1` & `LPTIM3` in Stop 2)

- **Anemometer (`LPTIM1_IN1` on `PC0`)** and **Tipping-Bucket Rain Gauge (`LPTIM3_IN1` on `PF3`)** are counted asynchronously in hardware while the STM32U575 remains in **Stop 2** (SmartRun Domain), requiring zero CPU wake-ups per reed-switch pulse.
- **Wind Direction Vane (`ADC1_IN6`)** and **Battery Voltage (`ADC1_IN8`)** are MOSFET power-gated and sampled only during scheduled wakes to eliminate continuous divider leakage.

### GP2Y1010AU0F (Optional Optical Smoke/Particle Module)

Retained as an optional, load-switched 5 V expansion module (0.32 ms IRED pulse, sampled at 0.28 ms, 0 nA when gated off) rather than a heater-based MOX gas sensor. Not treated as a standalone fire/toxicity detector; event classification belongs in the gateway/backend.

---

## Low-Power Firmware Architecture

Firmware is developed in **C (STM32CubeIDE / GCC, STM32Cube FW_U5 HAL + LL + ARM CMSIS-DSP)**, building directly on the STM32U575 low-power methodology validated in `STM32-POWER-PROFILING`:

```text
STOP 2 ARMED SLEEP (SMPS, LSE RTC, LPTIM1/3 ON, LIS3DH 50 Hz Stream-to-FIFO, SX1262 600 nA)
  │
  ├──► [EXTI14: LIS3DH INT1] ──► Drain 32-pt Pre-Trigger FIFO (SPI3)
  │                              ──► Switch to 200 Hz 12-bit HR Bypass Capture
  │                              ──► Cortex-M33 DSP: Butterworth BP (0.7-12 Hz)
  │                                  + Frozen-LTA STA/LTA + 512-pt RFFT + Duration + Ia
  │                              ──► If Confirmed: Priority SX1262 Seismic Packet TX
  │                              ──► Re-arm LIS3DH Stream-to-FIFO → STOP 2
  │
  └──► [RTC Wake-Up Timer]   ──► Run @ MSIS 16 MHz Range 4 (~312 µA, no PLL lock)
                                 ──► BME280 Forced Read (I2C2)
                                 ──► Read LPTIM1 (Wind) & LPTIM3 (Rain) Counters
                                 ──► Gated VBAT / Wind Vane ADC Read
                                 ──► Build Versioned Binary Packet + CRC-16
                                 ──► SX1262 TX (+14 dBm Optimal) + Optional RX Window
                                 ──► SX1262 Warm Sleep → STOP 2
```

Important firmware reliability features:

- Stop 2 with internal SMPS, unused SRAM power-down, unused GPIOs parked in Analog mode, `DBGMCU` disabled in Stop
- Independent Watchdog (`IWDG`) & sensor timeout/retry fault isolation (a failed external pod sensor never halts seismic monitoring or LoRa telemetry)
- Versioned binary packets with sequence numbers and CRC-16/CCITT
- Dedicated PPK2 / Logic Analyzer digital marker GPIOs (`LA_ACTIVE`, `LA_SEISMIC`, `LA_LORA`, `LA_ENV`) for phase-exact energy profiling

---

## Power Management & PPK2 Validation

Theoretical datasheet-derived armed sleep baseline (`25 °C`, 3.3 V):

- `STM32U575` Stop 2 + LSE RTC + SRAM2: **~4.3–8.2 µA**
- `LIS3DH` 50 Hz Normal Mode (Stream-to-FIFO armed): **~11 µA**
- `SX1262` Warm Sleep: **~0.6 µA**
- `BME280` Sleep: **~0.1 µA**
- Regulator quiescent current: **~1–3 µA**
- **Combined datasheet baseline:** **~19–23 µA** (theoretical average including 15-min SF9 LoRa TX + optional RX + seismic checks ≈ **~40 µA**, vs. the **~490 µA** theoretical 18-month ceiling on 6500 mAh).

The **Nordic Power Profiler Kit II (PPK2)** connected via **NUCLEO-U575ZI-Q `JP5` (`IDD`)** and external sensor rails is the primary validation instrument. Every state (Stop 2, LIS3DH armed, LIS3DH 200 Hz active, BME280 forced, SX1262 TX/RX, complete cycle, fault retries) will be measured independently in Phase 3 to replace all theoretical estimates with empirical charge-per-cycle data.

---

## Mechanical & PCB Design Philosophy

### Physical Separation (Two-Unit Outdoor Concept)
- **Central Enclosure:** Main PCB (`STM32U575` + `SX1262` + `LIS3DH` + battery + power management), bolted rigidly to a solid baseplate/anchor for faithful seismic coupling.
- **External Sensor Pod:** Ventilated, radiation-shielded 3D-printed Stevenson screen housing the `BME280` (and optional optical particle sensor), decoupled mechanically via flexible cable so wind buffeting does not couple into the accelerometer.

### PCB Layout Priorities (Phase 4 — KiCad)
- **Digital vs. RF Routing:** No blanket length-matching or serpentine traces on ordinary SPI/I²C/GPIO buses; treat the **SX1262 868 MHz RF path** strictly as a controlled **50 Ω** transmission line per Semtech `AN1200.40` with unbroken ground reference, antenna keep-out, and compact `DCC_SW`/`VREG` switching loop.
- **Tight Current Loops:** Minimize loop area around the STM32U575 SMPS inductor (`VLX`/`VDDSMPS`), main 3.3 V regulator decoupling, SX1262 PA supply bulk capacitance (for 45–118 mA TX bursts), and ESD protection on external pod/weather ports.

---

## Prototype Hardware

- **NUCLEO-U575ZI-Q** (`STM32U575ZIT6Q`, LQFP144 with internal SMPS, LSE 32.768 kHz crystal, `JP5` `IDD` header)
- **Semtech SX1262** 868 MHz LoRa transceiver modules (2× for P2P node ↔ gateway testing)
- **LIS3DH** breakout module (4-wire SPI + `INT1`/`INT2`)
- **BME280** module (plus **SHTC3** for bench comparison)
- **Nordic PPK2**, logic analyzer, oscilloscope, bench power supply

---

## Development Sequence

- **Phase 1 — Architecture & Datasheet Review *(Current — Complete for Core Review)*:** Freeze STM32U575 + SX1262 architecture, collect & audit official datasheets/errata, define pinout/power domains/telemetry packet, build & verify seismic DSP simulation.
- **Phase 2 — Bench Firmware Bring-Up (STM32CubeIDE):** Bring up `LIS3DH` 4-wire SPI + HPF + `Stream-to-FIFO` + `EXTI14` Stop 2 wake-up; bring up `SX1262` P2P 868 MHz link with DC-DC & errata fixes; port `BME280` Forced Mode; integrate `LPTIM1/LPTIM3` pulse counters and CMSIS-DSP seismic classifier.
- **Phase 3 — Measurement & Characterization:** PPK2 per-state current profiling, LIS3DH noise floor & shaker/knock/footstep capture tests, LoRa range & PER field tests, fault injection & watchdog recovery tests.
- **Phase 4 — Custom KiCad Schematic & PCB:** Downsize to `STM32U575RIT6Q/CIT6Q`, SX1262 RF layout (`AN1200.40`), rigid seismic mounting footprint (optionally dual-footprint with V2 `ADXL355` / `LIS2DW12`), load-switched external rails, test points, DRC, BOM/Gerbers.
- **Phase 5 — PCB Bring-Up:** Rail verification, SWD bring-up, sensor/RF validation, PPK2 full-board profiling.
- **Phase 6 — Mechanical Integration:** Weatherproof ASA enclosure, rigid seismic baseplate, Stevenson-screen pod, SMA bulkhead, cable glands.
- **Phase 7 — Field Validation:** Multi-week outdoor power, LoRa reliability, weather/wind noise floor logging, false-alarm rate validation.

---

## What V1 Does Not Claim

Until measured and documented in `measurements/`, TerraNode-ULP V1 will **not** claim:

- Guaranteed 12–18 months battery life
- Certified IP68 protection
- Scientific-grade broadband seismograph performance or Richter/moment magnitude estimation
- Detection of unfelt micro-earthquakes below LIS3DH's 16 mg hardware wake-up threshold (MMI I–III)
- Universal fire or toxic-gas detection
- Unmeasured LoRa range claims

---

## Repository Structure

```text
TerraNode-ULP/
├── README.md
├── LICENSE
├── hardware/
│   ├── architecture/
│   │   └── system_architecture.md     # STM32U575 + SX1262 block diagram, pinout, power budget, protocol
│   ├── datasheets/
│   │   ├── DATASHEET_INDEX.md         # Master spec & silicon errata checklist
│   │   ├── *.pdf                      # Official STM32U575, NUCLEO, SX1262, LIS3DH, AN3308, BME280, GP2Y1010
│   │   └── candidates/*.pdf           # Benchmark datasheets: SHTC3, LIS2DW12, ADXL362, ADXL355
│   ├── schematics/
│   ├── pcb/
│   └── bom/
├── firmware/
│   ├── node/                          # STM32CubeIDE C firmware (Phase 2)
│   └── gateway/
├── docs/
│   ├── design_decisions.md            # Formal Architecture Decision Records (ADR-001 to ADR-006)
│   ├── seismic_architecture.md        # Deep-dive LIS3DH + Cortex-M33 seismic detection spec
│   ├── development_log.md             # Chronological engineering log
│   └── media/
├── measurements/
│   ├── power/
│   ├── lora/
│   └── sensors/
└── tests/
    └── seismic_sim/
        └── seismic_detector_sim.py    # Physics-based LIS3DH + DSP verification harness (500-trial MC)
```

---

**Status:** Phase 1 Architecture & Seismic Specification Ready for Review → Preparing Phase 2 STM32CubeIDE Bench Bring-Up  
**Platform:** STM32U575 (Cortex-M33) · Semtech SX1262 (868 MHz LoRa) · LIS3DH (SPI + Interrupts) · BME280 (I²C) · C / STM32CubeIDE · KiCad  
**Focus:** Ultra-low-power embedded sensing, interrupt-driven seismic detection, and PPK2-validated engineering
