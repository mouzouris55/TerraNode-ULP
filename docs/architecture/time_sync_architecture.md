# TerraNode-ULP V1 — Time Synchronization & Dynamic Config Architecture

**Concept:** Class-A **Post-TX RX1 Downlink Window** with **Deterministic Air-Time Compensation** + **STM32U575 Hardware `RTC_CALR` Drift Calibration**

---

## 1. Why Pure Crystal Clocks Drift (and Why GPS Is Overkill)

| Timekeeping Approach | Typical Accuracy / Drift | Added Power Cost | BOM / Hardware Complexity | Verdict for TerraNode V1 |
|---|---|---|---|---|
| **Standard 32.768 kHz LSE Crystal** (`±20 ppm`, on NUCLEO-U575ZI-Q) | `±20 ppm` @ 25 °C = **~52 s/month**; outdoor Greece temp swing (`-5 °C` to `+55 °C`) adds parabolic shift `-0.035 ppm/°C² × (ΔT)²` → **~1.5–2.5 min/month** | `~0.3 µA` (already in Stop 2) | Zero extra parts | Good short-term clock, **needs periodic sync** |
| **External TCXO RTC** (e.g. `DS3231` / `RV-3032-C7`, `±2 ppm`) | **~5.2 s/month** (~1 min/year) | `+1.0 – 2.0 µA` continuous | Extra IC + I²C wiring + €3–6 | Still drifts over months without sync |
| **GPS / GNSS Module** (1 fix/day @ 30 mA × 30 s) | `< 100 µs` | **`+10.4 µA` avg** (plus cold-fix spikes > 1 mAh!) | Expensive module + sky-view antenna + bad indoors/forest | **Overkill** for a node that already has a Gateway! |
| **Gateway RX1 Downlink Time Sync (Recommended!)** | **±1 – 5 ms** (with ToA compensation) + auto `RTC_CALR` crystal trim! | **`+0.01 – 0.77 µA`** (SX1262 DC-DC RX = 4.6 mA) | **Zero extra hardware!** (Gateway already has Internet/NTP or 1 central GPS) | **Best-in-class ULP solution** (same principle as LoRaWAN Class A!) |

---

## 2. How the Gateway RX1-Window Protocol Works

Right after the Node transmits its normal periodic uplink, the Gateway (which is mains-powered and synced to **NTP** or a single central GPS) immediately replies inside a tightly timed **RX1 Window** with both **Real-Time Clock sync** and **Dynamic Control Flags** (such as a new sleep interval or seismic threshold):

```text
   NODE (STM32U575 + SX1262)                                 GATEWAY (NTP-Synced)
   =========================                                 ====================
 1. Wake from Stop 2, read BME280
 2. SX1262 TX Uplink (seq #42) ─────────── LoRa Air ────────► 3. Gateway receives Uplink
    [DIO1: TxDone]                                               (captures RxDone timestamp)
    └─► Start local timer: RX1_DELAY (e.g. 200 ms)           4. Gateway checks queued user
        (MCU stays in Stop 2 during delay!)                      config (new interval, flags)
                                                             5. At t = RxDone + RX1_DELAY:
 6. Wake after RX1_DELAY (~195 ms)                               Gateway stamps T_gw_tx (UTC ms),
    Open SX1262 RX Window (150 ms @ 4.6 mA)                      packs Downlink (16 bytes),
    ◄───────────────────────── LoRa Downlink (ToA_dn) ─────────  calls SX1262 SetTx()
 7. [DIO1: RxDone] → EXTI13 ISR fires!
    └─► IMMEDIATELY latch local RTC_SSR (t_rx_done)
        BEFORE reading SPI or parsing bytes!
 8. Read 16-byte Downlink over SPI1, verify CRC-16
 9. Compute exact true time:
      T_true = T_gw_tx + ToA_dn(SF, BW, CR, 16B) + t_cal
    Apply RTC update & dynamic config flags
10. SX1262 Warm Sleep (600 nA) → STM32 Stop 2
```

### Smart Power Policy: When to Open RX1?
- **Every packet (15 min):** Costs only **`0.77 µA`** — allows the user to change the node's interval or settings within at most 15 minutes!
- **Sync-only schedule (e.g., every 4th packet = 1 hr, or once/day):** Costs **`0.19 µA`** (1/hr) or **`0.008 µA`** (1/day). The Node sets a `RX_OPEN` flag bit in the Uplink header whenever it plans to listen in RX1, so the Gateway knows exactly when to transmit!

---

## 3. Exact Latency Breakdown & Air-Time Compensation

When the Gateway sends its timestamp inside the Downlink packet, **four delays** sit between the moment the Gateway writes the timestamp and the moment the Node finishes reading it:

| Delay Component | Typical Magnitude | Deterministic? | How We Cancel It |
|---|---|---|---|
| **1. RF Propagation Delay ($t_{\text{prop}}$)** | `3.3 µs / km` (at 10 km = `33 µs`) | Negligible | Ignored (`< 0.05 ms` even at 15 km) |
| **2. LoRa Time-on-Air ($t_{\text{ToA}}$)** | **Huge!** For 16-byte Downlink (`BW=125 kHz, CR=4/5`):<br>• `SF7`: **`46.34 ms`**<br>• `SF9`: **`164.86 ms`**<br>• `SF10`: **`329.73 ms`** | **100% Exact!** | Calculated analytically from Semtech `DS Sec 6.1.4` (or lookup table by SF) and **added directly** to $T_{\text{gw\_tx}}$! |
| **3. Gateway SPI + PA Ramp + Demod Pipeline ($t_{\text{cal}}$)** | `~1.0 – 3.0 ms` | **Fixed constant** per SF/BW | Measured **once on the bench** with a logic analyzer between Gateway `SetTx` and Node `DIO1 RxDone`, stored as constant `t_cal_ms`! |
| **4. Node SPI Read + CRC + Parsing ($t_{\text{parse}}$)** | `~0.5 – 2.0 ms` | Variable in SW | **100% Eliminated** by latching STM32U575 `RTC_SSR` **inside the `EXTI13` (`DIO1 RxDone`) hardware interrupt**, *before* reading the SX1262 buffer! |

### Resulting Precision
$$T_{\text{true}}(\text{at } t_{\text{rx\_done}}) = T_{\text{gw\_tx}} + t_{\text{ToA}}(\text{SF, BW, CR, len}) + t_{\text{cal}}$$

When the Node applies the offset $\Delta T = T_{\text{true}} - T_{\text{node}}(t_{\text{rx\_done}})$ (plus the tiny elapsed time between `EXTI13` ISR and the RTC write register update):
- **Achievable clock accuracy:** **±1 to ±3 milliseconds** (1000× better than needed for environmental logging, and even accurate enough to compare P-wave / S-wave arrival times across multiple TerraNode units in V2!).

---

## 4. Bonus: Automatic STM32U575 Crystal Drift Calibration (`RTC_CALR`)

Even better than just resetting the clock: the **STM32U575 RTC** has a dedicated **Smooth Digital Calibration Register (`RTC_CALR`)** (`RM0456`, step size `1 / 2^20 ≈ 0.9537 ppm`, range `-487 ppm` to `+488 ppm`).

1. On Sync #1 ($t_0$), Node sets RTC accurately.
2. On Sync #2 (e.g. 24 hours later = `86,400 s`), before correcting the clock, Node measures its drift error $\Delta T$ (e.g. `+1.73 s` over `86,400 s` = `+20.0 ppm`).
3. Node computes `cal_steps = round(drift_ppm / 0.9537)` and writes it to `RTC_CALR`.
4. **Result:** The STM32U575 automatically inserts/skips individual 32.768 kHz pulses in hardware! Even if the Gateway goes offline for **30 days**, the Node's cheap standard crystal now behaves like a **±2 ppm TCXO** at **zero extra power and zero BOM cost**!

---

## 5. Compact Downlink Packet Format (`pkt_type = 0x81`, 16 Bytes Total)

| Offset | Field | Type | Size | Purpose |
|---|---|---|---|---|
| 0 | `proto_ver` | `uint8_t` | 1 B | Protocol version (`0x02`) |
| 1 | `pkt_type` | `uint8_t` | 1 B | `0x81` = Gateway ACK + Time Sync + Config |
| 2 | `node_id` | `uint16_t` | 2 B | Target Node ID (ignores packets for other nodes) |
| 4 | `ack_seq_num` | `uint16_t` | 2 B | Echoes Uplink `seq_num` (confirms delivery!) |
| 6 | `cmd_flags` | `uint8_t` | 1 B | Bitmask: `b0=SYNC_TIME`, `b1=SET_INTERVAL`, `b2=SET_SEIS_THS`, `b3=SET_SF`, `b4=REQ_DIAG` |
| 7 | `unix_time_s` | `uint32_t` | 4 B | UTC Unix timestamp (seconds) stamped at Gateway `SetTx` |
| 11 | `unix_time_ms` | `uint16_t` | 2 B | Milliseconds (`0–999`) at Gateway `SetTx` |
| 13 | `param_val` | `uint8_t` | 1 B | Dynamic parameter: e.g. new `interval_min` (`1–240 min`) when `b1=1`, or new `INT1_THS` when `b2=1` |
| 14 | `crc16` | `uint16_t` | 2 B | CRC-16/CCITT-FALSE |

- **Total size:** **16 bytes** → Air time only **46.3 ms @ SF7** or **164.9 ms @ SF9**!
- **Security / Sanity Guard:** Node rejects any `new_interval_min` outside `[1, 240]` min and any time jump if CRC fails, so corrupted RF noise can never brick the node into an infinite sleep!
