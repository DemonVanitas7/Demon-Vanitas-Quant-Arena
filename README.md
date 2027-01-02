# Demon-Vanitas-Quant-Arena v2.2 (Round 3 Grand Finals + 15m Gold FRVP Fix + Built-In The5ers Monte Carlo & India INR)

Isolated quantitative research tournament built directly on top of your cached **348,960-bar 1H** and **60,000-bar 15m Gold** datasets (**0 Twelve Data credits, <60s runtime**) while keeping live Repo 3 and Repo 4 strictly frozen for your remaining `20/20` lock trades.

## What's Upgraded in v2.2
1. **Round 3 Pair-Gated Grand Finals (`FINALS_F` – `FINALS_H`) alongside all 5 Round 2 Benchmarks (`FINALS_A` – `FINALS_E`):**
   - **`FINALS_F_Fortress_v22`:** Upgrades `FINALS_A`'s `5/5`-year core with live-validated **`1H` Anti-Chop (`EMA13/55 Fan >= 0.35 ATR`)** and **Year-End Holiday Blackout (`Dec 24–25`, `Dec 31–Jan 1` UTC)**.
   - **`FINALS_G_Trend_VolCap`:** Upgrades `FINALS_C` (`+0.304R` OOS, `10.05%` DD) with a **`0.40%` Crypto Volatility Risk Cap** on `BTC/USD` & `ETH/USD` (`0.50%` on Gold) + Holiday Shield to pull Max DD cleanly below `10%`.
   - **`FINALS_H_Apex_Fortress_Plus`:** Combines `XAU/USD` Asian Range Break + Playbook S3 Anti-Chop, `USD/JPY` Playbook S3 Anti-Chop, `BTC/USD` Donchian (`0.40%` cap), and `ETH/USD` + `GBP/JPY` Pure SMC Inducement OB.
2. **Price-Scaled 15m Gold FRVP Ablation Lab (`mode = gold_15m_lab_offline` — `0` Credits!):**
   - Fixes the 6–19 month `$5.00` SL freeze at `$3,500–$5,595` Gold by introducing dynamic **`0.30%` and `0.35%` price-scaled SL ceilings** (slashing round-trip spread drag from `-0.184R` to `~-0.065R`).
   - Runs a 4-way showdown on your already-cached `XAU_USD_15min.parquet`: Legacy `$5` Close vs. v2.2 `0.30%` Close+Vetos vs. v2.2 `0.30%` Limit Retest+Vetos vs. v2.2 `0.35%` Close (No Veto).
3. **Built-In 10,000-Trial Empirical The5ers Monte Carlo & India INR Net Take-Home (`reports/the5ers_monte_carlo_inr.md` & `.csv`):**
   - Automatically simulates **The5ers High Stakes Classic (`8%+5%`, `10%` Static DD)** pass probability, median pass months, **12-Month High-Water-Mark Funded Survival %**, and **Real Net Take-Home in USD & INR** (`₹93.61/USD`, `80%` split, `3.5%` firm fee, Rise `$10 + 1.50%` FX, FY 2026-27 India New Tax Regime `₹0` up to `₹12L/yr`) on `$10K` and `$25K` accounts at `0.50%` and `0.65%` risk.
4. **Full Security Hardening & Zero-Credit Cache Reuse:**
   - Redacts both `TWELVEDATA_API_KEY` and `TELEGRAM_BOT_TOKEN` from all logs/errors.
   - Preserves `td-1h-cache-v2-` cache keys in `.github/workflows/run_arena.yml` so both 1H and 15m Parquet files load instantly at **0 API credits**.

## Quick Run Guide (GitHub Actions)
1. Replace the files in your repository with the v2.2 files (place `run_arena.yml` inside `.github/workflows/run_arena.yml`).
2. **Run 1H Round 3 Grand Finals (`0` credits, `<60s`):** Actions → `Run workflow` → `division = all`, `mode = offline_cached`, `risk_pct = 0.005`.
3. **Run 15m Gold FRVP Ablation Lab (`0` credits, `<15s`):** Actions → `Run workflow` → `mode = gold_15m_lab_offline`, `risk_pct = 0.005`.
