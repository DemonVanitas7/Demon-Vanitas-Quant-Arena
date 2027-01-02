"""
Demon-Vanitas-Quant-Arena (v2.2) — 3 PURE Divisions (13 Contenders) + Round 3 Grand Finals + 15m Gold FRVP Ablation Lab
STRICT PLAYBOOK PURITY COMPLIANCE — ZERO HYBRID MIXING:

Division 1 (div1) — Pure Trend & EMA 13/55 Fast Swing (Strategy 3 Family — Zero SMC/FRVP/Fib)
  1. D1_Playbook_S3_EMA13_55_2Step
  2. D1_EMA13_55_Pullback_Pro
  3. D1_Donchian_ATR_Runner
  4. D1_London_NY_AsianRange_Break

Division 2 (div2) — Pure Core SMC & ICT Liquidity (Strategy 1 Family — Zero EMA/FRVP!)
  5. D2_Playbook_S1_Core_SMC_OTE
  6. D2_ICT_Sweep_MSS_FVG
  7. D2_SMC_Inducement_OB_Pure
  8. D2_ICT_Killzone_Judas

Division 3 (div3) — Pure FRVP & Pure Volatility (Strategy 2 Family — Zero EMA/SMC/Fib!)
  9. D3_Playbook_S2_Gold_FRVP_v21_Limit5
 10. D3_Gold_FRVP_Trap_v21_LimitATR
 11. D3_FRVP_ValueArea_Breakout_Pure
 12. D3_FRVP_POC_Rejection_Pure
 13. D3_BB_ATR_Volatility_Squeeze

NEW v2.2 Auxiliary Pure Strategies (Used strictly by Round 3 Grand Finals FINALS_F .. FINALS_H):
  - V22_Playbook_S3_EMA13_55_AntiChop  (Adds 1H EMA13/55 Fan >= 0.35 ATR + Holiday Blackout)
  - V22_EMA13_55_Pullback_AntiChop     (Adds 1H EMA13/55 Fan >= 0.35 ATR + Holiday Blackout)
  - V22_Donchian_ATR_HolidayShield     (Adds 1H EMA13/55 Fan >= 0.25 ATR + Holiday Blackout)
  - V22_AsianRange_HolidayShield       (Adds Holiday Blackout)
  - V22_SMC_Inducement_HolidayShield   (Pure SMC + Holiday Blackout — Zero EMA!)

NEW v2.2 15m Gold FRVP Ablation Lab (GOLD_15M_LAB_STRATEGIES — 0 credits offline on cached 60k bars):
  1. Gold15m_Legacy_v2_Close_035Buf          (Run #3 Baseline: Fixed $5 cap, Close + $0.35 buf)
  2. Gold15m_v22_Close_PctSL030_Vetos        (Fixed Prior-Day VA + 0.30% price-scaled SL + 0.25 ATR buf + Vetos)
  3. Gold15m_v22_Limit_PctSL030_Vetos        (Limit Retest @ VAH/VAL + 0.30% price-scaled SL + 0.25 ATR buf + Vetos)
  4. Gold15m_v22_Close_PctSL035_NoVeto       (Ablation: 0.35% price-scaled SL + 0.25 ATR buf, no migration veto)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import arena_config as cfg


@dataclass
class StrategyMeta:
    name: str
    division: str                    # div1 | div2 | div3 | finals_aux
    archetype: str
    playbook_family: str             # S1_SMC | S2_GOLD_FRVP | S3_EMA_TREND | PURE_VOL
    exit_mode: str                   # dual_50_2r_trail | open_sky_ema13_trail | open_sky_trail | fixed_rr
    tp_r: float                      # Hard TP R-multiple (or runner cap)
    trail_atr_mult: float            # Trailing stop ATR multiplier
    allowed_pairs: Optional[Tuple[str, ...]] = None
    max_sl_price: Optional[float] = None
    min_sl_price: Optional[float] = None
    max_sl_price_pct: Optional[float] = None   # NEW v2.2: price-scaled SL ceiling (e.g. 0.0030 = 0.30%)
    min_sl_price_pct: Optional[float] = None   # NEW v2.2: price-scaled SL floor (e.g. 0.0010 = 0.10%)
    require_ldn_ny: bool = False
    respect_holiday_blackout: bool = False     # NEW v2.2: Dec 24-25 / Dec 31-Jan 1 shutdown shield
    entry_mode: str = "next_open"              # next_open | limit_retest
    limit_expiry_bars: int = 3
    fn: Callable[[pd.DataFrame], Dict[str, np.ndarray]] = lambda df: _empty_signals(len(df))


def _shift1(arr: np.ndarray, fill: float = np.nan) -> np.ndarray:
    """Strictly causal 1-bar lag (zero wraparound from future index -1)."""
    out = np.empty_like(arr, dtype=np.float64)
    out[0] = fill
    out[1:] = arr[:-1]
    return out


def _empty_signals(n: int) -> Dict[str, np.ndarray]:
    return {
        "side": np.zeros(n, dtype=np.int8),
        "sl_dist": np.zeros(n, dtype=np.float64),
        "limit_px": np.full(n, np.nan, dtype=np.float64),
        "stop_px": np.full(n, np.nan, dtype=np.float64),
    }


def _candle_parts(df: pd.DataFrame):
    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    rng = np.maximum(h - l, 1e-12)
    body = c - o
    bull = c > o
    bear = c < o
    lower_wick = np.minimum(o, c) - l
    upper_wick = h - np.maximum(o, c)
    return o, h, l, c, rng, body, bull, bear, lower_wick, upper_wick


# ==============================================================================
# DIVISION 1: PURE TREND & EMA 13/55 FAST SWING (ZERO SMC / FRVP / FIB)
# ==============================================================================

def _playbook_s3_core(df: pd.DataFrame, min_fan_atr: float = 0.0) -> Dict[str, np.ndarray]:
    """EXACT PLAYBOOK STRATEGY 3 (13/55 EMA 1H Fast Swing — Booming Bulls 2-Step Rule)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    ema13 = df["ema13"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    fan = df["ema_fan_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    sides = np.zeros(n, dtype=np.int8)
    sls = np.zeros(n, dtype=np.float64)

    long_state = 0
    short_state = 0
    retest_lo = np.inf
    retest_hi = -np.inf
    bars_since_retest = 999

    for i in range(205, n):
        # --- LONG SIDE ---
        if htf_bias[i] == 1 and ema13[i] > ema55[i] and slope[i] >= 0.20:
            if c[i] < ema55[i]:
                long_state = 0
                retest_lo = np.inf
                bars_since_retest = 999
            else:
                if long_state == 0:
                    if c[i - 1] <= ema55[i - 1] or l[i] <= ema55[i] + 0.5 * atr[i]:
                        long_state = 1
                elif long_state == 1:
                    if l[i] <= ema55[i] + 0.45 * atr[i] and c[i] >= ema55[i] and vr[i] < 1.0:
                        long_state = 2
                        retest_lo = l[i]
                        bars_since_retest = 0
                elif long_state == 2:
                    bars_since_retest += 1
                    if l[i] <= ema55[i] + 0.45 * atr[i]:
                        retest_lo = min(retest_lo, l[i])
                    strong_bull = bull[i] and (body[i] / rng[i] >= 0.40) and (body[i] >= 0.35 * atr[i])
                    fan_ok = fan[i] >= min_fan_atr
                    if strong_bull and fan_ok and c[i] > ema13[i] and vr[i] >= 1.0 and bars_since_retest <= 6:
                        sides[i] = 1
                        anchor_sl = min(retest_lo, ema55[i]) - 0.30 * atr[i]
                        sls[i] = max(c[i] - anchor_sl, 1.2 * atr[i])
                        long_state = 1
                        retest_lo = np.inf
                        bars_since_retest = 999
                    elif bars_since_retest > 6:
                        long_state = 1
                        retest_lo = np.inf
        else:
            long_state = 0
            retest_lo = np.inf
            bars_since_retest = 999

        # --- SHORT SIDE ---
        if htf_bias[i] == -1 and ema13[i] < ema55[i] and slope[i] <= -0.20:
            if c[i] > ema55[i]:
                short_state = 0
                retest_hi = -np.inf
                bars_since_retest = 999
            else:
                if short_state == 0:
                    if c[i - 1] >= ema55[i - 1] or h[i] >= ema55[i] - 0.5 * atr[i]:
                        short_state = 1
                elif short_state == 1:
                    if h[i] >= ema55[i] - 0.45 * atr[i] and c[i] <= ema55[i] and vr[i] < 1.0:
                        short_state = 2
                        retest_hi = h[i]
                        bars_since_retest = 0
                elif short_state == 2:
                    bars_since_retest += 1
                    if h[i] >= ema55[i] - 0.45 * atr[i]:
                        retest_hi = max(retest_hi, h[i])
                    strong_bear = bear[i] and ((-body[i]) / rng[i] >= 0.40) and ((-body[i]) >= 0.35 * atr[i])
                    fan_ok = fan[i] >= min_fan_atr
                    if strong_bear and fan_ok and c[i] < ema13[i] and vr[i] >= 1.0 and bars_since_retest <= 6:
                        sides[i] = -1
                        anchor_sl = max(retest_hi, ema55[i]) + 0.30 * atr[i]
                        sls[i] = max(anchor_sl - c[i], 1.2 * atr[i])
                        short_state = 1
                        retest_hi = -np.inf
                        bars_since_retest = 999
                    elif bars_since_retest > 6:
                        short_state = 1
                        retest_hi = -np.inf
        else:
            short_state = 0
            retest_hi = -np.inf

    sig["side"] = sides
    sig["sl_dist"] = sls
    return sig


def strat_d1_playbook_s3_ema13_55_2step(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _playbook_s3_core(df, min_fan_atr=0.0)


def strat_v22_playbook_s3_antichop(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _playbook_s3_core(df, min_fan_atr=cfg.MIN_EMA_FAN_ATR_V22)


def _ema13_55_pullback_core(df: pd.DataFrame, min_fan_atr: float = 0.0) -> Dict[str, np.ndarray]:
    """Pure 4H+1H EMA 13/55 Dynamic Pullback Continuation."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    ema13 = df["ema13"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    fan = df["ema_fan_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    adx = df["adx14"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    fan_ok = fan >= min_fan_atr

    long_cond = (
        (htf_bias == 1)
        & (ema13 > ema55)
        & (slope >= 0.20)
        & fan_ok
        & (adx >= 18.0)
        & (l <= ema13 + 0.15 * atr)
        & (l >= ema55 - 0.50 * atr)
        & (c > ema13)
        & bull
        & (body / rng >= 0.38)
        & (body >= 0.30 * atr)
        & (vr >= 1.0)
    )
    short_cond = (
        (htf_bias == -1)
        & (ema13 < ema55)
        & (slope <= -0.20)
        & fan_ok
        & (adx >= 18.0)
        & (h >= ema13 - 0.15 * atr)
        & (h <= ema55 + 0.50 * atr)
        & (c < ema13)
        & bear
        & ((-body) / rng >= 0.38)
        & ((-body) >= 0.30 * atr)
        & (vr >= 1.0)
    )

    sl_long = np.maximum(c - np.minimum(l, ema55 - 0.25 * atr), 1.3 * atr)
    sl_short = np.maximum(np.maximum(h, ema55 + 0.25 * atr) - c, 1.3 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d1_ema13_55_pullback_pro(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _ema13_55_pullback_core(df, min_fan_atr=0.0)


def strat_v22_ema13_55_pullback_antichop(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _ema13_55_pullback_core(df, min_fan_atr=cfg.MIN_EMA_FAN_ATR_V22)


def _donchian_atr_core(df: pd.DataFrame, min_fan_atr: float = 0.0) -> Dict[str, np.ndarray]:
    """Pure Open-Sky Trend Breakout: 4H EMA aligned + angled 55 EMA + 20-bar Donchian Break."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    d_hi = df["donchian_hi20"].to_numpy()
    d_lo = df["donchian_lo20"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    fan = df["ema_fan_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    atr_ma = df["atr_ma50"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    prev_c = _shift1(c, c[0])
    fan_ok = fan >= min_fan_atr

    long_cond = (
        (htf_bias == 1)
        & (slope >= 0.15)
        & fan_ok
        & (c > ema55)
        & (c > d_hi)
        & (prev_c <= _shift1(d_hi, np.nan))
        & bull
        & (body >= 0.45 * atr)
        & (atr >= 0.90 * atr_ma)
        & (vr >= 1.15)
    )
    short_cond = (
        (htf_bias == -1)
        & (slope <= -0.15)
        & fan_ok
        & (c < ema55)
        & (c < d_lo)
        & (prev_c >= _shift1(d_lo, np.nan))
        & bear
        & ((-body) >= 0.45 * atr)
        & (atr >= 0.90 * atr_ma)
        & (vr >= 1.15)
    )

    sl_dist = 1.8 * atr
    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(sig["side"] != 0, sl_dist, 0.0)
    return sig


def strat_d1_donchian_atr_runner(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _donchian_atr_core(df, min_fan_atr=0.0)


def strat_v22_donchian_atr_shield(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _donchian_atr_core(df, min_fan_atr=0.25)


def strat_d1_london_ny_asian_break(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure London+NY Session Asian Range Breakout aligned with 4H EMA bias + Vol >= 20 MA."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    asia_hi = df["asia_hi"].to_numpy()
    asia_lo = df["asia_lo"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1
    atr = df["atr14"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    prev_c = _shift1(c, c[0])
    asia_rng = asia_hi - asia_lo
    tight_asia = np.isfinite(asia_rng) & (asia_rng > 0.3 * atr) & (asia_rng <= 3.8 * atr)

    long_cond = (
        in_ldn_ny
        & tight_asia
        & (htf_bias == 1)
        & (slope >= 0.15)
        & (c > asia_hi)
        & (prev_c <= asia_hi)
        & bull
        & (body >= 0.35 * atr)
        & (vr >= 1.0)
    )
    short_cond = (
        in_ldn_ny
        & tight_asia
        & (htf_bias == -1)
        & (slope <= -0.15)
        & (c < asia_lo)
        & (prev_c >= asia_lo)
        & bear
        & ((-body) >= 0.35 * atr)
        & (vr >= 1.0)
    )

    sl_long = np.clip(c - (asia_hi - 0.5 * asia_rng), 1.1 * atr, 2.5 * atr)
    sl_short = np.clip((asia_lo + 0.5 * asia_rng) - c, 1.1 * atr, 2.5 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


# ==============================================================================
# DIVISION 2: PURE CORE SMC & ICT LIQUIDITY (ZERO EMA / ZERO FRVP!)
# ==============================================================================

def strat_d2_playbook_s1_core_smc_ote(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """EXACT PLAYBOOK STRATEGY 1 (Core SMC + 1 External 4H Swing Fib Location Filter)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    htf_smc = df["htf_smc_bias"].to_numpy()
    rpos = df["range_pos"].to_numpy()
    pdh = df["pdh"].to_numpy()
    pdl = df["pdl"].to_numpy()
    sw_hi = df["swing_hi"].to_numpy()
    sw_lo = df["swing_lo"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    sweep_lo_bar = (
        (np.isfinite(pdl) & (l < pdl) & (c > pdl))
        | (np.isfinite(sw_lo) & (l < sw_lo) & (c > sw_lo))
    )
    sweep_hi_bar = (
        (np.isfinite(pdh) & (h > pdh) & (c < pdh))
        | (np.isfinite(sw_hi) & (h > sw_hi) & (c < sw_hi))
    )
    recent_swp_lo = pd.Series(sweep_lo_bar.astype(int)).rolling(6, min_periods=1).max().to_numpy() > 0
    recent_swp_hi = pd.Series(sweep_hi_bar.astype(int)).rolling(6, min_periods=1).max().to_numpy() > 0

    micro_hi3 = pd.Series(h).rolling(3, min_periods=3).max().shift(1).to_numpy()
    micro_lo3 = pd.Series(l).rolling(3, min_periods=3).min().shift(1).to_numpy()

    in_discount = np.isfinite(rpos) & (rpos <= 0.50) & (rpos >= 0.05)
    in_premium = np.isfinite(rpos) & (rpos >= 0.50) & (rpos <= 0.95)

    long_cond = (
        (htf_smc == 1)
        & recent_swp_lo
        & in_discount
        & bull
        & (c > micro_hi3)
        & (body >= 0.35 * atr)
        & (vr >= 1.0)
    )
    short_cond = (
        (htf_smc == -1)
        & recent_swp_hi
        & in_premium
        & bear
        & (c < micro_lo3)
        & ((-body) >= 0.35 * atr)
        & (vr >= 1.0)
    )

    recent_lo6 = pd.Series(l).rolling(6, min_periods=1).min().to_numpy()
    recent_hi6 = pd.Series(h).rolling(6, min_periods=1).max().to_numpy()
    sl_long = np.clip(c - (recent_lo6 - 0.25 * atr), 1.0 * atr, 3.0 * atr)
    sl_short = np.clip((recent_hi6 + 0.25 * atr) - c, 1.0 * atr, 3.0 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d2_ict_sweep_mss_fvg(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure ICT Liquidity Sweep + 1H FVG Mitigation Sniper (Zero EMA!)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    fvg_b_hi = df["fvg_bull_hi"].to_numpy()
    fvg_b_lo = df["fvg_bull_lo"].to_numpy()
    fvg_s_hi = df["fvg_bear_hi"].to_numpy()
    fvg_s_lo = df["fvg_bear_lo"].to_numpy()
    d_lo10 = df["donchian_lo10"].to_numpy()
    d_hi10 = df["donchian_hi10"].to_numpy()
    atr = df["atr14"].to_numpy()
    htf_smc = df["htf_smc_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    swept_lo = (l < d_lo10) & (c > d_lo10)
    swept_hi = (h > d_hi10) & (c < d_hi10)
    recent_sweep_lo = pd.Series(swept_lo.astype(int)).rolling(10, min_periods=1).max().to_numpy() > 0
    recent_sweep_hi = pd.Series(swept_hi.astype(int)).rolling(10, min_periods=1).max().to_numpy() > 0

    long_cond = (
        (htf_smc >= 0)
        & recent_sweep_lo
        & np.isfinite(fvg_b_hi)
        & (l <= fvg_b_hi)
        & (c >= fvg_b_lo)
        & bull
        & (body >= 0.30 * atr)
        & (vr >= 1.0)
    )
    short_cond = (
        (htf_smc <= 0)
        & recent_sweep_hi
        & np.isfinite(fvg_s_lo)
        & (h >= fvg_s_lo)
        & (c <= fvg_s_hi)
        & bear
        & ((-body) >= 0.30 * atr)
        & (vr >= 1.0)
    )

    sl_long = np.clip(c - (np.minimum(l, fvg_b_lo) - 0.30 * atr), 1.0 * atr, 2.8 * atr)
    sl_short = np.clip((np.maximum(h, fvg_s_hi) + 0.30 * atr) - c, 1.0 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d2_smc_inducement_ob_pure(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure SMC Inducement (IDM) Sweep Trap — ZERO EMA!"""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    sw_lo = df["swing_lo"].to_numpy()
    sw_hi = df["swing_hi"].to_numpy()
    rpos = df["range_pos"].to_numpy()
    atr = df["atr14"].to_numpy()
    htf_smc = df["htf_smc_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    long_cond = (
        (htf_smc == 1)
        & np.isfinite(sw_lo)
        & np.isfinite(rpos)
        & (rpos <= 0.60)
        & (l < sw_lo)
        & (c > sw_lo)
        & bull
        & ((lw >= 0.35 * rng) | (body >= 0.45 * atr))
        & (vr >= 1.05)
    )
    short_cond = (
        (htf_smc == -1)
        & np.isfinite(sw_hi)
        & np.isfinite(rpos)
        & (rpos >= 0.40)
        & (h > sw_hi)
        & (c < sw_hi)
        & bear
        & ((uw >= 0.35 * rng) | ((-body) >= 0.45 * atr))
        & (vr >= 1.05)
    )

    sl_long = np.clip(c - (l - 0.35 * atr), 1.0 * atr, 2.8 * atr)
    sl_short = np.clip((h + 0.35 * atr) - c, 1.0 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d2_ict_killzone_judas(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure ICT London/NY Killzone Judas Swing Fakeout (Zero EMA!)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    asia_hi = df["asia_hi"].to_numpy()
    asia_lo = df["asia_lo"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1
    atr = df["atr14"].to_numpy()
    htf_smc = df["htf_smc_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    valid_asia = np.isfinite(asia_hi) & np.isfinite(asia_lo) & ((asia_hi - asia_lo) >= 0.4 * atr)

    long_cond = (
        in_ldn_ny
        & valid_asia
        & (htf_smc >= 0)
        & (l < asia_lo - 0.10 * atr)
        & (c > asia_lo)
        & bull
        & ((lw >= 0.30 * rng) | (body >= 0.35 * atr))
        & (vr >= 1.0)
    )
    short_cond = (
        in_ldn_ny
        & valid_asia
        & (htf_smc <= 0)
        & (h > asia_hi + 0.10 * atr)
        & (c < asia_hi)
        & bear
        & ((uw >= 0.30 * rng) | ((-body) >= 0.35 * atr))
        & (vr >= 1.0)
    )

    sl_long = np.clip(c - (l - 0.30 * atr), 1.0 * atr, 2.6 * atr)
    sl_short = np.clip((h + 0.30 * atr) - c, 1.0 * atr, 2.6 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


# ==============================================================================
# DIVISION 3: PURE FRVP & PURE VOLATILITY (ZERO EMA / ZERO SMC / ZERO FIB!)
# ==============================================================================

def _gold_frvp_trap_v21_core(
    df: pd.DataFrame, max_sl_usd: float, cushion_min: float = 1.25, cushion_atr_mult: float = 0.30
) -> Dict[str, np.ndarray]:
    """Upgraded Playbook Strategy 2 (Fixed USD cap — Round 2 Benchmark)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    vah = df["day_frvp_vah"].to_numpy()
    val = df["day_frvp_val"].to_numpy()
    mig = df["day_va_migration"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1

    va_width = vah - val
    valid_va = np.isfinite(vah) & np.isfinite(val) & (va_width >= 2.2 * cfg.GOLD_S2_MIN_SL_USD)

    out_hi = (np.isfinite(vah) & (c > vah)).astype(np.int8)
    out_lo = (np.isfinite(val) & (c < val)).astype(np.int8)
    consec_hi = ((out_hi == 1) & (_shift1(out_hi, 0) == 1)).astype(np.int8)
    consec_lo = ((out_lo == 1) & (_shift1(out_lo, 0) == 1)).astype(np.int8)
    accepted_above = pd.Series(consec_hi).shift(1).rolling(4, min_periods=1).max().fillna(0).to_numpy() > 0
    accepted_below = pd.Series(consec_lo).shift(1).rolling(4, min_periods=1).max().fillna(0).to_numpy() > 0

    cushion = np.maximum(cushion_min, cushion_atr_mult * np.nan_to_num(atr, nan=0.0))

    stop_long = l - cushion
    stop_short = h + cushion
    sl_long = val - stop_long
    sl_short = stop_short - vah

    room_long = (sl_long >= cfg.GOLD_S2_MIN_SL_USD) & (sl_long <= max_sl_usd) & (va_width >= cfg.GOLD_S2_ROOM_TO_RUN_MULT * sl_long)
    room_short = (sl_short >= cfg.GOLD_S2_MIN_SL_USD) & (sl_short <= max_sl_usd) & (va_width >= cfg.GOLD_S2_ROOM_TO_RUN_MULT * sl_short)

    long_cond = (
        in_ldn_ny & valid_va & (mig >= 0) & (~accepted_below)
        & (l < val) & (c > val) & (c < vah)
        & (lw >= 0.30 * rng) & (vr >= 1.25) & room_long
    )
    short_cond = (
        in_ldn_ny & valid_va & (mig <= 0) & (~accepted_above)
        & (h > vah) & (c < vah) & (c > val)
        & (uw >= 0.30 * rng) & (vr >= 1.25) & room_short
    )

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    sig["limit_px"] = np.where(long_cond, val, np.where(short_cond, vah, np.nan))
    sig["stop_px"] = np.where(long_cond, stop_long, np.where(short_cond, stop_short, np.nan))
    return sig


def _gold_frvp_15m_v22_pct_core(
    df: pd.DataFrame,
    max_sl_pct: float = cfg.GOLD_15M_MAX_SL_PCT_030,
    min_sl_pct: float = cfg.GOLD_15M_MIN_SL_PCT,
    use_limit_retest: bool = False,
    use_vetos: bool = True,
    min_vr: float = 1.15,
    cushion_atr_mult: float = 0.25,
) -> Dict[str, np.ndarray]:
    """
    NEW v2.2 Price-Scaled 15m Gold FRVP Engine (100% Pure FRVP, Zero EMA/SMC/Fib):
      - Replaces fixed $5.00 cap (which froze Strategy 2 for 6-19 months at $3,500-$5,595 Gold)
        with a dynamic percentage SL band [min_sl_pct, max_sl_pct] of Gold price.
      - Cuts spread/slippage friction drag from -0.184R down to ~-0.065R.
      - Supports clean 4-way ablation (Close vs Limit Retest; Vetos ON vs OFF).
    """
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    vah = df["day_frvp_vah"].to_numpy()
    val = df["day_frvp_val"].to_numpy()
    mig = df["day_va_migration"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1

    min_sl_arr = np.maximum(2.0, c * min_sl_pct)
    max_sl_arr = np.maximum(5.0, c * max_sl_pct)
    va_width = vah - val
    valid_va = np.isfinite(vah) & np.isfinite(val) & (va_width >= cfg.GOLD_15M_ROOM_MULT_V22 * min_sl_arr)

    if use_vetos:
        out_hi = (np.isfinite(vah) & (c > vah)).astype(np.int8)
        out_lo = (np.isfinite(val) & (c < val)).astype(np.int8)
        consec_hi = ((out_hi == 1) & (_shift1(out_hi, 0) == 1)).astype(np.int8)
        consec_lo = ((out_lo == 1) & (_shift1(out_lo, 0) == 1)).astype(np.int8)
        accepted_above = pd.Series(consec_hi).shift(1).rolling(4, min_periods=1).max().fillna(0).to_numpy() > 0
        accepted_below = pd.Series(consec_lo).shift(1).rolling(4, min_periods=1).max().fillna(0).to_numpy() > 0
        mig_long_ok = (mig >= 0) & (~accepted_below)
        mig_short_ok = (mig <= 0) & (~accepted_above)
    else:
        mig_long_ok = np.ones(n, dtype=bool)
        mig_short_ok = np.ones(n, dtype=bool)

    cushion = np.maximum(0.75, cushion_atr_mult * np.nan_to_num(atr, nan=0.0))
    stop_long = l - cushion
    stop_short = h + cushion

    if use_limit_retest:
        ref_long = val
        ref_short = vah
    else:
        ref_long = c
        ref_short = c

    sl_long = ref_long - stop_long
    sl_short = stop_short - ref_short

    room_long = (
        (sl_long >= min_sl_arr)
        & (sl_long <= max_sl_arr)
        & (va_width >= cfg.GOLD_15M_ROOM_MULT_V22 * sl_long)
    )
    room_short = (
        (sl_short >= min_sl_arr)
        & (sl_short <= max_sl_arr)
        & (va_width >= cfg.GOLD_15M_ROOM_MULT_V22 * sl_short)
    )

    long_cond = (
        in_ldn_ny & valid_va & mig_long_ok
        & (l < val) & (c > val) & (c < vah)
        & (lw >= 0.30 * rng) & (vr >= min_vr) & room_long
    )
    short_cond = (
        in_ldn_ny & valid_va & mig_short_ok
        & (h > vah) & (c < vah) & (c > val)
        & (uw >= 0.30 * rng) & (vr >= min_vr) & room_short
    )

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    if use_limit_retest:
        sig["limit_px"] = np.where(long_cond, val, np.where(short_cond, vah, np.nan))
        sig["stop_px"] = np.where(long_cond, stop_long, np.where(short_cond, stop_short, np.nan))
    return sig


def strat_d3_playbook_s2_gold_frvp_v21_limit5(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _gold_frvp_trap_v21_core(df, max_sl_usd=cfg.GOLD_S2_MAX_SL_USD, cushion_min=1.25, cushion_atr_mult=0.25)


def strat_d3_gold_frvp_trap_v21_limit_atr(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _gold_frvp_trap_v21_core(df, max_sl_usd=cfg.GOLD_S2_1H_MAX_SL_USD, cushion_min=1.50, cushion_atr_mult=0.35)


def strat_d3_gold_frvp_legacy_close(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Legacy Run #3 Baseline (Market Close + $0.35 cushion + fixed $5.00 cap + rolling 24h)."""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    vah = df["frvp24_vah"].to_numpy()
    val = df["frvp24_val"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1
    valid_va = np.isfinite(vah) & np.isfinite(val) & ((vah - val) >= 4.0)

    long_cond = (
        in_ldn_ny & valid_va & (l < val) & (c > val) & (c < vah)
        & (lw >= 0.30 * rng) & ((c - l) <= cfg.GOLD_S2_MAX_SL_USD - 0.35)
    )
    short_cond = (
        in_ldn_ny & valid_va & (h > vah) & (c < vah) & (c > val)
        & (uw >= 0.30 * rng) & ((h - c) <= cfg.GOLD_S2_MAX_SL_USD - 0.35)
    )
    sl_long = np.maximum(c - l + 0.35, 1.50)
    sl_short = np.maximum(h - c + 0.35, 1.50)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_gold15m_v22_close_pct030_vetos(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _gold_frvp_15m_v22_pct_core(
        df, max_sl_pct=cfg.GOLD_15M_MAX_SL_PCT_030, use_limit_retest=False, use_vetos=True, min_vr=1.15
    )


def strat_gold15m_v22_limit_pct030_vetos(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _gold_frvp_15m_v22_pct_core(
        df, max_sl_pct=cfg.GOLD_15M_MAX_SL_PCT_030, use_limit_retest=True, use_vetos=True, min_vr=1.15
    )


def strat_gold15m_v22_close_pct035_noveto(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    return _gold_frvp_15m_v22_pct_core(
        df, max_sl_pct=cfg.GOLD_15M_MAX_SL_PCT_035, use_limit_retest=False, use_vetos=False, min_vr=1.00
    )


def strat_d3_frvp_value_area_breakout_pure(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure 5-Day FRVP Value Area Breakout — ZERO EMA, ZERO SMC, ZERO Fib!"""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    vah = df["frvp_vah"].to_numpy()
    val = df["frvp_val"].to_numpy()
    poc = df["frvp_poc"].to_numpy()
    poc24 = df["frvp24_poc"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    prev_c = _shift1(c, c[0])

    long_cond = (
        np.isfinite(vah) & np.isfinite(poc24) & (poc24 >= poc)
        & (c > vah) & (prev_c <= vah) & (vah > poc)
        & bull & (body >= 0.40 * atr) & (vr >= 1.15)
    )
    short_cond = (
        np.isfinite(val) & np.isfinite(poc24) & (poc24 <= poc)
        & (c < val) & (prev_c >= val) & (val < poc)
        & bear & ((-body) >= 0.40 * atr) & (vr >= 1.15)
    )

    sl_long = np.clip(c - np.minimum(vah - 0.5 * atr, l - 0.3 * atr), 1.2 * atr, 2.8 * atr)
    sl_short = np.clip(np.maximum(val + 0.5 * atr, h + 0.3 * atr) - c, 1.2 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d3_frvp_poc_rejection_pure(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure 5-Day FRVP Point-of-Control (POC) Rejection — ZERO EMA, ZERO SMC, ZERO Fib!"""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    poc = df["frvp_poc"].to_numpy()
    poc24 = df["frvp24_poc"].to_numpy()
    val = df["frvp_val"].to_numpy()
    vah = df["frvp_vah"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    long_cond = (
        np.isfinite(poc) & np.isfinite(poc24) & (poc24 > poc)
        & (l <= poc + 0.25 * atr) & (l >= val - 0.35 * atr) & (c > poc)
        & bull & ((body / rng >= 0.38) | (lw / rng >= 0.38)) & (vr >= 1.0)
    )
    short_cond = (
        np.isfinite(poc) & np.isfinite(poc24) & (poc24 < poc)
        & (h >= poc - 0.25 * atr) & (h <= vah + 0.35 * atr) & (c < poc)
        & bear & (((-body) / rng >= 0.38) | (uw / rng >= 0.38)) & (vr >= 1.0)
    )

    sl_long = np.clip(c - (np.minimum(l, val) - 0.25 * atr), 1.1 * atr, 2.8 * atr)
    sl_short = np.clip((np.maximum(h, vah) + 0.25 * atr) - c, 1.1 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d3_bb_atr_volatility_squeeze(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """Pure Volatility Squeeze Explosion (Bollinger inside Keltner Release) — ZERO EMA/SMC/FRVP!"""
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    sq = df["squeeze_on"].to_numpy()
    mom = df["squeeze_mom"].to_numpy()
    prev_mom = _shift1(mom, 0.0)
    bb_hi = df["bb_hi"].to_numpy()
    bb_lo = df["bb_lo"].to_numpy()
    atr = df["atr14"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    sq_sum_prev = pd.Series(sq).shift(1).rolling(5, min_periods=5).sum().fillna(0).to_numpy()
    released = (sq == 0) & (sq_sum_prev >= 3)

    long_cond = (
        released & (mom > 0) & (mom > prev_mom) & (c > bb_hi)
        & bull & (body >= 0.45 * atr) & (vr >= 1.15)
    )
    short_cond = (
        released & (mom < 0) & (mom < prev_mom) & (c < bb_lo)
        & bear & ((-body) >= 0.45 * atr) & (vr >= 1.15)
    )

    sl_dist = 1.7 * atr
    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(sig["side"] != 0, sl_dist, 0.0)
    return sig


# ==============================================================================
# MASTER CONTENDER REGISTRY (13 PURE CONTENDERS + V2.2 FINALS AUX + 15M LAB)
# ==============================================================================

STRATEGY_REGISTRY: List[StrategyMeta] = [
    # Division 1 — Pure Trend & EMA 13/55 Fast Swing
    StrategyMeta(
        name="D1_Playbook_S3_EMA13_55_2Step",
        division="div1",
        archetype="Playbook S3 (2-Step 13/55 EMA)",
        playbook_family="S3_EMA_TREND",
        exit_mode="open_sky_ema13_trail",
        tp_r=6.0,
        trail_atr_mult=2.0,
        fn=strat_d1_playbook_s3_ema13_55_2step,
    ),
    StrategyMeta(
        name="D1_EMA13_55_Pullback_Pro",
        division="div1",
        archetype="Pure EMA 13/55 Pullback",
        playbook_family="S3_EMA_TREND",
        exit_mode="dual_50_2r_trail",
        tp_r=6.0,
        trail_atr_mult=2.0,
        fn=strat_d1_ema13_55_pullback_pro,
    ),
    StrategyMeta(
        name="D1_Donchian_ATR_Runner",
        division="div1",
        archetype="Pure Open-Sky Breakout",
        playbook_family="S3_EMA_TREND",
        exit_mode="open_sky_trail",
        tp_r=8.0,
        trail_atr_mult=2.4,
        fn=strat_d1_donchian_atr_runner,
    ),
    StrategyMeta(
        name="D1_London_NY_AsianRange_Break",
        division="div1",
        archetype="Pure Session Breakout",
        playbook_family="S3_EMA_TREND",
        exit_mode="dual_50_2r_trail",
        tp_r=5.0,
        trail_atr_mult=1.8,
        fn=strat_d1_london_ny_asian_break,
    ),
    # Division 2 — Pure Core SMC & ICT Liquidity (Zero EMA!)
    StrategyMeta(
        name="D2_Playbook_S1_Core_SMC_OTE",
        division="div2",
        archetype="Playbook S1 (Core SMC + 4H Fib)",
        playbook_family="S1_SMC",
        exit_mode="dual_50_2r_trail",
        tp_r=5.0,
        trail_atr_mult=1.8,
        fn=strat_d2_playbook_s1_core_smc_ote,
    ),
    StrategyMeta(
        name="D2_ICT_Sweep_MSS_FVG",
        division="div2",
        archetype="Pure ICT Sweep + FVG",
        playbook_family="S1_SMC",
        exit_mode="dual_50_2r_trail",
        tp_r=5.5,
        trail_atr_mult=1.8,
        fn=strat_d2_ict_sweep_mss_fvg,
    ),
    StrategyMeta(
        name="D2_SMC_Inducement_OB_Pure",
        division="div2",
        archetype="Pure SMC Inducement Trap",
        playbook_family="S1_SMC",
        exit_mode="dual_50_2r_trail",
        tp_r=5.5,
        trail_atr_mult=1.9,
        fn=strat_d2_smc_inducement_ob_pure,
    ),
    StrategyMeta(
        name="D2_ICT_Killzone_Judas",
        division="div2",
        archetype="Pure Killzone Judas Sweep",
        playbook_family="S1_SMC",
        exit_mode="dual_50_2r_trail",
        tp_r=4.5,
        trail_atr_mult=1.7,
        fn=strat_d2_ict_killzone_judas,
    ),
    # Division 3 — Pure FRVP & Pure Volatility (Zero EMA/SMC/Fib!)
    StrategyMeta(
        name="D3_Playbook_S2_Gold_FRVP_v21_Limit5",
        division="div3",
        archetype="Upgraded S2 (Gold Limit <=$5)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price=cfg.GOLD_S2_MAX_SL_USD,
        min_sl_price=cfg.GOLD_S2_MIN_SL_USD,
        require_ldn_ny=True,
        entry_mode="limit_retest",
        limit_expiry_bars=3,
        fn=strat_d3_playbook_s2_gold_frvp_v21_limit5,
    ),
    StrategyMeta(
        name="D3_Gold_FRVP_Trap_v21_LimitATR",
        division="div3",
        archetype="Upgraded S2 (Gold 1H Limit ATR)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price=cfg.GOLD_S2_1H_MAX_SL_USD,
        min_sl_price=cfg.GOLD_S2_MIN_SL_USD,
        require_ldn_ny=True,
        entry_mode="limit_retest",
        limit_expiry_bars=3,
        fn=strat_d3_gold_frvp_trap_v21_limit_atr,
    ),
    StrategyMeta(
        name="D3_FRVP_ValueArea_Breakout_Pure",
        division="div3",
        archetype="Pure FRVP Imbalance",
        playbook_family="S2_FRVP_PURE",
        exit_mode="open_sky_trail",
        tp_r=7.0,
        trail_atr_mult=2.2,
        fn=strat_d3_frvp_value_area_breakout_pure,
    ),
    StrategyMeta(
        name="D3_FRVP_POC_Rejection_Pure",
        division="div3",
        archetype="Pure FRVP POC Rejection",
        playbook_family="S2_FRVP_PURE",
        exit_mode="dual_50_2r_trail",
        tp_r=5.5,
        trail_atr_mult=1.9,
        fn=strat_d3_frvp_poc_rejection_pure,
    ),
    StrategyMeta(
        name="D3_BB_ATR_Volatility_Squeeze",
        division="div3",
        archetype="Pure Volatility Squeeze",
        playbook_family="PURE_VOL",
        exit_mode="open_sky_trail",
        tp_r=8.0,
        trail_atr_mult=2.3,
        fn=strat_d3_bb_atr_volatility_squeeze,
    ),
]

# NEW v2.2 Auxiliary Pure Strategies (strictly used by Round 3 Grand Finals FINALS_F .. FINALS_H)
V22_FINALS_AUX_STRATEGIES: List[StrategyMeta] = [
    StrategyMeta(
        name="V22_Playbook_S3_EMA13_55_AntiChop",
        division="finals_aux",
        archetype="Playbook S3 v2.2 (Fan>=0.35 ATR + Holiday Shield)",
        playbook_family="S3_EMA_TREND",
        exit_mode="open_sky_ema13_trail",
        tp_r=6.0,
        trail_atr_mult=2.0,
        respect_holiday_blackout=True,
        fn=strat_v22_playbook_s3_antichop,
    ),
    StrategyMeta(
        name="V22_EMA13_55_Pullback_AntiChop",
        division="finals_aux",
        archetype="EMA Pullback v2.2 (Fan>=0.35 ATR + Holiday Shield)",
        playbook_family="S3_EMA_TREND",
        exit_mode="dual_50_2r_trail",
        tp_r=6.0,
        trail_atr_mult=2.0,
        respect_holiday_blackout=True,
        fn=strat_v22_ema13_55_pullback_antichop,
    ),
    StrategyMeta(
        name="V22_Donchian_ATR_HolidayShield",
        division="finals_aux",
        archetype="Donchian Runner v2.2 (Fan>=0.25 ATR + Holiday Shield)",
        playbook_family="S3_EMA_TREND",
        exit_mode="open_sky_trail",
        tp_r=8.0,
        trail_atr_mult=2.4,
        respect_holiday_blackout=True,
        fn=strat_v22_donchian_atr_shield,
    ),
    StrategyMeta(
        name="V22_AsianRange_HolidayShield",
        division="finals_aux",
        archetype="Asian Range Break v2.2 (Holiday Shield)",
        playbook_family="S3_EMA_TREND",
        exit_mode="dual_50_2r_trail",
        tp_r=5.0,
        trail_atr_mult=1.8,
        respect_holiday_blackout=True,
        fn=strat_d1_london_ny_asian_break,
    ),
    StrategyMeta(
        name="V22_SMC_Inducement_HolidayShield",
        division="finals_aux",
        archetype="Pure SMC Inducement v2.2 (Holiday Shield, Zero EMA)",
        playbook_family="S1_SMC",
        exit_mode="dual_50_2r_trail",
        tp_r=5.5,
        trail_atr_mult=1.9,
        respect_holiday_blackout=True,
        fn=strat_d2_smc_inducement_ob_pure,
    ),
]

# NEW v2.2 4-Way 15m Gold FRVP Ablation Showdown (0 credits offline on cached 60k bars)
GOLD_15M_LAB_STRATEGIES: List[StrategyMeta] = [
    StrategyMeta(
        name="Gold15m_Legacy_v2_Close_035Buf",
        division="div3",
        archetype="Legacy S2 (Fixed $5 Cap + $0.35 Buf)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price=cfg.GOLD_S2_MAX_SL_USD,
        require_ldn_ny=True,
        entry_mode="next_open",
        fn=strat_d3_gold_frvp_legacy_close,
    ),
    StrategyMeta(
        name="Gold15m_v22_Close_PctSL030_Vetos",
        division="div3",
        archetype="v2.2 S2 (Close + 0.30% Price SL + Vetos)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price_pct=cfg.GOLD_15M_MAX_SL_PCT_030,
        min_sl_price_pct=cfg.GOLD_15M_MIN_SL_PCT,
        require_ldn_ny=True,
        respect_holiday_blackout=True,
        entry_mode="next_open",
        fn=strat_gold15m_v22_close_pct030_vetos,
    ),
    StrategyMeta(
        name="Gold15m_v22_Limit_PctSL030_Vetos",
        division="div3",
        archetype="v2.2 S2 (Limit Retest + 0.30% Price SL + Vetos)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price_pct=cfg.GOLD_15M_MAX_SL_PCT_030,
        min_sl_price_pct=cfg.GOLD_15M_MIN_SL_PCT,
        require_ldn_ny=True,
        respect_holiday_blackout=True,
        entry_mode="limit_retest",
        limit_expiry_bars=4,
        fn=strat_gold15m_v22_limit_pct030_vetos,
    ),
    StrategyMeta(
        name="Gold15m_v22_Close_PctSL035_NoVeto",
        division="div3",
        archetype="v2.2 S2 Ablation (Close + 0.35% Price SL, No Veto)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price_pct=cfg.GOLD_15M_MAX_SL_PCT_035,
        min_sl_price_pct=cfg.GOLD_15M_MIN_SL_PCT,
        require_ldn_ny=True,
        respect_holiday_blackout=True,
        entry_mode="next_open",
        fn=strat_gold15m_v22_close_pct035_noveto,
    ),
]


def get_strategies(division: str = "all") -> List[StrategyMeta]:
    div = division.strip().lower()
    if div in ("all", "finals"):
        return list(STRATEGY_REGISTRY)
    matched = [s for s in STRATEGY_REGISTRY if s.division == div]
    if not matched:
        raise ValueError(f"Unknown division '{division}'. Expected: all | finals | div1 | div2 | div3")
    return matched


def get_finals_aux_strategies() -> List[StrategyMeta]:
    return list(V22_FINALS_AUX_STRATEGIES)


def get_strategy_by_name(name: str) -> StrategyMeta:
    for s in STRATEGY_REGISTRY + V22_FINALS_AUX_STRATEGIES:
        if s.name == name:
            return s
    raise KeyError(f"Strategy '{name}' not found in registry")
