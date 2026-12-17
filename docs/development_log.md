# TerraNode-ULP — Engineering Development Log

---

## 2026-12-17 — Phase 1: STM32U575 + SX1262 Architecture, Datasheet Audit & Seismic Design

### Completed
1. **Clean V1 Scope Locked:** Focused strictly on **STM32U575** (`NUCLEO-U575ZI-Q` prototype) + **Semtech SX1262** (868 MHz LoRa) + **ST LIS3DH** (4-wire SPI + `INT1`/`INT2`) + **Bosch BME280** (isolated `I2C2`) + gated `VBAT` monitor on a single **3.3 V** rail. Weather/dust sensors and alternative accelerometers moved cleanly to V2.
2. **Official Datasheets Collected (`hardware/datasheets/`):** `STM32U575` (`DS13737 Rev 10`), `AN5652`, `NUCLEO-U575ZI-Q` (`UM2861 Rev 10`), `SX1261/2` (`Rev 2.2`), `LIS3DH` (`DocID17530 Rev 2`), `AN3308` (`Rev 3`), and `BME280` (`Rev 1.23`), indexed in [`hardware/datasheets/DATASHEET_INDEX.md`](../hardware/datasheets/DATASHEET_INDEX.md).
3. **Seismic Architecture & Simulation Verified:** Documented LIS3DH register setup and Cortex-M33 DSP verification in [`docs/seismic_architecture.md`](seismic_architecture.md) and validated across 10 scenarios / 500 Monte Carlo trials in [`tests/seismic_sim/seismic_detector_sim.py`](../tests/seismic_sim/seismic_detector_sim.py) (`10/10` single-seed, `500/500` Monte Carlo pass).

### Next Step (Before Phase 2 Firmware)
- Confirm exact ordered **SX1262 breakout module** (TCXO vs XTAL, `DIO2` RF switch vs external `TXEN`/`RXEN`) and **LIS3DH breakout** SPI pin availability (`CS`, `SDO`, `INT1`, `INT2`).
