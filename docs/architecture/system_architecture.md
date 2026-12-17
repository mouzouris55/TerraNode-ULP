# TerraNode-ULP V1 — STM32U575 & SX1262 System Architecture

**Prototype Board:** STMicroelectronics **NUCLEO-U575ZI-Q** (`STM32U575ZIT6Q`, LQFP144, Internal SMPS)  
**Target Custom PCB MCU:** `STM32U575RIT6Q` (LQFP64) or `STM32U575CIT6Q` (LQFP48) with SMPS  
**Core V1 Hardware:** `STM32U575` + `Semtech SX1262` (868 MHz LoRa) + `ST LIS3DH` (Seismic, SPI) + `Bosch BME280` (Env, I²C) + `VBAT` monitor

---

## 1. Clean V1 System Block Diagram

```text
                       ┌────────────────────────────────────┐
                       │      1S2P 18650 Li-Ion Pack        │
                       │    (3.0 V – 4.2 V, ~6000 mAh)      │
                       └──────────────────┬─────────────────┘
                                          │
                           ┌──────────────┴──────────────┐
                           ▼                             ▼
                ┌─────────────────────┐      ┌──────────────────────┐
                │  3.3 V ULP LDO/Buck │      │ Switched VBAT Divider│
                │  (Single clean rail │      │ (MOSFET-gated ADC)   │
                │   for entire V1!)   │      └──────────┬───────────┘
                └──────────┬──────────┘                 │
                           │ 3.3 V                      │
     ┌─────────────────────┼────────────────────────────┘
     │                     ▼
     │   ┌──────────────────────────────────────────────────────────┐
     │   │               STM32U575 (Arm® Cortex®-M33)               │
     │   │      Internal SMPS · FPU + CMSIS-DSP · 32.768 kHz LSE    │
     │   │              Stop 2 (~4.3–8.2 µA, ~20 µs wake)           │
     │   └──────┬─────────────────────┬──────────────────────┬──────┘
     │          │                     │                      │
     │     SPI1 (8 MHz)          SPI3 (8 MHz)          I2C2 (100 kHz)
     │   + DIO1 (EXTI13)       + INT1 (EXTI14)         (PF0 / PF1)
     │   + BUSY / NRST         + INT2 (EXTI15)               │
     │          │                     │                      │
     │    ┌─────▼──────┐        ┌─────▼──────┐        ┌──────▼──────┐
     └────┤   SX1262   │        │   LIS3DH   │        │   BME280    │
          │ LoRa 868MHz│        │ (Rigid PCB │        │ (External   │
          │  (DC-DC)   │        │  Seismic)  │        │  Env Pod)   │
          └─────┬──────┘        └────────────┘        └─────────────┘
                │ 50 Ω RF
               ═╩═ 868 MHz Antenna
```

> **Why a single 3.3 V rail?** Every V1 IC (`STM32U575`, `SX1262`, `LIS3DH`, `BME280`) operates natively at **3.3 V** (and down to 1.8 V). Keeping V1 purely 3.3 V eliminates noisy boost converters and minimizes quiescent power loss.

---

## 2. Pin Allocation — NUCLEO-U575ZI-Q Prototype

Conflict-free with ST-LINK VCP (`USART1` on `PA9/PA10`), SWD (`PA13/PA14`), and the on-board 32.768 kHz LSE crystal (`PC14/PC15`). Matches `I2C2` (`PF0/PF1`) from `STM32-POWER-PROFILING`.

| Subsystem | Signal | STM32U575 Pin | Zio Header | Notes |
|---|---|---|---|---|
| **SX1262 LoRa** | `SPI1_SCK / MISO / MOSI` | `PA5 / PA6 / PA7` | CN7 (`D13/D12/D11`) | SPI Mode 0, 8 MHz |
| | `SX1262_NSS / NRESET` | `PD14 / PD15` | CN7 (`D10 / D9`) | Output PP |
| | `SX1262_BUSY` | `PF12` | CN7 (`D8`) | Input — poll LOW before SPI |
| | `SX1262_DIO1` | `PF13` | CN10 (`D7`) | **EXTI13** (TxDone / RxDone) |
| **LIS3DH Seismic** | `SPI3_SCK / MISO / MOSI` | `PC10 / PC11 / PC12` | CN8 (`D45/D46/D47`) | Dedicated bus (`AF6`), zero Nucleo solder-bridge conflicts |
| | `LIS3DH_CS` | `PD2` | CN8 (`D48`) | Output PP, idle HIGH |
| | `LIS3DH_INT1` | `PF14` | CN10 (`D4`) | **EXTI14** — Seismic Stop 2 wake-up! |
| | `LIS3DH_INT2` | `PF15` | CN10 (`D2`) | **EXTI15** — Secondary / DRDY |
| **BME280 Env** | `I2C2_SCL / SDA` | `PF1 / PF0` | CN9 (`D69 / D68`) | Isolated I²C @ 100 kHz (same as `STM32-POWER-PROFILING`) |
| **Battery ADC** | `ADC1_IN8` + `VBAT_EN` | `PA3` + `PE4` | CN9 (`A0 / D57`) | MOSFET-gated 100k/100k divider |
| **Debug & PPK2** | `USART1_TX / RX` | `PA9 / PA10` | ST-LINK VCP | Disabled in production sleep builds |
| | `LA_ACTIVE / SEISMIC / LORA` | `PG0 / PG1 / PE3` | CN9 | Logic Analyzer / PPK2 digital markers |

---

## 3. Power States & Preliminary Energy Budget (3.3 V)

| State | MCU Mode | LIS3DH | SX1262 | BME280 | Datasheet Baseline (25 °C) |
|---|---|---|---|---|---|
| **S0: Armed Sleep** | **Stop 2** (SMPS, LSE RTC, SRAM2) | **50 Hz Normal** (`Stream-to-FIFO`, HPF ON) | **Warm Sleep** | **Sleep** | ~5–8 µA + 11 µA + 0.6 µA + 0.1 µA + Reg ~2 µA ≈ **~19–22 µA** |
| **S1: Periodic Wake** (every 15 min) | **Run, MSIS 16 MHz, Range 4** *(no PLL)* | Stays armed | TX (+14 dBm opt: **45 mA**) → opt. RX (**4.6 mA**) → Sleep | **Forced** (~8 ms) | ~0.32 mA MCU; LoRa TX @ SF9 (~205 ms) adds **~10.3 µA** avg |
| **S2: Seismic Check** (on `INT1`) | **Run MSIS 16 MHz** / Sleep between DRDY | **200 Hz 12-bit HR Bypass** (**38 µA**) | Warm Sleep | Sleep | ~0.2–0.4 mA for 2.5–12 s (~0.3 µA avg at 5 wakes/day) |
| **S3: Seismic Alert** | **Run MSIS 16 MHz** | Re-arm 50 Hz Normal | **Priority TX** (+14 dBm opt) | Sleep | Instant alert packet (~32 bytes) |

- **Total Theoretical Average:** **~32–36 µA** (vs. **~490 µA** theoretical ceiling for 18 months on a 6500 mAh pack). Real-world averages will be measured directly with the **PPK2** in Phase 3.

---

## 4. SX1262 EU868 Radio Defaults

- **Band:** 868.1 MHz (EU868 g1: max +14 dBm ERP, 1% duty cycle).
- **Power Saving:** Internal **DC-DC ON** (`4.6 mA` RX) + **Table 13-21 PA Optimal Settings** for +14 dBm (`paDutyCycle=0x02, hpMax=0x02` → **45 mA** instead of 90 mA).
- **Mandatory Errata:** Apply all four Section 15 workarounds (`0x0889`, `0x08D8`, `0x0902/0x0944`, `0x0736`) and `CalibrateImage(0xD7, 0xDB)`.

---

## 5. Compact V1 Binary Packet Structure (Little-Endian + CRC-16)

- **Common Header (6 B):** `proto_ver (1B)` · `pkt_type (1B)` · `node_id (2B)` · `seq_num (2B)`.
- **Periodic Telemetry (`0x01`, 20 B total):** Header + `uptime_min (4B)` + `temp_c_x100 (2B)` + `hum_rh_x100 (2B)` + `press_pa_off (2B)` + `vbat_mv (2B)` + `status_flags (2B)` + `CRC16 (2B)`.
- **Seismic Alert (`0x02`, 30 B total):** Header + `event_id (2B)` + `pga_x/y/z/vec_mg (8B)` + `duration_ds (2B)` + `dom_freq_dhz (2B)` + `seis_ratio_x100 (2B)` + `sta_lta_x10 (2B)` + `pseudo_arias_x100 (2B)` + `confidence_flags (2B)` + `CRC16 (2B)`.

---

## 6. Future V2 Expansion (Out of V1 Scope)

Reserved for V2 after V1 is fully validated on PPK2 and in the field:
- Weather peripherals (anemometer on `LPTIM1`, rain gauge on `LPTIM3`, wind vane, optical particle sensor).
- Higher-sensitivity seismic accelerometer (e.g., `ADXL355` / `LIS2DW12`) and solar trickle charging.
