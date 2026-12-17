#!/usr/bin/env python3
"""
TerraNode-ULP — Physics-Based LIS3DH + STM32U575 Seismic Detection Simulator
=============================================================================

Models the exact two-stage hardware/firmware seismic detection pipeline verified
against the STMicroelectronics LIS3DH datasheet (DocID17530 Rev 2) and AN3308:

  Stage 0 — Armed Sleep (MCU in Stop 2, LIS3DH @ 50 Hz Normal Mode, 11 uA):
    - White sensor noise: 220 ug/sqrt(Hz) per axis (BW = ODR/2 = 25 Hz)
    - 10-bit quantization (4 mg/LSB @ +/-2 g) matching LIS3DH Normal + FIFO width
    - Internal 1st-order High-Pass Filter (HPCF=01 -> fc = 0.5 Hz @ 50 Hz ODR)
    - Hardware INT1 comparator: 1 LSB = 16 mg @ +/-2 g, Duration = N / ODR
    - 32-level Stream-to-FIFO buffer: preserves 30 pre-trigger samples (0.60 s)
      + trigger sample + 1 post-trigger sample when LIR_INT1 = 1

  Stage 1 — Active Capture (MCU wakes via EXTI14 in ~20 us):
    - Drains 32-sample pre-trigger FIFO over SPI3
    - Reconfigures LIS3DH to Bypass + 200 Hz High-Resolution (12-bit, 1 mg/LSB,
      BW = ODR/9 = 22.2 Hz, 38 uA), discards 7/ODR = 35 ms settling samples
    - Captures active window (e.g. 12 s) at 200 Hz (decimated 2x -> 100 Hz for DSP)

  Stage 2 — Cortex-M33 FPU + CMSIS-DSP Verification Classifier:
    - 2nd-order Butterworth bandpass (0.7 - 12.0 Hz) via SOS biquads
    - Wideband reference filter (0.15 - 45.0 Hz) for wind-sway & HF-rattle ratios
    - Recursive STA/LTA (0.5 s / 5.0 s) initialized from Stream-to-FIFO pre-trigger
    - Multi-window 256-pt Hann RFFT (@ 100 Hz -> 2.56 s, df = 0.39 Hz):
        * Seismic spectral ratio R_seis = E(0.8-12 Hz) / E(0.8-45 Hz)
        * Wind-sway ratio        R_sway = E(0.15-0.7 Hz) / E(0.15-12 Hz)
        * Dominant frequency     f_dom  (Hz)
    - Envelope active duration T_active (s), Peak PGA (mg), Crest Factor,
      Pseudo-Arias Intensity (mm/s), and 3-axis coupling score

Usage:
    python3 tests/seismic_sim/seismic_detector_sim.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
from scipy import signal


# ---------------------------------------------------------------------------
# Verified LIS3DH Hardware Constants (DocID17530 Rev 2 & AN3308 Rev 3)
# ---------------------------------------------------------------------------
LIS3DH_NOISE_DENSITY_MG_PER_RT_HZ = 0.220   # 220 ug/sqrt(Hz) in HR @ +/-2 g
LIS3DH_ARMED_ODR_HZ = 50.0                  # Normal mode: BW = ODR/2 = 25 Hz, 11 uA
LIS3DH_ARMED_LSB_MG = 4.0                   # 10-bit Normal / FIFO @ +/-2 g
LIS3DH_ARMED_HPF_FC_HZ = 0.5                # AN3308 Table 11: ODR=50 Hz, HPCF=01
LIS3DH_INT1_THS_LSB_MG = 16.0               # DS Table 59: 1 LSB = 16 mg @ +/-2 g
LIS3DH_FIFO_DEPTH = 32                      # 30 pre-trigger + trigger + 1 post-trigger

LIS3DH_ACTIVE_ODR_HZ = 200.0                # HR mode: BW = ODR/9 = 22.2 Hz, 38 uA
LIS3DH_ACTIVE_LSB_MG = 1.0                  # 12-bit Bypass direct read @ +/-2 g
LIS3DH_ACTIVE_SETTLE_SAMPLES = 7            # DS Table 11: 7 / ODR = 35 ms
DSP_FS_HZ = 100.0                           # 2x decimated from 200 Hz -> 100 Hz

G_MM_S2 = 9806.65                           # 1 g in mm/s^2


@dataclass
class DetectorConfig:
    # Stage 0: Hardware LIS3DH armed sleep comparator
    int1_ths_lsb: int = 1                   # 1 LSB = 16 mg (min hardware step @ +/-2 g; ~14.5 sigma above noise!)
    int1_duration_samples: int = 0          # 0 = immediate (1 sample @ 50 Hz = 20 ms; avoids missing 6-10 Hz P-waves!)
    capture_window_s: float = 12.0          # Active verification capture length after wake
    site_bg_rms_mg: float = 1.8             # Quiet site baseline RMS tracked across periodic wakes (mg)

    # Stage 2: Cortex-M33 DSP verification thresholds
    min_pga_mg: float = 12.0                # Minimum filtered vector PGA (mg)
    min_active_duration_s: float = 1.5      # Reject sharp impulses (< 1.5 s envelope)
    min_sta_lta_peak: float = 3.0           # Distinct onset above frozen quiet baseline
    min_seismic_ratio: float = 0.65         # E(0.8-12 Hz) / E(0.8-45 Hz) >= 65%
    max_sway_ratio: float = 0.45            # Reject pole wind sway dominated by < 0.7 Hz
    min_dom_freq_hz: float = 0.7            # Seismic dominant freq lower bound
    max_dom_freq_hz: float = 12.5           # Seismic dominant freq upper bound
    max_crest_factor: float = 6.5           # Reject extreme impulsive spikes
    min_pseudo_arias_mm_s: float = 3.0      # Minimum integrated seismic wave energy (mm/s)
    min_axes_active: int = 2                # At least 2 axes showing significant dynamic energy


@dataclass
class DetectionResult:
    scenario: str
    expected_seismic: bool
    hw_woke: bool
    wake_time_s: float
    pre_trig_rms_mg: float
    pga_vec_mg: float
    active_duration_s: float
    sta_lta_peak: float
    r_seis: float
    r_sway: float
    f_dom_hz: float
    crest_factor: float
    pseudo_arias_mm_s: float
    axes_active: int
    confidence: int
    classified_seismic: bool
    reject_reasons: List[str]


def quantize(x_mg: np.ndarray, lsb_mg: float, fs_mg: float = 2000.0) -> np.ndarray:
    clipped = np.clip(x_mg, -fs_mg, fs_mg - lsb_mg)
    return np.round(clipped / lsb_mg) * lsb_mg


def add_lis3dh_noise(clean_xyz_mg: np.ndarray, fs_hz: float, bw_hz: float,
                     rng: np.random.Generator) -> np.ndarray:
    """
    Model LIS3DH white acceleration noise density (220 ug/sqrt(Hz)) integrated
    over sensor analog/digital bandwidth.
    """
    # Per-sample white noise at fs_hz has PSD = sigma^2 / (fs_hz/2).
    # We generate broadband white noise at fs_hz with PSD = (0.220 mg)^2 / Hz,
    # then pass through a 1st/2nd-order LPF at bw_hz to match LIS3DH bandwidth.
    sigma_nyq = LIS3DH_NOISE_DENSITY_MG_PER_RT_HZ * math.sqrt(fs_hz / 2.0)
    raw_noise = rng.normal(0.0, sigma_nyq, size=clean_xyz_mg.shape)
    if bw_hz < (fs_hz / 2.0) * 0.98:
        sos_lp = signal.butter(2, bw_hz, btype="low", fs=fs_hz, output="sos")
        raw_noise = signal.sosfilt(sos_lp, raw_noise, axis=0)
    return clean_xyz_mg + raw_noise


def simulate_stage0_lis3dh_wakeup(
    clean_xyz_200hz: np.ndarray,
    cfg: DetectorConfig,
    rng: np.random.Generator,
    tilt_deg: Tuple[float, float] = (4.0, -3.0),
) -> Tuple[bool, int, np.ndarray]:
    """
    Simulate LIS3DH running at 50 Hz Normal Mode (10-bit, BW=25 Hz, 11 uA) with:
      - Static 1g gravity + arbitrary mounting tilt
      - Internal 1st-order HPF (fc = 0.5 Hz)
      - INT1 AoI OR-combination on |XH| or |YH| or |ZH| > INT1_THS for INT1_DURATION
      - 32-level Stream-to-FIFO pre-trigger buffer
    Returns: (woke, wake_idx_200hz, pre_trigger_fifo_50hz [32, 3])
    """
    # Decimate ground motion to 50 Hz armed ODR
    xyz_50 = clean_xyz_200hz[::4].copy()
    n50 = len(xyz_50)

    # Add realistic static 1 g gravity with tilt + zero-g factory offset (+/-25 mg)
    tx, ty = math.radians(tilt_deg[0]), math.radians(tilt_deg[1])
    gravity = np.array([
        1000.0 * math.sin(tx) + 18.0,
        1000.0 * math.sin(ty) - 22.0,
        1000.0 * math.cos(tx) * math.cos(ty) + 12.0,
    ])
    xyz_50 += gravity

    # Add LIS3DH noise (BW = 25 Hz) and 10-bit quantization (4 mg/LSB)
    noisy_50 = add_lis3dh_noise(xyz_50, LIS3DH_ARMED_ODR_HZ, bw_hz=24.0, rng=rng)
    q_50 = quantize(noisy_50, LIS3DH_ARMED_LSB_MG)

    # Simulate LIS3DH internal 1st-order HPF (HPCF=01 -> 0.5 Hz @ 50 Hz)
    # After dummy read of REFERENCE (0x26), initial DC gravity is already zeroed!
    b_hp, a_hp = signal.butter(1, LIS3DH_ARMED_HPF_FC_HZ, btype="high", fs=LIS3DH_ARMED_ODR_HZ)
    zi_base = signal.lfilter_zi(b_hp, a_hp)
    hp_50 = np.zeros_like(q_50)
    for ax in range(3):
        hp_50[:, ax], _ = signal.lfilter(b_hp, a_hp, q_50[:, ax], zi=zi_base * q_50[0, ax])

    # Hardware INT1 threshold comparator (1 LSB = 16 mg @ +/-2 g)
    # Per LIS3DH DS/AN3308: INT1_DURATION = D requires D+1 consecutive ODR samples above threshold
    ths_mg = cfg.int1_ths_lsb * LIS3DH_INT1_THS_LSB_MG
    req_samples = cfg.int1_duration_samples + 1
    # Ignore first 0.5 s startup settling
    start_idx = max(LIS3DH_FIFO_DEPTH, int(0.5 * LIS3DH_ARMED_ODR_HZ))
    exceed = np.any(np.abs(hp_50) > ths_mg, axis=1)

    consec = 0
    for i in range(start_idx, n50 - 2):
        if exceed[i]:
            consec += 1
        else:
            consec = 0
        if consec >= req_samples:
            # Stream-to-FIFO freezes with 30 samples before trigger + trigger + 1 after
            end_fifo = min(i + 2, n50)
            start_fifo = max(0, end_fifo - LIS3DH_FIFO_DEPTH)
            fifo_pre = hp_50[start_fifo:end_fifo].copy()
            return True, i * 4, fifo_pre

    return False, -1, np.zeros((0, 3))


def run_stage2_cortex_m33_dsp(
    fifo_pre_50hz: np.ndarray,
    active_xyz_200hz: np.ndarray,
    cfg: DetectorConfig,
    scenario: str,
    expected_seismic: bool,
    wake_time_s: float,
) -> DetectionResult:
    """
    Exact Cortex-M33 CMSIS-DSP equivalent classifier:
      1. Estimate pre-trigger noise floor from Stream-to-FIFO buffer (first 24 samples),
         bounded by the node's tracked quiet-site baseline so a P-wave already inside the
         pre-trigger buffer does not poison LTA.
      2. Decimate 200 Hz 12-bit Bypass samples 2x -> 100 Hz with anti-aliasing LPF.
      3. Run SOS Butterworth bandpass (0.7-12 Hz) + wideband (0.15-45 Hz) filters.
      4. Compute Frozen-LTA recursive STA/LTA, 512-pt RFFT spectral ratios, envelope
         duration, crest factor, Pseudo-Arias intensity, and 3-axis coupling.
    """
    # 1. Pre-trigger quiet RMS baseline from Stream-to-FIFO (first ~24 of 32 slots = 0.48 s before trigger)
    pre_quiet = fifo_pre_50hz[:24] if len(fifo_pre_50hz) >= 24 else fifo_pre_50hz
    pre_vec = np.linalg.norm(pre_quiet, axis=1)
    pre_trig_rms = float(np.sqrt(np.mean(pre_vec ** 2))) if len(pre_vec) > 0 else cfg.site_bg_rms_mg
    # Prevent a pre-existing P-wave in FIFO from inflating the quiet-site baseline
    baseline_rms = min(max(pre_trig_rms, 1.5), cfg.site_bg_rms_mg * 1.5)

    # 2. Remove static gravity DC offset (computed via robust median of active window)
    ac_200 = active_xyz_200hz - np.median(active_xyz_200hz, axis=0, keepdims=True)

    # Anti-alias + decimate 200 Hz -> 100 Hz (matches simple 2nd-order LPF + 2x downsample on MCU)
    sos_aa = signal.butter(2, 40.0, btype="low", fs=LIS3DH_ACTIVE_ODR_HZ, output="sos")
    ac_100 = signal.sosfilt(sos_aa, ac_200, axis=0)[::2]

    # Prepend upsampled pre-trigger tail (last 0.4 s) to preserve onset into active analysis
    if len(fifo_pre_50hz) >= 10:
        pre_100 = np.repeat(fifo_pre_50hz[-20:], 2, axis=0)
        sig_100 = np.vstack([pre_100, ac_100])
    else:
        sig_100 = ac_100

    # 3. Causal CMSIS-DSP style biquad filters
    sos_seis = signal.butter(2, [0.7, 12.0], btype="bandpass", fs=DSP_FS_HZ, output="sos")
    sos_wide = signal.butter(2, [0.15, 45.0], btype="bandpass", fs=DSP_FS_HZ, output="sos")

    seis_xyz = signal.sosfilt(sos_seis, sig_100, axis=0)
    wide_xyz = signal.sosfilt(sos_wide, sig_100, axis=0)

    seis_vec = np.linalg.norm(seis_xyz, axis=1)
    wide_vec = np.linalg.norm(wide_xyz, axis=1)

    # 4. Peak Ground Acceleration (filtered seismic band)
    pga_vec = float(np.max(seis_vec))
    per_axis_pga = np.max(np.abs(seis_xyz), axis=0)
    axes_active = int(np.sum(per_axis_pga >= max(cfg.min_pga_mg * 0.45, 5.0)))

    # 5. Frozen-LTA Recursive STA/LTA (standard Allen/Withers seismic picker):
    #    Once STA/LTA >= 1.8, freeze LTA so an early P-wave does not creep LTA up
    #    and mask the subsequent S-wave during the post-wake verification window!
    alpha_sta = 1.0 / (0.5 * DSP_FS_HZ)    # 0.5 s short-term window
    alpha_lta = 1.0 / (5.0 * DSP_FS_HZ)    # 5.0 s long-term window
    sta = baseline_rms
    lta = baseline_rms
    lta_frozen = False
    sta_lta_peak = 0.0
    for val in seis_vec:
        sta = (1.0 - alpha_sta) * sta + alpha_sta * val
        ratio = sta / max(lta, 1.0)
        if ratio >= 1.8:
            lta_frozen = True
        elif ratio < 1.3:
            lta_frozen = False
        if not lta_frozen:
            lta = (1.0 - alpha_lta) * lta + alpha_lta * val
        if ratio > sta_lta_peak:
            sta_lta_peak = ratio

    # 6. Active Envelope Duration (0.4 s sliding RMS above 3.5x noise floor or 5 mg)
    win_env = int(0.4 * DSP_FS_HZ)
    kernel = np.ones(win_env) / win_env
    env_rms = np.sqrt(np.convolve(seis_vec ** 2, kernel, mode="same"))
    env_thresh = max(3.5 * 1.1, 5.0)  # 1.1 mg nominal LIS3DH 12-bit 12 Hz RMS noise
    active_mask = env_rms >= env_thresh
    active_duration_s = float(np.sum(active_mask) / DSP_FS_HZ)

    # Crest factor over the active portion (or whole window if very short)
    if np.sum(active_mask) >= 10:
        active_rms = float(np.sqrt(np.mean(seis_vec[active_mask] ** 2)))
    else:
        active_rms = float(np.sqrt(np.mean(seis_vec ** 2)))
    crest_factor = pga_vec / max(active_rms, 0.5)

    # 7. Pseudo-Arias Intensity (mm/s): (pi / (2*g)) * integral(a(t)^2 dt)
    # Convert mg -> mm/s^2: a_mm_s2 = (a_mg / 1000.0) * 9806.65 = a_mg * 9.80665
    a_mm_s2 = seis_vec * (G_MM_S2 / 1000.0)
    dt = 1.0 / DSP_FS_HZ
    pseudo_arias_mm_s = float((math.pi / (2.0 * G_MM_S2)) * np.sum((a_mm_s2 ** 2) * dt))

    # 8. Spectral Analysis around peak energy window (512-pt @ 100 Hz = 5.12 s, df = 0.195 Hz)
    # Using 512-pt Hann RFFT (arm_rfft_fast_f32 takes ~1.5 ms @ 16 MHz on STM32U575!)
    n_fft = 512
    peak_idx = int(np.argmax(env_rms))
    half = n_fft // 2
    start_f = max(0, min(peak_idx - half, len(wide_xyz) - n_fft))
    seg = wide_xyz[start_f : start_f + n_fft]
    if len(seg) < n_fft:
        seg = np.pad(seg, ((0, n_fft - len(seg)), (0, 0)))

    win = np.hanning(n_fft)[:, None]
    spec = np.fft.rfft(seg * win, axis=0)
    psd_total = np.sum(np.abs(spec) ** 2, axis=1)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / DSP_FS_HZ)

    m_sway = (freqs >= 0.15) & (freqs < 0.70)
    m_seis = (freqs >= 0.80) & (freqs <= 12.0)
    m_high = (freqs >= 15.0) & (freqs <= 45.0)

    e_sway = float(np.sum(psd_total[m_sway]))
    e_seis = float(np.sum(psd_total[m_seis]))
    e_high = float(np.sum(psd_total[m_high]))

    r_seis = e_seis / max(e_seis + e_high, 1e-9)
    r_sway = e_sway / max(e_sway + e_seis, 1e-9)

    # Dominant frequency in overall 0.2 - 45 Hz band
    m_all = (freqs >= 0.20) & (freqs <= 45.0)
    idx_all = np.where(m_all)[0]
    f_dom_hz = float(freqs[idx_all[int(np.argmax(psd_total[idx_all]))]])

    # 9. Multi-Criteria Deterministic Classification Gate + Confidence Score (0-100)
    rejects: List[str] = []
    if pga_vec < cfg.min_pga_mg:
        rejects.append(f"PGA<{cfg.min_pga_mg:.0f}mg")
    if active_duration_s < cfg.min_active_duration_s:
        rejects.append(f"Dur<{cfg.min_active_duration_s:.1f}s")
    if sta_lta_peak < cfg.min_sta_lta_peak:
        rejects.append(f"STALTA<{cfg.min_sta_lta_peak:.1f}")
    if r_seis < cfg.min_seismic_ratio:
        rejects.append(f"R_seis<{cfg.min_seismic_ratio:.2f}")
    if r_sway > cfg.max_sway_ratio:
        rejects.append(f"WindSway>{cfg.max_sway_ratio:.2f}")
    if not (cfg.min_dom_freq_hz <= f_dom_hz <= cfg.max_dom_freq_hz):
        rejects.append(f"f_dom={f_dom_hz:.1f}Hz")
    if crest_factor > cfg.max_crest_factor:
        rejects.append(f"Impulsive(CF={crest_factor:.1f})")
    if pseudo_arias_mm_s < cfg.min_pseudo_arias_mm_s:
        rejects.append(f"LowEnergy(Ia={pseudo_arias_mm_s:.3f})")
    if axes_active < cfg.min_axes_active:
        rejects.append(f"1AxisOnly({axes_active})")

    # Compute interpretable confidence score (0-100)
    score = 0
    score += 20 if r_seis >= 0.75 else (10 if r_seis >= cfg.min_seismic_ratio else 0)
    score += 20 if active_duration_s >= 3.0 else (12 if active_duration_s >= cfg.min_active_duration_s else 0)
    score += 15 if sta_lta_peak >= 4.5 else (10 if sta_lta_peak >= cfg.min_sta_lta_peak else 0)
    score += 15 if cfg.min_dom_freq_hz <= f_dom_hz <= cfg.max_dom_freq_hz else 0
    score += 10 if r_sway <= 0.25 else (5 if r_sway <= cfg.max_sway_ratio else 0)
    score += 10 if crest_factor <= 5.0 else (5 if crest_factor <= cfg.max_crest_factor else 0)
    score += 10 if (axes_active >= 2 and pseudo_arias_mm_s >= cfg.min_pseudo_arias_mm_s) else 0

    classified = (len(rejects) == 0) and (score >= 65)

    return DetectionResult(
        scenario=scenario,
        expected_seismic=expected_seismic,
        hw_woke=True,
        wake_time_s=wake_time_s,
        pre_trig_rms_mg=pre_trig_rms,
        pga_vec_mg=pga_vec,
        active_duration_s=active_duration_s,
        sta_lta_peak=sta_lta_peak,
        r_seis=r_seis,
        r_sway=r_sway,
        f_dom_hz=f_dom_hz,
        crest_factor=crest_factor,
        pseudo_arias_mm_s=pseudo_arias_mm_s,
        axes_active=axes_active,
        confidence=score,
        classified_seismic=classified,
        reject_reasons=rejects,
    )


# ---------------------------------------------------------------------------
# Synthetic Physically Grounded Waveform Generators (200 Hz, mg, 3-axis)
# ---------------------------------------------------------------------------
def make_time(total_s: float = 20.0) -> np.ndarray:
    return np.arange(0.0, total_s, 1.0 / LIS3DH_ACTIVE_ODR_HZ)


def gen_quiet(t: np.ndarray) -> np.ndarray:
    return np.zeros((len(t), 3))


def gen_knock_or_hail(t: np.ndarray) -> np.ndarray:
    """Sharp enclosure tap / hail impact: 35 Hz damped ring, 140 mg peak, 0.12 s decay."""
    xyz = np.zeros((len(t), 3))
    t0 = 4.0
    m = t >= t0
    dt = t[m] - t0
    env = np.exp(-dt / 0.045)
    xyz[m, 0] = 140.0 * env * np.sin(2 * math.pi * 34.0 * dt)
    xyz[m, 1] = 45.0 * env * np.sin(2 * math.pi * 29.0 * dt + 0.7)
    xyz[m, 2] = 60.0 * env * np.sin(2 * math.pi * 41.0 * dt + 1.2)
    return xyz


def gen_footsteps_or_bump(t: np.ndarray) -> np.ndarray:
    """Four heavy footsteps / animal bumps near post: 18-26 Hz bursts, 0.25 s each."""
    xyz = np.zeros((len(t), 3))
    for step_t in [4.0, 4.65, 5.30, 5.95]:
        m = t >= step_t
        dt = t[m] - step_t
        env = np.exp(-dt / 0.09)
        xyz[m, 2] += 55.0 * env * np.sin(2 * math.pi * 22.0 * dt)
        xyz[m, 0] += 25.0 * env * np.sin(2 * math.pi * 19.0 * dt + 0.4)
        xyz[m, 1] += 20.0 * env * np.sin(2 * math.pi * 25.0 * dt + 1.1)
    return xyz


def gen_wind_gust_pole_sway(t: np.ndarray) -> np.ndarray:
    """Strong outdoor wind gust: 0.35 Hz low-freq pole sway + 28 Hz enclosure rattle."""
    xyz = np.zeros((len(t), 3))
    t0 = 3.0
    env = np.exp(-0.5 * ((t - 7.5) / 2.5) ** 2)
    # Slow pole sway at 0.35 Hz (dominates X/Y) + turbulent HF rattle at 26-34 Hz
    xyz[:, 0] = env * (42.0 * np.sin(2 * math.pi * 0.35 * t) + 22.0 * np.sin(2 * math.pi * 27.0 * t))
    xyz[:, 1] = env * (35.0 * np.sin(2 * math.pi * 0.42 * t + 0.9) + 18.0 * np.sin(2 * math.pi * 31.0 * t))
    xyz[:, 2] = env * (12.0 * np.sin(2 * math.pi * 0.38 * t) + 15.0 * np.sin(2 * math.pi * 34.0 * t))
    return xyz


def gen_heavy_truck_machinery(t: np.ndarray) -> np.ndarray:
    """Heavy truck / generator passing nearby: 18-32 Hz cultural vibration for ~6 s."""
    xyz = np.zeros((len(t), 3))
    env = np.exp(-0.5 * ((t - 7.0) / 1.8) ** 2)
    xyz[:, 0] = env * (26.0 * np.sin(2 * math.pi * 21.0 * t) + 14.0 * np.sin(2 * math.pi * 29.0 * t))
    xyz[:, 1] = env * (22.0 * np.sin(2 * math.pi * 19.5 * t + 0.6) + 12.0 * np.sin(2 * math.pi * 26.5 * t))
    xyz[:, 2] = env * (34.0 * np.sin(2 * math.pi * 23.0 * t + 1.2) + 10.0 * np.sin(2 * math.pi * 16.0 * t))
    return xyz


def gen_inband_door_slam(t: np.ndarray) -> np.ndarray:
    """Worst-case false alarm: heavy door slam ringing a wall/post IN-BAND at 7.5 Hz for ~0.7 s."""
    xyz = np.zeros((len(t), 3))
    t0 = 4.0
    m = t >= t0
    dt = t[m] - t0
    env = np.exp(-dt / 0.18)
    xyz[m, 0] = 160.0 * env * np.sin(2 * math.pi * 7.5 * dt)
    xyz[m, 1] = 45.0 * env * np.sin(2 * math.pi * 9.0 * dt + 0.5)
    xyz[m, 2] = 55.0 * env * np.sin(2 * math.pi * 14.0 * dt + 1.0)
    return xyz


def gen_earthquake(
    t: np.ndarray,
    p_amp_mg: float,
    s_amp_mg: float,
    s_delay_s: float,
    p_freq_hz: float,
    s_freq_hz: float,
    coda_tau_s: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Physically grounded synthetic 3-axis earthquake accelerogram:
      - P-wave onset at t=4.0 s: higher frequency (4-9 Hz), vertical-dominant (Z)
      - S-wave arrival at t=4.0 + s_delay_s: lower frequency (1.5-5 Hz), horizontal-dominant (X,Y),
        higher amplitude, broadband modulated coda decaying over coda_tau_s.
    """
    xyz = np.zeros((len(t), 3))
    t0 = 4.0

    # Modulated P-wave (vertical + some horizontal), normalized so peak = p_amp_mg
    mp = t >= t0
    dtp = t[mp] - t0
    env_p = (1.0 - np.exp(-dtp / 0.25)) * np.exp(-dtp / (s_delay_s * 0.9))
    env_p /= max(float(np.max(env_p)), 1e-6)
    p_sig = (
        0.65 * np.sin(2 * math.pi * p_freq_hz * dtp)
        + 0.35 * np.sin(2 * math.pi * (p_freq_hz * 1.37) * dtp + 1.1)
    )
    xyz[mp, 2] += p_amp_mg * env_p * p_sig
    xyz[mp, 0] += 0.45 * p_amp_mg * env_p * np.sin(2 * math.pi * (p_freq_hz * 0.92) * dtp + 0.4)
    xyz[mp, 1] += 0.40 * p_amp_mg * env_p * np.sin(2 * math.pi * (p_freq_hz * 1.12) * dtp + 2.0)

    # Modulated S-wave + surface-wave coda (horizontal dominant + vertical component), normalized peak = s_amp_mg
    ts = t0 + s_delay_s
    ms = t >= ts
    dts = t[ms] - ts
    env_s = (1.0 - np.exp(-dts / 0.6)) * np.exp(-dts / coda_tau_s)
    env_s /= max(float(np.max(env_s)), 1e-6)

    # Realistic multi-frequency bandlimited seismic shaking
    s_x = (
        0.55 * np.sin(2 * math.pi * s_freq_hz * dts)
        + 0.30 * np.sin(2 * math.pi * (s_freq_hz * 1.65) * dts + 0.8)
        + 0.15 * np.sin(2 * math.pi * (s_freq_hz * 2.40) * dts + 2.1)
    )
    s_y = (
        0.50 * np.sin(2 * math.pi * (s_freq_hz * 1.12) * dts + 1.3)
        + 0.35 * np.sin(2 * math.pi * (s_freq_hz * 0.78) * dts + 0.2)
        + 0.15 * np.sin(2 * math.pi * (s_freq_hz * 2.10) * dts + 1.7)
    )
    s_z = (
        0.55 * np.sin(2 * math.pi * (s_freq_hz * 1.35) * dts + 0.5)
        + 0.45 * np.sin(2 * math.pi * (s_freq_hz * 2.05) * dts + 2.6)
    )
    # Add stochastic seismic coda texture band-limited to 1-8 Hz
    coda_raw = rng.normal(0.0, 1.0, size=(int(np.sum(ms)), 3))
    sos_coda = signal.butter(2, [1.0, 8.0], btype="bandpass", fs=LIS3DH_ACTIVE_ODR_HZ, output="sos")
    coda_tex = signal.sosfilt(sos_coda, coda_raw, axis=0)
    coda_tex /= max(float(np.std(coda_tex)), 1e-6)

    xyz[ms, 0] += s_amp_mg * env_s * (0.80 * s_x + 0.20 * coda_tex[:, 0])
    xyz[ms, 1] += 0.90 * s_amp_mg * env_s * (0.80 * s_y + 0.20 * coda_tex[:, 1])
    xyz[ms, 2] += 0.55 * s_amp_mg * env_s * (0.80 * s_z + 0.20 * coda_tex[:, 2])
    return xyz


def evaluate_scenario(
    name: str,
    clean_xyz_200hz: np.ndarray,
    expected_seismic: bool,
    cfg: DetectorConfig,
    rng: np.random.Generator,
) -> DetectionResult:
    woke, wake_idx_200, fifo_pre = simulate_stage0_lis3dh_wakeup(clean_xyz_200hz, cfg, rng)
    if not woke:
        return DetectionResult(
            scenario=name,
            expected_seismic=expected_seismic,
            hw_woke=False,
            wake_time_s=-1.0,
            pre_trig_rms_mg=0.0,
            pga_vec_mg=0.0,
            active_duration_s=0.0,
            sta_lta_peak=0.0,
            r_seis=0.0,
            r_sway=0.0,
            f_dom_hz=0.0,
            crest_factor=0.0,
            pseudo_arias_mm_s=0.0,
            axes_active=0,
            confidence=0,
            classified_seismic=False,
            reject_reasons=["NO_HW_WAKE"],
        )

    # Stage 1: Switch LIS3DH to 200 Hz HR 12-bit Bypass (BW = 22.2 Hz, 1 mg/LSB)
    # Account for 7/ODR = 35 ms settling after mode switch
    start_active = wake_idx_200 + LIS3DH_ACTIVE_SETTLE_SAMPLES
    n_cap = int(cfg.capture_window_s * LIS3DH_ACTIVE_ODR_HZ)
    seg_clean = clean_xyz_200hz[start_active : start_active + n_cap].copy()
    if len(seg_clean) < n_cap:
        seg_clean = np.pad(seg_clean, ((0, n_cap - len(seg_clean)), (0, 0)))

    # Add static gravity + LIS3DH 200 Hz HR noise (BW = 22.2 Hz) + 12-bit quantization (1 mg/LSB)
    seg_clean += np.array([70.0, -52.0, 996.0])
    noisy_200 = add_lis3dh_noise(seg_clean, LIS3DH_ACTIVE_ODR_HZ, bw_hz=22.2, rng=rng)
    q_200 = quantize(noisy_200, LIS3DH_ACTIVE_LSB_MG)

    return run_stage2_cortex_m33_dsp(
        fifo_pre_50hz=fifo_pre,
        active_xyz_200hz=q_200,
        cfg=cfg,
        scenario=name,
        expected_seismic=expected_seismic,
        wake_time_s=wake_idx_200 / LIS3DH_ACTIVE_ODR_HZ,
    )


def main() -> None:
    cfg = DetectorConfig()
    rng = np.random.default_rng(42)
    t = make_time(total_s=22.0)

    scenarios: List[Tuple[str, np.ndarray, bool]] = [
        ("1. Quiet Background Noise", gen_quiet(t), False),
        ("2. Sharp Knock / Hail Impact", gen_knock_or_hail(t), False),
        ("3. In-Band Heavy Door Slam (7.5 Hz, 0.7 s)", gen_inband_door_slam(t), False),
        ("4. Nearby Footsteps (4x)", gen_footsteps_or_bump(t), False),
        ("5. Strong Wind Pole Sway + Rattle", gen_wind_gust_pole_sway(t), False),
        ("6. Heavy Truck / Machinery", gen_heavy_truck_machinery(t), False),
        (
            "7. Micro-Tremor (MMI III, 10 mg - HW Limit)",
            gen_earthquake(t, p_amp_mg=5.0, s_amp_mg=10.0, s_delay_s=1.5,
                           p_freq_hz=6.0, s_freq_hz=3.5, coda_tau_s=2.5, rng=rng),
            False,  # Expected undetectable via LIS3DH 16 mg INT1_THS comparator (honest physical limit!)
        ),
        (
            "8. Light/Mod Quake (MMI IV, ~32 mg)",
            gen_earthquake(t, p_amp_mg=15.0, s_amp_mg=32.0, s_delay_s=1.8,
                           p_freq_hz=6.5, s_freq_hz=3.2, coda_tau_s=3.0, rng=rng),
            True,
        ),
        (
            "9. Moderate Quake (MMI V, ~65 mg)",
            gen_earthquake(t, p_amp_mg=28.0, s_amp_mg=65.0, s_delay_s=2.5,
                           p_freq_hz=5.8, s_freq_hz=2.4, coda_tau_s=4.5, rng=rng),
            True,
        ),
        (
            "10. Strong Regional Quake (MMI VI, ~140 mg)",
            gen_earthquake(t, p_amp_mg=48.0, s_amp_mg=140.0, s_delay_s=3.5,
                           p_freq_hz=4.5, s_freq_hz=1.8, coda_tau_s=6.0, rng=rng),
            True,
        ),
    ]

    print("=" * 124)
    print("TerraNode-ULP Seismic Detection Simulation — LIS3DH (50 Hz Stream-to-FIFO -> 200 Hz 12-bit HR) + STM32U575 DSP")
    print(f"HW Trigger: INT1_THS = {cfg.int1_ths_lsb} LSB ({cfg.int1_ths_lsb * 16} mg) | "
          f"INT1_DURATION = {cfg.int1_duration_samples} (1 sample = 20 ms) | "
          f"Noise = {LIS3DH_NOISE_DENSITY_MG_PER_RT_HZ*1000:.0f} ug/sqrt(Hz)")
    print("=" * 124)
    hdr = (
        f"{'Scenario':<44} {'Wake':<5} {'PGA':>6} {'Dur':>5} {'S/L':>5} "
        f"{'Rseis':>6} {'Rsway':>6} {'fdom':>5} {'CF':>5} {'Ia':>6} {'Conf':>4}  {'Decision'}"
    )
    print(hdr)
    print("-" * 124)

    passed = 0
    for name, wave, expected in scenarios:
        res = evaluate_scenario(name, wave, expected, cfg, rng)
        ok = res.classified_seismic == res.expected_seismic
        passed += int(ok)
        wake_str = f"{res.wake_time_s:.1f}s" if res.hw_woke else "NO"
        dec_str = "SEISMIC [OK]" if (res.classified_seismic and ok) else (
            "REJECT  [OK]" if ((not res.classified_seismic) and ok) else
            f"{'FALSE_POS' if res.classified_seismic else 'MISSED'} [FAIL]"
        )
        reason = "" if res.classified_seismic else f" ({', '.join(res.reject_reasons[:3])})"
        print(
            f"{res.scenario:<44} {wake_str:<5} {res.pga_vec_mg:5.1f}  {res.active_duration_s:4.1f}s "
            f"{res.sta_lta_peak:4.1f}  {res.r_seis:5.2f}  {res.r_sway:5.2f}  {res.f_dom_hz:4.1f} "
            f"{res.crest_factor:5.2f} {res.pseudo_arias_mm_s:6.2f} {res.confidence:4d}  {dec_str}{reason}"
        )

    print("-" * 124)
    print(f"Single-seed benchmark accuracy: {passed}/{len(scenarios)}")

    # Monte Carlo robustness check (50 random noise realizations per scenario)
    print("\nMonte Carlo Robustness Check (50 noise/phase seeds per scenario):")
    for idx, (name, _, expected) in enumerate(scenarios):
        wakes = 0
        alerts = 0
        for trial in range(50):
            r_mc = np.random.default_rng(1000 * idx + trial)
            if idx == 0:
                w = gen_quiet(t)
            elif idx == 1:
                w = gen_knock_or_hail(t)
            elif idx == 2:
                w = gen_inband_door_slam(t)
            elif idx == 3:
                w = gen_footsteps_or_bump(t)
            elif idx == 4:
                w = gen_wind_gust_pole_sway(t)
            elif idx == 5:
                w = gen_heavy_truck_machinery(t)
            elif idx == 6:
                w = gen_earthquake(t, 5.0, 10.0, 1.5, 6.0, 3.5, 2.5, r_mc)
            elif idx == 7:
                w = gen_earthquake(t, 15.0, 32.0, 1.8, 6.5, 3.2, 3.0, r_mc)
            elif idx == 8:
                w = gen_earthquake(t, 28.0, 65.0, 2.5, 5.8, 2.4, 4.5, r_mc)
            else:
                w = gen_earthquake(t, 48.0, 140.0, 3.5, 4.5, 1.8, 6.0, r_mc)
            res = evaluate_scenario(name, w, expected, cfg, r_mc)
            wakes += int(res.hw_woke)
            alerts += int(res.classified_seismic)
        tag = "PASS" if ((alerts == 50) if expected else (alerts == 0)) else "CHECK"
        print(f"  {name:<44} | HW Wakes: {wakes:2d}/50 | Seismic Alerts: {alerts:2d}/50 | [{tag}]")


if __name__ == "__main__":
    main()
