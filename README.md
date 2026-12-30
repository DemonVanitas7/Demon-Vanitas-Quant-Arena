# Demon-Vanitas-Quant-Arena v2 (Option A + 100% Playbook Compliant)

Isolated 1H quantitative research tournament built to discover your highest-return and highest-expectancy setups **without breaking a single Playbook rule** and without touching live execution repos (Repo 3 & Repo 4 stay frozen).

## Option A + Real Prop-Payout Model
- **Option A Compounding (`$10,000` baseline @ `0.5%` = `$50` start):** Keeps Year 1 and Year 5 on equal percentage footing so `CMGR %`, `Max DD %`, and `Expectancy R` stay 100% undistorted.
- **Side-by-Side `$10,000` Prop-Payout Reset Column:** Simulates monthly profit withdrawal back to `$10,000` (shrinking risk below `$50` in drawdown, capping at `$50` after reset) and reports estimated **Monthly Net Payout at 80% Split (`$`)**.

## Strict Playbook Guardrails Enforced
- **Zero Hybrid Mixing:** Division 1 is pure EMA/Trend (zero SMC/FRVP/Fib); Division 2 is pure Core SMC/ICT + 1 External 4H Fib location filter (zero EMA/FRVP); Division 3 is pure FRVP & Volatility (zero EMA/SMC/Fib).
- **Exact Playbook Benchmarks Seeded:**
  - `D1_Playbook_S3_EMA13_55_2Step` (2-step Booming Bulls 1H rule + angled 55 EMA + `Vol >= 20 MA` + `13 EMA` trail past `1:2R`)
  - `D2_Playbook_S1_Core_SMC_OTE` (Pure 4H SMC + Sweep + closed 1H CHoCH + External 4H Fib Discount/Premium + `Vol >= 20 MA`)
  - `D3_Playbook_S2_Gold_FRVP_Trap` (**Gold XAU/USD only**, prior 24h VAH/VAL fakeout, London/NY only, **Hard SL `<= $5.00`**, **Fixed `1:2R` TP**)
- **Risk & Execution Shields:** Uniform `0.5%` risk (`GBP/JPY` capped `<= 0.50%` even in `1.0%` Stress Mode), **Max 2 simultaneous trades (never 3)**, zero correlated cluster stacking until Trade #1 unlocks past `+1.5R`, **Daily `-1.0%` hard stop**, **Weekly `-2.5%` pause**, DST-aware **NY Rollover blackout (`4:45–6:05 PM NY`)**, **Anti-Chase `<= 0.30R`**, **Spread `<= 12%` of SL**, and **Hard `+1.5R` trailing floor**.

## Dual Separate Reports (GitHub Actions Artifact + Telegram)
1. `reports/monthly_return_report.md` & `.csv` — Goal #1 (Option A `CMGR %`, `$10k` Net80 Prop Payout, 24-month matrix)
2. `reports/expectancy_report.md` & `.csv` — Goal #2 (Net Expectancy `R`, Expectunity `R/mo`, PF, SQN, IS vs OOS)
3. `reports/pair_strategy_matrix.csv` & `reports/arena_leaderboard.json` — All-Star Per-Pair Champions
