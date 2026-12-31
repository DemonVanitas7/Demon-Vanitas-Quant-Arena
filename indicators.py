"""
Zero-Look-Ahead 1H/15m + Causal HTF (4H) + Fixed Prior-Day UTC FRVP + 5d FRVP + Pure SMC + DST Session Engine (v2.1)
STRICT CAUSALITY GUARANTEE:
 - Every indicator at index `i` uses ONLY data from bars `<= i`.
 - Fixed Prior-Day UTC FRVP (`day_vah`, `day_val`, `day_poc`) is computed strictly from
   the COMPLETED prior UTC trading day (`D-1`) and stays locked horizontally across all of day `D`.
 - Day-before-yesterday (`prev2_day_vah`, `prev2_day_val`) enables the Balanced Value / Migration Veto
   so Gold FRVP Traps NEVER fade runaway imbalanced trend days.
 - 4H bars use label='right', closed='left' so bar `i` ONLY reads the LAST CLOSED 4H candle.
 - Swing pivots are confirmed strictly AFTER `right` bars have closed (no repainting).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _ema(arr: np.ndarray, span: int) -> np.ndarray:
    return pd.Series(arr).ewm(span=span, adjust=False).mean().to_numpy(dtype=np.float64)


def _rma(arr: np.ndarray, period: int) -> np.ndarray:
    return pd.Series(arr).ewm(alpha=1.0 / period, adjust=False).mean().to_numpy(dtype=np.float64)


def _true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    prev_close = np.empty_like(close)
    prev_close[0] = close[0]
    prev_close[1:] = close[:-1]
    tr1 = high - low
    tr2 = np.abs(high - prev_close)
    tr3 = np.abs(low - prev_close)
    return np.maximum(tr1, np.maximum(tr2, tr3))


def _adx(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
    up_move = np.diff(high, prepend=high[0])
    down_move = -np.diff(low, prepend=low[0])
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    tr = _true_range(high, low, close)
    atr = _rma(tr, period)
    safe_atr = np.where(atr > 1e-12, atr, 1e-12)

    plus_di = 100.0 * _rma(plus_dm, period) / safe_atr
    minus_di = 100.0 * _rma(minus_dm, period) / safe_atr
    denom = plus_di + minus_di
    dx = np.zeros_like(denom, dtype=np.float64)
    np.divide(100.0 * np.abs(plus_di - minus_di), denom, out=dx, where=denom > 1e-12)
    return _rma(dx, period)


def _rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    delta = np.diff(close, prepend=close[0])
    gain = np.where(delta > 0, delta, 0.0)
    loss = np.where(delta < 0, -delta, 0.0)
    avg_gain = _rma(gain, period)
    avg_loss = _rma(loss, period)
    rs = np.where(avg_gain > 0, 100.0, 1.0)
    np.divide(avg_gain, avg_loss, out=rs, where=avg_loss > 1e-12)
    return 100.0 - (100.0 / (1.0 + rs))


def _causal_swings(
    high: np.ndarray, low: np.ndarray, left: int = 5, right: int = 3
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Causal swing highs/lows: pivot at bar `p = i - right` is ONLY known at bar `i`."""
    n = len(high)
    last_sh = np.full(n, np.nan, dtype=np.float64)
    last_sl = np.full(n, np.nan, dtype=np.float64)
    prev_sh = np.full(n, np.nan, dtype=np.float64)
    prev_sl = np.full(n, np.nan, dtype=np.float64)

    cur_sh = np.nan
    prv_sh = np.nan
    cur_sl = np.nan
    prv_sl = np.nan

    for i in range(left + right, n):
        p = i - right
        win_h = high[p - left : p + right + 1]
        win_l = low[p - left : p + right + 1]
        if high[p] == np.max(win_h) and high[p] > np.max(high[p - left : p]):
            prv_sh = cur_sh
            cur_sh = high[p]
        if low[p] == np.min(win_l) and low[p] < np.min(low[p - left : p]):
            prv_sl = cur_sl
            cur_sl = low[p]
        last_sh[i] = cur_sh
        prev_sh[i] = prv_sh
        last_sl[i] = cur_sl
        prev_sl[i] = prv_sl

    return last_sh, last_sl, prev_sh, prev_sl


def _compute_va_slice(
    w_tp: np.ndarray, w_hi: np.ndarray, w_lo: np.ndarray, w_close: np.ndarray, w_wt: np.ndarray, n_bins: int = 24
) -> tuple[float, float, float]:
    """Compute (POC, VAH, VAL) for a completed historical slice of bars."""
    lo = float(np.min(w_lo))
    hi = float(np.max(w_hi))
    if hi - lo <= 1e-12 or np.sum(w_wt) <= 0:
        return float(w_close[-1]), hi, lo
    hist, edges = np.histogram(w_tp, bins=n_bins, range=(lo, hi), weights=w_wt)
    centers = 0.5 * (edges[:-1] + edges[1:])
    poc_idx = int(np.argmax(hist))
    poc_val = float(centers[poc_idx])

    total_w = float(np.sum(hist))
    target_w = 0.70 * total_w
    cum_w = float(hist[poc_idx])
    lo_idx = poc_idx
    hi_idx = poc_idx
    while cum_w < target_w and (lo_idx > 0 or hi_idx < n_bins - 1):
        left_w = hist[lo_idx - 1] if lo_idx > 0 else -1.0
        right_w = hist[hi_idx + 1] if hi_idx < n_bins - 1 else -1.0
        if right_w >= left_w and hi_idx < n_bins - 1:
            hi_idx += 1
            cum_w += float(hist[hi_idx])
        elif lo_idx > 0:
            lo_idx -= 1
            cum_w += float(hist[lo_idx])
        else:
            break
    return poc_val, float(edges[hi_idx + 1]), float(edges[lo_idx])


def _fixed_prior_day_frvp(
    df: pd.DataFrame, weight: np.ndarray, n_bins: int = 24
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    STRICTLY CAUSAL Fixed Prior-Day UTC Session FRVP (v2.1 Upgrade for Playbook Strategy 2):
    - On trading day D, returns the FIXED horizontal (POC, VAH, VAL) of completed day D-1
      plus (prev2_vah, prev2_val) of day D-2 and a causal Value Migration flag:
        +1 = Bullish Imbalance (D-1 VAL > D-2 VAH — value shifted cleanly up -> DO NOT short VAH!)
        -1 = Bearish Imbalance (D-1 VAH < D-2 VAL — value shifted cleanly down -> DO NOT buy VAL!)
         0 = Overlapping / Balanced Value (ideal for FRVP Trap fades!)
    """
    n = len(df)
    day_poc = np.full(n, np.nan, dtype=np.float64)
    day_vah = np.full(n, np.nan, dtype=np.float64)
    day_val = np.full(n, np.nan, dtype=np.float64)
    prev2_vah = np.full(n, np.nan, dtype=np.float64)
    prev2_val = np.full(n, np.nan, dtype=np.float64)
    va_migration = np.zeros(n, dtype=np.int8)

    if n == 0:
        return day_poc, day_vah, day_val, prev2_vah, prev2_val, va_migration

    dates = df.index.date
    high = df["high"].to_numpy(dtype=np.float64)
    low = df["low"].to_numpy(dtype=np.float64)
    close = df["close"].to_numpy(dtype=np.float64)
    typical = (high + low + close) / 3.0

    # Track prior completed day's slice indices causally
    cur_date = dates[0]
    day_start = 0

    d1_poc = np.nan
    d1_vah = np.nan
    d1_val = np.nan
    d2_vah = np.nan
    d2_val = np.nan
    mig_flag = 0

    for i in range(n):
        d = dates[i]
        if d != cur_date:
            # Previous day [day_start : i] just completed strictly before bar i!
            if i - day_start >= 4:
                p_poc, p_vah, p_val = _compute_va_slice(
                    typical[day_start:i],
                    high[day_start:i],
                    low[day_start:i],
                    close[day_start:i],
                    weight[day_start:i],
                    n_bins=n_bins,
                )
                d2_vah = d1_vah
                d2_val = d1_val
                d1_poc = p_poc
                d1_vah = p_vah
                d1_val = p_val
                if np.isfinite(d1_val) and np.isfinite(d2_vah) and d1_val > d2_vah:
                    mig_flag = 1   # Strong upward value shift
                elif np.isfinite(d1_vah) and np.isfinite(d2_val) and d1_vah < d2_val:
                    mig_flag = -1  # Strong downward value shift
                else:
                    mig_flag = 0   # Balanced / overlapping value
            cur_date = d
            day_start = i

        day_poc[i] = d1_poc
        day_vah[i] = d1_vah
        day_val[i] = d1_val
        prev2_vah[i] = d2_vah
        prev2_val[i] = d2_val
        va_migration[i] = mig_flag

    return day_poc, day_vah, day_val, prev2_vah, prev2_val, va_migration


def _rolling_frvp(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    weight: np.ndarray,
    window: int = 120,
    n_bins: int = 24,
    step: int = 4,
    shift_one: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Causal rolling Fixed-Range Volume Profile."""
    n = len(close)
    poc = np.full(n, np.nan, dtype=np.float64)
    vah = np.full(n, np.nan, dtype=np.float64)
    val = np.full(n, np.nan, dtype=np.float64)

    typical = (high + low + close) / 3.0
    last_poc = np.nan
    last_vah = np.nan
    last_val = np.nan

    start_i = window if shift_one else (window - 1)
    for i in range(start_i, n):
        if (i - start_i) % step == 0:
            s_idx = i - window if shift_one else (i - window + 1)
            e_idx = i if shift_one else (i + 1)
            last_poc, last_vah, last_val = _compute_va_slice(
                typical[s_idx:e_idx],
                high[s_idx:e_idx],
                low[s_idx:e_idx],
                close[s_idx:e_idx],
                weight[s_idx:e_idx],
                n_bins=n_bins,
            )

        poc[i] = last_poc
        vah[i] = last_vah
        val[i] = last_val

    return poc, vah, val


def _asian_session_levels(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Causal Asian Range (00:00–06:59 UTC): returns COMPLETED Asian High & Low from 07:00 UTC onward."""
    n = len(df)
    asia_hi = np.full(n, np.nan, dtype=np.float64)
    asia_lo = np.full(n, np.nan, dtype=np.float64)

    hours = df.index.hour.to_numpy()
    dates = df.index.date
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)

    cur_date = None
    day_hi = -np.inf
    day_lo = np.inf
    completed_hi = np.nan
    completed_lo = np.nan
    has_asia = False

    for i in range(n):
        d = dates[i]
        h = hours[i]
        if d != cur_date:
            cur_date = d
            day_hi = -np.inf
            day_lo = np.inf
            completed_hi = np.nan
            completed_lo = np.nan
            has_asia = False

        if h < 7:
            day_hi = max(day_hi, highs[i])
            day_lo = min(day_lo, lows[i])
            has_asia = True
        else:
            if has_asia and np.isnan(completed_hi):
                completed_hi = day_hi
                completed_lo = day_lo
            asia_hi[i] = completed_hi
            asia_lo[i] = completed_lo

    return asia_hi, asia_lo


def _prior_day_levels(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Causal Previous Day High (PDH) and Previous Day Low (PDL) for Core SMC liquidity."""
    n = len(df)
    pdh = np.full(n, np.nan, dtype=np.float64)
    pdl = np.full(n, np.nan, dtype=np.float64)

    dates = df.index.date
    highs = df["high"].to_numpy(dtype=np.float64)
    lows = df["low"].to_numpy(dtype=np.float64)

    cur_date = None
    cur_hi = -np.inf
    cur_lo = np.inf
    prev_hi = np.nan
    prev_lo = np.nan

    for i in range(n):
        d = dates[i]
        if d != cur_date:
            if cur_date is not None:
                prev_hi = cur_hi
                prev_lo = cur_lo
            cur_date = d
            cur_hi = highs[i]
            cur_lo = lows[i]
        else:
            cur_hi = max(cur_hi, highs[i])
            cur_lo = min(cur_lo, lows[i])
        pdh[i] = prev_hi
        pdl[i] = prev_lo

    return pdh, pdl


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute full causal 1H/15m + 4H + Pure SMC + Fixed Prior-Day FRVP + 5d FRVP + DST Session features.
    Zero look-ahead guaranteed across every column.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    feat = df.copy()
    o = feat["open"].to_numpy(dtype=np.float64)
    h = feat["high"].to_numpy(dtype=np.float64)
    l = feat["low"].to_numpy(dtype=np.float64)
    c = feat["close"].to_numpy(dtype=np.float64)
    v = feat["volume"].to_numpy(dtype=np.float64)

    # Moving Averages & Volatility
    ema13 = _ema(c, 13)
    ema34 = _ema(c, 34)
    ema55 = _ema(c, 55)
    ema200 = _ema(c, 200)
    feat["ema13"] = ema13
    feat["ema34"] = ema34
    feat["ema55"] = ema55
    feat["ema200"] = ema200

    tr = _true_range(h, l, c)
    atr14 = _rma(tr, 14)
    feat["tr"] = tr
    feat["atr14"] = atr14
    feat["atr_ma50"] = pd.Series(atr14).rolling(50, min_periods=10).mean().to_numpy(dtype=np.float64)
    feat["adx14"] = _adx(h, l, c, 14)
    feat["rsi14"] = _rsi(c, 14)

    # Playbook Strategy 3 Anti-Chop Filter: Normalized 55 EMA 10-bar slope in ATR units
    ema55_lag10 = pd.Series(ema55).shift(10).to_numpy(dtype=np.float64)
    ema55_slope_atr = np.zeros_like(ema55)
    np.divide(
        ema55 - ema55_lag10,
        atr14,
        out=ema55_slope_atr,
        where=np.isfinite(ema55_lag10) & np.isfinite(atr14) & (atr14 > 1e-12),
    )
    feat["ema55_slope_atr"] = ema55_slope_atr

    # Strictly CAUSAL Volume / Activity Ratio (20 MA baseline per Playbook)
    v_pos = pd.Series((v > 0).astype(np.float64))
    causal_real_mask = (v_pos.rolling(20, min_periods=1).mean().to_numpy() >= 0.50)

    v_clean = pd.Series(np.where(v > 0, v, np.nan)).ffill().fillna(1.0)
    v_ma20 = v_clean.rolling(20, min_periods=5).mean().to_numpy(dtype=np.float64)
    v_arr = v_clean.to_numpy(dtype=np.float64)
    real_vr = np.ones_like(v_arr)
    np.divide(v_arr, v_ma20, out=real_vr, where=np.isfinite(v_ma20) & (v_ma20 > 1e-12))

    tr_ma20 = pd.Series(tr).rolling(20, min_periods=5).mean().to_numpy(dtype=np.float64)
    proxy_vr = np.ones_like(tr)
    np.divide(tr, tr_ma20, out=proxy_vr, where=np.isfinite(tr_ma20) & (tr_ma20 > 1e-12))

    vol_ratio = np.where(causal_real_mask, real_vr, proxy_vr)
    frvp_weight = np.where(causal_real_mask, np.maximum(v_arr, 1e-9), np.maximum(tr, 1e-9))

    feat["vol_ratio"] = np.nan_to_num(vol_ratio, nan=1.0, posinf=3.0, neginf=0.0)
    feat["vol_mode_real"] = causal_real_mask.astype(np.int8)

    # Donchian Channels (strictly shifted by 1)
    feat["donchian_hi20"] = pd.Series(h).rolling(20, min_periods=20).max().shift(1).to_numpy()
    feat["donchian_lo20"] = pd.Series(l).rolling(20, min_periods=20).min().shift(1).to_numpy()
    feat["donchian_hi10"] = pd.Series(h).rolling(10, min_periods=10).max().shift(1).to_numpy()
    feat["donchian_lo10"] = pd.Series(l).rolling(10, min_periods=10).min().shift(1).to_numpy()

    # Pure Volatility Squeeze (Bollinger 20,2.0 vs Keltner 20,1.5 using SMA20 midline)
    sma20 = pd.Series(c).rolling(20, min_periods=20).mean().to_numpy()
    std20 = pd.Series(c).rolling(20, min_periods=20).std(ddof=0).to_numpy()
    bb_hi = sma20 + 2.0 * std20
    bb_lo = sma20 - 2.0 * std20
    kc_hi = sma20 + 1.5 * atr14
    kc_lo = sma20 - 1.5 * atr14
    feat["bb_hi"] = bb_hi
    feat["bb_lo"] = bb_lo
    feat["kc_hi"] = kc_hi
    feat["kc_lo"] = kc_lo
    feat["squeeze_on"] = ((bb_hi < kc_hi) & (bb_lo > kc_lo)).astype(np.int8)
    mid_dc = 0.5 * (
        pd.Series(h).rolling(20, min_periods=20).max().to_numpy()
        + pd.Series(l).rolling(20, min_periods=20).min().to_numpy()
    )
    feat["squeeze_mom"] = c - 0.5 * (mid_dc + sma20)

    # Causal HTF (4H) Resampling — Strictly CLOSED 4H bars only!
    htf = (
        feat[["open", "high", "low", "close"]]
        .resample("4h", label="right", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )
    if len(htf) >= 60:
        htf_c = htf["close"].to_numpy(dtype=np.float64)
        htf_h = htf["high"].to_numpy(dtype=np.float64)
        htf_l = htf["low"].to_numpy(dtype=np.float64)
        htf["htf_ema13"] = _ema(htf_c, 13)
        htf["htf_ema55"] = _ema(htf_c, 55)
        htf["htf_adx14"] = _adx(htf_h, htf_l, htf_c, 14)
        htf["htf_ema_bias"] = np.where(
            (htf["htf_ema13"] > htf["htf_ema55"]) & (htf["close"] > htf["htf_ema55"]),
            1,
            np.where(
                (htf["htf_ema13"] < htf["htf_ema55"]) & (htf["close"] < htf["htf_ema55"]),
                -1,
                0,
            ),
        )
        # Pure 4H Swing Structure bias (ZERO EMA! Strictly for Division 2 Core SMC!)
        h_sh, h_sl, h_psh, h_psl = _causal_swings(htf_h, htf_l, left=3, right=2)
        h_ext_hi = pd.Series(htf_h).rolling(20, min_periods=10).max().to_numpy()
        h_ext_lo = pd.Series(htf_l).rolling(20, min_periods=10).min().to_numpy()
        h_mid = 0.5 * (h_ext_hi + h_ext_lo)
        htf["htf_smc_bias"] = np.where(
            (np.isfinite(h_sh) & np.isfinite(h_psh) & (h_sh > h_psh))
            | (np.isfinite(h_sl) & np.isfinite(h_psl) & (h_sl > h_psl) & (htf_c > h_mid)),
            1,
            np.where(
                (np.isfinite(h_sl) & np.isfinite(h_psl) & (h_sl < h_psl))
                | (np.isfinite(h_sh) & np.isfinite(h_psh) & (h_sh < h_psh) & (htf_c < h_mid)),
                -1,
                0,
            ),
        )
        htf["htf_ext_hi"] = h_ext_hi
        htf["htf_ext_lo"] = h_ext_lo

        cols = ["htf_ema13", "htf_ema55", "htf_adx14", "htf_ema_bias", "htf_smc_bias", "htf_ext_hi", "htf_ext_lo"]
        htf_aligned = htf[cols].reindex(feat.index, method="ffill")
        feat["htf_ema13"] = htf_aligned["htf_ema13"].to_numpy(dtype=np.float64)
        feat["htf_ema55"] = htf_aligned["htf_ema55"].to_numpy(dtype=np.float64)
        feat["htf_adx14"] = htf_aligned["htf_adx14"].fillna(0.0).to_numpy(dtype=np.float64)
        feat["htf_ema_bias"] = htf_aligned["htf_ema_bias"].fillna(0).to_numpy(dtype=np.int8)
        feat["htf_smc_bias"] = htf_aligned["htf_smc_bias"].fillna(0).to_numpy(dtype=np.int8)
        feat["htf_ext_hi"] = htf_aligned["htf_ext_hi"].to_numpy(dtype=np.float64)
        feat["htf_ext_lo"] = htf_aligned["htf_ext_lo"].to_numpy(dtype=np.float64)
    else:
        feat["htf_ema13"] = feat["ema55"]
        feat["htf_ema55"] = feat["ema200"]
        feat["htf_adx14"] = feat["adx14"]
        feat["htf_ema_bias"] = np.where(feat["ema13"] > feat["ema55"], 1, -1).astype(np.int8)
        feat["htf_smc_bias"] = np.zeros(len(feat), dtype=np.int8)
        feat["htf_ext_hi"] = pd.Series(h).rolling(40, min_periods=10).max().to_numpy(dtype=np.float64)
        feat["htf_ext_lo"] = pd.Series(l).rolling(40, min_periods=10).min().to_numpy(dtype=np.float64)

    feat["htf_bias"] = feat["htf_ema_bias"]

    # Causal Swing Structure + PDH/PDL (Pure SMC / ICT)
    sh, sl, prev_sh, prev_sl = _causal_swings(h, l, left=5, right=3)
    feat["swing_hi"] = sh
    feat["swing_lo"] = sl
    feat["prev_swing_hi"] = prev_sh
    feat["prev_swing_lo"] = prev_sl

    pdh, pdl = _prior_day_levels(feat)
    feat["pdh"] = pdh
    feat["pdl"] = pdl

    # External 4H Swing Fib Position (STRICTLY for Playbook Strategy 1 SMC only!)
    ext_hi = feat["htf_ext_hi"].to_numpy(dtype=np.float64)
    ext_lo = feat["htf_ext_lo"].to_numpy(dtype=np.float64)
    ext_rng = ext_hi - ext_lo
    range_pos = np.full(len(c), np.nan, dtype=np.float64)
    np.divide(c - ext_lo, ext_rng, out=range_pos, where=np.isfinite(ext_rng) & (ext_rng > 1e-12))
    feat["ext_hi"] = ext_hi
    feat["ext_lo"] = ext_lo
    feat["range_pos"] = range_pos

    # Causal 1H Fair Value Gaps (FVG)
    fvg_bull_hi = np.full(len(c), np.nan)
    fvg_bull_lo = np.full(len(c), np.nan)
    fvg_bear_hi = np.full(len(c), np.nan)
    fvg_bear_lo = np.full(len(c), np.nan)

    if len(c) >= 3:
        body_prev = np.abs(c[1:-1] - o[1:-1])
        atr_prev = atr14[1:-1]
        is_bull_fvg = (l[2:] > h[:-2]) & (c[1:-1] > o[1:-1]) & (body_prev > 0.6 * atr_prev)
        is_bear_fvg = (h[2:] < l[:-2]) & (c[1:-1] < o[1:-1]) & (body_prev > 0.6 * atr_prev)

        fvg_bull_hi[2:] = np.where(is_bull_fvg, l[2:], np.nan)
        fvg_bull_lo[2:] = np.where(is_bull_fvg, h[:-2], np.nan)
        fvg_bear_hi[2:] = np.where(is_bear_fvg, l[:-2], np.nan)
        fvg_bear_lo[2:] = np.where(is_bear_fvg, h[2:], np.nan)

    feat["fvg_bull_hi"] = pd.Series(fvg_bull_hi).ffill(limit=16).to_numpy()
    feat["fvg_bull_lo"] = pd.Series(fvg_bull_lo).ffill(limit=16).to_numpy()
    feat["fvg_bear_hi"] = pd.Series(fvg_bear_hi).ffill(limit=16).to_numpy()
    feat["fvg_bear_lo"] = pd.Series(fvg_bear_lo).ffill(limit=16).to_numpy()

    # NEW v2.1: Causal Fixed Prior-Day UTC FRVP (00:00-23:59 UTC locked horizontally!)
    day_poc, day_vah, day_val, prev2_vah, prev2_val, va_mig = _fixed_prior_day_frvp(feat, frvp_weight, n_bins=24)
    feat["day_frvp_poc"] = day_poc
    feat["day_frvp_vah"] = day_vah
    feat["day_frvp_val"] = day_val
    feat["prev2_day_vah"] = prev2_vah
    feat["prev2_day_val"] = prev2_val
    feat["day_va_migration"] = va_mig

    # Rolling 24-Bar FRVP (legacy baseline for comparison + 5d FRVP migration)
    poc24, vah24, val24 = _rolling_frvp(h, l, c, frvp_weight, window=24, n_bins=20, step=1, shift_one=True)
    feat["frvp24_poc"] = poc24
    feat["frvp24_vah"] = vah24
    feat["frvp24_val"] = val24

    # Rolling 5-Day (120-bar) FRVP (for Swing FRVP Contenders)
    poc5d, vah5d, val5d = _rolling_frvp(h, l, c, frvp_weight, window=120, n_bins=24, step=4, shift_one=True)
    feat["frvp_poc"] = poc5d
    feat["frvp_vah"] = vah5d
    feat["frvp_val"] = val5d

    # Causal Asian Range (00:00–06:59 UTC)
    asia_hi, asia_lo = _asian_session_levels(feat)
    feat["asia_hi"] = asia_hi
    feat["asia_lo"] = asia_lo

    # DST-Aware Session Timestamps (UTC, America/New_York, Europe/London)
    feat["hour_utc"] = feat.index.hour.to_numpy(dtype=np.int8)
    ny_idx = feat.index.tz_convert("America/New_York")
    ldn_idx = feat.index.tz_convert("Europe/London")
    ny_hr = ny_idx.hour.to_numpy(dtype=np.int8)
    ldn_hr = ldn_idx.hour.to_numpy(dtype=np.int8)
    feat["hour_ny"] = ny_hr
    feat["hour_ldn"] = ldn_hr

    # Playbook London + NY Liquidity Window: 8:00 AM London -> 1:30 PM NY (NY hour <= 13)
    feat["is_ldn_ny"] = ((ldn_hr >= 8) & (ny_hr <= 13)).astype(np.int8)
    # Playbook NY Rollover Blackout: 4:45 PM - 6:05 PM NY (1H bars starting at 16:00 or 17:00 NY)
    feat["is_ny_rollover"] = np.isin(ny_hr, [16, 17]).astype(np.int8)

    return feat
