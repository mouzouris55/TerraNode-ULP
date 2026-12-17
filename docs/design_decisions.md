# TerraNode-ULP — Architecture Decision Records (ADRs)

This document records the core engineering decisions behind the transition of TerraNode-ULP to a professional **STM32U575 + Semtech SX1262** ultra-low-power architecture.

---

## ADR-001: Migrate Main MCU from ESP32-C6 to STM32U575 (Cortex-M33)

- **Status:** Accepted
- **Context:** The original V1 concept targeted ESP32-C6 + ESP-IDF. While ESP32-C6 provides an LP-Core, its deep sleep exits via a full cold boot (~50–250 ms latency, high boot energy spike), its 2.4 GHz radio is unused in field telemetry, and active current is tens of mA. Meanwhile, hands-on university embedded systems work with the **STM32U575ZIT6Q** (NUCLEO-U575ZI-Q) and Nordic PPK2 demonstrated clean, deterministic Stop 2 behavior and native STM32CubeIDE HAL/LL tooling.
- **Decision:** Adopt **STM32U575** (Cortex-M33 with FPU, DSP extensions, internal SMPS) as the primary platform, prototyping on **NUCLEO-U575ZI-Q** and targeting **STM32U575RIT6Q / CIT6Q** on the Phase 4 custom PCB.
- **Consequences:**
  - **Pros:** Stop 2 + RTC (LSE) down to **4.30 µA typ** with full peripheral/SRAM retention and **~20 µs wake-up** (`DS13737`); Run mode **19.5 µA/MHz** (~312 µA @ 16 MHz MSIS Range 4); native Cortex-M33 FPU + CMSIS-DSP for real-time seismic filtering & FFT; hardware `LPTIM1/LPTIM3` pulse counting in Stop 2; zero unused 2.4 GHz radio silicon; unified C/STM32CubeIDE workflow.
  - **Cons:** No built-in Wi-Fi/BLE for local debug (solved via ST-LINK VCP / UART CLI and LoRa downlink); slightly steeper initial peripheral register setup (mitigated by structured modular drivers).

---

## ADR-002: Select Semtech SX1262 (868 MHz) over SX1276/SX1278

- **Status:** Accepted
- **Context:** Earlier prototypes used LILYGO TTGO LoRa32 boards based on the older SX1276. For a 12–18 month battery node, transceiver RX/Sleep currents and PA efficiency directly govern link budget vs battery life.
- **Decision:** Standardize on the **Semtech SX1262** sub-GHz LoRa transceiver (868 MHz EU ISM band) with internal **DC-DC converter enabled** and **Table 13-21 optimal PA settings** for +14 dBm EU operation.
- **Consequences:**
  - **Pros:** LoRa 125 kHz RX current drops to **4.6 mA** (vs ~10–12 mA on SX1276); Warm Sleep retains config at **600 nA**; +14 dBm EU TX draws **45 mA** with optimal PA tuning (`paDutyCycle=0x02, hpMax=0x02`) while still capable of up to +22 dBm (118 mA) where legally allowed; -148 dBm max sensitivity; compact 4×4 mm QFN24.
  - **Cons:** Command/opcode SPI protocol requires strict `BUSY` pin handshaking before every SPI transfer and implementation of four silicon errata workarounds (`DS Rev 2.2 Section 15`).

---

## ADR-003: Isolated Multi-Bus Topology — SPI for LIS3DH & SX1262, Dedicated I²C for External Environmental Pod

- **Status:** Accepted
- **Context:** In the mechanical architecture, the **LIS3DH** seismic sensor and **SX1262** radio reside inside the rigid central enclosure, whereas the **BME280** (or optional **SHTC3**) resides outside in a ventilated Stevenson-screen sensor pod connected via cable. Sharing a single I²C bus across internal and external components risks bus lockup (SDA stuck LOW from outdoor moisture/ESD) blinding the seismic detector, plus slower FIFO reads (400 kHz I²C vs 10 MHz SPI) and continuous pull-up current during transactions.
- **Decision:**
  - **`SPI1`** → Dedicated to **SX1262** (8–16 MHz, Mode 0).
  - **`SPI3`** (SmartRun Domain, Stop 2 LPBAM-capable) → Dedicated to **LIS3DH** (8–10 MHz, 4-wire SPI) with hardware **`INT1` (`EXTI14`)** and **`INT2` (`EXTI15`)**.
  - **`I2C2` (`PF0/PF1`)** → Isolated exclusively for the **External Environmental Pod (BME280 / SHTC3)** at 100 kHz, matching `STM32-POWER-PROFILING` and planned with a load-switched power rail on custom PCB for bus fault recovery.
- **Consequences:**
  - **Pros:** ~25× faster LIS3DH FIFO draining (0.2 ms vs ~4.5 ms); zero pull-up resistors on LIS3DH; physical/electrical fault isolation so an external pod fault cannot halt seismic detection or LoRa telemetry; `SPI3` unlocks future Stop 2 LPBAM autonomous DMA readout.
  - **Cons:** Uses 4 extra MCU pins compared to sharing I²C (trivial on 64–144 pin STM32U575). Note: `CTRL_REG0` `SDO_PU_DISC = 1` must be set to eliminate internal SDO pull-up leakage, and `LIS3DH_CS` must stay HIGH in Stop 2.

---

## ADR-004: Replace ESP32-C6 LP-Core Pulse Counting with Hardware LPTIM1 & LPTIM3 in Stop 2

- **Status:** Accepted
- **Context:** Both the reed-switch anemometer (wind speed) and tipping-bucket rain gauge produce asynchronous pulses while the MCU sleeps. Polling misses events, while waking the CPU on every reed closure wastes energy during storms.
- **Decision:** Route the anemometer to **`LPTIM1_IN1` (`PC0`)** and the rain gauge to **`LPTIM3_IN1` (`PF3`)**, both configured in external clock counter mode inside the STM32U575 SmartRun Domain (fully functional in **Stop 2** per `AN5652 Table 5`), backed by hardware RC debouncing (`10 kΩ` + `100 nF`) and high-value pull-ups (or low-energy pull-up strategy).
- **Consequences:**
  - **Pros:** Zero CPU wake-ups per wind/rain pulse; zero separate coprocessor toolchain; deterministic 16-bit hardware accumulation read out once per telemetry interval.
  - **Cons:** Requires Stop 2 (not Stop 3/Standby) while active pulse counting is enabled — well within budget (~4.3–8 µA typ).

---

## ADR-005: Hybrid Two-Stage Seismic Sensing Strategy on LIS3DH (Stream-to-FIFO Armed Sleep → 12-Bit Bypass Active Capture)

- **Status:** Accepted
- **Context:** Deep datasheet analysis of `LIS3DH` (`DocID17530 Rev 2` & `AN3308 Rev 3`) revealed two crucial hardware constraints:
  1. High-Resolution (12-bit) mode sets `BW = ODR/9`, meaning low ODRs (e.g. 25 Hz HR → `BW = 2.78 Hz`) attenuate 3–12 Hz seismic waves.
  2. The 32-level FIFO is **strictly 10-bit** (`4 mg/LSB` @ ±2 g), truncating the bottom 2 bits of 12-bit HR data.
- **Decision:** Split seismic acquisition into two specialized hardware configurations:
  - **Armed Sleep (MCU in Stop 2):** LIS3DH in **50 Hz Normal Mode (10-bit, `BW = 25 Hz`, 11 µA)** with **Internal High-Pass Filter ON (`0.2 Hz` or `0.5 Hz`)**, latched `INT1` (`LIR_INT1 = 1`), and **`Stream-to-FIFO`** (`FM = 11`, `TR = 0`). Captures **30 pre-trigger samples (0.60 s)** + trigger + 1 post-trigger sample automatically before freezing.
  - **Active Verification (MCU woken via `EXTI14` in ~20 µs):** Immediately drain the 32 pre-trigger samples over 8–10 MHz SPI, then switch LIS3DH to **Bypass Mode + 200 Hz High-Resolution 12-bit (`BW = 22.2 Hz`, `1 mg/LSB`, 38 µA)** with internal HPF bypassed (`FDS = 0`) so the Cortex-M33 FPU executes exact 32-bit floating-point **0.7–12 Hz Butterworth bandpass**, **STA/LTA**, **512-pt CMSIS-DSP RFFT spectral ratio**, **duration**, **crest factor**, and **Pseudo-Arias intensity** before approving a LoRa alert.
- **Consequences:**
  - **Pros:** Zero lost P-wave onset samples during MCU wake-up; true 12-bit (`1 mg/LSB`) precision during DSP verification (4× better quantization than FIFO-only designs); only **11 µA** continuous sensor draw during armed sleep; drastic reduction of false LoRa alarms from knocks, wind gusts, and trucks.
  - **Cons:** Hardware wake threshold remains quantized by LIS3DH `INT1_THS` (`16 mg/LSB` @ ±2 g → realistic detection floor ~MMI IV–V+ / nearby M3–4+ earthquakes). Documented honestly in `docs/seismic_architecture.md` with a clean V2 upgrade path to **LIS2DW12** (90 µg/√Hz) or **ADXL355** (22.5 µg/√Hz, 20-bit).

---

## ADR-006: Environmental Sensor Flexibility (BME280 Baseline vs SHTC3 Evaluation)

- **Status:** Accepted (Open to Bench Comparison)
- **Context:** BME280 provides Temperature, Humidity, and Barometric Pressure over I²C/SPI (0.1 µA sleep, Forced Mode ~8 ms). In `STM32-POWER-PROFILING`, SHTC3 is also being profiled alongside BME280 and offers superior temperature/humidity accuracy (±0.2 °C / ±2 %RH vs ±1 °C / ±3 %RH) and ultra-fast <1 ms low-power reads, though without barometric pressure.
- **Decision:** Keep **BME280** (I²C Forced Mode on isolated `I2C2`) as the V1 environmental baseline because atmospheric pressure is a V1 requirement, while keeping the `I2C2` environmental driver layer modular so **SHTC3** (or a **SHTC3 + BMP581** pair) can be swapped or compared directly on the PPK2 without changing the core firmware architecture.
