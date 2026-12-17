# TerraNode-ULP — STM32U575 & SX1262 System Architecture

**Revision:** V2.0-Draft (STM32U575 Architecture Pivot)  
**Target Prototype Board:** STMicroelectronics **NUCLEO-U575ZI-Q** (`STM32U575ZIT6Q`, LQFP144, Internal SMPS)  
**Target Custom PCB MCU:** `STM32U575RIT6Q` (LQFP64, SMPS) or `STM32U575CIT6Q` (LQFP48, SMPS)  
**Primary RF Link:** Semtech **SX1262** (868 MHz EU ISM, ETSI EN 300 220)  
**Core Sensing:** ST **LIS3DH** (Seismic/Vibration, SPI + EXTI) · Bosch **BME280** (Environmental T/RH/P, Isolated I²C)

---

## 1. System Block Diagram

```text
                           ┌──────────────────────────────────────────────────┐
                           │             1S2P 18650 Li-Ion Pack               │
                           │        (3.0 V – 4.2 V, ~6000–6500 mAh)           │
                           └────────────────────────┬─────────────────────────┘
                                                    │
                       ┌────────────────────────────┼────────────────────────────┐
                       ▼                            ▼                            ▼
            ┌────────────────────┐       ┌─────────────────────┐      ┌─────────────────────┐
            │  ULP Buck / LDO    │       │  Switched VBAT ADC  │      │ Optional Gated 5V   │
            │  3.3 V Rail        │       │  Divider (MOSFET)   │      │ Boost (GP2Y1010*)   │
            │  (Iq ≤ 2 µA)       │       └──────────┬──────────┘      └──────────┬──────────┘
            └─────────┬──────────┘                  │                            │
                      │ 3.3 V                       │                            │
     ┌────────────────┼─────────────────────────────┼────────────────────────────┘
     │                │                             │
     │   ┌────────────▼─────────────────────────────▼────────────────────────────┐
     │   │                     STM32U575ZIT6Q (Cortex-M33)                       │
     │   │      Internal SMPS · FPU + CMSIS-DSP · 2 MB Flash · 786 KB SRAM       │
     │   │      Stop 2 (4.3 µA typ) · LSE 32.768 kHz RTC · LPTIM1 & LPTIM3       │
     │   └───┬───────────────┬────────────────┬─────────────────┬────────────────┘
     │       │               │                │                 │
     │    SPI1 (8-16 MHz) SPI3 (8-10 MHz)  I2C2 (Isolated)   LPTIM1 / LPTIM3 / ADC1
     │    + DIO1(EXTI13)  + INT1(EXTI14)   (External Pod)    (Autonomous Stop 2)
     │    + BUSY/NRST/NSS + INT2(EXTI15)      │                 │
     │       │               │                │                 │
     │  ┌────▼─────┐    ┌────▼──────┐   ┌─────▼───────┐   ┌─────▼────────────────┐
     └──┤  SX1262  │    │  LIS3DH   │   │   BME280    │   │ Weather / Analog     │
        │  868 MHz │    │  (On-PCB  │   │ (External   │   │ • Anemometer (LPTIM1)│
        │  LoRa RF │    │   Rigid   │   │  Stevenson  │   │ • Rain Gauge (LPTIM3)│
        │ (DC-DC)  │    │   Mount)  │   │   Pod, I2C) │   │ • Wind Vane (Gated)  │
        └────┬─────┘    └───────────┘   └─────────────┘   │ • VBAT / Dust (ADC)  │
             │ 50 Ω RF                                    └──────────────────────┘
            ═╩═ 868 MHz Antenna
```

> \*Note on `GP2Y1010AU0F`: Requires a **5.0 V ± 0.5 V** supply (`E4-A01501EN`), 150 Ω + 220 µF pulse network, and voltage divider to keep `VOUT ≤ 3.3 V`. On the STM32U575 platform it is strictly isolated behind a load-switched 5 V boost stage (optional V1 expansion module) so it draws **0 nA** during sleep and never contaminates the 3.3 V core/seismic domain.

---

## 2. Why STM32U575 Replaces ESP32-C6

| Engineering Dimension | ESP32-C6 (Previous Concept) | STM32U575 (New Architecture) | Impact on TerraNode-ULP |
|---|---|---|---|
| **Deep Sleep + Wakeup Latency** | Deep sleep ~14–20 µA (RTC/LP-core active); wake-up triggers full cold boot (~50–250 ms!) losing CPU context | **Stop 2 + RTC (LSE) + SRAM2: 4.30 µA typ @ 3.3 V** (`DS13737 Table 58`); wake-up in **17.5–20.5 µs** (`Table 74`) with full RAM/peripheral state preserved! | Instantaneous seismic interrupt response; zero missed P-wave samples; no boot-current spike on every wake-up |
| **Background Pulse Counting** | Requires separate RISC-V LP-Core firmware image & shared RTC memory sync | Hardware **LPTIM1 & LPTIM3** asynchronous external counters in SmartRun Domain (active in **Stop 2** at sub-µA cost, zero CPU intervention) | Clean, deterministic, single-firmware hardware pulse accumulation for anemometer & rain gauge |
| **Active Processing Efficiency** | ~30–40 mA active (160 MHz, no SMPS flexibility for 16 MHz ULP bursts) | **19.5 µA/MHz** on internal SMPS → **~312 µA @ 16 MHz MSIS** (Range 4) or **~3.1 mA @ 160 MHz**; Cortex-M33 **FPU + DSP + CORDIC + FMAC** | ~100× lower active current for routine telemetry cycles; fast local 256/512-pt RFFT (~1.5 ms @ 16 MHz) for seismic verification |
| **Analog & Bus Isolation** | Shared 2.4 GHz RF silicon, 12-bit SAR ADC with non-linearity quirks, fewer independent buses | 3× SPI (incl. Stop 2 LPBAM `SPI3`), 4× I²C, 14-bit `ADC1` + 12-bit autonomous `ADC4`, clean zero-RF digital MCU | Physical/electrical separation of SX1262 (`SPI1`), LIS3DH (`SPI3`), and external pod (`I2C2`), with clean low-noise analog rails |
| **Bench Power Profiling** | Dev boards carry USB-UART bridges & LDOs requiring hardware surgery | **NUCLEO-U575ZI-Q** has dedicated `JP5` (`IDD`) jumper + native PPK2 workflow already validated in `STM32-POWER-PROFILING` | Seamless continuity with university embedded systems lab workflow |

---

## 3. Peripheral & Pin Allocation — NUCLEO-U575ZI-Q Prototype

Designed to be **100% conflict-free** with ST-LINK V3E VCP (`USART1`), SWD (`PA13/PA14`), on-board LSE 32.768 kHz crystal (`PC14/PC15`), internal SMPS pins, and aligned with the existing `STM32-POWER-PROFILING` project conventions (`I2C2` on `PF0/PF1`, `USART1` on `PA9/PA10`).

### 3.1 Bus & Pin Mapping Table

| Subsystem | Peripheral / Signal | STM32U575 Pin | Zio Header (`UM2861`) | Configuration & Engineering Rationale |
|---|---|---|---|---|
| **SX1262 LoRa 868 MHz** | `SPI1_SCK` | `PA5` | CN7-10 (`D13`) | SPI Mode 0 (`CPOL=0, CPHA=0`), 8 MHz (max 16 MHz) |
| | `SPI1_MISO` | `PA6` | CN7-12 (`D12`) | Dedicated radio bus — zero sensor contention |
| | `SPI1_MOSI` | `PA7` | CN7-14 (`D11`) | |
| | `SX1262_NSS` | `PD14` | CN7-16 (`D10`) | Software CS (Output PP, idle HIGH) |
| | `SX1262_NRESET` | `PD15` | CN7-18 (`D9`) | Output OD/PP (active LOW reset, ≥100 µs pulse) |
| | `SX1262_BUSY` | `PF12` | CN7-20 (`D8`) | Input (NOPULL) — MUST poll LOW before every SPI cmd |
| | `SX1262_DIO1` | `PF13` | CN10-2 (`D7`) | **EXTI13** (Rising edge) — TxDone / RxDone / Timeout wake |
| **LIS3DH Seismic Accel** | `SPI3_SCK` | `PB3` *(or `PC10`)* | CN7-15 (`D23`) *(CN8-6)* | Dedicated on-board bus in SmartRun Domain (Stop 2 LPBAM capable); 8–10 MHz (`CPOL=1, CPHA=1` Mode 3 or Mode 0 — LIS3DH supports Mode 3 natively) |
| | `SPI3_MISO` | `PB4` *(or `PC11`)* | CN7-19 (`D25`) *(CN8-8)* | Note: verify Nucleo `SB35–SB43` bridges (`UM2861 Table 20`); `PC10/PC11/PC12` (`AF6`) available on `CN8` if `PB3` SWO is desired |
| | `SPI3_MOSI` | `PB5` *(or `PC12`)* | CN7-13 (`D22`) *(CN8-10)* | |
| | `LIS3DH_CS` | `PA4` *(or `PD2`)* | CN7-17 (`D24`) *(CN8-12)* | Software CS (Output PP, idle HIGH to lock SPI mode) |
| | `LIS3DH_INT1` | `PF14` | CN10-8 (`D4`) | **EXTI14** (Rising edge, active-high) — **Primary Seismic Stop 2 Wake-Up!** |
| | `LIS3DH_INT2` | `PF15` | CN10-12 (`D2`) | **EXTI15** (Rising edge) — Secondary DRDY / Activity IRQ |
| **External Env Pod (BME280 / SHTC3)** | `I2C2_SCL` | `PF1` | CN9-19 (`D69`) | **Matches `STM32-POWER-PROFILING`**; 100 kHz Standard Mode (better margin over external pod cable capacitance) |
| | `I2C2_SDA` | `PF0` | CN9-21 (`D68`) | Isolated from SPI1/SPI3 so outdoor cable moisture/short never blinds seismic or LoRa |
| | `ENV_PWR_EN` *(PCB)* | `PE2` | CN9-14 (`D56`) | Optional high-side load switch control to hard-reset hung external I²C sensor |
| **Weather Pulse Counters (Stop 2)** | `LPTIM1_IN1` (`AF1`) | `PC0` | CN9-11 (`A5`) | **Anemometer** (external clock mode 1, counts reed pulses in **Stop 2**, RC hardware debounce 10 kΩ + 100 nF) |
| | `LPTIM3_IN1` (`AF2`) | `PF3` | CN8-14 (`D49`) | **Rain Gauge** (tipping-bucket reed pulses in **Stop 2**, RC debounce 10 kΩ + 100 nF) |
| **Power-Gated Analog** | `ADC1_IN8` | `PA3` | CN9-1 (`A0`) | **VBAT sense** (100 kΩ / 100 kΩ divider behind N-ch/P-ch MOSFET gated by `PE4`) |
| | `ADC1_IN6` | `PA1` | CN10-11 (`A8`) | **Wind Vane** (resistor network gated by `PE5`) |
| | `ADC1_IN4` | `PC3` | CN9-5 (`A2`) | **GP2Y1010AU0F `VOUT`** (optional, through 2:1 divider; 5 V boost + IRED pulse on `PE6`/`PE7`) |
| **Debug & PPK2 Markers** | `USART1_TX/RX` | `PA9 / PA10` | ST-LINK VCP | **Matches `STM32-POWER-PROFILING`**; disabled (`GPIO_MODE_ANALOG`) in production build |
| | `LA_ACTIVE / SEISMIC / LORA / ENV` | `PG0, PG1, PE3, PF5` | CN9/CN8 | Logic Analyzer / PPK2 digital channels (`D0–D3`) for exact per-phase energy correlation |
| **Timebase** | `OSC32_IN / OUT` | `PC14 / PC15` | On-board `X2` | **32.768 kHz LSE crystal (±20 ppm)** — drives RTC wake-up timer & timestamps |

> **EXTI Line Hygiene Check:** Every external wake interrupt uses a **distinct EXTI pin index** (`13` = SX1262 `DIO1`, `14` = LIS3DH `INT1`, `15` = LIS3DH `INT2`). Because STM32 EXTI muxes `Px_n` across ports onto a single line `EXTIn`, distinct indices guarantee zero interrupt ambiguity or mux conflict.

> **NUCLEO-U575ZI-Q SPI3 Note (`UM2861 Table 20`):** On the Nucleo-144 board, `PB3/PB4/PB5/PA4` on CN7 are shared with SAI_D via solder bridges `SB35–SB43`. For zero-soldering bench prototyping, `SPI3` can alternatively be routed cleanly to `PC10` (`SPI3_SCK`, CN8-6), `PC11` (`SPI3_MISO`, CN8-8), `PC12` (`SPI3_MOSI`, CN8-10) with `PD2` (`CS`, CN8-12) — all exposed on CN8 (`AF6`) with zero bridge conflicts and preserving `PB3` (`SWO`) if needed.

---

## 4. Semtech SX1262 868 MHz Integration Specification

### 4.1 Operating Parameters (EU868 — Greece / ETSI EN 300 220)
- **Band:** `868.0 – 868.6 MHz` (EU868 g1 sub-band: max **+14 dBm ERP / 25 mW**, **1% duty cycle** = max 36 s/hour air time; note `869.4 – 869.65 MHz` g3 allows up to +27 dBm / 10% duty cycle if ever required for emergency alerts — check local EETT/ETSI compliance before exceeding +14 dBm!).
- **Default Telemetry Profile (Baseline for Field Validation):**
  - Frequency: `868.100 MHz` (or configurable channel)
  - Bandwidth: `125 kHz`
  - Spreading Factor: `SF7` (short range / ultra-low energy: ~56 ms ToA for 28-byte payload) to `SF10` (long range: ~370 ms ToA) — selected experimentally during Phase 3.
  - Coding Rate: `4/5`, Explicit Header, CRC ON, Preamble 8 symbols, Sync Word `0x1424` (private P2P) or `0x3444` (LoRaWAN public).
- **Power Regulation:** Always enable internal **DC-DC converter** via `SetRegulatorMode(0x01)` (`USE_DCDC`). Cuts LoRa 125 kHz RX current from **8.8 mA (LDO)** to **4.6 mA (DC-DC)**!
- **EU +14 dBm Optimal PA Configuration (`DS1261-2 Table 13-21`):**
  - Call `SetPaConfig(paDutyCycle=0x02, hpMax=0x02, deviceSel=0x00, paLut=0x01)` + `SetTxParams(power=+22, rampTime=SET_RAMP_200U)`.
  - Reduces 868 MHz TX current at +14 dBm from **90 mA → 45 mA** (50% savings!).
- **Mandatory Startup & Errata Sequence:**
  1. Hardware reset (`NRESET` LOW ≥ 200 µs), wait `BUSY == LOW`.
  2. `SetStandby(STDBY_RC)` → `SetRegulatorMode(USE_DCDC)`.
  3. If module uses TCXO on DIO3: `SetDIO3AsTcxoCtrl(voltage, timeout)` before calibration!
  4. If module uses DIO2 for RF switch: `SetDIO2AsRfSwitchCtrl(0x01)`.
  5. `Calibrate(0x7F)` + `CalibrateImage(0xD7, 0xDB)` (863–870 MHz band).
  6. Apply **Section 15.2 Erratum** (`TxClampConfig` `0x08D8` bits `[4:1] = 1111`).
  7. Before every TX/RX: apply **Section 15.1** (`0x0889` bit 2 = `1` for BW ≠ 500 kHz) and **Section 15.4** (`0x0736` bit 2 = `1` for standard IQ).
  8. After TX/RX: return radio to **Sleep Warm Start** (`SetSleep(0x04)`) → **600 nA typ** with configuration retained! (Wake via NSS falling edge + wait `BUSY == LOW`).

### 4.2 Module Variant Verification Required Before Phase 2
Because SX1262 breakout modules (e.g. Waveshare Core1262, EBYTE E22-900M22S, NiceRF LoRa1262, Seeed Wio-SX1262, Heltec HT-RA62) differ in two hardware details, we MUST verify the exact ordered module before locking firmware init:
1. **Clock Reference:** Passive 32 MHz XTAL vs DIO3-powered TCXO (and exact TCXO voltage: 1.8 V vs 2.4 V vs 3.0 V).
2. **RF Antenna Switch:** Single-pin `DIO2` automatic control vs dual-pin external `TXEN`/`RXEN` controlled by STM32 GPIOs.

---

## 5. Low-Power Operating States & Clock Strategy

Unlike the ESP32-C6 architecture (which forced a full cold reboot out of deep sleep), the STM32U575 operates across **four clean, deterministic power states**:

| State | MCU Mode & Clock | LIS3DH State | SX1262 State | BME280 State | Est. Typical Current @ 3.3 V (Datasheet Baseline)* |
|---|---|---|---|---|---|
| **S0: Armed Deep Sleep** | **Stop 2** (SMPS, LSE RTC ON, `LPTIM1/3` ON, 64 KB SRAM2 retained, unused SRAM powered down) | **50 Hz Normal Mode** (`BW=25 Hz`, HPF ON, `INT1` armed, **Stream-to-FIFO**) | **Sleep Warm** (`0x04`) | **Sleep** (`0x00`) | STM32 ~5–8 µA + LIS3DH ~11 µA + SX1262 ~0.6 µA + BME280 ~0.1 µA + Reg Iq ~2 µA ≈ **~19–22 µA** |
| **S1: Periodic Telemetry Wake** (~15 ms active + TX) | **Run, MSIS 16 MHz, Range 4 (SMPS)** — *NO PLL lock!* | Stays armed (50 Hz Normal) | Wake → TX (+14 dBm optimal: 45 mA) → opt. RX (4.6 mA) → Sleep | Forced mode (`x1/x1/x1`, ~8 ms, ~500 µA avg) | MCU ~0.32 mA + BME280 ~0.5 mA (8 ms); SX1262 TX 45 mA × ToA (e.g. 60 ms @ SF7 or 370 ms @ SF10) |
| **S2: Seismic Verification** (Rare: 10–20 s on `INT1`) | **Run MSIS 16–24 MHz** (short bursts) / **Sleep/Stop 1** between DRDY reads; Cortex-M33 FPU + CMSIS-DSP | Drain 32-pt FIFO → **200 Hz High-Res 12-bit Bypass** (`BW=22.2 Hz`, 1 mg/LSB, **38 µA**) | Sleep Warm (`0.6 µA`) until event confirmed | Sleep (`0.1 µA`) | Avg ~0.15–0.40 mA during 15 s verification window; ~1.5 ms RFFT burst |
| **S3: Seismic Alert TX** | **Run MSIS 16 MHz, Range 4** | Re-arm 50 Hz Normal Stream-to-FIFO (or holdoff cooldown) | **Priority TX** (+14 dBm / +20 dBm configurable) | Sleep | 45 mA × ToA (or 84 mA @ +20 dBm if permitted) |

> **\*Strict Honesty Note:** All currents above are **theoretical datasheet baselines at 25 °C** (`DS13737`, `DocID17530`, `DS.SX1261-2`, `BST-BME280-DS001`). Real-world outdoor averages at 55 °C (where STM32U575 Stop 2 leakage increases ~2.5×) plus PCB/battery/pull-up/wind-debounce leakage will be **measured directly on the PPK2** in Phase 3.

### 5.1 Preliminary Energy Budget Check (1S2P 18650 = 6500 mAh, 80% Usable = 5200 mAh)
Assuming a **15-minute (900 s)** telemetry interval, **SF9 / BW 125 kHz** (28-byte payload → ToA ≈ **205 ms**), +14 dBm optimal PA (**45 mA**), 150 ms optional RX window (**4.6 mA**), plus **5 seismic false/test verification wakes per day** (15 s each @ 0.35 mA avg):

| Component | Average Current Contribution | Notes |
|---|---|---|
| Armed Sleep Baseline (25 °C / 55 °C weighted) | ~25 µA (conservative incl. thermal margin + LDO Iq) | Dominated by LIS3DH 50 Hz (11 µA) + STM32 Stop 2 (~5–10 µA) |
| Periodic Env + Weather Wake (every 900 s) | `(0.8 mA × 15 ms) / 900 s` ≈ **0.013 µA** | Negligible at 16 MHz MSIS Range 4 |
| Periodic LoRa TX (`45 mA × 205 ms / 900 s`) | **10.25 µA** | Using SX1262 optimal +14 dBm PA config |
| Optional Post-TX RX Window (`4.6 mA × 150 ms / 900 s`) | **0.77 µA** | SX1262 DC-DC RX is ~2.5× lower than SX1276! |
| Seismic Verification Events (5/day × 15 s × 0.35 mA) | **0.30 µA** | Plus rare confirmed TX bursts |
| Wind/Rain Reed Switch Pull-Up Pulses | **~2–5 µA** | Using 1 MΩ pull-up or short-pulse sensing (critical PCB detail!) |
| **Total Theoretical Average Current** | **~38–42 µA** | **~12× below** the 490 µA ceiling for 18 months on 6500 mAh! |

Even with a conservative **3×–4× real-world field penalty** (aging, self-discharge, cold temperatures, higher SF10/SF11 retries, occasional dust sensor pulses), the STM32U575 + SX1262 baseline sits comfortably within the **12–18+ month autonomy target** — leaving massive margin to invest in better seismic sensing or shorter reporting intervals.

---

## 6. Binary Telemetry Protocol (V2 — Compact Packed Framing)

All multi-byte fields are **little-endian**, explicitly sized (`stdint.h`), versioned, and protected by **CRC-16/CCITT-FALSE** (in addition to SX1262 hardware LoRa CRC).

### 6.1 Common 6-Byte Header
| Offset | Field | Type | Description |
|---|---|---|---|
| 0 | `proto_ver` | `uint8_t` | Protocol version (`0x02` for STM32U575/SX1262) |
| 1 | `pkt_type` | `uint8_t` | `0x01` = Periodic Telemetry, `0x02` = Seismic Event Alert, `0x03` = Health/Diag |
| 2 | `node_id` | `uint16_t` | Unique 16-bit Node ID |
| 4 | `seq_num` | `uint16_t` | Monotonic packet sequence counter (detects packet loss) |

### 6.2 Periodic Telemetry Payload (`pkt_type = 0x01`, 22 bytes payload → **30 bytes total** with header + CRC16)
| Field | Type | Units / Scaling |
|---|---|---|
| `uptime_min` | `uint32_t` | Minutes since boot |
| `temp_c_x100` | `int16_t` | 0.01 °C (e.g. `2456` = 24.56 °C) |
| `hum_rh_x100` | `uint16_t` | 0.01 %RH (`0`–`10000`) |
| `press_pa_off` | `uint16_t` | `(Press_Pa - 50000) / 2` (covers 500–1810 hPa @ 2 Pa res) |
| `vbat_mv` | `uint16_t` | Battery voltage in mV |
| `wind_pulses` | `uint16_t` | `LPTIM1` accumulated pulses in interval |
| `wind_dir_deg` | `uint16_t` | Calibrated wind vane angle (0–359°, `0xFFFF` = N/A) |
| `rain_pulses` | `uint16_t` | `LPTIM3` accumulated bucket tips in interval |
| `dust_mv` | `uint16_t` | GP2Y1010AU0F raw pulse voltage in mV (`0xFFFF` = unpopulated) |
| `status_flags` | `uint16_t` | Bitmask: BME280 OK, LIS3DH OK, SX1262 OK, LowBatt, WindHigh, SeismicWakeCount |

### 6.3 Priority Seismic Event Payload (`pkt_type = 0x02`, 24 bytes payload → **32 bytes total** with header + CRC16)
| Field | Type | Units / Scaling |
|---|---|---|
| `event_id` | `uint16_t` | Monotonic seismic event counter |
| `pga_x_mg` | `uint16_t` | Peak filtered |X| acceleration (mg) |
| `pga_y_mg` | `uint16_t` | Peak filtered |Y| acceleration (mg) |
| `pga_z_mg` | `uint16_t` | Peak filtered |Z| acceleration (mg) |
| `pga_vec_mg` | `uint16_t` | Peak 3-axis vector magnitude (mg) |
| `duration_ds` | `uint16_t` | Active duration in 0.1 s steps (e.g. `125` = 12.5 s) |
| `dom_freq_dhz` | `uint16_t` | Dominant FFT frequency in 0.1 Hz steps (e.g. `28` = 2.8 Hz) |
| `seis_ratio_x100` | `uint16_t` | Band energy ratio `E(0.8–12 Hz) / E(0.8–45 Hz) × 100` (0–100) |
| `sta_lta_peak_x10` | `uint16_t` | Peak STA/LTA ratio × 10 |
| `pseudo_arias_x100` | `uint16_t` | Pseudo-Arias intensity proxy (scaled) |
| `crest_factor_x100` | `uint16_t` | Peak-to-RMS ratio × 100 |
| `confidence_flags` | `uint16_t` | Low byte: score 0–100; High byte: context flags (wind_active, rain_active, clipped, pre_trig_ok) |

---

## 7. Firmware State Machine (STM32 HAL/LL Modular C Architecture)

Aligned with university STM32CubeIDE C standards (`Core/` + dedicated `App/` & `Drivers_Ext/` layers so CubeMX regeneration never clobbers application logic):

```text
firmware/node/
├── Core/                      # STM32CubeMX generated HAL/LL startup & peripheral init
├── Drivers_Ext/
│   ├── lis3dh_spi.c/.h        # LIS3DH 4-wire SPI driver (HPF, Stream-to-FIFO, INT1/2, 12-bit HR)
│   ├── sx1262.c/.h            # Semtech SX1262 driver (BUSY-safe, DC-DC, PA optimal, Sec 15 errata)
│   ├── bme280_i2c.c/.h        # Bosch BME280 Forced-Mode driver (ported from STM32-POWER-PROFILING)
│   └── shtc3_i2c.c/.h         # Optional SHTC3 companion/comparison driver
└── App/
    ├── node_fsm.c/.h          # Event-driven low-power state machine (Stop 2, RTC, EXTI dispatch)
    ├── seismic_dsp.c/.h       # Butterworth BP, STA/LTA, CMSIS-DSP RFFT, multi-feature classifier
    ├── weather_lptim.c/.h     # LPTIM1/LPTIM3 pulse readout & gated ADC VBAT/vane sampling
    ├── telemetry_proto.c/.h   # Binary packet builder, CRC-16/CCITT, sequence & fault flags
    └── power_mgr.c/.h         # SMPS, Range 4 MSIS 16 MHz, SRAM2 retention, GPIO analog parking
```

---

## 8. Custom PCB Migration Notes (Phase 4 Preview)

When transitioning from **NUCLEO-U575ZI-Q** to the custom TerraNode PCB:
1. **MCU Package:** Downsize from `STM32U575ZIT6Q` (LQFP144) to **`STM32U575RIT6Q`** (LQFP64 with SMPS) or **`STM32U575CIT6Q`** (LQFP48 with SMPS) — identical silicon, registers, and firmware with minimal PCB area! Include the required SMPS external 2.2 µH inductor (`VLX` → `VDDSMPS`) and 4.7 µF low-ESR capacitor per `DS13737`.
2. **SX1262 RF Section:** Follow Semtech **`AN1200.40`** strictly: 4-layer PCB with uninterrupted ground reference plane under the 50 Ω coplanar waveguide RF trace, compact DC-DC switching loop at `DCC_SW`/`VREG`, RF shield can (or pre-certified SX1262 SMD module with castellated pads for easier CE/RF bring-up), and SMA/U.FL bulkhead connector.
3. **Seismic Mechanical Coupling:** Place `LIS3DH` (and optional V2 `ADXL355` footprint on the same SPI3 bus with a second CS pin!) near a **rigid mounting standoff** bolted directly to the baseplate/ground anchor — NEVER on a flexible daughterboard or floating wire!
4. **External Pod Protection:** Add low-capacitance ESD TVS diodes + series 100 Ω resistors + switchable P-MOSFET power rail on the external `I2C2` connector to the Stevenson screen pod.
