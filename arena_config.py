"""
Demon-Vanitas-Quant-Arena (v2 — Option A + 100% Playbook-Compliant)
Master Configuration
  - Option A Baseline: $10,000 starting equity compounding at uniform 0.5% risk ($50 initial)
  - Side-by-Side Prop-Payout Reset Metric: $10,000 account with monthly profit withdrawal ($50/R)
  - Dual Research Goals:
      Goal #1: Highest Prop-Safe Monthly Return (CMGR %) + Est. $10k Monthly Prop Payout
      Goal #2: Highest Net Expectancy (R / Trade) & Expectunity (R / Month)
"""

import os
from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple

# ------------------------------------------------------------------------------
# DATA & TIMEFRAME SETTINGS (MAX-DEPTH 1H RESEARCH)
# ------------------------------------------------------------------------------
TIMEFRAME: str = "1h"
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
TD_OUTPUTSIZE: int = 5000          # Maximum bars per request
TD_TIMEZONE: str = "UTC"           # Mandatory: aligns Forex (default Sydney) & Crypto (UTC)
TD_MAX_CALLS_PER_MIN: int = 7      # Safe ceiling below 8/min hard limit
TD_MIN_SECONDS_BETWEEN_CALLS: float = 8.6
TD_DAILY_CREDIT_CAP: int = 720     # 80-credit safety buffer under 800/day limit
TD_REQUEST_TIMEOUT_SEC: int = 30
TD_MAX_RETRIES: int = 4

CACHE_DIR: str = "data_cache"
REPORT_DIR: str = "reports"

# ------------------------------------------------------------------------------
# ASSET BASKET (CORE 6 PLAYBOOK PAIRS + 2 HIGH-BETA EXPANSION PAIRS)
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
    "XAG/USD",
]

PAIRS: List[str] = CORE_PAIRS + EXPANSION_PAIRS

# Playbook Correlation Clusters (blocks splitting risk across correlated pairs)
PAIR_CLUSTERS: Dict[str, Set[str]] = {
    "XAU/USD": {"USD", "METALS"},
    "XAG/USD": {"USD", "METALS"},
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
    "XAG/USD": {"spread_bps": 3.0, "slippage_bps": 0.8},
    "EUR/USD": {"spread_bps": 0.9, "slippage_bps": 0.2},
    "GBP/JPY": {"spread_bps": 1.8, "slippage_bps": 0.5},
    "GBP/USD": {"spread_bps": 1.1, "slippage_bps": 0.3},
    "USD/JPY": {"spread_bps": 1.1, "slippage_bps": 0.3},
}

# ------------------------------------------------------------------------------
# OPTION A EQUITY & PLAYBOOK RISK / EXECUTION GUARDRAILS
# ------------------------------------------------------------------------------
STARTING_EQUITY: float = 10_000.0  # Option A: $10,000 prop-scale baseline ($50 initial risk @ 0.5%)
RISK_PER_TRADE: float = float(os.getenv("ARENA_RISK_PCT", "0.005"))  # Uniform 0.5% risk
STRESS_RISK_PER_TRADE: float = 0.010  # Post-lock A+ 1.0% growth stress calculation
GBPJPY_MAX_RISK_PCT: float = 0.005    # Playbook Hard Rule: NEVER > 0.50% on GBP/JPY
PROP_PAYOUT_SPLIT: float = 0.80       # FTMO / The5ers standard 80% funded profit split

# Playbook Execution & Circuit-Breaker Guardrails
MIN_SL_ATR_MULT: float = 0.80         # Anti-choking SL floor (except Gold S2 hard $5 cap)
MAX_SL_ATR_MULT: float = 4.50         # Prevents bloated low-R stops
GOLD_S2_MAX_SL_USD: float = 5.00      # Playbook Strategy 2 Hard Rule: SL <= $5.00 on Gold
MAX_SPREAD_TO_SL_RATIO: float = 0.12  # Hard Disqualifier: spread > 12% of SL distance
MAX_CHASE_R: float = 0.30             # Hard Disqualifier: gap/chase > 0.30R past signal close

# Universal Physical Spread Blackout: 4:45 PM - 6:05 PM America/New_York (DST-aware)
# In 1H bar timestamps (bar open time), NY hours 16 (4-5 PM NY) & 17 (5-6 PM NY) span rollover
NY_ROLLOVER_BLACKOUT_NY_HOURS: Tuple[int, ...] = (16, 17)

# Playbook Multi-Trade, Correlation & Circuit Breakers
MAX_CONCURRENT_PORTFOLIO_TRADES: int = 2  # Hard Playbook Rule: Max 2 simultaneous trades (never 3!)
DAILY_HARD_STOP_PCT: float = 1.0          # Playbook Circuit Breaker: 1.0% (2-loss) daily hard stop
WEEKLY_PAUSE_STOP_PCT: float = 2.5        # Playbook Circuit Breaker: 2.5% weekly pause & review
MAX_HOLD_BARS: int = 168                  # Fast Swing target hold <= 1 week (168 1H bars)

# Playbook Hard +1.5R Trailing Floor (never move SL to BE or trail before +1.5R)
TRAILING_UNLOCK_R: float = 1.50
PARTIAL_BANK_R: float = 2.00

# Tournament Qualification & Prop-Firm Survival Gates (2026 FTMO / The5ers rules)
MIN_TOTAL_TRADES: int = 50            # Statistical significance floor across portfolio
MIN_TRADES_PER_PAIR: int = 12         # Per-pair qualification floor
MAX_PROP_TOTAL_DD_PCT: float = 10.0   # 10% static/absolute max loss limit
MAX_PROP_DAILY_DD_PCT: float = 3.0    # Strict cushion (covers 3% FTMO Swing & 5% High Stakes)

# Telegram Settings
TELEGRAM_MAX_CHARS: int = 3850        # Safe chunk boundary below Telegram's 4096 cap


@dataclass
class ArenaRunConfig:
    division: str = "all"             # all | div1 | div2 | div3
    pairs: List[str] = field(default_factory=lambda: list(PAIRS))
    timeframe: str = TIMEFRAME
    target_start: str = TARGET_START_DATE
    benchmark_start: str = BENCHMARK_START_DATE
    benchmark_end: str = BENCHMARK_END_DATE
    risk_per_trade: float = RISK_PER_TRADE
    fetch_only: bool = False
    offline: bool = False
    send_telegram: bool = True
