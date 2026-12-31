"""
Demon-Vanitas-Quant-Arena (v2.1 — Round 2 Finals + Upgraded Pure FRVP + Security Patched)
Master Configuration
 - Option A Baseline: $10,000 starting equity compounding at uniform 0.5% risk ($50 initial)
 - Side-by-Side Prop-Payout Reset Metric: $10,000 account with monthly profit withdrawal ($50/R)
 - Removes dead XAG/USD (404 on Twelve Data) -> clean 7-pair 1H universe matching cached Parquet
 - Adds 4 Pair-Gated Pure Finals Portfolios (FINALS_A .. FINALS_D)
 - Adds Upgraded Gold FRVP Trap v2.1 (Fixed Prior-Day UTC VA + Limit Retest + Stop-Hunt Buffer
   + Balanced Value & Acceptance Vetos + Room-to-Run >= 2.2x SL + Vol >= 1.25)
 - Adds optional 15m Gold FRVP Lab mode (gold_15m_lab) for direct 15-minute validation
"""

import os
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

# ------------------------------------------------------------------------------
# DATA & TIMEFRAME SETTINGS
# ------------------------------------------------------------------------------
TIMEFRAME: str = "1h"
GOLD_LAB_TIMEFRAME: str = "15min"
GOLD_LAB_TARGET_START: str = "2024-01-01"
GOLD_LAB_BENCHMARK_START: str = "2024-02-01"

# Pull maximum available 1H history back to 2020-01-01 (stops gracefully at earliest bar)
TARGET_START_DATE: str = "2020-01-01"
# Primary 5-year tournament benchmark window
BENCHMARK_START_DATE: str = "2022-01-01"
BENCHMARK_END_DATE: str = "2026-12-31"
# Walk-Forward Out-of-Sample Split (anti-curve-fitting check)
IS_END_DATE: str = "2024-12-31"
OOS_START_DATE: str = "2025-01-01"

# Twelve Data Dedicated Key Maximizer (Basic plan: 8 credits/min, 800/day)
TD_BASE_URL: str = "https://api.twelvedata.com"
TD_OUTPUTSIZE: int = 5000
TD_TIMEZONE: str = "UTC"
TD_MAX_CALLS_PER_MIN: int = 7
TD_MIN_SECONDS_BETWEEN_CALLS: float = 8.6
TD_DAILY_CREDIT_CAP: int = 720
TD_REQUEST_TIMEOUT_SEC: int = 30
TD_MAX_RETRIES: int = 4

CACHE_DIR: str = "data_cache"
REPORT_DIR: str = "reports"

# ------------------------------------------------------------------------------
# ASSET BASKET (CORE 6 PLAYBOOK PAIRS + BTC/USD; XAG/USD REMOVED AFTER 404)
# ------------------------------------------------------------------------------
CORE_PAIRS: List[str] = [
    "XAU/USD",
    "ETH/USD",
    "EUR/USD",
    "GBP/JPY",
    "GBP/USD",
    "USD/JPY",
]

EXPANSION_PAIRS: List[str] = [
    "BTC/USD",
]

PAIRS: List[str] = CORE_PAIRS + EXPANSION_PAIRS

# Playbook Correlation Clusters (blocks splitting risk across correlated pairs)
PAIR_CLUSTERS: Dict[str, Set[str]] = {
    "XAU/USD": {"USD", "METALS"},
    "EUR/USD": {"USD", "EUR"},
    "GBP/USD": {"USD", "GBP"},
    "USD/JPY": {"USD", "JPY"},
    "GBP/JPY": {"GBP", "JPY"},
    "ETH/USD": {"USD", "CRYPTO"},
    "BTC/USD": {"USD", "CRYPTO"},
}

# Realistic broker friction in basis points (1 bp = 0.01% of price)
# Applied BOTH on entry and exit (round-trip = spread + 2 * slippage)
PAIR_FRICTION_BPS: Dict[str, Dict[str, float]] = {
    "XAU/USD": {"spread_bps": 1.4, "slippage_bps": 0.4},
    "ETH/USD": {"spread_bps": 4.5, "slippage_bps": 1.5},
    "BTC/USD": {"spread_bps": 3.5, "slippage_bps": 1.2},
    "EUR/USD": {"spread_bps": 0.9, "slippage_bps": 0.2},
    "GBP/JPY": {"spread_bps": 1.8, "slippage_bps": 0.5},
    "GBP/USD": {"spread_bps": 1.1, "slippage_bps": 0.3},
    "USD/JPY": {"spread_bps": 1.1, "slippage_bps": 0.3},
}

# ------------------------------------------------------------------------------
# OPTION A EQUITY & PLAYBOOK RISK / EXECUTION GUARDRAILS
# ------------------------------------------------------------------------------
STARTING_EQUITY: float = 10_000.0
RISK_PER_TRADE: float = float(os.getenv("ARENA_RISK_PCT", "0.005"))
STRESS_RISK_PER_TRADE: float = 0.010
GBPJPY_MAX_RISK_PCT: float = 0.005  # Playbook Hard Rule: NEVER > 0.50% on GBP/JPY
PROP_PAYOUT_SPLIT: float = 0.80     # FTMO / The5ers standard 80% funded profit split

# Playbook Execution & Circuit-Breaker Guardrails
MIN_SL_ATR_MULT: float = 0.80
MAX_SL_ATR_MULT: float = 4.50
GOLD_S2_MAX_SL_USD: float = 5.00    # Playbook Strategy 2 Hard Cap ($5.00 on 5m/15m Gold)
GOLD_S2_1H_MAX_SL_USD: float = 18.0 # 1H ATR-scaled Gold FRVP research ceiling
GOLD_S2_MIN_SL_USD: float = 2.00    # Minimum SL floor so spread stays <= 12%
GOLD_S2_ROOM_TO_RUN_MULT: float = 2.20  # (VAH - VAL) >= 2.2x SL so 1:2R TP sits cleanly inside VA
MAX_SPREAD_TO_SL_RATIO: float = 0.12    # Hard Disqualifier: spread > 12% of SL distance
MAX_CHASE_R: float = 0.30               # Hard Disqualifier: gap/chase > 0.30R past signal close

# Universal Physical Spread Blackout: 4:45 PM - 6:05 PM America/New_York (DST-aware)
NY_ROLLOVER_BLACKOUT_NY_HOURS: Tuple[int, ...] = (16, 17)

# Playbook Multi-Trade, Correlation & Circuit Breakers
MAX_CONCURRENT_PORTFOLIO_TRADES: int = 2  # Hard Playbook Rule: Max 2 simultaneous trades
DAILY_HARD_STOP_PCT: float = 1.0          # Playbook Circuit Breaker: 1.0% (2-loss) daily hard stop
WEEKLY_PAUSE_STOP_PCT: float = 2.5        # Playbook Circuit Breaker: 2.5% weekly pause & review
MAX_HOLD_BARS: int = 168                  # 1H Fast Swing max hold <= 1 week (168 bars)
MAX_HOLD_BARS_15M: int = 48               # 15m Gold FRVP intraday max hold <= 12 hours (48 bars)

# Playbook Hard +1.5R Trailing Floor (never move SL to BE or trail before +1.5R)
TRAILING_UNLOCK_R: float = 1.50
PARTIAL_BANK_R: float = 2.00

# Tournament Qualification & Prop-Firm Survival Gates (2026 FTMO / The5ers rules)
MIN_TOTAL_TRADES: int = 50
MIN_TRADES_PER_PAIR: int = 12
MAX_PROP_TOTAL_DD_PCT: float = 10.0
MAX_PROP_DAILY_DD_PCT: float = 3.0

# Telegram Settings
TELEGRAM_MAX_CHARS: int = 3850

# ------------------------------------------------------------------------------
# ROUND 2 FINALS — PAIR-GATED PURE ALL-STAR PORTFOLIOS (ZERO HYBRID MIXING)
# Each pair trades strictly its assigned pure strategy; all Playbook portfolio
# guardrails (Max 2 trades, zero correlation stacking until +1.5R, daily/weekly
# circuit breakers, GBP/JPY <= 0.50% cap) are enforced chronologically.
# ------------------------------------------------------------------------------
FINALS_PORTFOLIOS: Dict[str, Dict] = {
    "FINALS_A_Prop_Fortress": {
        "division": "finals",
        "playbook_family": "PAIR_GATED_ALLSTAR",
        "archetype": "Finals A: Prop-Fortress (Lowest DD)",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("XAU/USD", "D1_London_NY_AsianRange_Break"),
            ("USD/JPY", "D1_Playbook_S3_EMA13_55_2Step"),
            ("BTC/USD", "D1_EMA13_55_Pullback_Pro"),
            ("ETH/USD", "D2_SMC_Inducement_OB_Pure"),
            ("GBP/JPY", "D2_SMC_Inducement_OB_Pure"),
        ],
    },
    "FINALS_B_Max_Yield_AllStar": {
        "division": "finals",
        "playbook_family": "PAIR_GATED_ALLSTAR",
        "archetype": "Finals B: Max-Yield All-Star",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("XAU/USD", "D3_FRVP_ValueArea_Breakout_Pure"),
            ("USD/JPY", "D1_Playbook_S3_EMA13_55_2Step"),
            ("BTC/USD", "D1_EMA13_55_Pullback_Pro"),
            ("ETH/USD", "D1_Donchian_ATR_Runner"),
            ("EUR/USD", "D3_FRVP_ValueArea_Breakout_Pure"),
            ("GBP/JPY", "D2_SMC_Inducement_OB_Pure"),
        ],
    },
    "FINALS_C_Pure_Trend_Trio": {
        "division": "finals",
        "playbook_family": "S3_EMA_TREND",
        "archetype": "Finals C: Donchian Trio (No FX Chop)",
        "exit_mode": "open_sky_trail",
        "assignments": [
            ("XAU/USD", "D1_Donchian_ATR_Runner"),
            ("BTC/USD", "D1_Donchian_ATR_Runner"),
            ("ETH/USD", "D1_Donchian_ATR_Runner"),
        ],
    },
    "FINALS_D_Playbook_Core_S1_S3": {
        "division": "finals",
        "playbook_family": "PLAYBOOK_S1_S3",
        "archetype": "Finals D: Pure Playbook Core (S1+S3)",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("USD/JPY", "D1_Playbook_S3_EMA13_55_2Step"),
            ("XAU/USD", "D2_Playbook_S1_Core_SMC_OTE"),
            ("XAU/USD", "D1_Playbook_S3_EMA13_55_2Step"),
        ],
    },
    "FINALS_E_Gold_Elite_Trio": {
        "division": "finals",
        "playbook_family": "GOLD_PURE_SPECIALIST",
        "archetype": "Finals E: Gold + UJ + BTC Fortress",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("XAU/USD", "D1_London_NY_AsianRange_Break"),
            ("USD/JPY", "D1_Playbook_S3_EMA13_55_2Step"),
            ("BTC/USD", "D1_EMA13_55_Pullback_Pro"),
        ],
    },
}


@dataclass
class ArenaRunConfig:
    division: str = "all"  # all | finals | div1 | div2 | div3
    pairs: List[str] = field(default_factory=lambda: list(PAIRS))
    timeframe: str = TIMEFRAME
    target_start: str = TARGET_START_DATE
    benchmark_start: str = BENCHMARK_START_DATE
    benchmark_end: str = BENCHMARK_END_DATE
    risk_per_trade: float = RISK_PER_TRADE
    fetch_only: bool = False
    offline: bool = False
    send_telegram: bool = True
