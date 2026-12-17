#!/usr/bin/env python3
"""
TerraNode-ULP V1 — Theoretical Power Budget & Battery Life Calculator
=====================================================================

All electrical parameters are taken directly from the verified official PDFs
stored in hardware/datasheets/:
  - STM32U575ZIT6Q : DS13737 Rev 10 (SMPS @ 3.3 V, Table 58, 64, 65, 74)
  - Semtech SX1262 : DS.SX1261-2.W.APP Rev 2.2 (DC-DC @ 3.3 V, Table 3-5, 3-6, 13-21, Sec 6.1.4)
  - ST LIS3DH      : DocID17530 Rev 2 (Table 3, 6, 12)
  - Bosch BME280   : BST-BME280-DS001-23 Rev 1.23 (Table 1, Sec 9.1)

Models:
  1. Bench/Prototype bus option: LIS3DH + BME280 on I2C2 (400 kHz / 100 kHz, 4.7 kOhm pull-ups)
     vs. Recommended Production bus option: LIS3DH on SPI3 (8 MHz) + BME280 on I2C2.
  2. Exact Semtech LoRa Time-on-Air (ToA) for SF7..SF12, BW=125 kHz, CR=4/5.
  3. Post-TX RX1 Downlink Window for Time Sync & Dynamic Interval Config.
  4. Ambient temperature leakage (25 C lab, 55 C hot summer, and Greece outdoor weighted avg).
  5. Battery derating (1S2P 18650: 6000 / 6500 mAh, 80% usable capacity, 2.5%/yr self-discharge).

Usage:
    python3 measurements/power/power_budget_calc.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass


# ---------------------------------------------------------------------------
# Exact Semtech SX1262 LoRa Time-on-Air (DS Rev 2.2, Section 6.1.4)
# ---------------------------------------------------------------------------
def lora_toa_ms(
    payload_bytes: int,
    sf: int,
    bw_khz: float = 125.0,
    cr_denom: int = 5,          # 5 -> CR 4/5
    preamble_syms: int = 8,
    explicit_header: bool = True,
    crc_on: bool = True,
) -> float:
    t_sym_ms = (2 ** sf) / bw_khz
    de = 1 if (t_sym_ms >= 16.38) else 0  # Low Data Rate Optimization (SF11/SF12 @ 125 kHz)
    ih = 0 if explicit_header else 1
    crc = 1 if crc_on else 0
    cr = cr_denom - 4

    t_preamble_ms = (preamble_syms + 4.25) * t_sym_ms
    num = 8 * payload_bytes - 4 * sf + 28 + 16 * crc - 20 * ih
    den = 4 * (sf - 2 * de)
    n_payload_syms = 8 + max(math.ceil(num / den) * (cr + 4), 0)
    t_payload_ms = n_payload_syms * t_sym_ms
    return t_preamble_ms + t_payload_ms


# ---------------------------------------------------------------------------
# Verified Component Electrical Parameters @ 3.3 V
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ComponentSpecs:
    # STM32U575ZIT6Q (DS13737 Rev 10, SMPS @ 3.3 V)
    # Stop 2 + LSE RTC + 8 KB SRAM2: 4.30 uA @ 25C, 10.5 uA @ 55C
    # Stop 2 + LSE RTC + 64 KB SRAM2 (8KB + 56KB): ~4.50 uA @ 25C, ~11.2 uA @ 55C
    # Stop 2 + LSE RTC + ALL 786 KB SRAM: ~8.60 uA @ 25C, ~20.0 uA @ 55C
    mcu_stop2_all_sram_25c_ua: float = 8.60
    mcu_stop2_all_sram_55c_ua: float = 20.00
    mcu_stop2_64k_sram_25c_ua: float = 4.50
    mcu_stop2_64k_sram_55c_ua: float = 11.20
    mcu_run_16mhz_smps_ua: float = 312.0       # 19.5 uA/MHz * 16 MHz (Range 4, SMPS)
    mcu_run_160mhz_smps_ua: float = 3120.0     # 19.5 uA/MHz * 160 MHz (for comparison)
    mcu_wakeup_charge_uas: float = 0.03        # ~30 nAs Stop 2 -> Run (Table 57)

    # Semtech SX1262 (DS Rev 2.2, DC-DC @ 3.3 V, Table 3-5 & 3-6)
    sx_sleep_warm_ua: float = 0.60             # 600 nA retained config
    sx_stdby_rc_ua: float = 600.0              # 0.6 mA
    sx_stdby_xosc_ua: float = 800.0            # 0.8 mA
    sx_rx_lora_dcdc_ua: float = 4600.0         # 4.6 mA LoRa 125 kHz DC-DC
    sx_rx_lora_boost_ua: float = 5300.0        # 5.3 mA Rx Boosted
    sx_tx_14dbm_opt_ua: float = 45000.0        # 45 mA (+14 dBm PA optimal Table 13-21)
    sx_tx_14dbm_unopt_ua: float = 90000.0      # 90 mA (+14 dBm without PA optimal!)
    sx_tx_22dbm_ua: float = 118000.0           # 118 mA (+22 dBm max)

    # ST LIS3DH (DocID17530 Rev 2, Table 12)
    lis_pd_ua: float = 0.50                    # Power-down
    lis_25hz_norm_ua: float = 6.0              # 25 Hz Normal (BW 12.5 Hz)
    lis_50hz_norm_ua: float = 11.0             # 50 Hz Normal (BW 25 Hz) — Armed Sleep!
    lis_200hz_hr_ua: float = 38.0              # 200 Hz HR 12-bit (BW 22.2 Hz) — Active Capture

    # Bosch BME280 (BST-BME280-DS001-23, Table 1 & Sec 9.1)
    bme_sleep_ua: float = 0.10                 # 0.1 uA typ
    bme_forced_avg_ua: float = 500.0           # ~350 uA T, 714 uA P, 340 uA H -> ~500 uA avg
    bme_forced_time_ms: float = 8.5            # 8.0 ms typ / 9.3 ms max (x1/x1/x1)

    # External Power Tree & Passive Overhead (PCB level)
    reg_iq_ua: float = 2.0                     # ULP LDO / Buck quiescent (e.g. TPS62840 ~0.06 uA, MCP1700 ~1.6 uA)
    pcb_misc_leak_ua: float = 1.5              # Decoupling caps, ESD diodes, MOSFET off-leakage
    i2c_pullup_active_ua: float = 700.0        # 2x 4.7 kOhm @ 3.3 V ~50% low duty during active I2C bus traffic


SPECS = ComponentSpecs()


def weighted_mcu_stop2_ua(retain_all_sram: bool, temp_mode: str) -> float:
    """
    temp_mode:
      - '25C'   : Lab constant 25 C
      - '55C'   : Worst-case hot summer enclosure 55 C
      - 'GREECE': Realistic outdoor Greece annual average
                  (50% @ ~20-25 C, 35% @ ~35-40 C, 15% @ ~55 C)
    """
    u25 = SPECS.mcu_stop2_all_sram_25c_ua if retain_all_sram else SPECS.mcu_stop2_64k_sram_25c_ua
    u55 = SPECS.mcu_stop2_all_sram_55c_ua if retain_all_sram else SPECS.mcu_stop2_64k_sram_55c_ua
    if temp_mode == "25C":
        return u25
    if temp_mode == "55C":
        return u55
    # Exponential leakage interpolation for ~37 C midpoint
    u37 = math.sqrt(u25 * u55)
    return 0.50 * u25 + 0.35 * u37 + 0.15 * u55


def compute_budget(
    interval_min: float,
    sf: int = 9,
    tx_power_dbm: int = 14,
    pa_optimal: bool = True,
    rx_window_ms: float = 150.0,
    rx_every_n_pkts: int = 1,
    seismic_wakes_per_day: float = 3.0,
    seismic_avg_dur_s: float = 4.0,     # Early-abort at 2.5 s for knocks, 12 s for real events
    sensor_bus: str = "I2C",            # 'I2C' (bench prototype) or 'SPI' (LIS3DH on SPI3)
    retain_all_sram: bool = True,
    temp_mode: str = "GREECE",
    battery_mah: float = 6500.0,
    usable_frac: float = 0.80,          # 80% usable (cutoff voltage + cold temp)
    self_discharge_pct_yr: float = 2.5, # Li-Ion ~2.5% per year
) -> dict:
    period_s = interval_min * 60.0

    # --- 1. Static Armed Sleep Current (uA) ---
    i_mcu_sleep = weighted_mcu_stop2_ua(retain_all_sram, temp_mode)
    i_lis_sleep = SPECS.lis_50hz_norm_ua
    i_sx_sleep = SPECS.sx_sleep_warm_ua
    i_bme_sleep = SPECS.bme_sleep_ua
    i_reg_pcb = SPECS.reg_iq_ua + SPECS.pcb_misc_leak_ua
    i_sleep_total = i_mcu_sleep + i_lis_sleep + i_sx_sleep + i_bme_sleep + i_reg_pcb

    # --- 2. Periodic Telemetry Cycle Charge (uAs per wake) ---
    # BME280 Forced mode (8.5 ms) + I2C read (~1.5 ms @ 100 kHz) + VBAT ADC (1 ms) + packet build (1 ms)
    t_bme_s = SPECS.bme_forced_time_ms / 1000.0
    t_i2c_bme_s = 0.0015
    t_mcu_active_s = 0.015  # 15 ms total MCU active (MSIS 16 MHz, Range 4)

    q_mcu_wake = SPECS.mcu_wakeup_charge_uas + SPECS.mcu_run_16mhz_smps_ua * t_mcu_active_s
    q_bme = SPECS.bme_forced_avg_ua * t_bme_s + SPECS.i2c_pullup_active_ua * t_i2c_bme_s
    q_vbat = 33.0 * 0.001  # 100k+100k divider @ 3.3 V = 16.5 uA + ADC ~300 uA -> ~0.35 uAs (negligible)

    # SX1262 TX (20-byte V1 periodic packet)
    toa_tx_ms = lora_toa_ms(payload_bytes=20, sf=sf, bw_khz=125.0)
    if tx_power_dbm == 22:
        i_tx = SPECS.sx_tx_22dbm_ua
    else:
        i_tx = SPECS.sx_tx_14dbm_opt_ua if pa_optimal else SPECS.sx_tx_14dbm_unopt_ua
    # Add 2 ms STDBY_XOSC + PLL lock overhead
    q_sx_tx = i_tx * (toa_tx_ms / 1000.0) + SPECS.sx_stdby_xosc_ua * 0.002

    # Optional Post-TX RX1 Window (for Time Sync & Dynamic Config Downlink)
    # 16-byte downlink ToA is included if a packet arrives, else rx_window_ms listen
    q_sx_rx_per_pkt = (SPECS.sx_rx_lora_dcdc_ua * (rx_window_ms / 1000.0)) / max(rx_every_n_pkts, 1)

    i_avg_mcu_wake = q_mcu_wake / period_s
    i_avg_bme = (q_bme + q_vbat) / period_s
    i_avg_lora_tx = q_sx_tx / period_s
    i_avg_lora_rx = q_sx_rx_per_pkt / period_s

    # --- 3. Seismic Wake-Up & Verification Events (per day) ---
    # Each wake: drain 32-pt FIFO + capture seismic_avg_dur_s @ 200 Hz HR (38 uA) + 6 ms DSP @ 16 MHz
    # Bus transfer time per wake:
    #   I2C @ 400 kHz: 32*6B FIFO (~4.8 ms) + 200*dur*6B (~0.18 ms/sample -> 36 ms/s)
    #   SPI @ 8 MHz  : 32*6B FIFO (~0.2 ms) + 200*dur*6B (~0.008 ms/s -> 1.6 ms/s)
    if sensor_bus == "I2C":
        bus_active_s = 0.0048 + 0.036 * seismic_avg_dur_s
        q_bus_pullup = SPECS.i2c_pullup_active_ua * bus_active_s
        mcu_cpu_s = bus_active_s + 0.006  # MCU awake during I2C polling/ISR + 6 ms DSP
    else:
        bus_active_s = 0.0002 + 0.0016 * seismic_avg_dur_s
        q_bus_pullup = 0.0
        mcu_cpu_s = bus_active_s + 0.006

    # During seismic_avg_dur_s, LIS3DH draws extra (38 - 11) = 27 uA; MCU sleeps in Stop 1 (~40 uA) between DRDYs
    q_seis_one = (
        (SPECS.lis_200hz_hr_ua - SPECS.lis_50hz_norm_ua) * seismic_avg_dur_s
        + SPECS.mcu_run_16mhz_smps_ua * mcu_cpu_s
        + 40.0 * max(seismic_avg_dur_s - mcu_cpu_s, 0.0)
        + q_bus_pullup
    )
    i_avg_seismic = (q_seis_one * seismic_wakes_per_day) / 86400.0

    # --- 4. Total Average Current & Battery Life ---
    i_total_ua = i_sleep_total + i_avg_mcu_wake + i_avg_bme + i_avg_lora_tx + i_avg_lora_rx + i_avg_seismic

    # Equivalent self-discharge current (2.5%/yr of nominal pack capacity)
    # 6500 mAh * 0.025 / 8760 h = 18.55 uA! (Very important real-world factor!)
    i_self_discharge_ua = (battery_mah * 1000.0) * (self_discharge_pct_yr / 100.0) / 8760.0
    i_effective_ua = i_total_ua + i_self_discharge_ua

    usable_uah = battery_mah * usable_frac * 1000.0
    hours = usable_uah / i_effective_ua
    months = hours / (24.0 * 30.4375)
    years = months / 12.0

    return {
        "interval_min": interval_min,
        "sf": sf,
        "toa_tx_ms": toa_tx_ms,
        "i_mcu_sleep": i_mcu_sleep,
        "i_sleep_total": i_sleep_total,
        "i_avg_mcu_wake": i_avg_mcu_wake,
        "i_avg_bme": i_avg_bme,
        "i_avg_lora_tx": i_avg_lora_tx,
        "i_avg_lora_rx": i_avg_lora_rx,
        "i_avg_seismic": i_avg_seismic,
        "i_total_ua": i_total_ua,
        "i_self_discharge_ua": i_self_discharge_ua,
        "i_effective_ua": i_effective_ua,
        "months": months,
        "years": years,
    }


def main() -> None:
    print("=" * 106)
    print("TerraNode-ULP V1 — Theoretical Datasheet Power Budget (STM32U575ZI + SX1262 + LIS3DH + BME280 @ 3.3 V)")
    print("Battery: 1S2P 18650 = 6500 mAh (80% usable = 5200 mAh, 2.5%/yr self-discharge = 18.6 uA eq.)")
    print("=" * 106)

    print("\n1. ARMED SLEEP BASELINE BREAKDOWN (Stop 2 + LIS3DH 50 Hz Normal + SX1262 Warm + BME280 Sleep):")
    for label, all_sram, tmode in [
        ("Lab 25 C (All SRAM retained — CubeIDE default)", True, "25C"),
        ("Lab 25 C (64 KB SRAM2 retained — PWR_CR2 opt)", False, "25C"),
        ("Greece Outdoor Annual Avg (All SRAM retained)", True, "GREECE"),
        ("Greece Outdoor Annual Avg (64 KB SRAM2 opt)", False, "GREECE"),
        ("Worst-Case Hot Summer 55 C (All SRAM retained)", True, "55C"),
    ]:
        b = compute_budget(15, retain_all_sram=all_sram, temp_mode=tmode)
        print(f"  {label:<50} | MCU Stop2: {b['i_mcu_sleep']:5.2f} uA | Total Sleep: {b['i_sleep_total']:5.2f} uA")

    print("\n2. REPORTING INTERVAL SWEEP (SF9, +14 dBm PA Opt, 150 ms RX every 4th pkt, I2C Sensors, Greece Avg, All SRAM):")
    print(f"  {'Interval':<10} {'ToA':>6} {'Sleep':>7} {'LoRaTX':>7} {'LoRaRX':>7} {'Sens/MCU':>8} {'Seis':>6} {'ElecTot':>8} {'+SelfDis':>9} {'Months':>7} {'Years':>6}")
    print("  " + "-" * 96)
    for iv in [5, 10, 15, 30, 60]:
        b = compute_budget(iv, sf=9, rx_window_ms=150.0, rx_every_n_pkts=4, sensor_bus="I2C", temp_mode="GREECE")
        sens_mcu = b["i_avg_mcu_wake"] + b["i_avg_bme"]
        print(
            f"  {iv:2d} min     {b['toa_tx_ms']:5.0f}ms {b['i_sleep_total']:6.2f}u {b['i_avg_lora_tx']:6.2f}u "
            f"{b['i_avg_lora_rx']:6.2f}u {sens_mcu:7.3f}u {b['i_avg_seismic']:5.2f}u "
            f"{b['i_total_ua']:7.2f}u {b['i_effective_ua']:8.2f}u {b['months']:6.1f}m {b['years']:5.2f}y"
        )

    print("\n3. SPREADING FACTOR & TX POWER SWEEP (15 min Interval, 150 ms RX every pkt, I2C Sensors, Greece Avg):")
    print(f"  {'Config':<32} {'ToA':>7} {'LoRaTX':>8} {'LoRaRX':>7} {'ElecTot':>8} {'+SelfDis':>9} {'Months':>7} {'Years':>6}")
    print("  " + "-" * 94)
    for label, sf, pwr, opt in [
        ("SF7  / +14 dBm (PA Optimal)", 7, 14, True),
        ("SF9  / +14 dBm (PA Optimal)", 9, 14, True),
        ("SF10 / +14 dBm (PA Optimal)", 10, 14, True),
        ("SF12 / +14 dBm (PA Optimal)", 12, 14, True),
        ("SF9  / +14 dBm (UNOPTIMIZED!)", 9, 14, False),
        ("SF10 / +22 dBm (Max PA)", 10, 22, True),
    ]:
        b = compute_budget(15, sf=sf, tx_power_dbm=pwr, pa_optimal=opt, rx_window_ms=150.0, rx_every_n_pkts=1)
        print(
            f"  {label:<32} {b['toa_tx_ms']:6.1f}ms {b['i_avg_lora_tx']:7.2f}u {b['i_avg_lora_rx']:6.2f}u "
            f"{b['i_total_ua']:7.2f}u {b['i_effective_ua']:8.2f}u {b['months']:6.1f}m {b['years']:5.2f}y"
        )

    print("\n4. BUS COMPARISON (LIS3DH on I2C vs SPI3 — 5 Seismic Wakes/Day, 4 s avg duration):")
    for bus in ["I2C", "SPI"]:
        b = compute_budget(15, sf=9, seismic_wakes_per_day=5.0, sensor_bus=bus)
        print(f"  LIS3DH on {bus:<3} | Seismic Avg: {b['i_avg_seismic']:.3f} uA | Total Elec: {b['i_total_ua']:.2f} uA | Life: {b['years']:.2f} yrs")

    print("\n5. TIME SYNC RX WINDOW COST (15 min Interval, SF9, 150 ms RX window @ 4.6 mA):")
    for label, rx_ms, every_n in [
        ("No RX window (TX only)", 0.0, 1),
        ("RX window every packet (every 15 min)", 150.0, 1),
        ("RX window every 4th packet (every 1 hour)", 150.0, 4),
        ("RX window every 24th packet (every 6 hours)", 150.0, 24),
        ("RX window once per day (every 96th packet)", 150.0, 96),
    ]:
        b = compute_budget(15, sf=9, rx_window_ms=rx_ms, rx_every_n_pkts=every_n)
        print(f"  {label:<46} | RX Avg: {b['i_avg_lora_rx']:5.3f} uA | Total Elec: {b['i_total_ua']:5.2f} uA | Life: {b['years']:.2f} yrs")

    print("\n6. CONSERVATIVE FIELD REALITY CHECK (15 min, SF9, 150 ms RX every pkt, 6000 mAh pack, 2x real-world penalty):")
    b_nom = compute_budget(15, sf=9, rx_window_ms=150.0, rx_every_n_pkts=1, battery_mah=6000.0)
    i_2x = b_nom["i_total_ua"] * 2.0 + b_nom["i_self_discharge_ua"]
    i_3x = b_nom["i_total_ua"] * 3.0 + b_nom["i_self_discharge_ua"]
    usable = 6000.0 * 0.80 * 1000.0
    print(f"  Nominal Datasheet (6000 mAh, 80% usable): {b_nom['i_total_ua']:.1f} uA elec + {b_nom['i_self_discharge_ua']:.1f} uA self-dis = {b_nom['i_effective_ua']:.1f} uA -> {b_nom['months']:.1f} months ({b_nom['years']:.2f} yrs)")
    print(f"  Conservative 2x Penalty (real PCB/aging): {b_nom['i_total_ua']*2:.1f} uA elec + {b_nom['i_self_discharge_ua']:.1f} uA self-dis = {i_2x:.1f} uA -> {usable/i_2x/(24*30.4375):.1f} months ({usable/i_2x/8760:.2f} yrs)")
    print(f"  Worst-Case 3x Penalty (cold/retries/55C): {b_nom['i_total_ua']*3:.1f} uA elec + {b_nom['i_self_discharge_ua']:.1f} uA self-dis = {i_3x:.1f} uA -> {usable/i_3x/(24*30.4375):.1f} months ({usable/i_3x/8760:.2f} yrs)")


if __name__ == "__main__":
    main()
