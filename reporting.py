"""
Separate Dual-Goal Report Compiler, Built-In The5ers Monte Carlo (INR) & Auto-Chunked Telegram Broadcaster (v2.2)
Generates:
  1. reports/monthly_return_report.md & .csv   (GOAL #1: Option A CMGR % + $10k Prop Net80)
  2. reports/expectancy_report.md & .csv       (GOAL #2: Highest Expectancy R/Trade + IS/OOS)
  3. reports/finals_showdown.md                (Round 2 + Round 3 Grand Finals + 15m Gold FRVP Ablation + INR)
  4. reports/the5ers_monte_carlo_inr.md & .csv (10,000-Trial Empirical The5ers Pass % + HWM Funded USD & INR Take-Home)
  5. reports/pair_strategy_matrix.csv          (All-Star Per-Pair Champions)
  6. reports/arena_leaderboard.json            (Machine-readable full ledger — 100% API-key sanitized)
  7. reports/telegram_digest.txt               (Exact message sent to @Vanitas_Quant_Arena_bot)
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import requests

import arena_config as cfg
from backtest_engine import run_the5ers_monte_carlo_inr
from data_cache import sanitize_secret_text


def _rank_key_monthly(row: Dict) -> Tuple:
    return (
        1 if (row["qualified"] and row["prop_safe"]) else 0,
        1 if row["qualified"] else 0,
        row["cmgr_pct"],
        row["expectunity_r_month"],
    )


def _rank_key_expectancy(row: Dict) -> Tuple:
    return (
        1 if (row["qualified"] and row["prop_safe"]) else 0,
        1 if row["qualified"] else 0,
        row["expectancy_r"],
        row["profit_factor"],
    )


def _rank_key_dual_crown(row: Dict) -> Tuple:
    oos_ok = 1 if row["oos_expectancy_r"] > 0 else 0
    return (
        1 if (row["qualified"] and row["prop_safe"]) else 0,
        oos_ok,
        row["expectunity_r_month"],
        row["arena_score"],
    )


def _attach_the5ers_monte_carlo(rows: List[Dict]) -> None:
    """Attach empirical 10k-trial The5ers Monte Carlo & India INR metrics to finals & top qualified rows."""
    for r in rows:
        should_run = (
            r.get("division") == "finals"
            or (r.get("qualified") and r.get("months", 0) >= 6 and r.get("cmgr_pct", 0.0) > 0.0)
        )
        if should_run and r.get("monthly_matrix"):
            r["the5ers_mc"] = run_the5ers_monte_carlo_inr(
                monthly_matrix=r["monthly_matrix"],
                trade_max_dd_pct=r.get("max_dd_pct", 0.0),
                base_risk_pct=r.get("risk_pct_used", cfg.RISK_PER_TRADE),
            )
        else:
            r["the5ers_mc"] = {"valid": False}


def compile_reports(
    portfolio_results: List[Dict],
    pair_results: List[Dict],
    data_meta: Dict[str, Dict],
    credits_used: int,
    report_dir: str = cfg.REPORT_DIR,
    run_label: str = "v2.2 Round 3 Grand Finals (1H)",
    timeframe: str = cfg.TIMEFRAME,
) -> Dict[str, str]:
    """Build separate Monthly Return, Expectancy, Finals Showdown, The5ers Monte Carlo (INR) & All-Star reports."""
    out = Path(report_dir)
    out.mkdir(parents=True, exist_ok=True)
    ts_now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    _attach_the5ers_monte_carlo(portfolio_results)

    by_monthly = sorted(portfolio_results, key=_rank_key_monthly, reverse=True)
    by_expectancy = sorted(portfolio_results, key=_rank_key_expectancy, reverse=True)
    by_dual = sorted(portfolio_results, key=_rank_key_dual_crown, reverse=True)

    finals_rows = sorted(
        [r for r in portfolio_results if r.get("division") == "finals"],
        key=_rank_key_monthly,
        reverse=True,
    )
    frvp_rows = [r for r in portfolio_results if "FRVP" in r["strategy"] or "Gold15m" in r["strategy"]]

    # 1. MONTHLY RETURN REPORT (.csv + .md)
    mon_rows = []
    all_months_set = set()
    for r in by_monthly:
        all_months_set.update(r.get("monthly_matrix", {}).keys())
    all_months = sorted(all_months_set)

    for rank, r in enumerate(by_monthly, start=1):
        mc = r.get("the5ers_mc", {})
        mc05 = mc.get("risk_050", {}) if mc.get("valid") else {}
        base = {
            "rank_monthly": rank,
            "strategy": r["strategy"],
            "division": r["division"],
            "playbook_family": r.get("playbook_family", ""),
            "exit_mode": r["exit_mode"],
            "prop_safe": "PASS" if r["prop_safe"] else "BREACH",
            "qualified": "YES" if r["qualified"] else "LOW_N",
            "cmgr_pct_05risk": r["cmgr_pct"],
            "mean_monthly_pct": r["mean_monthly_pct"],
            "median_monthly_pct": r["median_monthly_pct"],
            "prop_10k_gross_usd_mo": r["prop_10k_gross_usd_mo"],
            "prop_10k_net80_usd_mo": r["prop_10k_net80_usd_mo"],
            "the5ers_pass_pct_05": mc05.get("pass_pct", ""),
            "the5ers_10k_net_inr_mo": mc05.get("acct_10k", {}).get("net_mo_inr", ""),
            "the5ers_25k_net_inr_mo": mc05.get("acct_25k", {}).get("net_mo_inr", ""),
            "ending_equity_10k": r["ending_equity_10k"],
            "stress_1pct_cmgr_pct": r["stress_1pct_cmgr_pct"],
            "stress_1pct_max_dd": r["stress_1pct_max_dd_pct"],
            "pos_months_pct": r["pos_months_pct"],
            "best_month_pct": r["best_month_pct"],
            "worst_month_pct": r["worst_month_pct"],
            "total_return_pct": r["total_return_pct"],
            "max_dd_pct": r["max_dd_pct"],
            "max_daily_dd_pct": r["max_daily_dd_pct"],
            "trades": r["trades"],
            "trades_per_month": r["trades_per_month"],
        }
        for mk in all_months:
            base[mk] = r.get("monthly_matrix", {}).get(mk, 0.0)
        mon_rows.append(base)

    mon_csv_path = out / "monthly_return_report.csv"
    pd.DataFrame(mon_rows).to_csv(mon_csv_path, index=False)

    mon_md_lines = [
        f"# DEMON-VANITAS QUANT ARENA ({run_label}) — GOAL #1: MONTHLY RETURN REPORT",
        f"- **Generated:** {ts_now}",
        f"- **Model:** Option A (`${cfg.STARTING_EQUITY:,.0f}` compounding @ `{cfg.RISK_PER_TRADE*100:.2f}%`) + True High-Water-Mark The5ers INR Net Take-Home (`₹{cfg.USD_INR_RATE:.2f}/USD`, `₹0` tax <= `₹12L/yr`)",
        f"- **Playbook Guardrails:** Max 2 Trades | Zero Correlation Stack | Daily -1.0% / Weekly -2.5% Circuit Breakers | GBP/JPY <= 0.50% Cap",
        f"- **TF:** {timeframe}",
        "",
        "## Leaderboard — Ranked by Prop-Safe Option A CMGR (%)",
        "",
        "| Rank | Strategy | Div | Gate | CMGR/mo | $10k Net80/mo | Real Net INR/mo ($10K / $25K) | 1.0% Stress/mo | Pos Mos % | Worst Mo % | Max DD % | Daily DD % | Trades/mo |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for rank, r in enumerate(by_monthly, start=1):
        gate = "PASS" if (r["prop_safe"] and r["qualified"]) else ("LOW_N" if not r["qualified"] else "DD_FAIL")
        mc = r.get("the5ers_mc", {})
        if mc.get("valid"):
            i10 = mc["risk_050"]["acct_10k"]["net_mo_inr"]
            i25 = mc["risk_050"]["acct_25k"]["net_mo_inr"]
            inr_str = f"₹{i10:,.0f} / ₹{i25:,.0f}"
        else:
            inr_str = "—"
        mon_md_lines.append(
            f"| {rank} | `{r['strategy']}` | {r['division']} | {gate} | "
            f"**{r['cmgr_pct']:+.2f}%** | **${r['prop_10k_net80_usd_mo']:,.0f}** | {inr_str} | "
            f"{r['stress_1pct_cmgr_pct']:+.2f}% | {r['pos_months_pct']:.1f}% | {r['worst_month_pct']:+.2f}% | "
            f"{r['max_dd_pct']:.2f}% | {r['max_daily_dd_pct']:.2f}% | {r['trades_per_month']:.1f} |"
        )

    recent_months = all_months[-24:] if len(all_months) > 24 else all_months
    if recent_months and by_monthly:
        mon_md_lines.extend([
            "",
            "## Top 3 Monthly Champions — Recent 24-Month Calendar Breakdown (%)",
            "",
            "| Month | " + " | ".join(f"`{r['strategy']}`" for r in by_monthly[:3]) + " |",
            "|---|" + "|".join(["---:"] * len(by_monthly[:3])) + "|",
        ])
        for mk in recent_months:
            vals = [f"{r.get('monthly_matrix', {}).get(mk, 0.0):+.2f}%" for r in by_monthly[:3]]
            mon_md_lines.append(f"| {mk} | " + " | ".join(vals) + " |")

    mon_md_path = out / "monthly_return_report.md"
    mon_md_path.write_text("\n".join(mon_md_lines) + "\n", encoding="utf-8")

    # 2. EXPECTANCY & EDGE REPORT (.csv + .md)
    exp_rows = []
    for rank, r in enumerate(by_expectancy, start=1):
        exp_rows.append({
            "rank_expectancy": rank,
            "strategy": r["strategy"],
            "division": r["division"],
            "playbook_family": r.get("playbook_family", ""),
            "archetype": r["archetype"],
            "prop_safe": "PASS" if r["prop_safe"] else "BREACH",
            "qualified": "YES" if r["qualified"] else "LOW_N",
            "expectancy_r": r["expectancy_r"],
            "expectunity_r_month": r["expectunity_r_month"],
            "prop_10k_net80_usd_mo": r["prop_10k_net80_usd_mo"],
            "profit_factor": r["profit_factor"],
            "win_rate_pct": r["win_rate_pct"],
            "avg_win_r": r["avg_win_r"],
            "avg_loss_r": r["avg_loss_r"],
            "payoff_ratio": r["payoff_ratio"],
            "sqn": r["sqn"],
            "total_net_r": r["total_net_r"],
            "is_expectancy_r": r["is_expectancy_r"],
            "oos_expectancy_r": r["oos_expectancy_r"],
            "max_consec_losses": r["max_consec_losses"],
            "positive_years": r["positive_years"],
            "sharpe": r["sharpe"],
            "calmar": r["calmar"],
            "arena_score": r["arena_score"],
            "trades": r["trades"],
        })

    exp_csv_path = out / "expectancy_report.csv"
    pd.DataFrame(exp_rows).to_csv(exp_csv_path, index=False)

    exp_md_lines = [
        f"# DEMON-VANITAS QUANT ARENA ({run_label}) — GOAL #2: EXPECTANCY & EDGE QUALITY REPORT",
        f"- **Generated:** {ts_now}",
        f"- **Walk-Forward Split:** In-Sample (<= {cfg.IS_END_DATE}) vs Out-of-Sample (>= {cfg.OOS_START_DATE})",
        "- **Purity:** Zero hybrid indicator mixing across every contender and Pair-Gated Finals portfolio.",
        "",
        "## Leaderboard — Ranked by Prop-Safe Net Expectancy (R per Trade)",
        "",
        "| Rank | Strategy | Div | Gate | Expectancy (R) | Expectunity (R/mo) | PF | Win % | Avg Win R | Avg Loss R | SQN | IS Exp R | OOS Exp R | Pos Yrs | Score |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|",
    ]
    for rank, r in enumerate(by_expectancy, start=1):
        gate = "PASS" if (r["prop_safe"] and r["qualified"]) else ("LOW_N" if not r["qualified"] else "DD_FAIL")
        exp_md_lines.append(
            f"| {rank} | `{r['strategy']}` | {r['division']} | {gate} | "
            f"**{r['expectancy_r']:+.3f}R** | {r['expectunity_r_month']:+.2f}R | {r['profit_factor']:.2f} | "
            f"{r['win_rate_pct']:.1f}% | {r['avg_win_r']:.2f}R | {r['avg_loss_r']:.2f}R | "
            f"{r['sqn']:.2f} | {r['is_expectancy_r']:+.3f}R | {r['oos_expectancy_r']:+.3f}R | "
            f"{r['positive_years']} | {r['arena_score']:.1f} |"
        )

    exp_md_path = out / "expectancy_report.md"
    exp_md_path.write_text("\n".join(exp_md_lines) + "\n", encoding="utf-8")

    # 3. DEDICATED ROUND 3 GRAND FINALS & 15m GOLD FRVP SHOWDOWN REPORT (.md)
    finals_md_lines = [
        f"# ROUND 3 GRAND FINALS & UPGRADED GOLD FRVP SHOWDOWN ({run_label})",
        f"- **Generated:** {ts_now} | **TF:** {timeframe} | **FX Benchmark:** `1 USD = ₹{cfg.USD_INR_RATE:.2f}`",
        "",
    ]
    if finals_rows:
        finals_md_lines.extend([
            "## Pair-Gated Pure All-Star Finals Portfolios (R2 Benchmarks + R3 Grand Finals)",
            "",
            "| Portfolio | Gate | CMGR/mo | Exp (R) | PF | IS -> OOS (R) | Max DD % | Pos Yrs | The5ers Pass (0.5%) | 12m Surv % | Real Net INR/mo ($10K / $25K) | Trades |",
            "|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|",
        ])
        for r in finals_rows:
            gate = "PASS" if (r["prop_safe"] and r["qualified"]) else ("LOW_N" if not r["qualified"] else "DD_FAIL")
            mc = r.get("the5ers_mc", {})
            if mc.get("valid"):
                r05 = mc["risk_050"]
                p_str = f"{r05['pass_pct']:.1f}% ({r05['median_months']:.0f}m)"
                s_str = f"{r05['funded_12m_survival_pct']:.1f}%"
                inr_str = f"**₹{r05['acct_10k']['net_mo_inr']:,.0f} / ₹{r05['acct_25k']['net_mo_inr']:,.0f}**"
            else:
                p_str, s_str, inr_str = "—", "—", "—"
            finals_md_lines.append(
                f"| `{r['strategy']}` | **{gate}** | **{r['cmgr_pct']:+.2f}%** | "
                f"{r['expectancy_r']:+.3f}R | {r['profit_factor']:.2f} | "
                f"{r['is_expectancy_r']:+.3f} -> {r['oos_expectancy_r']:+.3f} | **{r['max_dd_pct']:.2f}%** | "
                f"{r['positive_years']} | {p_str} | {s_str} | {inr_str} | {r['trades']} |"
            )
        finals_md_lines.append("")

    if frvp_rows:
        finals_md_lines.extend([
            "## Pure Gold FRVP Trap & Ablation Showdown (Zero Hybrid Mixing)",
            "",
            "| Strategy | Gate | Trades | WR % | Avg Win R | Avg Loss R | Exp (R) | PF | IS -> OOS (R) | CMGR/mo | Max DD % | Pos Yrs |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ])
        for r in frvp_rows:
            gate = "PASS" if (r["prop_safe"] and r["qualified"]) else ("LOW_N" if not r["qualified"] else "DD_FAIL")
            finals_md_lines.append(
                f"| `{r['strategy']}` | {gate} | {r['trades']} | {r['win_rate_pct']:.1f}% | "
                f"{r['avg_win_r']:.2f}R | {r['avg_loss_r']:.2f}R | **{r['expectancy_r']:+.3f}R** | "
                f"{r['profit_factor']:.2f} | {r['is_expectancy_r']:+.3f} -> {r['oos_expectancy_r']:+.3f} | "
                f"{r['cmgr_pct']:+.2f}% | {r['max_dd_pct']:.2f}% | {r['positive_years']} |"
            )

    finals_md_path = out / "finals_showdown.md"
    finals_md_path.write_text("\n".join(finals_md_lines) + "\n", encoding="utf-8")

    # 4. NEW v2.2: DEDICATED THE5ERS MONTE CARLO & INDIA INR TAKE-HOME REPORT (.md + .csv)
    mc_rows = []
    mc_cols = [
        "strategy", "division", "gate", "risk_pct", "pass_pct", "median_months",
        "p75_months", "expected_tries", "funded_12m_survival_pct", "funded_avg_gross_mo_pct",
        "acct_10k_net_mo_usd", "acct_10k_net_mo_inr", "acct_25k_net_mo_usd",
        "acct_25k_net_mo_inr", "acct_25k_net_yr_inr", "acct_25k_tax_yr_inr",
    ]
    mc_md_lines = [
        f"# THE5ERS HIGH STAKES CLASSIC MONTE CARLO & INDIA INR NET TAKE-HOME ({run_label})",
        f"- **Generated:** {ts_now} | **Trials:** `{cfg.MC_TRIALS:,}` (2-Month Block Bootstrap + Intramonth DD Cushion)",
        f"- **The5ers Rules Modeled:** `8%` Phase 1 + `5%` Phase 2, `10%` Static Max Loss, `80%` Split, `3.5%` Withdrawal Fee",
        f"- **India Rail & Tax:** Rise Local INR (`$10` flat + `1.50%` FX) @ **`₹{cfg.USD_INR_RATE:.2f}/USD`** · FY 2026-27 New Tax Regime (`₹0` tax <= `₹12,00,000/yr`)",
        "",
        "## Empirical Pass Odds & True High-Water-Mark Funded Take-Home (`0.50%` vs `0.65%` Risk)",
        "",
        "| Strategy | Gate | Risk | Pass % | Med Mos | 12m Surv % | $10K Net/mo (USD / INR) | $25K Net/mo (USD / INR) | $25K Net/yr (INR) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in by_monthly:
        mc = r.get("the5ers_mc", {})
        if not mc.get("valid"):
            continue
        gate = "PASS" if (r["prop_safe"] and r["qualified"]) else ("LOW_N" if not r["qualified"] else "DD_FAIL")
        for r_label, r_key in (("0.50%", "risk_050"), ("0.65%", "risk_065")):
            d = mc[r_key]
            mc_rows.append({
                "strategy": r["strategy"],
                "division": r["division"],
                "gate": gate,
                "risk_pct": r_label,
                "pass_pct": d["pass_pct"],
                "median_months": d["median_months"],
                "p75_months": d["p75_months"],
                "expected_tries": d["expected_tries"],
                "funded_12m_survival_pct": d["funded_12m_survival_pct"],
                "funded_avg_gross_mo_pct": d["funded_avg_gross_mo_pct"],
                "acct_10k_net_mo_usd": d["acct_10k"]["net_mo_usd"],
                "acct_10k_net_mo_inr": d["acct_10k"]["net_mo_inr"],
                "acct_25k_net_mo_usd": d["acct_25k"]["net_mo_usd"],
                "acct_25k_net_mo_inr": d["acct_25k"]["net_mo_inr"],
                "acct_25k_net_yr_inr": d["acct_25k"]["net_yr_inr"],
                "acct_25k_tax_yr_inr": d["acct_25k"]["tax_yr_inr"],
            })
            mc_md_lines.append(
                f"| `{r['strategy']}` | {gate} | {r_label} | **{d['pass_pct']:.1f}%** | {d['median_months']:.1f}m | "
                f"{d['funded_12m_survival_pct']:.1f}% | ${d['acct_10k']['net_mo_usd']:.2f} (**₹{d['acct_10k']['net_mo_inr']:,.0f}**) | "
                f"${d['acct_25k']['net_mo_usd']:.2f} (**₹{d['acct_25k']['net_mo_inr']:,.0f}**) | ₹{d['acct_25k']['net_yr_inr']:,.0f} |"
            )

    mc_csv_path = out / "the5ers_monte_carlo_inr.csv"
    pd.DataFrame(mc_rows, columns=mc_cols).to_csv(mc_csv_path, index=False)
    mc_md_path = out / "the5ers_monte_carlo_inr.md"
    mc_md_path.write_text("\n".join(mc_md_lines) + "\n", encoding="utf-8")

    # 5. PAIR-BY-PAIR MATRIX & ALL-STAR CHAMPIONS
    pair_csv_path = out / "pair_strategy_matrix.csv"
    pair_df = pd.DataFrame(pair_results)
    if not pair_df.empty:
        drop_cols = [c for c in ("monthly_matrix", "yearly_r", "the5ers_mc") if c in pair_df.columns]
        pair_df.drop(columns=drop_cols).to_csv(pair_csv_path, index=False)
    else:
        pd.DataFrame(columns=["pair", "strategy", "trades", "cmgr_pct", "expectancy_r"]).to_csv(
            pair_csv_path, index=False
        )

    all_star_by_pair: Dict[str, Dict] = {}
    for sym in sorted({r["pair"] for r in pair_results}):
        subset = [r for r in pair_results if r["pair"] == sym and r["trades"] >= cfg.MIN_TRADES_PER_PAIR]
        if not subset:
            subset = [r for r in pair_results if r["pair"] == sym and r["trades"] > 0]
        if subset:
            best_mon = max(subset, key=lambda x: (x["cmgr_pct"], x["expectancy_r"]))
            best_exp = max(subset, key=lambda x: (x["expectancy_r"], x["profit_factor"]))
            all_star_by_pair[sym] = {
                "best_monthly_strategy": best_mon["strategy"],
                "best_monthly_cmgr_pct": best_mon["cmgr_pct"],
                "best_monthly_trades": best_mon["trades"],
                "best_expectancy_strategy": best_exp["strategy"],
                "best_expectancy_r": best_exp["expectancy_r"],
                "best_expectancy_trades": best_exp["trades"],
            }

    # 6. MASTER MACHINE-READABLE JSON LEDGER
    ledger = {
        "version": "v2.2_round3_grand_finals_mc_inr",
        "run_label": run_label,
        "generated_utc": ts_now,
        "starting_equity_usd": cfg.STARTING_EQUITY,
        "usd_inr_rate": cfg.USD_INR_RATE,
        "timeframe": timeframe,
        "benchmark_window": [cfg.BENCHMARK_START_DATE, cfg.BENCHMARK_END_DATE],
        "twelvedata_credits_used": credits_used,
        "data_coverage": data_meta,
        "goal1_monthly_return_champion": by_monthly[0]["strategy"] if by_monthly else None,
        "goal2_expectancy_champion": by_expectancy[0]["strategy"] if by_expectancy else None,
        "dual_crown_expectunity_champion": by_dual[0]["strategy"] if by_dual else None,
        "all_star_by_pair": all_star_by_pair,
        "finals_portfolios": [
            {k: v for k, v in r.items() if k != "monthly_matrix"} for r in finals_rows
        ],
        "leaderboard_monthly": [
            {k: v for k, v in r.items() if k != "monthly_matrix"} for r in by_monthly
        ],
        "leaderboard_expectancy": [
            {k: v for k, v in r.items() if k != "monthly_matrix"} for r in by_expectancy
        ],
    }
    json_path = out / "arena_leaderboard.json"
    json_path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")

    # 7. TELEGRAM DIGEST TEXT
    digest = build_telegram_digest(
        by_monthly=by_monthly,
        by_expectancy=by_expectancy,
        by_dual=by_dual,
        finals_rows=finals_rows,
        frvp_rows=frvp_rows,
        data_meta=data_meta,
        credits_used=credits_used,
        run_label=run_label,
    )
    digest_path = out / "telegram_digest.txt"
    digest_path.write_text(digest, encoding="utf-8")

    return {
        "monthly_md": str(mon_md_path),
        "monthly_csv": str(mon_csv_path),
        "expectancy_md": str(exp_md_path),
        "expectancy_csv": str(exp_csv_path),
        "finals_md": str(finals_md_path),
        "the5ers_mc_md": str(mc_md_path),
        "the5ers_mc_csv": str(mc_csv_path),
        "pair_csv": str(pair_csv_path),
        "ledger_json": str(json_path),
        "telegram_digest": str(digest_path),
        "digest_text": digest,
    }


def build_telegram_digest(
    by_monthly: List[Dict],
    by_expectancy: List[Dict],
    by_dual: List[Dict],
    finals_rows: List[Dict],
    frvp_rows: List[Dict],
    data_meta: Dict[str, Dict],
    credits_used: int,
    run_label: str = "v2.2 Round 3 Grand Finals",
) -> str:
    total_bars = sum(int(m.get("bars", 0)) for m in data_meta.values())
    lines = [
        f"⚔️ DEMON-VANITAS QUANT ARENA — {run_label}",
        f"Option A: ${cfg.STARTING_EQUITY:,.0f} @ {cfg.RISK_PER_TRADE*100:.2f}% | Guardrails ON | ₹{cfg.USD_INR_RATE:.2f}/USD",
        f"Bars: {total_bars:,} | TD Credits: {credits_used} | API Keys Redacted",
    ]

    if finals_rows:
        lines.extend(["", "🏟️ ROUND 3 GRAND FINALS (Prop <=10% DD | The5ers MC + Real Net INR)"])
        for i, r in enumerate(finals_rows, start=1):
            gate = "✅ PASS" if (r["prop_safe"] and r["qualified"]) else ("⚠️ LOW_N" if not r["qualified"] else "⚠️ DD_FAIL")
            mc = r.get("the5ers_mc", {})
            mc_line = ""
            if mc.get("valid"):
                r05 = mc["risk_050"]
                mc_line = (
                    f"\n   The5ers(0.5%): Pass {r05['pass_pct']:.1f}% ({r05['median_months']:.0f}m) | "
                    f"12m Surv {r05['funded_12m_survival_pct']:.1f}% | "
                    f"Net: ₹{r05['acct_10k']['net_mo_inr']:,.0f} ($10K) / ₹{r05['acct_25k']['net_mo_inr']:,.0f} ($25K)"
                )
            lines.append(
                f"{i}. {gate} | {r['strategy']}\n"
                f"   CMGR: {r['cmgr_pct']:+.2f}%/mo | Exp: {r['expectancy_r']:+.3f}R (OOS {r['oos_expectancy_r']:+.3f}R) | "
                f"PF: {r['profit_factor']:.2f} | DD: {r['max_dd_pct']:.2f}% | Yrs: {r['positive_years']}"
                f"{mc_line}"
            )

    gold_frvp = [r for r in frvp_rows if ("Gold" in r["strategy"])]
    if gold_frvp:
        lines.extend(["", "🥇 GOLD FRVP TRAP ABLATION SHOWDOWN (Price-Scaled SL vs Legacy)"])
        for r in gold_frvp:
            gate = "✅" if (r["prop_safe"] and r["qualified"]) else "⚠️"
            lines.append(
                f"• {gate} {r['strategy']}\n"
                f"   Tr: {r['trades']} | WR: {r['win_rate_pct']:.1f}% | Exp: {r['expectancy_r']:+.3f}R | "
                f"PF: {r['profit_factor']:.2f} | OOS: {r['oos_expectancy_r']:+.3f}R | DD: {r['max_dd_pct']:.1f}%"
            )

    lines.extend(["", "🏆 GOAL #1 — TOP 5 OVERALL MONTHLY RETURN"])
    for i, r in enumerate(by_monthly[:5], start=1):
        gate = "✅" if (r["prop_safe"] and r["qualified"]) else "⚠️"
        mc = r.get("the5ers_mc", {})
        inr_tag = ""
        if mc.get("valid"):
            r05 = mc["risk_050"]
            inr_tag = f" | ₹{r05['acct_25k']['net_mo_inr']:,.0f}/mo ($25K)"
        lines.append(
            f"{i}. {gate} {r['strategy']} ({r['division']})\n"
            f"   CMGR: {r['cmgr_pct']:+.2f}%/mo | DD: {r['max_dd_pct']:.1f}% | Tr/mo: {r['trades_per_month']:.1f}{inr_tag}"
        )

    lines.extend(["", "🎯 GOAL #2 — TOP 5 OVERALL EXPECTANCY (R / TRADE)"])
    for i, r in enumerate(by_expectancy[:5], start=1):
        gate = "✅" if (r["prop_safe"] and r["qualified"]) else "⚠️"
        lines.append(
            f"{i}. {gate} {r['strategy']} ({r['division']})\n"
            f"   Exp: {r['expectancy_r']:+.3f}R | PF: {r['profit_factor']:.2f} | "
            f"WR: {r['win_rate_pct']:.1f}% | OOS: {r['oos_expectancy_r']:+.3f}R"
        )

    if by_dual:
        top = by_dual[0]
        gate = "✅ PROP-SAFE" if (top["prop_safe"] and top["qualified"]) else "⚠️ DD BREACH"
        mc = top.get("the5ers_mc", {})
        inr_summary = ""
        if mc.get("valid"):
            r05 = mc["risk_050"]
            inr_summary = (
                f"\nThe5ers Pass: {r05['pass_pct']:.1f}% ({r05['median_months']:.0f}m) | "
                f"Real Net: ₹{r05['acct_10k']['net_mo_inr']:,.0f}/mo ($10K) | ₹{r05['acct_25k']['net_mo_inr']:,.0f}/mo ($25K)"
            )
        lines.extend([
            "",
            f"👑 DUAL-CROWN CHAMPION ({gate})",
            f"{top['strategy']} | {top['expectunity_r_month']:+.2f} R/mo | "
            f"CMGR {top['cmgr_pct']:+.2f}% | Exp {top['expectancy_r']:+.3f}R | "
            f"DD {top['max_dd_pct']:.2f}% | Score {top['arena_score']}/100{inr_summary}",
        ])

    return "\n".join(lines)


def chunk_telegram_message(text: str, max_len: int = cfg.TELEGRAM_MAX_CHARS) -> List[str]:
    if len(text) <= max_len:
        return [text]
    chunks: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for line in text.splitlines():
        add_len = len(line) + (1 if cur else 0)
        if cur_len + add_len > max_len and cur:
            chunks.append("\n".join(cur))
            cur = [line[:max_len]]
            cur_len = len(cur[0])
        else:
            cur.append(line)
            cur_len += add_len
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def send_telegram_report(text: str, bot_token: str = "", chat_id: str = "") -> bool:
    token = (bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = (chat_id or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not cid:
        print("[TG] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing — skipping Telegram push.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = chunk_telegram_message(text)
    ok_all = True
    for idx, chunk in enumerate(chunks, start=1):
        try:
            resp = requests.post(
                url,
                json={"chat_id": cid, "text": chunk, "disable_web_page_preview": True},
                timeout=20,
            )
            if resp.status_code != 200:
                safe_body = sanitize_secret_text(resp.text[:200], token)
                print(f"[TG ERR] Chunk {idx}/{len(chunks)} HTTP {resp.status_code}: {safe_body}")
                ok_all = False
        except requests.RequestException as exc:
            safe_exc = sanitize_secret_text(str(exc), token)
            print(f"[TG ERR] Chunk {idx}/{len(chunks)} network failure: {safe_exc}")
            ok_all = False
    return ok_all
