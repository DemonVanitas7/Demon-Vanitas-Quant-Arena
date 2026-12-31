"""
Institutional 1H/15m Backtest & Dual-Goal Portfolio Analytics Engine (v2.1 — Limit-Retest + Finals)
NON-NEGOTIABLE PLAYBOOK GUARDRAILS ENFORCED:
 - Option A Compounding: $10,000 starting equity compounding at uniform 0.5% risk ($50 initial)
 - Side-by-Side $10,000 Monthly Reset Prop-Payout Model (gross & 80% net USD/month)
 - Causal Limit-Retest Execution (v2.1): places limit order at VAH/VAL for up to `limit_expiry_bars`;
   cancels if price runs away >= 1.0R without tagging limit, if session ends, or if stop is gapped;
   evaluates same-bar SL pessimistically first on fill bar!
 - GBP/JPY Hard Risk Cap: NEVER > 0.50% even in 1.0% Post-Lock A+ Stress Mode
 - DST-Aware NY Rollover Blackout: 4:45 PM – 6:05 PM America/New_York
 - Anti-Chase <= 0.30R | Spread <= 12% of SL | Hard +1.5R Trailing Floor
 - Max 2 Simultaneous Trades | Zero Correlated Cluster Stacking (until +1.5R unlock)
 - Daily Hard Stop (-1.0% = 2 losses) & Weekly Pause Circuit Breaker (-2.5%)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import arena_config as cfg
from strategies import StrategyMeta


@dataclass
class TradeRecord:
    strategy: str
    division: str
    pair: str
    side: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    unlock_time: Optional[pd.Timestamp]
    entry_price: float
    exit_price: float
    sl_dist: float
    gross_r: float
    friction_r: float
    net_r: float
    bars_held: int
    exit_reason: str


def _pair_friction_rate(pair: str) -> Tuple[float, float]:
    info = cfg.PAIR_FRICTION_BPS.get(pair, {"spread_bps": 2.0, "slippage_bps": 0.5})
    return info["spread_bps"] * 1e-4, info["slippage_bps"] * 1e-4


def simulate_pair_strategy(
    pair: str,
    feat: pd.DataFrame,
    strat: StrategyMeta,
    benchmark_start: str = cfg.BENCHMARK_START_DATE,
    benchmark_end: str = cfg.BENCHMARK_END_DATE,
    max_hold_bars: int = cfg.MAX_HOLD_BARS,
) -> List[TradeRecord]:
    """Simulate a single Playbook-compliant strategy on a single pair's OHLCV feature dataframe."""
    if feat is None or len(feat) < 220:
        return []
    if strat.allowed_pairs is not None and pair not in strat.allowed_pairs:
        return []

    sigs = strat.fn(feat)
    sides = sigs["side"]
    sl_dists = sigs["sl_dist"]
    limit_pxs = sigs.get("limit_px", np.full(len(feat), np.nan, dtype=np.float64))
    stop_pxs = sigs.get("stop_px", np.full(len(feat), np.nan, dtype=np.float64))

    idx = feat.index
    o = feat["open"].to_numpy(dtype=np.float64)
    h = feat["high"].to_numpy(dtype=np.float64)
    l = feat["low"].to_numpy(dtype=np.float64)
    c = feat["close"].to_numpy(dtype=np.float64)
    ema13 = feat["ema13"].to_numpy(dtype=np.float64)
    atr = feat["atr14"].to_numpy(dtype=np.float64)
    is_rollover = feat["is_ny_rollover"].to_numpy(dtype=np.int8)
    is_ldn_ny = feat["is_ldn_ny"].to_numpy(dtype=np.int8)

    spread_rate, slip_rate = _pair_friction_rate(pair)
    b_start = pd.to_datetime(benchmark_start, utc=True)
    b_end = pd.to_datetime(benchmark_end, utc=True) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)

    trades: List[TradeRecord] = []
    n = len(feat)
    i = 205

    while i < n - 2:
        side = int(sides[i])
        if side == 0:
            i += 1
            continue

        bar_atr = atr[i]
        raw_sl = float(sl_dists[i])
        if not np.isfinite(bar_atr) or bar_atr <= 0 or not np.isfinite(raw_sl) or raw_sl <= 0:
            i += 1
            continue

        # ------------------------------------------------------------------
        # ENTRY RESOLUTION: CAUSAL LIMIT-RETEST vs NEXT-BAR OPEN
        # ------------------------------------------------------------------
        if strat.entry_mode == "limit_retest":
            lim = float(limit_pxs[i])
            stp = float(stop_pxs[i])
            if not np.isfinite(lim) or not np.isfinite(stp):
                i += 1
                continue
            sl_dist = abs(lim - stp)
            if strat.min_sl_price is not None and sl_dist < strat.min_sl_price:
                i += 1
                continue
            if strat.max_sl_price is not None and sl_dist > strat.max_sl_price:
                i += 1
                continue

            # Spread <= 12% of SL check before arming limit
            spread_px = lim * spread_rate
            if (spread_px / sl_dist) > cfg.MAX_SPREAD_TO_SL_RATIO:
                i += 1
                continue

            # Scan next `limit_expiry_bars` bars strictly causally for a limit fill
            filled_idx: Optional[int] = None
            max_wait = min(n - 2, i + max(1, strat.limit_expiry_bars))
            for k in range(i + 1, max_wait + 1):
                if idx[k] < b_start or idx[k] > b_end:
                    break
                if int(is_rollover[k]) == 1:
                    break
                if strat.require_ldn_ny and int(is_ldn_ny[k]) == 0:
                    break
                if side == 1:
                    # Cancel if bar gaps straight through stop
                    if o[k] <= stp:
                        break
                    # Limit tagged if low touches limit price
                    if l[k] <= lim:
                        filled_idx = k
                        break
                    # Cancel if price ran away >= +1.0R without tagging our limit
                    if h[k] >= lim + sl_dist:
                        break
                else:
                    if o[k] >= stp:
                        break
                    if h[k] >= lim:
                        filled_idx = k
                        break
                    if l[k] <= lim - sl_dist:
                        break

            if filled_idx is None:
                i += 1
                continue

            entry_idx = filled_idx
            entry_ts = idx[entry_idx]
            entry_px = lim
            stop_px = stp
            one_way_cost_px = entry_px * (0.5 * spread_rate + slip_rate)
            round_trip_cost_px = 2.0 * one_way_cost_px
            friction_r = round_trip_cost_px / sl_dist

        else:
            entry_idx = i + 1
            entry_ts = idx[entry_idx]
            if entry_ts < b_start:
                i += 1
                continue
            if entry_ts > b_end:
                break

            # Guardrail 1: DST-Aware NY Rollover Spread Blackout (4:45–6:05 PM NY)
            if int(is_rollover[entry_idx]) == 1:
                i += 1
                continue

            # Guardrail 2: Strategy-specific London/NY requirement
            if strat.require_ldn_ny and int(is_ldn_ny[entry_idx]) == 0:
                i += 1
                continue

            raw_open = o[entry_idx]
            sig_close = c[i]
            if not np.isfinite(raw_open) or raw_open <= 0:
                i += 1
                continue

            # Guardrail 3: SL Bounds
            if strat.max_sl_price is not None:
                if raw_sl <= 0 or raw_sl > strat.max_sl_price:
                    i += 1
                    continue
                if strat.min_sl_price is not None and raw_sl < strat.min_sl_price:
                    i += 1
                    continue
                sl_dist = float(raw_sl)
            else:
                min_sl = cfg.MIN_SL_ATR_MULT * bar_atr
                max_sl = cfg.MAX_SL_ATR_MULT * bar_atr
                sl_dist = float(np.clip(raw_sl, min_sl, max_sl))

            # Guardrail 4: Anti-Chase <= 0.30R
            chase_move = (raw_open - sig_close) if side == 1 else (sig_close - raw_open)
            if (chase_move / sl_dist) > cfg.MAX_CHASE_R:
                i += 1
                continue

            # Guardrail 5: Spread <= 12% of SL distance
            spread_px = raw_open * spread_rate
            if (spread_px / sl_dist) > cfg.MAX_SPREAD_TO_SL_RATIO:
                i += 1
                continue

            one_way_cost_px = raw_open * (0.5 * spread_rate + slip_rate)
            round_trip_cost_px = 2.0 * one_way_cost_px
            friction_r = round_trip_cost_px / sl_dist
            entry_px = raw_open
            stop_px = entry_px - sl_dist if side == 1 else entry_px + sl_dist

        tp_px = entry_px + strat.tp_r * sl_dist if side == 1 else entry_px - strat.tp_r * sl_dist
        partial_px = entry_px + cfg.PARTIAL_BANK_R * sl_dist if side == 1 else entry_px - cfg.PARTIAL_BANK_R * sl_dist
        unlock_px = entry_px + cfg.TRAILING_UNLOCK_R * sl_dist if side == 1 else entry_px - cfg.TRAILING_UNLOCK_R * sl_dist

        rem_weight = 1.0
        realized_gross_r = 0.0
        partial_taken = False
        be_armed = False
        unlock_ts: Optional[pd.Timestamp] = None
        peak_px = entry_px
        exit_idx = entry_idx
        exit_px = entry_px
        exit_reason = "time_exit"

        max_j = min(n - 1, entry_idx + max_hold_bars)
        for j in range(entry_idx, max_j + 1):
            bh = h[j]
            bl = l[j]
            bc = c[j]
            j_atr = atr[j] if np.isfinite(atr[j]) and atr[j] > 0 else bar_atr

            if side == 1:
                # 1) Pessimistic SL check FIRST (even on fill bar for limit orders!)
                if bl <= stop_px:
                    exit_px = stop_px
                    realized_gross_r += rem_weight * ((exit_px - entry_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "trail_stop" if (partial_taken or be_armed) else "stop_loss"
                    rem_weight = 0.0
                    break

                # For limit fill bar j == entry_idx, do NOT claim same-bar TP without knowing intrabar path
                can_take_tp = not (strat.entry_mode == "limit_retest" and j == entry_idx)

                if can_take_tp and unlock_ts is None and bh >= unlock_px:
                    unlock_ts = idx[j]

                if can_take_tp and strat.exit_mode == "dual_50_2r_trail" and not partial_taken and bh >= partial_px:
                    realized_gross_r += 0.50 * cfg.PARTIAL_BANK_R
                    rem_weight = 0.50
                    partial_taken = True
                    be_armed = True
                    stop_px = max(stop_px, entry_px + round_trip_cost_px)

                if can_take_tp and bh >= tp_px:
                    exit_px = tp_px
                    realized_gross_r += rem_weight * ((exit_px - entry_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "take_profit"
                    rem_weight = 0.0
                    break

                if can_take_tp and strat.exit_mode == "open_sky_ema13_trail" and peak_px >= partial_px and bc < ema13[j]:
                    exit_px = bc
                    realized_gross_r += rem_weight * ((exit_px - entry_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "ema13_trail_exit"
                    rem_weight = 0.0
                    break

                if can_take_tp:
                    peak_px = max(peak_px, bh)
                    if strat.exit_mode in ("open_sky_trail", "open_sky_ema13_trail"):
                        if not be_armed and peak_px >= unlock_px:
                            be_armed = True
                            stop_px = max(stop_px, entry_px + round_trip_cost_px)
                        if be_armed and strat.exit_mode == "open_sky_trail":
                            stop_px = max(stop_px, peak_px - strat.trail_atr_mult * j_atr)
                    elif strat.exit_mode == "dual_50_2r_trail" and partial_taken:
                        stop_px = max(stop_px, peak_px - strat.trail_atr_mult * j_atr)

            else:  # Short (-1)
                if bh >= stop_px:
                    exit_px = stop_px
                    realized_gross_r += rem_weight * ((entry_px - exit_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "trail_stop" if (partial_taken or be_armed) else "stop_loss"
                    rem_weight = 0.0
                    break

                can_take_tp = not (strat.entry_mode == "limit_retest" and j == entry_idx)

                if can_take_tp and unlock_ts is None and bl <= unlock_px:
                    unlock_ts = idx[j]

                if can_take_tp and strat.exit_mode == "dual_50_2r_trail" and not partial_taken and bl <= partial_px:
                    realized_gross_r += 0.50 * cfg.PARTIAL_BANK_R
                    rem_weight = 0.50
                    partial_taken = True
                    be_armed = True
                    stop_px = min(stop_px, entry_px - round_trip_cost_px)

                if can_take_tp and bl <= tp_px:
                    exit_px = tp_px
                    realized_gross_r += rem_weight * ((entry_px - exit_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "take_profit"
                    rem_weight = 0.0
                    break

                if can_take_tp and strat.exit_mode == "open_sky_ema13_trail" and peak_px <= partial_px and bc > ema13[j]:
                    exit_px = bc
                    realized_gross_r += rem_weight * ((entry_px - exit_px) / sl_dist)
                    exit_idx = j
                    exit_reason = "ema13_trail_exit"
                    rem_weight = 0.0
                    break

                if can_take_tp:
                    peak_px = min(peak_px, bl)
                    if strat.exit_mode in ("open_sky_trail", "open_sky_ema13_trail"):
                        if not be_armed and peak_px <= unlock_px:
                            be_armed = True
                            stop_px = min(stop_px, entry_px - round_trip_cost_px)
                        if be_armed and strat.exit_mode == "open_sky_trail":
                            stop_px = min(stop_px, peak_px + strat.trail_atr_mult * j_atr)
                    elif strat.exit_mode == "dual_50_2r_trail" and partial_taken:
                        stop_px = min(stop_px, peak_px + strat.trail_atr_mult * j_atr)

        if rem_weight > 0.0:
            exit_idx = max_j
            exit_px = c[exit_idx]
            move_r = ((exit_px - entry_px) / sl_dist) if side == 1 else ((entry_px - exit_px) / sl_dist)
            realized_gross_r += rem_weight * move_r
            exit_reason = "time_exit"

        net_r = realized_gross_r - friction_r
        trades.append(
            TradeRecord(
                strategy=strat.name,
                division=strat.division,
                pair=pair,
                side=side,
                entry_time=entry_ts,
                exit_time=idx[exit_idx],
                unlock_time=unlock_ts,
                entry_price=float(entry_px),
                exit_price=float(exit_px),
                sl_dist=float(sl_dist),
                gross_r=float(realized_gross_r),
                friction_r=float(friction_r),
                net_r=float(net_r),
                bars_held=int(exit_idx - entry_idx + 1),
                exit_reason=exit_reason,
            )
        )

        i = exit_idx + 1

    return trades


def apply_playbook_portfolio_guardrails(
    trades: List[TradeRecord],
    risk_pct: float = cfg.RISK_PER_TRADE,
    max_concurrent: int = cfg.MAX_CONCURRENT_PORTFOLIO_TRADES,
) -> Tuple[List[TradeRecord], Dict[str, int]]:
    """
    Strictly enforces Playbook Portfolio Guardrails in chronological order:
    1. Max 2 Simultaneous Trades (never 3!)
    2. Zero Correlated Cluster Stacking (USD/GBP/JPY/CRYPTO/METALS) unless open trade
       is already risk-free unlocked past +1.5R (`unlock_time <= new.entry_time`).
    3. Zero Duplicate Same-Pair Concurrent Trades (even if two pure strategies signal same pair).
    4. Daily Hard Stop (-1.0% = 2 full losses) & Weekly Pause Circuit Breaker (-2.5%).
    """
    stats = {"blocked_max2": 0, "blocked_correlation": 0, "blocked_circuit_breaker": 0}
    if not trades:
        return [], stats

    ordered = sorted(trades, key=lambda t: (t.entry_time, t.pair, t.strategy))
    active: List[TradeRecord] = []
    accepted: List[TradeRecord] = []

    daily_r_loss: Dict[str, float] = {}
    weekly_r_loss: Dict[Tuple[int, int], float] = {}
    settled_ids: set[int] = set()

    max_daily_loss_r = cfg.DAILY_HARD_STOP_PCT / max(risk_pct * 100.0, 1e-6)
    max_weekly_loss_r = cfg.WEEKLY_PAUSE_STOP_PCT / max(risk_pct * 100.0, 1e-6)

    for tr in ordered:
        still_active: List[TradeRecord] = []
        for act in active:
            if act.exit_time <= tr.entry_time:
                aid = id(act)
                if aid not in settled_ids:
                    settled_ids.add(aid)
                    d_key = act.exit_time.strftime("%Y-%m-%d")
                    iso = act.exit_time.isocalendar()
                    w_key = (int(iso.year), int(iso.week))
                    daily_r_loss[d_key] = daily_r_loss.get(d_key, 0.0) + act.net_r
                    weekly_r_loss[w_key] = weekly_r_loss.get(w_key, 0.0) + act.net_r
            else:
                still_active.append(act)
        active = still_active

        cur_day = tr.entry_time.strftime("%Y-%m-%d")
        cur_iso = tr.entry_time.isocalendar()
        cur_wk = (int(cur_iso.year), int(cur_iso.week))
        if daily_r_loss.get(cur_day, 0.0) <= -max_daily_loss_r or weekly_r_loss.get(cur_wk, 0.0) <= -max_weekly_loss_r:
            stats["blocked_circuit_breaker"] += 1
            continue

        if len(active) >= max_concurrent:
            stats["blocked_max2"] += 1
            continue

        new_clusters = cfg.PAIR_CLUSTERS.get(tr.pair, {tr.pair})
        corr_conflict = False
        for act in active:
            # Never stack two simultaneous open positions on the exact same pair
            if act.pair == tr.pair:
                corr_conflict = True
                break
            act_unlocked = (act.unlock_time is not None) and (act.unlock_time <= tr.entry_time)
            if not act_unlocked:
                act_clusters = cfg.PAIR_CLUSTERS.get(act.pair, {act.pair})
                if new_clusters & act_clusters:
                    corr_conflict = True
                    break

        if corr_conflict:
            stats["blocked_correlation"] += 1
            continue

        accepted.append(tr)
        active.append(tr)

    return accepted, stats


def evaluate_trade_set(
    trades: List[TradeRecord],
    risk_pct: float = cfg.RISK_PER_TRADE,
    starting_equity: float = cfg.STARTING_EQUITY,
    min_trades_gate: int = cfg.MIN_TOTAL_TRADES,
) -> Dict:
    """Compute complete Option A + Playbook Dual-Goal metrics."""
    if not trades:
        return _empty_metrics(risk_pct)

    ordered = sorted(trades, key=lambda t: (t.exit_time, t.entry_time))
    net_rs = np.array([t.net_r for t in ordered], dtype=np.float64)
    n_trades = len(ordered)

    equity = starting_equity
    peak = starting_equity
    max_dd_pct = 0.0
    daily_pnl: Dict[str, float] = {}
    daily_start_eq: Dict[str, float] = {}

    monthly_returns: Dict[str, float] = {}
    month_start_eq: Dict[str, float] = {}

    stress_eq = starting_equity
    stress_peak = starting_equity
    stress_max_dd = 0.0

    prop_monthly_usd: Dict[str, float] = {}
    prop_month_eq = starting_equity
    cur_prop_mon: Optional[str] = None

    for tr in ordered:
        day_key = tr.exit_time.strftime("%Y-%m-%d")
        mon_key = tr.exit_time.strftime("%Y-%m")

        eff_risk = min(risk_pct, cfg.GBPJPY_MAX_RISK_PCT) if tr.pair == "GBP/JPY" else risk_pct
        eff_stress_risk = (
            min(cfg.STRESS_RISK_PER_TRADE, cfg.GBPJPY_MAX_RISK_PCT)
            if tr.pair == "GBP/JPY"
            else cfg.STRESS_RISK_PER_TRADE
        )

        if day_key not in daily_start_eq:
            daily_start_eq[day_key] = equity
            daily_pnl[day_key] = 0.0
        if mon_key not in month_start_eq:
            month_start_eq[mon_key] = equity

        pnl = equity * eff_risk * tr.net_r
        equity = max(1.0, equity + pnl)
        daily_pnl[day_key] += pnl
        peak = max(peak, equity)
        dd_pct = 100.0 * (peak - equity) / peak if peak > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd_pct)
        monthly_returns[mon_key] = 100.0 * (equity - month_start_eq[mon_key]) / month_start_eq[mon_key]

        stress_pnl = stress_eq * eff_stress_risk * tr.net_r
        stress_eq = max(1.0, stress_eq + stress_pnl)
        stress_peak = max(stress_peak, stress_eq)
        s_dd = 100.0 * (stress_peak - stress_eq) / stress_peak if stress_peak > 0 else 0.0
        stress_max_dd = max(stress_max_dd, s_dd)

        if cur_prop_mon != mon_key:
            if cur_prop_mon is not None and prop_month_eq > starting_equity:
                prop_month_eq = starting_equity
            cur_prop_mon = mon_key
            prop_monthly_usd.setdefault(mon_key, 0.0)
        prop_risk_usd = min(prop_month_eq * eff_risk, starting_equity * eff_risk)
        p_usd = prop_risk_usd * tr.net_r
        prop_month_eq = max(1.0, prop_month_eq + p_usd)
        prop_monthly_usd[mon_key] += p_usd

    max_daily_dd_pct = 0.0
    for d_key, d_pnl in daily_pnl.items():
        if d_pnl < 0 and daily_start_eq[d_key] > 0:
            max_daily_dd_pct = max(max_daily_dd_pct, 100.0 * (-d_pnl) / daily_start_eq[d_key])

    first_month = ordered[0].entry_time.tz_convert("UTC").tz_localize(None).to_period("M")
    last_month = ordered[-1].exit_time.tz_convert("UTC").tz_localize(None).to_period("M")
    all_periods = pd.period_range(first_month, last_month, freq="M")
    n_months = max(1, len(all_periods))

    full_monthly_map: Dict[str, float] = {}
    prop_payout_series: List[float] = []
    for p in all_periods:
        mk = str(p)
        full_monthly_map[mk] = round(float(monthly_returns.get(mk, 0.0)), 3)
        prop_payout_series.append(float(prop_monthly_usd.get(mk, 0.0)))

    mon_vals = np.array(list(full_monthly_map.values()), dtype=np.float64)
    total_return_pct = 100.0 * (equity / starting_equity - 1.0)
    cmgr_pct = 100.0 * ((equity / starting_equity) ** (1.0 / n_months) - 1.0)
    stress_cmgr_pct = 100.0 * ((stress_eq / starting_equity) ** (1.0 / n_months) - 1.0)

    avg_prop_gross_usd = float(np.mean(prop_payout_series))
    avg_prop_net80_usd = float(np.mean([max(0.0, x) * cfg.PROP_PAYOUT_SPLIT for x in prop_payout_series]))

    mean_monthly_pct = float(np.mean(mon_vals))
    median_monthly_pct = float(np.median(mon_vals))
    std_monthly_pct = float(np.std(mon_vals, ddof=1)) if len(mon_vals) > 1 else 0.0
    pos_months_pct = 100.0 * float(np.mean(mon_vals > 0))
    best_month_pct = float(np.max(mon_vals))
    worst_month_pct = float(np.min(mon_vals))

    yearly_r: Dict[int, float] = {}
    for tr in ordered:
        yr = int(tr.exit_time.year)
        yearly_r[yr] = yearly_r.get(yr, 0.0) + tr.net_r
    pos_years = sum(1 for v in yearly_r.values() if v > 0)
    total_years = max(1, len(yearly_r))

    wins = net_rs[net_rs > 0]
    losses = net_rs[net_rs <= 0]
    win_rate_pct = 100.0 * (len(wins) / n_trades)
    avg_win_r = float(np.mean(wins)) if len(wins) > 0 else 0.0
    avg_loss_r = float(np.abs(np.mean(losses))) if len(losses) > 0 else 0.0
    expectancy_r = float(np.mean(net_rs))
    total_net_r = float(np.sum(net_rs))

    gross_profit_r = float(np.sum(wins)) if len(wins) > 0 else 0.0
    gross_loss_r = float(np.abs(np.sum(losses))) if len(losses) > 0 else 0.0
    profit_factor = (
        gross_profit_r / gross_loss_r
        if gross_loss_r > 1e-9
        else (99.99 if gross_profit_r > 0 else 0.0)
    )
    payoff_ratio = avg_win_r / avg_loss_r if avg_loss_r > 1e-9 else (99.99 if avg_win_r > 0 else 0.0)

    std_r = float(np.std(net_rs, ddof=1)) if n_trades > 1 else 0.0
    sqn = (expectancy_r / std_r) * np.sqrt(min(n_trades, 100)) if std_r > 1e-9 else 0.0

    trades_per_month = n_trades / n_months
    expectunity_r_per_month = expectancy_r * trades_per_month

    max_consec_losses = 0
    cur_streak = 0
    for r in net_rs:
        if r <= 0:
            cur_streak += 1
            max_consec_losses = max(max_consec_losses, cur_streak)
        else:
            cur_streak = 0

    sharpe = (mean_monthly_pct / std_monthly_pct) * np.sqrt(12.0) if std_monthly_pct > 1e-9 else 0.0
    cagr_pct = 100.0 * ((equity / starting_equity) ** (12.0 / n_months) - 1.0)
    calmar = cagr_pct / max_dd_pct if max_dd_pct > 1e-9 else (99.99 if cagr_pct > 0 else 0.0)

    is_cut = pd.to_datetime(cfg.IS_END_DATE, utc=True) + pd.Timedelta(days=1)
    is_rs = [t.net_r for t in ordered if t.exit_time < is_cut]
    oos_rs = [t.net_r for t in ordered if t.exit_time >= is_cut]
    is_exp_r = float(np.mean(is_rs)) if is_rs else 0.0
    oos_exp_r = float(np.mean(oos_rs)) if oos_rs else 0.0

    qualified = n_trades >= min_trades_gate
    prop_safe = (max_dd_pct <= cfg.MAX_PROP_TOTAL_DD_PCT) and (max_daily_dd_pct <= cfg.MAX_PROP_DAILY_DD_PCT)

    s_pf = min(30.0, max(0.0, (profit_factor - 1.0) * 25.0))
    s_dd = max(0.0, 25.0 * (1.0 - (max_dd_pct / 15.0)))
    s_yr = 25.0 * (pos_years / total_years)
    s_cal = min(20.0, max(0.0, calmar * 4.0))
    arena_score = round(s_pf + s_dd + s_yr + s_cal, 2)
    if not qualified:
        arena_score = round(arena_score * 0.65, 2)

    return {
        "trades": int(n_trades),
        "months": int(n_months),
        "trades_per_month": round(trades_per_month, 2),
        "qualified": bool(qualified),
        "prop_safe": bool(prop_safe),
        "cmgr_pct": round(cmgr_pct, 3),
        "mean_monthly_pct": round(mean_monthly_pct, 3),
        "median_monthly_pct": round(median_monthly_pct, 3),
        "prop_10k_gross_usd_mo": round(avg_prop_gross_usd, 2),
        "prop_10k_net80_usd_mo": round(avg_prop_net80_usd, 2),
        "ending_equity_10k": round(equity, 2),
        "pos_months_pct": round(pos_months_pct, 1),
        "best_month_pct": round(best_month_pct, 2),
        "worst_month_pct": round(worst_month_pct, 2),
        "total_return_pct": round(total_return_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "stress_1pct_cmgr_pct": round(stress_cmgr_pct, 3),
        "stress_1pct_max_dd_pct": round(stress_max_dd, 2),
        "monthly_matrix": full_monthly_map,
        "expectancy_r": round(expectancy_r, 4),
        "expectunity_r_month": round(expectunity_r_per_month, 3),
        "total_net_r": round(total_net_r, 2),
        "win_rate_pct": round(win_rate_pct, 2),
        "avg_win_r": round(avg_win_r, 3),
        "avg_loss_r": round(avg_loss_r, 3),
        "payoff_ratio": round(payoff_ratio, 2),
        "profit_factor": round(profit_factor, 3),
        "sqn": round(sqn, 2),
        "is_expectancy_r": round(is_exp_r, 4),
        "oos_expectancy_r": round(oos_exp_r, 4),
        "max_dd_pct": round(max_dd_pct, 2),
        "max_daily_dd_pct": round(max_daily_dd_pct, 2),
        "max_consec_losses": int(max_consec_losses),
        "sharpe": round(sharpe, 2),
        "calmar": round(calmar, 2),
        "positive_years": f"{pos_years}/{total_years}",
        "yearly_r": {str(k): round(v, 2) for k, v in sorted(yearly_r.items())},
        "arena_score": arena_score,
        "risk_pct_used": risk_pct,
    }


def _empty_metrics(risk_pct: float) -> Dict:
    return {
        "trades": 0,
        "months": 0,
        "trades_per_month": 0.0,
        "qualified": False,
        "prop_safe": True,
        "cmgr_pct": 0.0,
        "mean_monthly_pct": 0.0,
        "median_monthly_pct": 0.0,
        "prop_10k_gross_usd_mo": 0.0,
        "prop_10k_net80_usd_mo": 0.0,
        "ending_equity_10k": cfg.STARTING_EQUITY,
        "pos_months_pct": 0.0,
        "best_month_pct": 0.0,
        "worst_month_pct": 0.0,
        "total_return_pct": 0.0,
        "cagr_pct": 0.0,
        "stress_1pct_cmgr_pct": 0.0,
        "stress_1pct_max_dd_pct": 0.0,
        "monthly_matrix": {},
        "expectancy_r": 0.0,
        "expectunity_r_month": 0.0,
        "total_net_r": 0.0,
        "win_rate_pct": 0.0,
        "avg_win_r": 0.0,
        "avg_loss_r": 0.0,
        "payoff_ratio": 0.0,
        "profit_factor": 0.0,
        "sqn": 0.0,
        "is_expectancy_r": 0.0,
        "oos_expectancy_r": 0.0,
        "max_dd_pct": 0.0,
        "max_daily_dd_pct": 0.0,
        "max_consec_losses": 0,
        "sharpe": 0.0,
        "calmar": 0.0,
        "positive_years": "0/0",
        "yearly_r": {},
        "arena_score": 0.0,
        "risk_pct_used": risk_pct,
    }
