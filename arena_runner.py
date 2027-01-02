"""
Demon-Vanitas Legendary Quant Arena (v2.2 — Round 3 Grand Finals + 15m Gold FRVP Fix + The5ers Monte Carlo INR)
Main Orchestrator
Modes:
  - offline_cached (DEFAULT): 0 Twelve Data credits, <60s runtime using cached 1H Parquet (348,960 bars)
  - gold_15m_lab_offline:     0 Twelve Data credits, <15s runtime using cached 15min Gold Parquet (60,000 bars)
  - gold_15m_lab:             Syncs/fetches 15min XAU/USD data + runs 4-way v2.2 Gold FRVP Ablation Lab
  - full_arena:               Sync newest 1H bars + run full 1H Arena + Round 2 & Round 3 Grand Finals
  - fetch_only:               Warms 1H Parquet cache only
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Dict, List, Set, Tuple

import arena_config as cfg
from backtest_engine import (
    TradeRecord,
    apply_playbook_portfolio_guardrails,
    evaluate_trade_set,
    simulate_pair_strategy,
)
from data_cache import load_universe
from indicators import compute_features
from reporting import compile_reports, send_telegram_report
from strategies import GOLD_15M_LAB_STRATEGIES, get_finals_aux_strategies, get_strategies


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Demon-Vanitas Legendary Quant Arena v2.2")
    parser.add_argument(
        "--division",
        default=os.getenv("ARENA_DIVISION", "all"),
        choices=["all", "finals", "div1", "div2", "div3"],
        help="Division to run (all = 13 contenders + 8 Finals | finals = Round 2+3 Finals + Gold FRVP)",
    )
    parser.add_argument(
        "--mode",
        default=os.getenv("ARENA_MODE", "offline_cached"),
        choices=["offline_cached", "gold_15m_lab_offline", "full_arena", "gold_15m_lab", "fetch_only"],
        help="Execution mode (default: offline_cached = 0 API credits, <60s)",
    )
    parser.add_argument(
        "--risk",
        type=float,
        default=cfg.RISK_PER_TRADE,
        help="Uniform risk per trade as decimal (default 0.005 = 0.5%%)",
    )
    parser.add_argument(
        "--cache-dir",
        default=cfg.CACHE_DIR,
        help="Directory for parquet data cache",
    )
    parser.add_argument(
        "--report-dir",
        default=cfg.REPORT_DIR,
        help="Directory for separate Monthly Return, Expectancy, Finals & The5ers INR reports",
    )
    parser.add_argument(
        "--no-telegram",
        action="store_true",
        help="Disable Telegram broadcast",
    )
    return parser.parse_args()


def _run_gold_15m_lab(
    risk_pct: float,
    cache_dir: str,
    report_dir: str,
    send_tg: bool,
    offline: bool = True,
) -> Dict:
    t0 = time.monotonic()
    mode_tag = "OFFLINE 0-CREDIT" if offline else "LIVE SYNC"
    print("=" * 78)
    print(f"DEMON-VANITAS 15m GOLD FRVP ABLATION LAB v2.2 ({mode_tag}) | TF={cfg.GOLD_LAB_TIMEFRAME} | RISK={risk_pct*100:.2f}%")
    print("=" * 78)

    data_map, data_meta, credits_used = load_universe(
        pairs=["XAU/USD"],
        cache_dir=cache_dir,
        target_start=cfg.GOLD_LAB_TARGET_START,
        interval=cfg.GOLD_LAB_TIMEFRAME,
        offline=offline,
        max_pages=12,
    )
    df = data_map.get("XAU/USD")
    if df is None or len(df) < 220:
        raise RuntimeError(
            "No valid 15min XAU/USD data available (>= 220 bars). "
            "Run once with mode='gold_15m_lab' to warm XAU_USD_15min.parquet."
        )

    feat = compute_features(df)
    print(f"[15m LAB] Computed causal features on {len(feat):,} real 15m Gold bars.")

    portfolio_results: List[Dict] = []
    pair_results: List[Dict] = []
    for strat in GOLD_15M_LAB_STRATEGIES:
        raw_trades = simulate_pair_strategy(
            pair="XAU/USD",
            feat=feat,
            strat=strat,
            benchmark_start=cfg.GOLD_LAB_BENCHMARK_START,
            benchmark_end=cfg.BENCHMARK_END_DATE,
            max_hold_bars=cfg.MAX_HOLD_BARS_15M,
        )
        guarded, guard_stats = apply_playbook_portfolio_guardrails(
            raw_trades, risk_pct=risk_pct, max_concurrent=cfg.MAX_CONCURRENT_PORTFOLIO_TRADES
        )
        metrics = evaluate_trade_set(
            guarded,
            risk_pct=risk_pct,
            starting_equity=cfg.STARTING_EQUITY,
            min_trades_gate=cfg.MIN_TRADES_PER_PAIR,
        )
        metrics.update({
            "pair": "XAU/USD",
            "strategy": strat.name,
            "division": strat.division,
            "playbook_family": strat.playbook_family,
            "archetype": strat.archetype,
            "exit_mode": strat.exit_mode,
            "raw_signals_total": len(raw_trades),
            "guard_blocked_cb": guard_stats["blocked_circuit_breaker"],
        })
        portfolio_results.append(metrics)
        pair_results.append(dict(metrics))
        print(
            f"  [15m GOLD] {strat.name:36s} | Tr={metrics['trades']:4d} | WR={metrics['win_rate_pct']:5.1f}% | "
            f"Exp={metrics['expectancy_r']:+6.3f}R | PF={metrics['profit_factor']:.2f} | DD={metrics['max_dd_pct']:5.2f}%"
        )

    outputs = compile_reports(
        portfolio_results=portfolio_results,
        pair_results=pair_results,
        data_meta=data_meta,
        credits_used=credits_used,
        report_dir=report_dir,
        run_label=f"v2.2 15m Gold FRVP Lab ({mode_tag})",
        timeframe=cfg.GOLD_LAB_TIMEFRAME,
    )
    print(f"\n[DONE] 15m Gold FRVP Ablation Lab finished in {time.monotonic() - t0:.1f}s.")
    if send_tg:
        sent = send_telegram_report(outputs["digest_text"])
        print(f"[TELEGRAM] Broadcast status: {'SENT' if sent else 'SKIPPED/FAILED'}")
    return {"outputs": outputs, "portfolio_results": portfolio_results, "credits_used": credits_used}


def run_arena(
    division: str = "all",
    mode: str = "offline_cached",
    risk_pct: float = cfg.RISK_PER_TRADE,
    cache_dir: str = cfg.CACHE_DIR,
    report_dir: str = cfg.REPORT_DIR,
    send_tg: bool = True,
) -> Dict:
    if mode == "gold_15m_lab_offline":
        return _run_gold_15m_lab(
            risk_pct=risk_pct, cache_dir=cache_dir, report_dir=report_dir, send_tg=send_tg, offline=True
        )
    if mode == "gold_15m_lab":
        return _run_gold_15m_lab(
            risk_pct=risk_pct, cache_dir=cache_dir, report_dir=report_dir, send_tg=send_tg, offline=False
        )

    t0 = time.monotonic()
    offline = mode == "offline_cached"

    print("=" * 78)
    print(f"DEMON-VANITAS LEGENDARY QUANT ARENA v2.2 | Option A (${cfg.STARTING_EQUITY:,.0f}) | TF={cfg.TIMEFRAME}")
    print(f"DIV={division} | MODE={mode} | RISK={risk_pct*100:.2f}% | FX=₹{cfg.USD_INR_RATE:.2f}/USD | MC={cfg.MC_TRIALS:,}")
    print(f"PAIRS ({len(cfg.PAIRS)}): {', '.join(cfg.PAIRS)}")
    print("=" * 78)

    data_map, data_meta, credits_used = load_universe(
        pairs=cfg.PAIRS,
        cache_dir=cache_dir,
        target_start=cfg.TARGET_START_DATE,
        interval=cfg.TIMEFRAME,
        offline=offline,
    )

    valid_pairs = {sym: df for sym, df in data_map.items() if df is not None and len(df) >= 220}
    print(f"\n[UNIVERSE] Valid 1H pairs loaded: {len(valid_pairs)}/{len(cfg.PAIRS)} | TD credits used: {credits_used}")

    if mode == "fetch_only":
        print("[MODE] fetch_only complete. Cache warmed successfully.")
        return {"data_meta": data_meta, "credits_used": credits_used}

    if not valid_pairs:
        raise RuntimeError(
            "No valid 1H pair datasets (>= 220 bars) available in cache. "
            "Run once with mode='full_arena' if cache has expired."
        )

    print("\n[FEATURES] Computing causal 1H + 4H + EMA Fan + Holiday Blackout + Pure SMC + FRVP + DST Session...")
    feat_map = {}
    for sym, df in valid_pairs.items():
        ft0 = time.monotonic()
        feat_map[sym] = compute_features(df)
        print(f"  -> {sym:8s}: {len(df):6d} bars computed in {time.monotonic() - ft0:.2f}s")

    contenders = get_strategies(division)
    print(f"\n[TOURNAMENT] Simulating {len(contenders)} pure strategies across {len(feat_map)} pairs...")

    portfolio_results: List[Dict] = []
    pair_results: List[Dict] = []
    pair_trade_cache: Dict[Tuple[str, str], List[TradeRecord]] = {}

    for strat in contenders:
        all_strat_trades: List[TradeRecord] = []
        for sym, feat in feat_map.items():
            if strat.allowed_pairs is not None and sym not in strat.allowed_pairs:
                continue
            pair_trades = simulate_pair_strategy(
                pair=sym,
                feat=feat,
                strat=strat,
                benchmark_start=cfg.BENCHMARK_START_DATE,
                benchmark_end=cfg.BENCHMARK_END_DATE,
            )
            pair_trade_cache[(sym, strat.name)] = pair_trades
            all_strat_trades.extend(pair_trades)

            p_metrics = evaluate_trade_set(
                pair_trades,
                risk_pct=risk_pct,
                starting_equity=cfg.STARTING_EQUITY,
                min_trades_gate=cfg.MIN_TRADES_PER_PAIR,
            )
            p_metrics.update({
                "pair": sym,
                "strategy": strat.name,
                "division": strat.division,
                "playbook_family": strat.playbook_family,
                "archetype": strat.archetype,
                "exit_mode": strat.exit_mode,
            })
            pair_results.append(p_metrics)

        if division == "finals" and strat.playbook_family != "S2_GOLD_FRVP":
            continue

        guarded_trades, guard_stats = apply_playbook_portfolio_guardrails(
            all_strat_trades,
            risk_pct=risk_pct,
            max_concurrent=cfg.MAX_CONCURRENT_PORTFOLIO_TRADES,
        )
        min_gate = cfg.MIN_TRADES_PER_PAIR if (strat.allowed_pairs and len(strat.allowed_pairs) == 1) else cfg.MIN_TOTAL_TRADES
        port_metrics = evaluate_trade_set(
            guarded_trades,
            risk_pct=risk_pct,
            starting_equity=cfg.STARTING_EQUITY,
            min_trades_gate=min_gate,
        )
        port_metrics.update({
            "strategy": strat.name,
            "division": strat.division,
            "playbook_family": strat.playbook_family,
            "archetype": strat.archetype,
            "exit_mode": strat.exit_mode,
            "raw_signals_total": len(all_strat_trades),
            "guard_blocked_max2": guard_stats["blocked_max2"],
            "guard_blocked_corr": guard_stats["blocked_correlation"],
            "guard_blocked_cb": guard_stats["blocked_circuit_breaker"],
        })
        portfolio_results.append(port_metrics)
        print(
            f"  [{strat.division.upper():6s}] {strat.name:36s} | "
            f"Tr={port_metrics['trades']:4d} | "
            f"CMGR={port_metrics['cmgr_pct']:+6.2f}%/mo | "
            f"Net80=${port_metrics['prop_10k_net80_usd_mo']:6.0f} | "
            f"Exp={port_metrics['expectancy_r']:+6.3f}R | "
            f"DD={port_metrics['max_dd_pct']:5.2f}%"
        )

    if division in ("all", "finals"):
        needed_aux: Set[Tuple[str, str]] = set()
        for fmeta in cfg.FINALS_PORTFOLIOS.values():
            for sym, sname in fmeta["assignments"]:
                if (sym, sname) not in pair_trade_cache:
                    needed_aux.add((sym, sname))

        aux_by_name = {s.name: s for s in get_finals_aux_strategies()}
        if needed_aux:
            print(f"\n[V2.2 AUX] Simulating {len(needed_aux)} live-validated Anti-Chop/Holiday-Shielded pair legs...")
            for sym, sname in sorted(needed_aux):
                if sym not in feat_map or sname not in aux_by_name:
                    continue
                aux_strat = aux_by_name[sname]
                pair_trade_cache[(sym, sname)] = simulate_pair_strategy(
                    pair=sym,
                    feat=feat_map[sym],
                    strat=aux_strat,
                    benchmark_start=cfg.BENCHMARK_START_DATE,
                    benchmark_end=cfg.BENCHMARK_END_DATE,
                )

        print("\n[ROUND 3 GRAND FINALS] Evaluating Pair-Gated Pure All-Star Portfolios (FINALS_A .. FINALS_H)...")
        for fname, fmeta in cfg.FINALS_PORTFOLIOS.items():
            combined_raw: List[TradeRecord] = []
            for sym, sname in fmeta["assignments"]:
                combined_raw.extend(pair_trade_cache.get((sym, sname), []))

            guarded, gstats = apply_playbook_portfolio_guardrails(
                combined_raw,
                risk_pct=risk_pct,
                max_concurrent=cfg.MAX_CONCURRENT_PORTFOLIO_TRADES,
            )
            pair_caps = fmeta.get("pair_risk_caps")
            f_metrics = evaluate_trade_set(
                guarded,
                risk_pct=risk_pct,
                starting_equity=cfg.STARTING_EQUITY,
                min_trades_gate=cfg.MIN_TOTAL_TRADES,
                pair_risk_caps=pair_caps,
            )
            f_metrics.update({
                "strategy": fname,
                "division": "finals",
                "playbook_family": fmeta["playbook_family"],
                "archetype": fmeta["archetype"],
                "exit_mode": fmeta["exit_mode"],
                "assignments": [f"{p}:{s}" for p, s in fmeta["assignments"]],
                "pair_risk_caps": pair_caps or {},
                "raw_signals_total": len(combined_raw),
                "guard_blocked_max2": gstats["blocked_max2"],
                "guard_blocked_corr": gstats["blocked_correlation"],
                "guard_blocked_cb": gstats["blocked_circuit_breaker"],
            })
            portfolio_results.append(f_metrics)
            gate_tag = "PASS" if (f_metrics["prop_safe"] and f_metrics["qualified"]) else "FAIL"
            print(
                f"  [FINALS] {fname:36s} | {gate_tag:4s} | "
                f"Tr={f_metrics['trades']:4d} | "
                f"CMGR={f_metrics['cmgr_pct']:+6.2f}%/mo | "
                f"Net80=${f_metrics['prop_10k_net80_usd_mo']:6.0f} | "
                f"Exp={f_metrics['expectancy_r']:+6.3f}R | "
                f"DD={f_metrics['max_dd_pct']:5.2f}%"
            )

    outputs = compile_reports(
        portfolio_results=portfolio_results,
        pair_results=pair_results,
        data_meta=data_meta,
        credits_used=credits_used,
        report_dir=report_dir,
        run_label=f"v2.2 Round 3 Grand Finals ({division.upper()})",
        timeframe=cfg.TIMEFRAME,
    )

    elapsed = time.monotonic() - t0
    print(f"\n[DONE] Tournament v2.2 finished in {elapsed:.1f}s. Reports written to '{report_dir}/':")
    for k, v in outputs.items():
        if k != "digest_text":
            print(f"  - {k:16s}: {v}")

    if send_tg:
        sent = send_telegram_report(outputs["digest_text"])
        print(f"[TELEGRAM] Broadcast status: {'SENT' if sent else 'SKIPPED/FAILED'}")

    return {
        "outputs": outputs,
        "portfolio_results": portfolio_results,
        "pair_results": pair_results,
        "credits_used": credits_used,
    }


if __name__ == "__main__":
    args = parse_args()
    try:
        run_arena(
            division=args.division,
            mode=args.mode,
            risk_pct=args.risk,
            cache_dir=args.cache_dir,
            report_dir=args.report_dir,
            send_tg=not args.no_telegram,
        )
    except Exception as exc:
        print(f"[FATAL] Arena run aborted: {exc}", file=sys.stderr)
        sys.exit(1)
