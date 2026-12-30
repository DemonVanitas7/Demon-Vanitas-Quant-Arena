"""
Demon-Vanitas-Quant-Arena (v2) — 3 PURE Divisions x 4 Contenders (12 Strategies)
STRICT PLAYBOOK PURITY COMPLIANCE — ZERO HYBRID MIXING:

Division 1 (div1) — Pure Trend & EMA 13/55 Fast Swing (Strategy 3 Family — Zero SMC/FRVP/Fib)
  1. D1_Playbook_S3_EMA13_55_2Step     (Exact Playbook S3: 2-step 55 EMA break->low-vol retest->Vol>=20MA + 13 EMA trail)
  2. D1_EMA13_55_Pullback_Pro          (4H+1H EMA 13/55 pullback rejection, angled 55 EMA, Vol>=20MA, 50% @ 2R + trail)
  3. D1_Donchian_ATR_Runner            (Pure 20-bar Donchian Open-Sky Runner, 4H EMA aligned, Vol>=20MA)
  4. D1_London_NY_AsianRange_Break     (Pure London-NY Asian Range Breakout, 4H EMA aligned, Vol>=20MA)

Division 2 (div2) — Pure Core SMC & ICT Liquidity (Strategy 1 Family — Zero EMA/FRVP!)
  5. D2_Playbook_S1_Core_SMC_OTE       (Exact Playbook S1: Pure 4H SMC + Sweep + 1H CHoCH + 1 External 4H Fib OTE + Vol>=20MA)
  6. D2_ICT_Sweep_MSS_FVG              (Pure Liquidity Sweep + 1H FVG Mitigation — Zero EMA)
  7. D2_SMC_Inducement_OB_Pure         (Pure Swing Low/High IDM Sweep + Displacement — Zero EMA!)
  8. D2_ICT_Killzone_Judas             (Pure London/NY Killzone Asian Sweep Reclaim — Zero EMA)

Division 3 (div3) — Pure FRVP & Pure Volatility (Strategy 2 Family — Zero EMA/SMC/Fib!)
  9. D3_Playbook_S2_Gold_FRVP_Trap     (Exact Playbook S2: GOLD ONLY, 24h VAH/VAL fakeout, LDN/NY only, SL<=$5, Fixed 1:2R TP!)
 10. D3_FRVP_ValueArea_Breakout_Pure   (Pure 5-Day VAH/VAL Imbalance Breakout + Vol>=20MA — Zero EMA/SMC/Fib)
 11. D3_FRVP_POC_Rejection_Pure        (Pure 5-Day POC Rejection + Vol>=20MA — Zero EMA/SMC/Fib)
 12. D3_BB_ATR_Volatility_Squeeze      (Pure BB/KC Volatility Compression Release + Vol>=20MA — Zero EMA/SMC/FRVP)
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
    division: str                           # div1 | div2 | div3
    archetype: str
    playbook_family: str                    # S1_SMC | S2_GOLD_FRVP | S3_EMA_TREND | PURE_VOL
    exit_mode: str                          # dual_50_2r_trail | open_sky_ema13_trail | open_sky_trail | fixed_rr
    tp_r: float                             # Hard TP R-multiple (or runner cap)
    trail_atr_mult: float                   # Trailing stop ATR multiplier
    allowed_pairs: Optional[Tuple[str, ...]] = None  # None = all pairs; ("XAU/USD",) for S2 Gold Trap
    max_sl_price: Optional[float] = None    # e.g., $5.00 hard SL cap for Playbook Strategy 2 Gold
    require_ldn_ny: bool = False            # True for Strategy 2 Gold FRVP Trap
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

def strat_d1_playbook_s3_ema13_55_2step(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    EXACT PLAYBOOK STRATEGY 3 (13/55 EMA 1H Fast Swing — Booming Bulls 2-Step Rule):
      - 4H EMA directional bias + visibly angled 55 EMA (auto NO TRADE in flat chop)
      - Step 1: Ignore 1st 1H close beyond 55 EMA (arms setup state)
      - Step 2: Low-volume (< 20 MA) retest touching 55 EMA zone WITHOUT closing on opposite side
                (opposite close resets state!), followed by a closed strong-bodied 1H rejection/engulfing
                candle (no tiny dojis) with Vol >= 20 MA.
      - 24/5 session-agnostic (NY rollover blocked by engine); SL beyond 55 EMA + retest wick.
    """
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    ema13 = df["ema13"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    sides = np.zeros(n, dtype=np.int8)
    sls = np.zeros(n, dtype=np.float64)

    # Causal state machine for exact 2-step rule:
    # long_state: 0=idle, 1=first_break_ignored(armed), 2=low_vol_retest_seen
    long_state = 0
    short_state = 0
    retest_lo = np.inf
    retest_hi = -np.inf
    bars_since_retest = 999

    for i in range(205, n):
        # --- LONG SIDE ---
        if htf_bias[i] == 1 and ema13[i] > ema55[i] and slope[i] >= 0.20:
            if c[i] < ema55[i]:
                # Opposite close resets setup completely
                long_state = 0
                retest_lo = np.inf
                bars_since_retest = 999
            else:
                if long_state == 0:
                    # Step 1: 1H close beyond 55 EMA -> arm (ignore 1st break!)
                    if c[i - 1] <= ema55[i - 1] or l[i] <= ema55[i] + 0.5 * atr[i]:
                        long_state = 1
                elif long_state == 1:
                    # Step 2a: Low-vol (< 20 MA) pullback to 55 EMA zone without opposite close
                    if l[i] <= ema55[i] + 0.45 * atr[i] and c[i] >= ema55[i] and vr[i] < 1.0:
                        long_state = 2
                        retest_lo = l[i]
                        bars_since_retest = 0
                elif long_state == 2:
                    bars_since_retest += 1
                    if l[i] <= ema55[i] + 0.45 * atr[i]:
                        retest_lo = min(retest_lo, l[i])
                    # Step 2b: Strong-bodied 1H rejection/engulfing close (no tiny dojis) + Vol >= 20 MA
                    strong_bull = bull[i] and (body[i] / rng[i] >= 0.40) and (body[i] >= 0.35 * atr[i])
                    if strong_bull and c[i] > ema13[i] and vr[i] >= 1.0 and bars_since_retest <= 6:
                        sides[i] = 1
                        anchor_sl = min(retest_lo, ema55[i]) - 0.30 * atr[i]
                        sls[i] = max(c[i] - anchor_sl, 1.2 * atr[i])
                        long_state = 1  # Reset to armed after entry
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
                    if strong_bear and c[i] < ema13[i] and vr[i] >= 1.0 and bars_since_retest <= 6:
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


def strat_d1_ema13_55_pullback_pro(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure 4H+1H EMA 13/55 Dynamic Pullback Continuation (angled 55 EMA + Vol >= 20 MA).
    Zero SMC, zero FRVP, zero Fib retracements.
    """
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    ema13 = df["ema13"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    adx = df["adx14"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    long_cond = (
        (htf_bias == 1)
        & (ema13 > ema55)
        & (slope >= 0.20)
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


def strat_d1_donchian_atr_runner(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure Open-Sky Trend Breakout: 4H EMA aligned + angled 55 EMA + 20-bar Donchian Break + Vol >= 1.15.
    """
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, _, _ = _candle_parts(df)
    d_hi = df["donchian_hi20"].to_numpy()
    d_lo = df["donchian_lo20"].to_numpy()
    ema55 = df["ema55"].to_numpy()
    slope = df["ema55_slope_atr"].to_numpy()
    atr = df["atr14"].to_numpy()
    atr_ma = df["atr_ma50"].to_numpy()
    htf_bias = df["htf_ema_bias"].to_numpy()
    vr = df["vol_ratio"].to_numpy()

    prev_c = _shift1(c, c[0])

    long_cond = (
        (htf_bias == 1)
        & (slope >= 0.15)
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


def strat_d1_london_ny_asian_break(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure London+NY Session Asian Range Breakout aligned with 4H EMA bias + Vol >= 20 MA.
    """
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
    """
    EXACT PLAYBOOK STRATEGY 1 (Core SMC + 1 External 4H Swing Fib Location Filter):
      - Pure 4H swing structure bias (ZERO EMA!)
      - Real liquidity sweep of PDH/PDL or causal 1H swing extreme within last 6 bars
      - Price positioned inside External 4H Discount (<= 0.50, OTE 0.214–0.382) or Premium (>= 0.50)
      - Closed 1H CHoCH / strong displacement candle back inside range + Vol >= 20 MA.
      - Never uses Fib as standalone trigger; strictly requires sweep + closed confirmation.
    """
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

    # Liquidity Sweep of PDL or causal 1H Swing Low (reclaiming inside)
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

    # 1H CHoCH: closed close breaks prior 3-bar swing micro-high / micro-low
    micro_hi3 = pd.Series(h).rolling(3, min_periods=3).max().shift(1).to_numpy()
    micro_lo3 = pd.Series(l).rolling(3, min_periods=3).min().shift(1).to_numpy()

    # External 4H Discount (<= 0.50) / Premium (>= 0.50) location filter (Playbook Fib rule)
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

    # SL strictly beyond sweep extreme + spread buffer
    recent_lo6 = pd.Series(l).rolling(6, min_periods=1).min().to_numpy()
    recent_hi6 = pd.Series(h).rolling(6, min_periods=1).max().to_numpy()
    sl_long = np.clip(c - (recent_lo6 - 0.25 * atr), 1.0 * atr, 3.0 * atr)
    sl_short = np.clip((recent_hi6 + 0.25 * atr) - c, 1.0 * atr, 3.0 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d2_ict_sweep_mss_fvg(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure ICT Liquidity Sweep + 1H FVG Mitigation Sniper (Zero EMA!).
    Uses pure 4H SMC structure bias + 10-bar liquidity sweep + active FVG tap + Vol >= 20 MA.
    """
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
    """
    Pure SMC Inducement (IDM) Sweep Trap — ZERO EMA!
      - Pure 4H SMC structure bias + 1H causal swing sweep + displacement close back inside + Vol >= 1.05.
    """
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
    """
    Pure ICT London/NY Killzone Judas Swing Fakeout (Zero EMA!).
    Raids Asian Low/High during London+NY liquidity window and snaps back inside with Vol >= 20 MA.
    """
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

def strat_d3_playbook_s2_gold_frvp_trap(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    EXACT PLAYBOOK STRATEGY 2 (Gold FRVP Trap — XAU/USD ONLY):
      - Zero EMA, zero SMC, zero Fib overlays!
      - Prior 24h session VAH/VAL extended right (POC hidden / ignored).
      - Strictly London + NY Liquidity Window (8:00 AM London – 1:30 PM NY).
      - Sell decisive fakeout wick above 24h VAH closing back inside; Buy below 24h VAL closing inside.
      - Hard SL <= $5.00 beyond fakeout wick + spread (enforced by engine!).
      - Always Fixed TP (1:2R) — never trailed!
    """
    n = len(df)
    sig = _empty_signals(n)
    if n < 210:
        return sig

    o, h, l, c, rng, body, bull, bear, lw, uw = _candle_parts(df)
    vah = df["frvp24_vah"].to_numpy()
    val = df["frvp24_val"].to_numpy()
    in_ldn_ny = df["is_ldn_ny"].to_numpy() == 1

    valid_va = np.isfinite(vah) & np.isfinite(val) & ((vah - val) >= 4.0)

    # Buy fakeout wick below 24h VAL closing back inside VA
    long_cond = (
        in_ldn_ny
        & valid_va
        & (l < val)
        & (c > val)
        & (c < vah)
        & (lw >= 0.30 * rng)
        & ((c - l) <= cfg.GOLD_S2_MAX_SL_USD - 0.35)
    )
    # Sell fakeout wick above 24h VAH closing back inside VA
    short_cond = (
        in_ldn_ny
        & valid_va
        & (h > vah)
        & (c < vah)
        & (c > val)
        & (uw >= 0.30 * rng)
        & ((h - c) <= cfg.GOLD_S2_MAX_SL_USD - 0.35)
    )

    sl_long = np.maximum(c - l + 0.35, 1.50)
    sl_short = np.maximum(h - c + 0.35, 1.50)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d3_frvp_value_area_breakout_pure(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure 5-Day FRVP Value Area Breakout — ZERO EMA, ZERO SMC, ZERO Fib!
    Uses strictly FRVP Value Area migration (VAH/VAL vs prior 24h POC) + breakout close + Vol >= 1.15.
    """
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

    # Pure profile directional migration: 24h POC above/below 5-day POC
    long_cond = (
        np.isfinite(vah)
        & np.isfinite(poc24)
        & (poc24 >= poc)
        & (c > vah)
        & (prev_c <= vah)
        & (vah > poc)
        & bull
        & (body >= 0.40 * atr)
        & (vr >= 1.15)
    )
    short_cond = (
        np.isfinite(val)
        & np.isfinite(poc24)
        & (poc24 <= poc)
        & (c < val)
        & (prev_c >= val)
        & (val < poc)
        & bear
        & ((-body) >= 0.40 * atr)
        & (vr >= 1.15)
    )

    sl_long = np.clip(c - np.minimum(vah - 0.5 * atr, l - 0.3 * atr), 1.2 * atr, 2.8 * atr)
    sl_short = np.clip(np.maximum(val + 0.5 * atr, h + 0.3 * atr) - c, 1.2 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d3_frvp_poc_rejection_pure(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure 5-Day FRVP Point-of-Control (POC) Rejection — ZERO EMA, ZERO SMC, ZERO Fib!
    Requires rising/falling POC migration (24h POC vs 5d POC) + rejection off 5d POC + Vol >= 20 MA.
    """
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
        np.isfinite(poc)
        & np.isfinite(poc24)
        & (poc24 > poc)
        & (l <= poc + 0.25 * atr)
        & (l >= val - 0.35 * atr)
        & (c > poc)
        & bull
        & ((body / rng >= 0.38) | (lw / rng >= 0.38))
        & (vr >= 1.0)
    )
    short_cond = (
        np.isfinite(poc)
        & np.isfinite(poc24)
        & (poc24 < poc)
        & (h >= poc - 0.25 * atr)
        & (h <= vah + 0.35 * atr)
        & (c < poc)
        & bear
        & (((-body) / rng >= 0.38) | (uw / rng >= 0.38))
        & (vr >= 1.0)
    )

    sl_long = np.clip(c - (np.minimum(l, val) - 0.25 * atr), 1.1 * atr, 2.8 * atr)
    sl_short = np.clip((np.maximum(h, vah) + 0.25 * atr) - c, 1.1 * atr, 2.8 * atr)

    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(long_cond, sl_long, np.where(short_cond, sl_short, 0.0))
    return sig


def strat_d3_bb_atr_volatility_squeeze(df: pd.DataFrame) -> Dict[str, np.ndarray]:
    """
    Pure Volatility Squeeze Explosion (Bollinger inside Keltner Release) — ZERO EMA/SMC/FRVP!
    Pure statistical volatility expansion + momentum break + Vol >= 1.15.
    """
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
        released
        & (mom > 0)
        & (mom > prev_mom)
        & (c > bb_hi)
        & bull
        & (body >= 0.45 * atr)
        & (vr >= 1.15)
    )
    short_cond = (
        released
        & (mom < 0)
        & (mom < prev_mom)
        & (c < bb_lo)
        & bear
        & ((-body) >= 0.45 * atr)
        & (vr >= 1.15)
    )

    sl_dist = 1.7 * atr
    sig["side"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(np.int8)
    sig["sl_dist"] = np.where(sig["side"] != 0, sl_dist, 0.0)
    return sig


# ==============================================================================
# MASTER CONTENDER REGISTRY (12 PURE PLAYBOOK-ALIGNED CONTENDERS)
# ==============================================================================

STRATEGY_REGISTRY: List[StrategyMeta] = [
    # Division 1 — Pure Trend & EMA 13/55 Fast Swing (Strategy 3 Family)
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
    # Division 2 — Pure Core SMC & ICT Liquidity (Strategy 1 Family — Zero EMA!)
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
    # Division 3 — Pure FRVP & Pure Volatility (Strategy 2 Family — Zero EMA/SMC/Fib!)
    StrategyMeta(
        name="D3_Playbook_S2_Gold_FRVP_Trap",
        division="div3",
        archetype="Playbook S2 (Gold 24h FRVP Trap)",
        playbook_family="S2_GOLD_FRVP",
        exit_mode="fixed_rr",
        tp_r=2.0,
        trail_atr_mult=0.0,
        allowed_pairs=("XAU/USD",),
        max_sl_price=cfg.GOLD_S2_MAX_SL_USD,
        require_ldn_ny=True,
        fn=strat_d3_playbook_s2_gold_frvp_trap,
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


def get_strategies(division: str = "all") -> List[StrategyMeta]:
    div = division.strip().lower()
    if div == "all":
        return list(STRATEGY_REGISTRY)
    matched = [s for s in STRATEGY_REGISTRY if s.division == div]
    if not matched:
        raise ValueError(f"Unknown division '{division}'. Expected: all | div1 | div2 | div3")
    return matched
