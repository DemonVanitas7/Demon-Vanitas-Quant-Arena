"""
Twelve Data Max-Depth Fetcher & Parquet Cache Manager (v2.2 — Security Hardened)
- Sanitizes ALL exception and log strings so `apikey=...` can NEVER leak into logs or JSON!
- Supports both 1H (cached 348,960 bars) and 15min (cached 60,000 Gold bars) offline & live modes.
- Maximizes dedicated Twelve Data key safely (7 req/min token window, 720/day cap).
- Forces timezone=UTC so Forex and Crypto align cleanly.
"""

from __future__ import annotations

import json
import os
import re
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

import arena_config as cfg

_APIKEY_RE = re.compile(r"(apikey=)[^&\s\'\"]+", flags=re.IGNORECASE)
_TG_BOT_RE = re.compile(r"(bot)[0-9]+:[A-Za-z0-9_-]+", flags=re.IGNORECASE)


def sanitize_secret_text(text: str, secret_value: str = "") -> str:
    """Redact apikey query params, Telegram bot tokens, and raw secret strings."""
    cleaned = _APIKEY_RE.sub(r"\1***REDACTED***", str(text))
    cleaned = _TG_BOT_RE.sub(r"\1***REDACTED***", cleaned)
    if secret_value and len(secret_value.strip()) >= 6:
        cleaned = cleaned.replace(secret_value.strip(), "***REDACTED***")
    return cleaned


def _symbol_slug(symbol: str) -> str:
    return symbol.replace("/", "_").replace(" ", "_").upper()


class RateLimiter:
    """Rolling 60-second & daily credit governor for Twelve Data Basic (8/min, 800/day)."""

    def __init__(
        self,
        max_per_min: int = cfg.TD_MAX_CALLS_PER_MIN,
        min_gap_sec: float = cfg.TD_MIN_SECONDS_BETWEEN_CALLS,
        daily_cap: int = cfg.TD_DAILY_CREDIT_CAP,
    ) -> None:
        self.max_per_min = max_per_min
        self.min_gap_sec = min_gap_sec
        self.daily_cap = daily_cap
        self.timestamps: deque[float] = deque()
        self.credits_used: int = 0
        self._last_call: float = 0.0

    def remaining_daily(self) -> int:
        return max(0, self.daily_cap - self.credits_used)

    def wait_for_slot(self, credits: int = 1) -> None:
        if self.credits_used + credits > self.daily_cap:
            raise RuntimeError(
                f"Daily Twelve Data credit safety cap ({self.daily_cap}) reached. "
                f"Cached data will be used."
            )
        now = time.monotonic()
        gap = now - self._last_call
        if self._last_call > 0 and gap < self.min_gap_sec:
            time.sleep(self.min_gap_sec - gap)

        while True:
            now = time.monotonic()
            while self.timestamps and (now - self.timestamps[0]) >= 61.0:
                self.timestamps.popleft()
            if len(self.timestamps) + credits <= self.max_per_min:
                break
            sleep_for = 61.5 - (now - self.timestamps[0])
            if sleep_for > 0:
                time.sleep(sleep_for)

        call_time = time.monotonic()
        for _ in range(credits):
            self.timestamps.append(call_time)
        self._last_call = call_time
        self.credits_used += credits


class TwelveDataClient:
    """Robust REST client for Twelve Data historical pagination with strict secret redaction."""

    def __init__(self, api_key: str, limiter: Optional[RateLimiter] = None) -> None:
        self.api_key = api_key.strip()
        self.limiter = limiter or RateLimiter()
        self.session = requests.Session()

    def _get(self, endpoint: str, params: Dict[str, str | int]) -> Dict:
        url = f"{cfg.TD_BASE_URL}/{endpoint.lstrip('/')}"
        req_params = dict(params)
        req_params["apikey"] = self.api_key

        last_err: Optional[str] = None
        for attempt in range(1, cfg.TD_MAX_RETRIES + 1):
            self.limiter.wait_for_slot(credits=1)
            try:
                resp = self.session.get(
                    url, params=req_params, timeout=cfg.TD_REQUEST_TIMEOUT_SEC
                )
                if resp.status_code == 429:
                    wait_sec = 62.0 * attempt
                    print(f"[TD 429] Rate limited on {endpoint}. Cooling {wait_sec:.0f}s...")
                    time.sleep(wait_sec)
                    continue
                if resp.status_code == 404:
                    return {"status": "error", "code": 404, "message": f"404 Not Found for {endpoint}"}
                resp.raise_for_status()
                payload = resp.json()
            except (requests.RequestException, ValueError) as exc:
                safe_exc = sanitize_secret_text(str(exc), self.api_key)
                last_err = safe_exc
                backoff = min(30.0, 3.0 * attempt)
                print(f"[TD NET] Attempt {attempt}/{cfg.TD_MAX_RETRIES} failed: {safe_exc}. Sleeping {backoff}s...")
                time.sleep(backoff)
                continue

            if isinstance(payload, dict) and payload.get("status") == "error":
                code = int(payload.get("code", 0) or 0)
                msg = sanitize_secret_text(str(payload.get("message", "Unknown Twelve Data error")), self.api_key)
                if code == 429 or "run out of API credits for the current minute" in msg.lower():
                    print(f"[TD LIMIT] Minute cap hit: {msg}. Sleeping 62s...")
                    time.sleep(62.0)
                    continue
                if "daily" in msg.lower() and "credit" in msg.lower():
                    raise RuntimeError(f"Twelve Data daily quota exhausted: {msg}")
                return {"status": "error", "code": code, "message": msg}

            return payload

        raise RuntimeError(f"Twelve Data request failed after retries: {last_err}")

    def fetch_earliest_timestamp(self, symbol: str, interval: str = cfg.TIMEFRAME) -> Optional[pd.Timestamp]:
        payload = self._get(
            "earliest_timestamp",
            {"symbol": symbol, "interval": interval, "timezone": cfg.TD_TIMEZONE},
        )
        if not isinstance(payload, dict) or payload.get("status") == "error":
            return None
        dt_str = payload.get("datetime")
        if not dt_str:
            return None
        try:
            return pd.to_datetime(dt_str, utc=True)
        except Exception:
            return None

    def fetch_chunk(
        self,
        symbol: str,
        interval: str = cfg.TIMEFRAME,
        end_date: Optional[str] = None,
        start_date: Optional[str] = None,
        outputsize: int = cfg.TD_OUTPUTSIZE,
    ) -> pd.DataFrame:
        params: Dict[str, str | int] = {
            "symbol": symbol,
            "interval": interval,
            "outputsize": outputsize,
            "timezone": cfg.TD_TIMEZONE,
            "order": "ASC",
        }
        if end_date:
            params["end_date"] = end_date
        if start_date:
            params["start_date"] = start_date

        payload = self._get("time_series", params)
        if not isinstance(payload, dict) or payload.get("status") == "error":
            msg = sanitize_secret_text(
                payload.get("message", "no data") if isinstance(payload, dict) else "bad response",
                self.api_key,
            )
            print(f"[TD INFO] {symbol} ({interval}) chunk ({start_date}..{end_date}) returned no rows: {msg}")
            return pd.DataFrame()

        values = payload.get("values")
        if not values:
            return pd.DataFrame()

        return _clean_ohlcv(pd.DataFrame(values))


def _clean_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize OHLCV columns, UTC timestamps, numeric types, and candle integrity."""
    if df is None or df.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    work = df.copy()
    if "datetime" in work.columns:
        work["datetime"] = pd.to_datetime(work["datetime"], utc=True, errors="coerce")
        work = work.dropna(subset=["datetime"]).set_index("datetime")
    elif not isinstance(work.index, pd.DatetimeIndex):
        work.index = pd.to_datetime(work.index, utc=True, errors="coerce")
        work = work[~work.index.isna()]
    else:
        if work.index.tz is None:
            work.index = work.index.tz_localize("UTC")
        else:
            work.index = work.index.tz_convert("UTC")

    for col in ("open", "high", "low", "close"):
        if col not in work.columns:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
        work[col] = pd.to_numeric(work[col], errors="coerce")

    if "volume" not in work.columns:
        work["volume"] = 0.0
    else:
        work["volume"] = pd.to_numeric(work["volume"], errors="coerce").fillna(0.0)

    work = work[["open", "high", "low", "close", "volume"]].dropna(
        subset=["open", "high", "low", "close"]
    )
    valid_px = (
        (work["open"] > 0)
        & (work["high"] > 0)
        & (work["low"] > 0)
        & (work["close"] > 0)
    )
    work = work[valid_px]

    work["high"] = np.maximum(work["high"], np.maximum(work["open"], work["close"]))
    work["low"] = np.minimum(work["low"], np.minimum(work["open"], work["close"]))

    work = work[~work.index.duplicated(keep="last")].sort_index()
    return work


def detect_volume_mode(df: pd.DataFrame) -> str:
    """Return 'real' if symbol provides meaningful exchange volume, else 'range_proxy'."""
    if df.empty or "volume" not in df.columns:
        return "range_proxy"
    non_zero_ratio = float((df["volume"] > 0).mean())
    return "real" if non_zero_ratio >= 0.25 else "range_proxy"


def load_or_fetch_pair(
    symbol: str,
    client: Optional[TwelveDataClient],
    cache_dir: str = cfg.CACHE_DIR,
    target_start: str = cfg.TARGET_START_DATE,
    interval: str = cfg.TIMEFRAME,
    offline: bool = False,
    max_pages: int = 14,
) -> Tuple[pd.DataFrame, Dict]:
    """
    Loads cached parquet/CSV if present, tops up newest bars incrementally,
    or backfills backward in 5,000-bar chunks to target_start / earliest available.
    """
    cdir = Path(cache_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    slug = _symbol_slug(symbol)
    pq_path = cdir / f"{slug}_{interval}.parquet"
    csv_path = cdir / f"{slug}_{interval}.csv"
    meta_path = cdir / f"{slug}_{interval}.meta.json"

    cached = pd.DataFrame()
    if pq_path.exists():
        try:
            cached = _clean_ohlcv(pd.read_parquet(pq_path))
        except Exception as exc:
            print(f"[CACHE WARN] Failed reading {pq_path}: {exc}. Trying CSV fallback.")
            cached = pd.DataFrame()
    if cached.empty and csv_path.exists():
        try:
            cached = _clean_ohlcv(pd.read_csv(csv_path, index_col=0))
        except Exception as exc:
            print(f"[CACHE WARN] Failed reading {csv_path}: {exc}. Will rebuild.")
            cached = pd.DataFrame()

    target_start_ts = pd.to_datetime(target_start, utc=True)
    now_utc = pd.Timestamp(datetime.now(timezone.utc)).floor("h")

    if offline or client is None:
        meta = _build_meta(symbol, interval, cached, source="offline_cache")
        return cached, meta

    frames: List[pd.DataFrame] = []
    if not cached.empty:
        frames.append(cached)

    # 1) Incremental forward sync if cache exists and is stale by >= 2 hours
    if not cached.empty:
        last_ts = cached.index.max()
        if (now_utc - last_ts) >= pd.Timedelta(hours=2) and client.limiter.remaining_daily() > 0:
            fwd_start = (last_ts + pd.Timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
            print(f"[SYNC FWD] {symbol} ({interval}): fetching bars after {fwd_start}...")
            fwd_df = client.fetch_chunk(symbol, interval=interval, start_date=fwd_start)
            if not fwd_df.empty:
                frames.append(fwd_df)

    # 2) Backward deep backfill toward target_start (or earliest available timestamp)
    current_earliest = cached.index.min() if not cached.empty else None
    need_backfill = current_earliest is None or (current_earliest > target_start_ts + pd.Timedelta(days=14))

    if need_backfill and client.limiter.remaining_daily() >= 2:
        earliest_avail = client.fetch_earliest_timestamp(symbol, interval=interval)
        effective_floor = target_start_ts
        if earliest_avail is not None and earliest_avail > effective_floor:
            effective_floor = earliest_avail
            print(f"[TD FLOOR] {symbol} ({interval}) earliest available = {earliest_avail.strftime('%Y-%m-%d')}")

        cursor_end: Optional[pd.Timestamp] = (
            current_earliest - pd.Timedelta(seconds=1) if current_earliest is not None else now_utc
        )

        for page in range(1, max_pages + 1):
            if client.limiter.remaining_daily() <= 0:
                print(f"[TD CAP] Daily credit cap reached during {symbol} backfill.")
                break
            if cursor_end is not None and cursor_end <= effective_floor:
                break

            end_str = cursor_end.strftime("%Y-%m-%d %H:%M:%S") if cursor_end is not None else None
            print(f"[BACKFILL {page}/{max_pages}] {symbol} ({interval}) <= {end_str} (credits left: {client.limiter.remaining_daily()})")
            chunk = client.fetch_chunk(symbol, interval=interval, end_date=end_str, outputsize=cfg.TD_OUTPUTSIZE)
            if chunk.empty:
                break

            frames.append(chunk)
            chunk_min = chunk.index.min()
            if cursor_end is not None and chunk_min >= cursor_end:
                break

            cursor_end = chunk_min - pd.Timedelta(seconds=1)
            if len(chunk) < int(cfg.TD_OUTPUTSIZE * 0.85):
                break

    merged = _clean_ohlcv(pd.concat(frames)) if frames else pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    if not merged.empty:
        try:
            merged.to_parquet(pq_path)
        except Exception:
            merged.to_csv(csv_path)

    meta = _build_meta(symbol, interval, merged, source="twelvedata_cached")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return merged, meta


def _build_meta(symbol: str, interval: str, df: pd.DataFrame, source: str) -> Dict:
    vol_mode = detect_volume_mode(df)
    if df.empty:
        return {
            "symbol": symbol,
            "interval": interval,
            "bars": 0,
            "start_utc": None,
            "end_utc": None,
            "volume_mode": vol_mode,
            "source": source,
        }
    return {
        "symbol": symbol,
        "interval": interval,
        "bars": int(len(df)),
        "start_utc": df.index.min().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "end_utc": df.index.max().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "volume_mode": vol_mode,
        "source": source,
    }


def load_universe(
    pairs: List[str],
    api_key: Optional[str] = None,
    cache_dir: str = cfg.CACHE_DIR,
    target_start: str = cfg.TARGET_START_DATE,
    interval: str = cfg.TIMEFRAME,
    offline: bool = False,
    max_pages: int = 14,
) -> Tuple[Dict[str, pd.DataFrame], Dict[str, Dict], int]:
    """Load/fetch the asset universe and return (data_map, meta_map, credits_used)."""
    key = (api_key or os.getenv("TWELVEDATA_API_KEY", "")).strip()
    limiter = RateLimiter()
    client = TwelveDataClient(key, limiter=limiter) if (key and not offline) else None

    if not offline and client is None:
        print("[WARN] TWELVEDATA_API_KEY not set — falling back to offline cache mode.")

    data_map: Dict[str, pd.DataFrame] = {}
    meta_map: Dict[str, Dict] = {}

    for sym in pairs:
        try:
            df, meta = load_or_fetch_pair(
                symbol=sym,
                client=client,
                cache_dir=cache_dir,
                target_start=target_start,
                interval=interval,
                offline=(offline or client is None),
                max_pages=max_pages,
            )
            data_map[sym] = df
            meta_map[sym] = meta
            print(
                f"[DATA] {sym:8s} ({interval}) | bars={meta['bars']:6d} | "
                f"{meta['start_utc']} -> {meta['end_utc']} | vol={meta['volume_mode']}"
            )
        except Exception as exc:
            safe_err = sanitize_secret_text(str(exc), key)
            print(f"[DATA ERR] {sym}: {safe_err}")
            meta_map[sym] = {
                "symbol": sym,
                "interval": interval,
                "bars": 0,
                "start_utc": None,
                "end_utc": None,
                "volume_mode": "error",
                "error": safe_err,
            }

    return data_map, meta_map, limiter.credits_used
