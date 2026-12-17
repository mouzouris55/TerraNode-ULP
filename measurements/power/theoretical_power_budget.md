# TerraNode-ULP V1 — Theoretical Datasheet Power Budget & Battery Life Analysis

**Platform:** `STM32U575ZIT6Q` (Internal SMPS) + `Semtech SX1262` (DC-DC, 868 MHz) + `ST LIS3DH` + `Bosch BME280`  
**Supply Voltage:** Single **3.3 V** rail (1S2P 18650 Li-Ion pack: `6000–6500 mAh`, `80%` usable = `4800–5200 mAh`)  
**Reproducible Calculator:** [`measurements/power/power_budget_calc.py`](./power_budget_calc.py)

> **Engineering Note:** All numbers below are **theoretical calculations from official manufacturer datasheets** (`DS13737 Rev 10`, `SX1261-2 Rev 2.2`, `LIS3DH DocID17530 Rev 2`, `BME280 Rev 1.23`). Every row will be verified and updated with real **Nordic PPK2** bench measurements in Phase 3.

---

## 1. Component-by-Component Datasheet Table (@ 3.3 V)

### 1.1 Armed Deep Sleep Baseline (99.9%+ of Node Lifetime)

| Component | Operating Mode | Datasheet Source | Current @ 25 °C | Current @ 55 °C | Greece Outdoor Weighted Avg* |
|---|---|---|---|---|---|
| **STM32U575ZIT6Q** | **Stop 2** + LSE 32.768 kHz RTC + **All SRAM** (SMPS) | `DS13737 Table 58` | `8.60 µA` | `20.00 µA` | **`11.89 µA`** |
| *(Optional opt.)* | *Stop 2 + LSE RTC + 64 KB SRAM2 only (`PWR_CR2`)* | *`DS13737 Table 58/65`* | *`4.50 µA`* | *`11.20 µA`* | *`6.41 µA`* |
| **ST LIS3DH** | **50 Hz Normal Mode** (`BW = 25 Hz`, HPF + `Stream-to-FIFO` armed, `CTRL_REG0=0x90`) | `DocID17530 Table 12` | `11.00 µA` | `11.00 µA` | **`11.00 µA`** |
| **Semtech SX1262** | **Warm Sleep** (configuration retained) | `DS Rev 2.2 Table 3-5` | `0.60 µA` | `0.60 µA` | **`0.60 µA`** |
| **Bosch BME280** | **Sleep Mode** (auto-entered after Forced Mode) | `BST-BME280 Table 1` | `0.10 µA` | `0.10 µA` | **`0.10 µA`** |
| **3.3 V Regulator** | ULP LDO / Buck quiescent current ($I_q$, e.g. MCP1700 / TPS62840) | Typical ULP reg | `2.00 µA` | `2.00 µA` | **`2.00 µA`** |
| **PCB Leakage** | Decoupling caps, ESD diodes, gated-VBAT MOSFET off-leakage | Engineering margin | `1.50 µA` | `1.50 µA` | **`1.50 µA`** |
| **TOTAL ARMED SLEEP** | **Default (All SRAM retained)** | **Sum** | **`23.80 µA`** | **`35.20 µA`** | **`27.09 µA`** |
| *(Optimized SRAM2)* | *(64 KB SRAM2 retained)* | *(Sum)* | *`19.70 µA`* | *`26.40 µA`* | *`21.61 µA`* |

*\*Greece Outdoor Weighted Average models: 50% time at ~20–25 °C, 35% at ~35–40 °C, and 15% inside a hot 55 °C summer enclosure.*

---

### 1.2 Active Burst Energy Per Event (@ 3.3 V)

| Event / Phase | Current Draw | Duration | Charge per Event ($\mu\text{As}$) | Notes |
|---|---|---|---|---|
| **STM32U575 Wake + Run** | `312 µA` (`19.5 µA/MHz × 16 MHz`, SMPS Range 4) | `15 ms` | `4.71 µAs` | No 160 MHz PLL lock needed! |
| **BME280 Forced Read** | `~500 µA` avg + `700 µA` I²C pull-ups (`1.5 ms`) | `8.5 ms` | `5.30 µAs` | `×1/×1/×1` oversampling, auto-sleep |
| **VBAT MOSFET + ADC** | `~33 µA` divider + ADC burst | `1 ms` | `0.03 µAs` | Negligible |
| **SX1262 TX (20 B, SF7, +14 dBm opt)** | **`45 mA`** (`Table 13-21` PA optimal) | `56.6 ms` | **`2,549 µAs`** | Best urban/medium-range efficiency |
| **SX1262 TX (20 B, SF9, +14 dBm opt)** | **`45 mA`** (`Table 13-21` PA optimal) | `185.3 ms` | **`8,340 µAs`** | Balanced long-range baseline |
| **SX1262 TX (20 B, SF10, +14 dBm opt)** | **`45 mA`** (`Table 13-21` PA optimal) | `370.7 ms` | **`16,683 µAs`** | Deep rural / obstructed link |
| **SX1262 TX (20 B, SF12, +14 dBm opt)** | **`45 mA`** (`Table 13-21` PA optimal) | `1318.9 ms` | **`59,352 µAs`** | Extreme link budget only |
| **SX1262 RX1 Time-Sync Window** | **`4.6 mA`** (LoRa 125 kHz, DC-DC ON) | `150 ms` | **`690 µAs`** | 12× cheaper than an SF9 TX! |
| **Seismic Wake & Check (I²C, 4 s avg)** | LIS3DH +27 µA, Stop 1 ~40 µA, I²C + 6 ms DSP | `4.0 s` | **`416 µAs`** | Early-abort at 2.5 s for knocks |

---

## 2. Reporting Interval Sweep (I²C Sensors, SF9, +14 dBm Optimal, Greece Outdoor Avg)

Assumes: `STM32U575` All-SRAM Stop 2, **LIS3DH + BME280 on I²C**, `SF9 / BW 125 kHz`, `150 ms` RX1 Time-Sync window every 4th packet (1/hour), 3 seismic verification wakes/day, **6500 mAh pack** (`80%` usable = `5200 mAh`, `2.5%/yr` Li-Ion self-discharge = **`18.55 µA`** equivalent):

| Interval | Sleep Avg | LoRa TX (SF9) | LoRa RX1 (1/hr) | BME+MCU | Seismic | **Electronic Total** | **+ Battery Self-Disch.** | **Theoretical Life** |
|---|---|---|---|---|---|---|---|---|
| **5 min** | `27.09 µA` | `27.81 µA` | `0.57 µA` | `0.033 µA` | `0.01 µA` | **`55.52 µA`** | `74.07 µA` | `96.1 mo` (`8.0 yrs`) |
| **10 min** | `27.09 µA` | `13.90 µA` | `0.29 µA` | `0.017 µA` | `0.01 µA` | **`41.31 µA`** | `59.86 µA` | `118.9 mo` (`9.9 yrs`) |
| **15 min ★** | `27.09 µA` | **`9.27 µA`** | **`0.19 µA`** | **`0.011 µA`** | `0.01 µA` | **`36.58 µA`** | **`55.13 µA`** | **`129.1 mo` (`10.8 yrs`)** |
| **30 min** | `27.09 µA` | `4.63 µA` | `0.10 µA` | `0.006 µA` | `0.01 µA` | **`31.84 µA`** | `50.39 µA` | `141.3 mo` (`11.8 yrs`) |
| **60 min** | `27.09 µA` | `2.32 µA` | `0.05 µA` | `0.003 µA` | `0.01 µA` | **`29.47 µA`** | `48.02 µA` | `148.2 mo` (`12.4 yrs`) |

### Recommended Ideal Reporting Interval: **15 Minutes** (Dynamic: `5–60 min`)
- At **5 minutes**, LoRa TX (`27.8 µA`) equals the entire sleep baseline.
- At **15 minutes**, LoRa TX drops to **`9.27 µA`** (~25% of electronic draw), giving **96 environmental readings/day** (every quarter hour) while sitting near the diminishing-returns knee of the battery self-discharge curve.
- Moving from **15 min → 60 min** sacrifices 4× time resolution while only saving ~13% total effective current (`55.1 → 48.0 µA`).
- Because the Gateway can update the interval dynamically via the RX1 downlink (`docs/time_sync_architecture.md`), the node can default to **15 min**, speed up to **5 min** during active weather/testing, or drop to **30–60 min** automatically when `VBAT < 3.4 V`.

---

## 3. Spreading Factor, PA Optimization & Bus Comparisons (15 min Interval)

### 3.1 LoRa Spreading Factor & PA Tuning Impact (RX1 every packet = `0.77 µA`)

| LoRa Configuration (20 B Payload) | Time-on-Air | LoRa TX Avg | Electronic Total | + Self-Disch. | Theoretical Life |
|---|---|---|---|---|---|
| `SF7  / +14 dBm` (PA Optimal `45 mA`) | `56.6 ms` | `2.83 µA` | `30.71 µA` | `49.26 µA` | `12.0 yrs` |
| **`SF9  / +14 dBm` (PA Optimal `45 mA`)** | **`185.3 ms`** | **`9.27 µA`** | **`37.15 µA`** | **`55.70 µA`** | **`10.7 yrs`** |
| `SF10 / +14 dBm` (PA Optimal `45 mA`) | `370.7 ms` | `18.54 µA` | `46.42 µA` | `64.97 µA` | `9.1 yrs` |
| `SF12 / +14 dBm` (PA Optimal `45 mA`) | `1318.9 ms` | `65.95 µA` | `93.83 µA` | `112.38 µA` | `5.3 yrs` |
| `SF9  / +14 dBm` (**UNOPTIMIZED `90 mA`**) | `185.3 ms` | `18.54 µA` | `46.42 µA` | `64.97 µA` | `9.1 yrs` *(2× TX waste!)* |
| `SF10 / +22 dBm` (Max PA `118 mA`) | `370.7 ms` | `48.60 µA` | `76.49 µA` | `95.04 µA` | `6.2 yrs` |

### 3.2 LIS3DH on I²C vs. SPI — Power Impact
With **5 seismic verification wakes/day** (4 s avg capture @ 200 Hz):
- **LIS3DH on I²C (400 kHz, 4.7 kΩ pull-ups):** `0.024 µA` average → **virtually identical power** to SPI (`0.016 µA`)!
- **Takeaway:** Keeping both `LIS3DH` and `BME280` on **I²C2** on the bench prototype (`NUCLEO-U575ZI-Q`) has **zero meaningful battery penalty** (as long as `CTRL_REG0 = 0x90` disconnects the internal SA0 pull-up!). Separating `LIS3DH` onto `SPI3` on the final custom PCB is purely for **fault isolation** (so an outdoor BME280 cable short cannot lock up the seismic bus) and faster 0.2 ms FIFO reads.

### 3.3 Time-Sync RX1 Window Power Cost (`150 ms` @ `4.6 mA` DC-DC)
- **Every single packet (every 15 min):** **`+0.77 µA`** (~2% of electronic budget — almost free!)
- **Every 4th packet (every 1 hour):** **`+0.19 µA`**
- **Once per day (every 96th packet):** **`+0.008 µA`**

---

## 4. Realistic Field Autonomy Range (Honest Derating)

Datasheet numbers never tell the whole story — real 18650 Li-Ion packs suffer calendar aging (~5–7 year practical ceiling regardless of low current), cold winter capacity loss, PCB humidity leakage, and occasional LoRa retries. Modeling a **6000 mAh** 1S2P pack (`80%` usable = `4800 mAh`, `15 min`, `SF9`, `150 ms` RX1 every packet):

| Scenario | Electronic Avg | + Self-Disch. | Effective Current | **Projected Autonomy** |
|---|---|---|---|---|
| **Datasheet Nominal** | `37.2 µA` | `17.1 µA` | `54.3 µA` | ~10.1 yrs *(capped by Li-Ion cell calendar life ~5–7 yrs)* |
| **Realistic Conservative (2× field penalty)** | `74.3 µA` | `17.1 µA` | `91.4 µA` | **~6.0 years (72 months)** |
| **Harsh Worst-Case (3× penalty: hot/cold/retries)** | `111.5 µA` | `17.1 µA` | `128.6 µA` | **~4.3 years (51 months)** |

**Conclusion:** The **12–18 month V1 target** is exceeded by a **3×–4× safety margin** on 1S2P 18650 (and would even be comfortably met on a single **1S1P 3000 mAh** cell!).
