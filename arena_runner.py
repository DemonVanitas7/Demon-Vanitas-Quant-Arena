"""
Demon-Vanitas Legendary Quant Arena (v2 — Option A + 100% Playbook Compliant)
Main Orchestrator
Executes 3 Pure Divisions x 4 Contenders (12 Strategies) across 8 1H Swing Pairs
and outputs SEPARATE Monthly Return (+ $10k Prop Payout) & Expectancy reports + Telegram Leaderboard.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Dict, List

import arena_config as cfg
from backtest_engine import (
    apply_playbook_portfolio_guardrails,
    evaluate_trade_set,
    simulate_pair_strategy,
)
from data_cache import load_universe
from indicators import compute_features
from reporting import compile_reports, send_telegram_report
from strategies import get_strategies


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Demon-Vanitas Legendary 1H Quant Arena v2")
    parser.add_argument(
        "--division",
        default=os.getenv("ARENA_DIVISION", "all"),
        choices=["all", "div1", "div2", "div3"],
        help="Tournament division to run",
    )
    parser.add_argument(
        "--mode",
        default=os.getenv("ARENA_MODE", "full_arena"),
        choices=["full_arena", "fetch_only", "offline_cached"],
        help="full_arena = sync API + run | fetch_only = warm cache only | offline_cached = run from cache",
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
        help="Directory for parquet 1H data cache",
    )
    parser.add_argument(
        "--report-dir",
        default=cfg.REPORT_DIR,
        help="Directory for separate Monthly Return & Expectancy reports",
    )
    parser.add_argument(
        "--no-telegram",
        action="store_true",
        help="Disable Telegram broadcast",
    )
    return parser.parse_args()


def run_arena(
    division: str = "all",
    mode: str = "full_arena",
    risk_pct: float = cfg.RISK_PER_TRADE,
    cache_dir: str = cfg.CACHE_DIR,
    report_dir: str = cfg.REPORT_DIR,
    send_tg: bool = True,
) -> Dict:
    t0 = time.monotonic()
    offline = mode == "offline_cached"

    print("=" * 76)
    print(f"DEMON-VANITAS LEGENDARY QUANT ARENA v2 | Option A (${cfg.STARTING_EQUITY:,.0f}) | TF={cfg.TIMEFRAME}")
    print(f"DIV={division} | MODE={mode} | RISK={risk_pct*100:.2f}% | PLAYBOOK GUARDRAILS=STRICT")
    print(f"PAIRS ({len(cfg.PAIRS)}): {', '.join(cfg.PAIRS)}")
    print("=" * 76)

    data_map, data_meta, credits_used = load_universe(
        pairs=cfg.PAIRS,
        cache_dir=cache_dir,
        target_start=cfg.TARGET_START_DATE,
        offline=offline,
    )

    valid_pairs = {sym: df for sym, df in data_map.items() if df is not None and len(df) >= 220}
    print(f"\n[UNIVERSE] Valid 1H pairs loaded: {len(valid_pairs)}/{len(cfg.PAIRS)} | TD credits used: {credits_used}")

    if mode == "fetch_only":
        print("[MODE] fetch_only complete. Cache warmed successfully.")
        return {"data_meta": data_meta, "credits_used": credits_used}

    if not valid_pairs:
        raise RuntimeError(
            "No valid 1H pair datasets (>= 220 bars) available. "
            "Verify TWELVEDATA_API_KEY secret or populate data_cache/."
        )

    print("\n[FEATURES] Computing causal 1H + 4H + Pure SMC + 24h/5d FRVP + DST Session indicators...")
    feat_map = {}
    for sym, df in valid_pairs.items():
        ft0 = time.monotonic()
        feat_map[sym] = compute_features(df)
        print(f"  -> {sym:8s}: {len(df):6d} bars computed in {time.monotonic() - ft0:.2f}s")

    contenders = get_strategies(division)
    print(f"\n[TOURNAMENT] Evaluating {len(contenders)} pure contender strategies across {len(feat_map)} pairs...")

    portfolio_results: List[Dict] = []
    pair_results: List[Dict] = []

    for strat in contenders:
        all_strat_trades = []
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

        # Portfolio-level Playbook guardrails (Max 2 trades, zero correlation stacking, daily/weekly breakers)
        guarded_trades, guard_stats = apply_playbook_portfolio_guardrails(
            all_strat_trades,
            risk_pct=risk_pct,
            max_concurrent=cfg.MAX_CONCURRENT_PORTFOLIO_TRADES,
        )
        # Single-pair specialist strategies (e.g., Strategy 2 Gold FRVP Trap) use pair qualification floor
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
            f"  [{strat.division.upper()}] {strat.name:32s} | "
            f"Tr={port_metrics['trades']:4d} | "
            f"CMGR={port_metrics['cmgr_pct']:+6.2f}%/mo | "
            f"Net80=${port_metrics['prop_10k_net80_usd_mo']:6.0f} | "
            f"Exp={port_metrics['expectancy_r']:+6.3f}R | "
            f"DD={port_metrics['max_dd_pct']:5.2f}%"
        )

    outputs = compile_reports(
        portfolio_results=portfolio_results,
        pair_results=pair_results,
        data_meta=data_meta,
        credits_used=credits_used,
        report_dir=report_dir,
    )

    elapsed = time.monotonic() - t0
    print(f"\n[DONE] Tournament finished in {elapsed:.1f}s. Reports written to '{report_dir}/':")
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
