"""
Demon-Vanitas-Quant-Arena (v2.2 — Round 3 Grand Finals + 15m Gold FRVP Fix + Built-In The5ers Monte Carlo & INR)
Master Configuration
  - Option A Baseline: $10,000 starting equity compounding at uniform 0.5% risk ($50 initial)
  - Side-by-Side Prop-Payout Reset Metric + True High-Water-Mark Funded Survival & India INR Net Take-Home
  - Preserves ALL 5 Round 2 Finals (FINALS_A .. FINALS_E) + adds 3 Round 3 Grand Finals (FINALS_F .. FINALS_H)
  - Live-Validated v2.2 Filters: 1H Anti-Chop EMA13/55 Fan (>= 0.35 ATR) & Year-End Holiday Blackout
  - Fixes 15m Gold FRVP with Price-Scaled SL Caps (0.30% / 0.35% of Gold price) + 0-Credit Offline 15m Mode
  - Built-In 10,000-Trial Empirical The5ers High Stakes Monte Carlo + FY 2026-27 India Tax & INR Net Take-Home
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
# ASSET BASKET (CORE 6 PLAYBOOK PAIRS + BTC/USD; 7-PAIR CLEAN UNIVERSE)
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
GBPJPY_MAX_RISK_PCT: float = 0.005     # Playbook Hard Rule: NEVER > 0.50% on GBP/JPY
CRYPTO_VOL_CAP_RISK_PCT: float = 0.004  # Round 3 Volatility Cap for BTC/ETH in Trend VolCap
PROP_PAYOUT_SPLIT: float = 0.80         # The5ers / FTMO standard 80% funded profit split

# Playbook Execution & Circuit-Breaker Guardrails
MIN_SL_ATR_MULT: float = 0.80
MAX_SL_ATR_MULT: float = 4.50
GOLD_S2_MAX_SL_USD: float = 5.00        # Legacy Playbook Strategy 2 Hard Cap ($5.00)
GOLD_S2_1H_MAX_SL_USD: float = 18.0     # 1H ATR-scaled Gold FRVP research ceiling
GOLD_S2_MIN_SL_USD: float = 2.00        # Minimum SL floor so spread stays <= 12%
GOLD_S2_ROOM_TO_RUN_MULT: float = 2.20  # (VAH - VAL) >= 2.2x SL so 1:2R TP sits cleanly inside VA
MAX_SPREAD_TO_SL_RATIO: float = 0.12    # Hard Disqualifier: spread > 12% of SL distance
MAX_CHASE_R: float = 0.30               # Hard Disqualifier: gap/chase > 0.30R past signal close

# NEW v2.2: Price-Scaled 15m Gold FRVP SL Bounds (eliminates $5 cap freeze at $3,500-$5,595 Gold)
GOLD_15M_MIN_SL_PCT: float = 0.0010     # 0.10% floor (~$3.55 @ $3,550 Gold -> spread <= 12%)
GOLD_15M_MAX_SL_PCT_030: float = 0.0030 # 0.30% ceiling (~$10.65 @ $3,550 Gold -> ~0.07R friction)
GOLD_15M_MAX_SL_PCT_035: float = 0.0035 # 0.35% ceiling (~$12.40 @ $3,550 Gold)
GOLD_15M_ROOM_MULT_V22: float = 2.00    # (VAH - VAL) >= 2.0x SL inside fixed prior-day VA

# NEW v2.2: Live-Validated 1H Anti-Chop & Year-End Holiday Blackout Filters
MIN_EMA_FAN_ATR_V22: float = 0.35       # Rejects flat 1H EMA13/55 chop (e.g. Dec 31 Gold 0.03-0.17 ATR)
HOLIDAY_BLACKOUT_MMDD: Tuple[Tuple[int, int], ...] = (
    (12, 24),
    (12, 25),
    (12, 31),
    (1, 1),
)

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

# Tournament Qualification & Prop-Firm Survival Gates
MIN_TOTAL_TRADES: int = 50
MIN_TRADES_PER_PAIR: int = 12
MAX_PROP_TOTAL_DD_PCT: float = 10.0
MAX_PROP_DAILY_DD_PCT: float = 3.0

# ------------------------------------------------------------------------------
# BUILT-IN THE5ERS MONTE CARLO & INDIA INR NET TAKE-HOME SETTINGS (JAN 2027)
# ------------------------------------------------------------------------------
USD_INR_RATE: float = float(os.getenv("ARENA_USD_INR", "93.61395"))
THE5ERS_WITHDRAW_FEE_PCT: float = 0.035   # 3.5% The5ers withdrawal commission
RISE_FLAT_FEE_USD: float = 10.00          # RiseWorks Local INR flat payout fee
RISE_FX_MARGIN_PCT: float = 0.015         # RiseWorks 1.50% INR FX margin
INDIA_TAX_ZERO_REBATE_INR: float = 1_200_000.0  # FY 2026-27 New Tax Regime rebate <= ₹12L/yr
MC_TRIALS: int = int(os.getenv("ARENA_MC_TRIALS", "10000"))
MC_BLOCK_LEN: int = 2
MC_SEED: int = 42

# Telegram Settings
TELEGRAM_MAX_CHARS: int = 3850

# ------------------------------------------------------------------------------
# ROUND 2 + ROUND 3 GRAND FINALS — PAIR-GATED PURE ALL-STAR PORTFOLIOS
# Zero hybrid indicator mixing. Each pair trades strictly its assigned pure strategy.
# Optional `pair_risk_caps` allows per-pair volatility capping (e.g., 0.40% crypto).
# ------------------------------------------------------------------------------
FINALS_PORTFOLIOS: Dict[str, Dict] = {
    # --- ROUND 2 BENCHMARK FINALS (PRESERVED IDENTICALLY) ---
    "FINALS_A_Prop_Fortress": {
        "division": "finals",
        "playbook_family": "PAIR_GATED_ALLSTAR",
        "archetype": "R2 Finals A: Prop-Fortress (5/5 Yrs)",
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
        "archetype": "R2 Finals B: Max-Yield All-Star",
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
        "archetype": "R2 Finals C: Donchian Trio (No FX Chop)",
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
        "archetype": "R2 Finals D: Pure Playbook Core (S1+S3)",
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
        "archetype": "R2 Finals E: Gold + UJ + BTC Fortress",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("XAU/USD", "D1_London_NY_AsianRange_Break"),
            ("USD/JPY", "D1_Playbook_S3_EMA13_55_2Step"),
            ("BTC/USD", "D1_EMA13_55_Pullback_Pro"),
        ],
    },
    # --- NEW ROUND 3 GRAND FINALS (LIVE-VALIDATED ANTI-CHOP, HOLIDAY & VOLCAP) ---
    "FINALS_F_Fortress_v22": {
        "division": "finals",
        "playbook_family": "PAIR_GATED_ALLSTAR_V22",
        "archetype": "R3 Finals F: Fortress v2.2 (Anti-Chop + Holiday Shield)",
        "exit_mode": "pair_gated_pure",
        "assignments": [
            ("XAU/USD", "V22_AsianRange_HolidayShield"),
            ("USD/JPY", "V22_Playbook_S3_EMA13_55_AntiChop"),
            ("BTC/USD", "V22_EMA13_55_Pullback_AntiChop"),
            ("ETH/USD", "V22_SMC_Inducement_HolidayShield"),
            ("GBP/JPY", "V22_SMC_Inducement_HolidayShield"),
        ],
    },
    "FINALS_G_Trend_VolCap": {
        "division": "finals",
        "playbook_family": "S3_TREND_VOLCAP_V22",
        "archetype": "R3 Finals G: Trend Trio + 0.40% Crypto VolCap",
        "exit_mode": "open_sky_trail",
        "pair_risk_caps": {
            "BTC/USD": CRYPTO_VOL_CAP_RISK_PCT,
            "ETH/USD": CRYPTO_VOL_CAP_RISK_PCT,
        },
        "assignments": [
            ("XAU/USD", "V22_Donchian_ATR_HolidayShield"),
            ("BTC/USD", "V22_Donchian_ATR_HolidayShield"),
            ("ETH/USD", "V22_Donchian_ATR_HolidayShield"),
        ],
    },
    "FINALS_H_Apex_Fortress_Plus": {
        "division": "finals",
        "playbook_family": "PAIR_GATED_ALLSTAR_V22",
        "archetype": "R3 Finals H: Apex Fortress + Gold S3 + Crypto VolCap",
        "exit_mode": "pair_gated_pure",
        "pair_risk_caps": {
            "BTC/USD": CRYPTO_VOL_CAP_RISK_PCT,
            "ETH/USD": CRYPTO_VOL_CAP_RISK_PCT,
        },
        "assignments": [
            ("XAU/USD", "V22_AsianRange_HolidayShield"),
            ("XAU/USD", "V22_Playbook_S3_EMA13_55_AntiChop"),
            ("USD/JPY", "V22_Playbook_S3_EMA13_55_AntiChop"),
            ("BTC/USD", "V22_Donchian_ATR_HolidayShield"),
            ("ETH/USD", "V22_SMC_Inducement_HolidayShield"),
            ("GBP/JPY", "V22_SMC_Inducement_HolidayShield"),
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
