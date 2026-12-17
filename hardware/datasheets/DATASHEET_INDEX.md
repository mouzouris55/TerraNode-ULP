# TerraNode-ULP — Official Datasheet & Technical Reference Index

This directory stores the official manufacturer datasheets, application notes, and board user manuals collected during **Phase 1 (Architecture & Datasheet Review)** for the STM32U575 + Semtech SX1262 platform.

> **Engineering rule:** Every register address, bitfield, electrical limit, current budget figure, and silicon erratum workaround in TerraNode-ULP must trace directly back to the exact document revision indexed here — never to unverified blog posts or library defaults.

---

## 1. Core V1 System Documents (`hardware/datasheets/`)

| File | Component / Board | Manufacturer | Document ID & Revision | Key Verified Highlights |
|---|---|---|---|---|
| [`STM32U575_Datasheet_DS13737_ST.pdf`](./STM32U575_Datasheet_DS13737_ST.pdf) | **STM32U575xx** (Cortex-M33, SMPS) | STMicroelectronics | `DS13737` Rev 10 (Jul 2024) | 1.71–3.6 V, 160 MHz FPU+DSP, 2 MB Flash, 786 KB SRAM. SMPS @ 3.3 V (25 °C): Run **19.5 µA/MHz**, Stop 2 + RTC(LSE) + 8 KB SRAM2 **4.30 µA** (all SRAM **8.20 µA**), Stop 3 + RTC(LSE) **2.35 µA**, Standby + RTC **530 nA**, Shutdown **160 nA**. Stop 2→Run wake-up (FLASH, MSI 24 MHz): **17.5–20.5 µs typ**. |
| [`STM32U5_AN5652_PowerOptimization_ST.pdf`](./STM32U5_AN5652_PowerOptimization_ST.pdf) | **STM32U5 Power Optimization** | STMicroelectronics | `AN5652` | SMPS vs LDO efficiency, ICACHE 1-way direct-mapped optimization, partial SRAM retention (`PWR_CR2`), waking at MSI 16–24 MHz Range 4 without PLL lock overhead, LPBAM autonomous Stop 2 peripherals (`SPI3`, `I2C3`, `LPTIM1`, `LPTIM3`, `ADC4`, `LPDMA1`). |
| [`NUCLEO-U575ZI-Q_UM2861_ST.pdf`](./NUCLEO-U575ZI-Q_UM2861_ST.pdf) | **NUCLEO-U575ZI-Q** (MB1549) | STMicroelectronics | `UM2861` Rev 10 | `STM32U575ZIT6Q` (LQFP144, internal SMPS). Default 3.3 V (`JP4 [1-2]`), `JP5` dedicated `VDD_MCU` `IDD` jumper for PPK2 measurement, on-board **32.768 kHz LSE crystal (`X2`, 20 ppm)** populated by default (`R32/R33 ON`), `USART1` (`PA9/PA10`) on STLINK-V3E VCP, Zio `CN7`–`CN10` & Morpho pinouts. |
| [`SX1261-2_Datasheet_Rev2.2_Semtech.pdf`](./SX1261-2_Datasheet_Rev2.2_Semtech.pdf) | **SX1262** Sub-GHz LoRa Transceiver | Semtech | `DS.SX1261-2.W.APP` Rev 2.2 (Dec 2024) | 150–960 MHz, up to +22 dBm PA, sensitivity down to **-148 dBm** (SF12/10.4 kHz) / **-137 dBm** (SF12/125 kHz). DC-DC @ 3.3 V: Sleep cold **160 nA**, Sleep warm (retained) **600 nA**, LoRa 125 kHz RX **4.6 mA** (5.3 mA Boosted), TX 868 MHz **45 mA @ +14 dBm** (optimal PA settings) vs **90 mA** (unoptimized!) and **118 mA @ +22 dBm**. SPI up to 16 MHz (Mode 0) + mandatory `BUSY` pin handshake. |
| [`LIS3DH_Datasheet_ST.pdf`](./LIS3DH_Datasheet_ST.pdf) | **LIS3DH** 3-Axis MEMS Accelerometer | STMicroelectronics | `DocID17530` Rev 2 (Dec 2016) | 1.71–3.6 V, SPI (10 MHz) / I²C (400 kHz), ±2/4/8/16 g. Noise density **220 µg/√Hz** (HR, ±2 g). Sensitivity @ ±2 g: HR 12-bit **1 mg/digit** (`BW = ODR/9`), Normal 10-bit **4 mg/digit** (`BW = ODR/2`), LP 8-bit **16 mg/digit** (`BW = ODR/2`). Current: Power-down **0.5 µA**, 25 Hz Normal **6 µA**, 50 Hz Normal **11 µA**, 100 Hz HR **20 µA**, 200 Hz HR **38 µA**. **32-level 10-bit FIFO** (Stream-to-FIFO supported). `INT1_THS` = **16 mg/LSB** @ ±2 g. |
| [`LIS3DH_AN3308_AppNote_ST.pdf`](./LIS3DH_AN3308_AppNote_ST.pdf) | **LIS3DH Application Note** | STMicroelectronics | `AN3308` (`DocID18198` Rev 3) | High-pass filter cutoff table (`Table 11`: @ 50 Hz ODR → `1.0 / 0.5 / 0.2 / 0.1 Hz`), `REFERENCE (0x26)` dummy-read zeroing, inertial wake-up with HPF (`Section 6.3.3`), Stream-to-FIFO latch & reset rules (`Section 9.3.4`: 30 pre-trigger + trigger + 1 post-trigger sample). |
| [`BME280_Datasheet_Bosch.pdf`](./BME280_Datasheet_Bosch.pdf) | **BME280** Temp / RH / Pressure | Bosch Sensortec | `BST-BME280-DS001-23` Rev 1.23 (Jan 2022) | 1.71–3.6 V (`VDD`), 1.2–3.6 V (`VDDIO`), I²C (3.4 MHz) & SPI (10 MHz). Sleep **0.1 µA typ** (0.3 µA max), 1 Hz forced T+P+H **3.6 µA**. Active peaks: T **350 µA**, H **340 µA**, P **714 µA**. Forced mode measurement time (`x1/x1/x1`, Section 9.1): **8.0 ms typ / 9.3 ms max**. Accuracy: ±1 °C (0–65 °C), ±3 %RH, ±1 hPa abs / ±0.12 hPa rel. |
| [`GP2Y1010AU0F_Datasheet_Sharp.pdf`](./GP2Y1010AU0F_Datasheet_Sharp.pdf) | **GP2Y1010AU0F** Optical Dust Sensor | Sharp | `E4-A01501EN` (Dec 2006) | Requires **5.0 V ± 0.5 V** supply, max 20 mA (typ 11 mA), pulse-driven IRED (`T = 10 ms`, `PW = 0.32 ms`, ADC sample at **0.28 ms**), external `R = 150 Ω` + `C = 220 µF`, analog output up to >3.4 V (requires resistor divider + power-gating boost converter for 3.3 V STM32 ADC). |
| [`GP2Y1010AU0F_AppNote_Sharp.pdf`](./GP2Y1010AU0F_AppNote_Sharp.pdf) | **GP2Y1010AU0F Application Note** | Sharp | Sharp App Note | Optical chamber airflow/orientation rules, LED pulse drive circuit, smoke vs house dust pulse behavior, calibration caveats. |

---

## 2. Candidate / Comparison Sensor Datasheets (`hardware/datasheets/candidates/`)

Collected to ground V1/V2 trade-offs in verified manufacturer specifications (comparing environmental alternatives already profiled on STM32U575 and lower-noise seismic MEMS accelerometers):

| File | Component | Manufacturer | Role in Trade Study | Key Verified Specs |
|---|---|---|---|---|
| [`SHTC3_Datasheet_Sensirion.pdf`](./candidates/SHTC3_Datasheet_Sensirion.pdf) | **SHTC3** (T + RH) | Sensirion | Environmental alternative/companion to BME280 (already profiled in `STM32-POWER-PROFILING`) | 1.62–3.6 V, I²C only, **±0.2 °C / ±2.0 %RH** (tighter T/RH than BME280, but **no barometric pressure**), Sleep **0.3 µA**, Low-Power meas **270 µA** (~0.8 ms → <1 µJ/meas). |
| [`LIS2DW12_Datasheet_ST.pdf`](./candidates/LIS2DW12_Datasheet_ST.pdf) | **LIS2DW12** 3-Axis Accel | STMicroelectronics | Direct ST upgrade over LIS3DH | 1.62–3.6 V, **14-bit** (`0.244 mg/LSB` @ ±2 g), Noise density **90 µg/√Hz** (2.4× quieter than LIS3DH), LP 50 Hz **3 µA**, HP mode **90 µA**, Power-down **50 nA**, 32-level FIFO. |
| [`ADXL362_Datasheet_ADI.pdf`](./candidates/ADXL362_Datasheet_ADI.pdf) | **ADXL362** 3-Axis Accel | Analog Devices | Ultra-low-power wake-on-motion benchmark (referenced in original README) | 1.6–3.5 V, SPI only, **12-bit** (1 mg/LSB @ ±2 g), **512-sample FIFO** (170 XYZ triplets!), Wake-up mode **270 nA**, 100 Hz Normal **1.8 µA** (550 µg/√Hz) / Ultralow Noise **15 µA @ 3.3 V** (**175 µg/√Hz**). |
| [`ADXL355_Datasheet_ADI_RevB.pdf`](./candidates/ADXL355_Datasheet_ADI_RevB.pdf) | **ADXL355** Seismic-Grade MEMS | Analog Devices | V2 scientific/high-sensitivity seismic upgrade | 2.25–3.6 V, SPI/I²C, **20-bit ADC** (**3.9 µg/LSB** @ ±2 g), Ultra-low noise **22.5 µg/√Hz** (~10× quieter than LIS3DH!), 0g temp drift **0.15 mg/°C max**, Measurement **200 µA**, Standby **21 µA**. |

---

## 3. Critical Datasheet Pitfalls & Silicon Errata Checklist

Every single item below was verified directly from the downloaded PDFs and MUST be enforced in firmware & schematic design:

1. **LIS3DH — SDO/SA0 Internal Pull-Up Leakage (`DS Table 3` & `CTRL_REG0 0x1E`):**
   - Pin 7 (`SDO/SA0`) has an internal pull-up (~20.4 kΩ @ 3.6 V, ~30.4 kΩ @ 2.5 V). If tied low in I²C mode (`0x18`) or driven low while idle in SPI mode without setting `SDO_PU_DISC = 1` (`CTRL_REG0 = 0x90`), it leaks **~140–160 µA** continuously!
2. **LIS3DH — FIFO is 10-bit Only (`DS Section 3.6`):**
   - Even when High-Resolution 12-bit mode (`HR = 1`, `LPen = 0`) is enabled, the internal 32-level FIFO stores **10-bit** samples (`4 mg/LSB` @ ±2 g). True 12-bit (`1 mg/LSB`) samples require direct readout from `OUT_X_L..OUT_Z_H` in **Bypass mode**.
3. **LIS3DH — High-Resolution Mode Bandwidth is `ODR/9` (`DS Table 10`):**
   - Normal & LP modes have `BW = ODR/2`, whereas HR mode has `BW = ODR/9` and turn-on time `7/ODR`. Running HR at 25 Hz limits bandwidth to **2.78 Hz** (attenuating 3–12 Hz seismic P-waves!). Use **50 Hz Normal (`BW = 25 Hz`, 11 µA)** for armed sleep and **200 Hz HR (`BW = 22.2 Hz`, 38 µA)** for active 12-bit seismic capture.
4. **LIS3DH — `INT1_THS` Quantization Floor (`DS Table 59`):**
   - At ±2 g FS, `1 LSB = 16 mg`. Hardware wake-up cannot be set below **16 mg** (`INT1_THS = 0x01`).
5. **LIS3DH — Stream-to-FIFO Level Sensitivity & Reset (`AN3308 Section 9.3.4`):**
   - Stream-to-FIFO is **level-sensitive** on `IA`. Always set `LIR_INT1 = 1` (`CTRL_REG5`) so the pre-trigger buffer stays frozen after a brief spike. Always perform a dummy read of `REFERENCE (0x26)` after configuring HPF so static gravity tilt zeroes immediately. Always cycle FIFO through **Bypass (`FM = 00`)** before re-arming Stream-to-FIFO, and allow `2/ODR` after reading `INT1_SRC` for `IA` to deassert.
6. **SX1262 — EU 868 MHz +14 dBm PA Optimal Settings (`DS Table 3-6` & `Table 13-21`):**
   - Leaving `SetPaConfig` at +22 dBm (`0x04, 0x07`) and simply passing `+14 dBm` to `SetTxParams` draws **90 mA**. Using optimal PA settings `SetPaConfig(0x02, 0x02, 0x00, 0x01)` with `SetTxParams(+22, ramp)` achieves +14 dBm at **45 mA** (50% TX current reduction!). Never exceed `paDutyCycle = 0x04` or `hpMax = 0x07` on SX1262 (risk of permanent PA overstress).
7. **SX1262 — All Four Mandatory Silicon Errata (`DS Section 15`):**
   - **15.1 (500 kHz BW):** Clear bit 2 of `0x0889` for 500 kHz LoRa BW; set bit 2 = `1` for all other BWs (125/250 kHz).
   - **15.2 (PA Antenna Mismatch Clamp):** Set bits `[4:1]` of `TxClampConfig (0x08D8)` to `1111` after POR or Cold Start to prevent 5–6 dB premature power back-off.
   - **15.3 (Implicit Header RX Timeout):** Write `0x00` to `0x0902` and set bit 1 of `0x0944` after RX with timeout in implicit mode so the internal RTC timer stops cleanly.
   - **15.4 (Inverted IQ):** Clear bit 2 of `0x0736` when using inverted IQ, set to `1` for standard IQ.
8. **SX1262 — `BUSY` Handshake, Image Calibration & Module Variants:**
   - Never send any SPI opcode while `BUSY == HIGH`. Run `CalibrateImage(0xD7, 0xDB)` for the 863–870 MHz EU band. Verify whether the ordered SX1262 breakout module uses a **TCXO powered by `DIO3`** (`SetDIO3AsTcxoCtrl`) or a passive 32 MHz XTAL, and whether the **RF switch** is controlled by `DIO2` (`SetDIO2AsRfSwitchCtrl`) or external MCU GPIOs.
9. **STM32U575 — Stop 2 SmartRun Domain & Wake-Up Discipline (`DS13737` & `AN5652`):**
   - Only SRD peripherals (`LPTIM1`, `LPTIM3`, `SPI3`, `I2C3`, `ADC4`, `LPUART1`, `LPDMA1`) can operate autonomously in **Stop 2**.
   - Disable `DBGMCU` in Stop/Standby (`HAL_DBGMCU_DisableDBGStopMode()`), configure unused GPIOs as **Analog (`GPIO_MODE_ANALOG`, `NOPULL`)**, enable internal **SMPS (`PWR_SMPS_SUPPLY`)**, power down unused SRAM banks in `PWR_CR2`, and wake directly into **MSIS 16–24 MHz (Range 4)** for fast/low-energy routine cycles without wasting energy locking the 160 MHz PLL.
10. **BME280 — Forced Mode & `CTRL_HUM` Ordering (`DS Section 5.4.3`):**
    - Changes to `CTRL_HUM (0xF2)` only take effect after a subsequent write to `CTRL_MEAS (0xF4)`. Always use **Forced Mode** (sensor automatically returns to 0.1 µA Sleep after one conversion, ~8–9.3 ms at `×1/×1/×1`).

---

## 4. Large Reference Manuals (Linked Externally — Not Committed to Git)

To keep the repository lightweight, large multi-thousand-page MCU reference manuals are linked rather than committed as binaries:

- **STM32U575/U585 Reference Manual (`RM0456`, ~3,400 pages):** <https://www.st.com/resource/en/reference_manual/rm0456-stm32u5-series-armbased-32bit-mcus-stmicroelectronics.pdf>
- **STM32U575/U585 Device Errata (`ES0499`):** <https://www.st.com/resource/en/errata_sheet/es0499-stm32u575xx-and-stm32u585xx-device-errata-stmicroelectronics.pdf>
- **STM32U5 LPBAM Application Note (`AN5645`):** <https://www.st.com/resource/en/application_note/an5645-stm32u5-series-power-optimization-using-lpbam-stmicroelectronics.pdf>
- **Semtech SX1261/2 Hardware Reference Design (`AN1200.40`):** <https://www.semtech.com/products/wireless-rf/lora-connect/sx1262#documentation>
