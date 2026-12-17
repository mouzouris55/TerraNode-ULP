# TerraNode-ULP — Engineering Development Log

---

## 2026-12-17 — Phase 1: Architecture Pivot to STM32U575 + Semtech SX1262 & Seismic Deep Dive

### Summary of Work Completed
1. **Platform Migration (ESP32-C6 → STM32U575 + SX1262):**
   - Aligned TerraNode-ULP with the university embedded systems STM32U575 (`NUCLEO-U575ZI-Q`, `STM32U575ZIT6Q` Cortex-M33 with internal SMPS) and Nordic PPK2 profiling workflow established in `STM32-POWER-PROFILING`.
   - Documented complete hardware architecture, zero-conflict Nucleo-144 pinout, SmartRun Domain `LPTIM1`/`LPTIM3` background pulse counting in Stop 2, isolated `SPI1`/`SPI3`/`I2C2` bus topology, theoretical datasheet power budget (~19–23 µA armed sleep, ~40 µA avg baseline), and V2 binary telemetry framing in [`hardware/architecture/system_architecture.md`](../hardware/architecture/system_architecture.md).
   - Recorded six formal Architecture Decision Records (`ADR-001` through `ADR-006`) in [`docs/design_decisions.md`](design_decisions.md).

2. **Official Datasheet & Errata Collection (`hardware/datasheets/`):**
   - Downloaded and verified official manufacturer PDFs for: `STM32U575` (`DS13737 Rev 10`), `AN5652`, `NUCLEO-U575ZI-Q` (`UM2861 Rev 10`), `SX1261/2` (`Rev 2.2`), `LIS3DH` (`DocID17530 Rev 2`), `AN3308` (`Rev 3`), `BME280` (`BST-BME280-DS001-23`), `GP2Y1010AU0F` (DS + App Note), plus benchmark candidates `SHTC3`, `LIS2DW12`, `ADXL362`, and `ADXL355`.
   - Compiled all verified specs and ten critical hardware/silicon pitfalls (including LIS3DH 10-bit FIFO truncation, `BW = ODR/9` in HR mode, `CTRL_REG0` pull-up leakage, SX1262 +14 dBm PA optimal settings saving 50% TX current, and all four SX1262 Section 15 silicon errata) in [`hardware/datasheets/DATASHEET_INDEX.md`](../hardware/datasheets/DATASHEET_INDEX.md).

3. **Seismic Detection Deep Dive & Physics-Based Simulation:**
   - Authored [`docs/seismic_architecture.md`](seismic_architecture.md) detailing exact LIS3DH armed sleep (`50 Hz Normal` + `0.5 Hz HPF` + `LIR_INT1 = 1` + `Stream-to-FIFO` capturing 0.60 s pre-trigger history) transitioning to active `200 Hz 12-bit HR Bypass` capture + Cortex-M33 CMSIS-DSP verification.
   - Built and ran [`tests/seismic_sim/seismic_detector_sim.py`](../tests/seismic_sim/seismic_detector_sim.py) across 10 scenarios / 500 Monte Carlo trials.
   - **Key discoveries caught by simulation before writing C code:**
     - `INT1_DURATION = 2` (60 ms @ 50 Hz) misses fast 6–10 Hz P-waves and borderline MMI IV shaking; setting `INT1_DURATION = 0` (20 ms, still 14.5 σ above quiet noise) achieved `0/50` quiet false wakes and `50/50` MMI IV–VI wakes.
     - Naive continuous STA/LTA fails on sleep-to-wake nodes when a P-wave already occupies the pre-trigger FIFO or slowly raises LTA before the S-wave; switching to a site-bounded pre-trigger baseline + **Frozen-LTA** (`freeze >= 1.8`) achieved **500/500 (100%)** separation across knocks, in-band 7.5 Hz door slams, footsteps, wind pole sway, heavy trucks, MMI III HW floor, and MMI IV–VI earthquakes.

### Open Hardware Confirmations Before Starting Phase 2 (Bench Bring-Up)
- Exact **SX1262 breakout module** ordered (TCXO on `DIO3` vs passive 32 MHz XTAL; `DIO2` automatic RF switch vs external `TXEN`/`RXEN` pins).
- Exact **LIS3DH breakout board** pin availability (whether `CS`, `SDO`, `INT1`, and `INT2` are all broken out cleanly for 4-wire SPI).
- **V1 Phase 2 Bench Scope:** Confirm starting Phase 2 strictly with the core 4-chip bench (`STM32U575` + `SX1262` + `LIS3DH` + `BME280`), adding anemometer/rain/wind-vane/dust later in Phase 2b.
