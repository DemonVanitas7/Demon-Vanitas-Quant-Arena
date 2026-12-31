# Demon-Vanitas-Quant-Arena v2.1 (Round 2 Finals + Upgraded Pure FRVP)

Isolated quantitative research tournament built on top of your cached 348,960-bar 1H dataset (**0 Twelve Data credits, <60s runtime** in `offline_cached` mode) while keeping live Repo 3 and Repo 4 frozen for your remaining lock trades.

## What's Upgraded in v2.1
1. **Round 2 Pair-Gated Pure All-Star Finals (`FINALS_A` – `FINALS_E`):** Evaluates 5 pair-gated pure portfolios built from Round 1's 11 dual-regime (`IS > 0` & `OOS > 0`) prop-safe gems under strict Playbook portfolio guardrails (`Max 2 trades`, zero correlation stacking until `+1.5R`, Daily `-1.0%` / Weekly `-2.5%` circuit breakers, `GBP/JPY <= 0.50%` cap).
2. **Upgraded Pure Gold FRVP Trap v2.1 (Zero Hybrid Mixing):**
   - **Fixed Prior-Day UTC Session VAH/VAL** locked horizontally across the entire next day.
   - **Limit Retest Entry at VAH/VAL** (valid 3 bars; auto-cancels if price runs away `>= 1R` without tagging limit).
   - **Generous Stop-Hunt Cushion** beyond the sweep wick (`>= $1.25–$1.50`).
   - **Balanced Value & Acceptance Vetos** (blocks fading runaway value-migration days and 2-bar outside closes).
   - **Room-to-Run Inside VA** (`(VAH - VAL) >= 2.2 × SL`) + **Absorption Volume** (`Vol >= 1.25× 20 MA`).
   - Tests both **Hard `<= $5.00` SL** (`D3_Playbook_S2_Gold_FRVP_v21_Limit5`) and **1H ATR-Scaled SL** (`D3_Gold_FRVP_Trap_v21_LimitATR`).
3. **Optional 15-Minute Gold FRVP Lab (`mode = gold_15m_lab`):** Pulls real `15min` XAU/USD history (~10–15 Twelve Data credits) and runs a head-to-head showdown between Legacy Close (`$0.35` buffer) and Upgraded Limit-Retest v2.1 (`$1.25` buffer + vetos).
4. **Security & Data Hygiene Patch:** Removes dead `XAG/USD` (404) and strips `apikey=...` from all error logs and JSON outputs.
