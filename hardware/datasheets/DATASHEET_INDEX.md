# TerraNode-ULP V1 — Datasheet & Errata Index

Official manufacturer documentation for the **four core V1 components** (`STM32U575`, `SX1262`, `LIS3DH`, `BME280`).

## 1. Collected Official PDFs (`hardware/datasheets/`)

| File | Component | Revision | Key Verified Specs (3.3 V, 25 °C) |
|---|---|---|---|
| [`STM32U575_Datasheet_DS13737_ST.pdf`](./STM32U575_Datasheet_DS13737_ST.pdf) | **STM32U575xx** (Cortex-M33, SMPS) | `DS13737` Rev 10 | 1.71–3.6 V, 160 MHz FPU+DSP. SMPS: Run **19.5 µA/MHz**, Stop 2 + LSE RTC **4.3–8.2 µA**, wake-up **~20 µs**. |
| [`STM32U5_AN5652_PowerOptimization_ST.pdf`](./STM32U5_AN5652_PowerOptimization_ST.pdf) | **STM32U5 Power Guide** | `AN5652` | SMPS efficiency, 1-way ICACHE, SRAM power-down (`PWR_CR2`), MSIS 16 MHz wake without PLL. |
| [`NUCLEO-U575ZI-Q_UM2861_ST.pdf`](./NUCLEO-U575ZI-Q_UM2861_ST.pdf) | **NUCLEO-U575ZI-Q** (MB1549) | `UM2861` Rev 10 | `STM32U575ZIT6Q` (LQFP144, SMPS), `JP5` (`IDD` PPK2 jumper), on-board **32.768 kHz LSE crystal (`X2`)**, Zio pinout. |
| [`SX1261-2_Datasheet_Rev2.2_Semtech.pdf`](./SX1261-2_Datasheet_Rev2.2_Semtech.pdf) | **Semtech SX1262** (868 MHz LoRa) | `Rev 2.2` (Dec 2024) | 1.8–3.7 V, SPI up to 16 MHz + `BUSY`. DC-DC: Warm Sleep **600 nA**, LoRa 125 kHz RX **4.6 mA**, TX @ +14 dBm **45 mA** (optimal PA) / +22 dBm **118 mA**. |
| [`LIS3DH_Datasheet_ST.pdf`](./LIS3DH_Datasheet_ST.pdf) | **ST LIS3DH** (3-Axis MEMS) | `DocID17530` Rev 2 | 1.71–3.6 V, SPI 10 MHz / I²C 400 kHz, ±2 g FS, **220 µg/√Hz** noise. Power-down **0.5 µA**, 50 Hz Normal **11 µA**, 200 Hz HR **38 µA**. 32-level 10-bit FIFO. |
| [`LIS3DH_AN3308_AppNote_ST.pdf`](./LIS3DH_AN3308_AppNote_ST.pdf) | **LIS3DH App Note** | `AN3308` Rev 3 | HPF cutoff table (`Table 11`: 0.5 Hz @ 50 Hz ODR), `REFERENCE (0x26)` dummy read, `INT1` wake-up, `Stream-to-FIFO` rules. |
| [`BME280_Datasheet_Bosch.pdf`](./BME280_Datasheet_Bosch.pdf) | **Bosch BME280** (T / RH / P) | `Rev 1.23` (Jan 2022) | 1.71–3.6 V, I²C / SPI. Sleep **0.1 µA**, Forced Mode (`×1/×1/×1`) **~8 ms** conversion, auto-returns to sleep. |

---

## 2. Must-Remember Hardware Rules & Silicon Errata

1. **LIS3DH `CTRL_REG0 = 0x90`:** Disconnects internal `SDO/SA0` pull-up — avoids **~150 µA** continuous leakage.
2. **LIS3DH 10-bit FIFO & `BW = ODR/9`:** FIFO stores 10-bit (`4 mg/LSB`) only; HR 12-bit mode has `BW = ODR/9`. Use **50 Hz Normal (`BW = 25 Hz`, 11 µA)** during sleep (`Stream-to-FIFO`) and switch to **200 Hz HR Bypass (`BW = 22.2 Hz`, 12-bit, 38 µA)** after wake-up.
3. **LIS3DH `INT1` Latch + `REFERENCE`:** Set `LIR_INT1 = 1` so Stream-to-FIFO stays frozen until read, and dummy-read `REFERENCE (0x26)` after enabling HPF to cancel gravity/tilt immediately.
4. **SX1262 EU +14 dBm PA Optimal Settings (`Table 13-21`):** Use `SetPaConfig(0x02, 0x02, 0x00, 0x01)` + `SetTxParams(+22, ramp)` to cut +14 dBm TX current from **90 mA → 45 mA**. Always enable **DC-DC** (`SetRegulatorMode(0x01)`).
5. **SX1262 Section 15 Errata:** Always apply fixes for `0x0889` (BW ≠ 500 kHz), `0x08D8` (PA mismatch clamp), `0x0902/0x0944` (implicit RX timeout), and `0x0736` (IQ polarity). Never talk over SPI while `BUSY == HIGH`.
6. **STM32U575 Stop 2 Hygiene:** Enable internal **SMPS**, disable `DBGMCU` in Stop mode, park unused GPIOs as `ANALOG`, and wake at **MSIS 16 MHz (Range 4)** without locking the 160 MHz PLL for routine cycles.
7. **BME280 Forced Mode:** Always write `CTRL_HUM (0xF2)` **before** `CTRL_MEAS (0xF4)`; Forced Mode automatically drops back to `0.1 µA` Sleep after measurement.

---

## 3. External Reference Manuals (Linked Only)

- **STM32U575 Reference Manual (`RM0456`):** <https://www.st.com/resource/en/reference_manual/rm0456-stm32u5-series-armbased-32bit-mcus-stmicroelectronics.pdf>
- **STM32U575 Device Errata (`ES0499`):** <https://www.st.com/resource/en/errata_sheet/es0499-stm32u575xx-and-stm32u585xx-device-errata-stmicroelectronics.pdf>
