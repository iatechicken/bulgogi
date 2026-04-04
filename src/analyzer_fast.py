#!/usr/bin/env python3
"""Korean Stock Analyzer — FAST version using async I/O.

~12x faster than the sequential version by using:
1. asyncio + aiohttp with concurrent workers
2. Merged Phase 2+3 (fundamentals + financials in one pass)
3. Configurable price history lookback (default 1yr instead of 3yr)
4. Connection pooling and keep-alive

Usage:
    python analyzer_fast.py                              # ~35 min for all KOSPI >100B
    python analyzer_fast.py --market KOSPI --workers 10  # faster with more workers
    python analyzer_fast.py --price-days 365             # 1yr price history (default)
    python analyzer_fast.py --skip-prices                # ~5 min, no price history
"""

import argparse
import asyncio
import os
import time
from datetime import datetime

import ssl

import aiohttp
import certifi
import numpy as np
import pandas as pd

from config import MIN_MARKET_CAP, OUTPUT_DIR, NAVER_API_BASE, HEADERS

# SSL context using certifi bundle (fixes macOS Python 3.14 cert issues)
SSL_CTX = ssl.create_default_context(cafile=certifi.where())

DEFAULT_WORKERS = 5
DEFAULT_PRICE_DAYS = 365


# ── Helpers ──────────────────────────────────────────────────────────

def _parse(val) -> float | None:
    if val is None or val == "N/A":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val).replace(",", "").replace("배", "").replace("원", "").replace("%", "").strip())
    except (ValueError, TypeError):
        return None


def _parse_market_value(val_str: str) -> int | None:
    if not val_str or val_str == "N/A":
        return None
    try:
        return int(val_str.replace(",", "")) * 1_0000_0000
    except (ValueError, TypeError):
        return None


# ── Phase 1: Screening (sync, fast enough) ──────────────────────────

def fetch_all_tickers(markets: list[str] | None = None) -> pd.DataFrame:
    import requests
    if markets is None:
        markets = ["KOSPI", "KOSDAQ"]

    frames = []
    for market in markets:
        page, all_stocks = 1, []
        while True:
            url = f"{NAVER_API_BASE}/stocks/marketValue/{market}"
            resp = requests.get(url, params={"page": page, "pageSize": 100},
                                headers=HEADERS, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            stocks = data.get("stocks", [])
            if not stocks:
                break
            all_stocks.extend(stocks)
            if len(all_stocks) >= data.get("totalCount", 0):
                break
            page += 1

        print(f"[Screener] Fetched {len(all_stocks)} {market} stocks")
        for s in all_stocks:
            frames.append({
                "ticker": s["itemCode"],
                "name": s["stockName"],
                "market": market,
                "close": _parse(s.get("closePrice")),
                "market_cap": _parse_market_value(s.get("marketValue")),
                "volume": _parse(s.get("accumulatedTradingVolume")),
                "change_pct": _parse(s.get("fluctuationsRatio")),
            })

    result = pd.DataFrame(frames)
    result["ticker"] = result["ticker"].astype(str).str.zfill(6)
    return result


def screen(min_cap: int, markets: list[str] | None = None) -> pd.DataFrame:
    df = fetch_all_tickers(markets)
    filtered = df[df["market_cap"] >= min_cap].sort_values(
        "market_cap", ascending=False
    ).reset_index(drop=True)
    print(f"[Screener] {len(filtered)} stocks >= {min_cap/1e8:,.0f}억 KRW")
    return filtered


# ── Async fetch helpers ──────────────────────────────────────────────

async def _fetch_json(session: aiohttp.ClientSession, url: str,
                      params: dict | None = None, retries: int = 3) -> dict | list | None:
    for attempt in range(retries):
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status == 200:
                    return await resp.json()
        except Exception:
            pass
        if attempt < retries - 1:
            await asyncio.sleep(2 ** attempt)
    return None


# ── Phase 2+3: Combined fundamentals + financials (async) ───────────

INFO_CODE_MAP = {
    "per": "PER", "eps": "EPS", "pbr": "PBR", "bps": "BPS",
    "dividendYieldRatio": "dividend_yield", "dividend": "DPS",
    "cnsPer": "consensus_PER", "cnsEps": "consensus_EPS",
    "foreignRate": "foreign_rate",
    "highPriceOf52Weeks": "high_52w", "lowPriceOf52Weeks": "low_52w",
}

METRIC_MAP = {
    "매출액": "revenue", "영업이익": "operating_profit",
    "당기순이익": "net_income", "지배주주순이익": "controlling_net_income",
    "비지배주주순이익": "minority_net_income",
    "영업이익률": "operating_margin", "순이익률": "net_margin",
    "ROE": "ROE", "부채비율": "debt_ratio", "당좌비율": "quick_ratio",
    "유보율": "reserve_ratio", "EPS": "EPS_fin", "PER": "PER_fin",
    "BPS": "BPS_fin", "PBR": "PBR_fin", "주당배당금": "DPS_fin",
}


async def _fetch_one_stock(session: aiohttp.ClientSession, ticker: str,
                           semaphore: asyncio.Semaphore) -> dict:
    async with semaphore:
        result = {"ticker": ticker}

        # Fundamentals
        data = await _fetch_json(session, f"{NAVER_API_BASE}/stock/{ticker}/integration")
        if data:
            for info in data.get("totalInfos", []):
                code = info.get("code")
                if code in INFO_CODE_MAP:
                    result[INFO_CODE_MAP[code]] = _parse(info.get("value", ""))

        # Financials
        fin_data = await _fetch_json(session, f"{NAVER_API_BASE}/stock/{ticker}/finance/annual")
        if fin_data and isinstance(fin_data, dict):
            fi = fin_data.get("financeInfo")
            if fi and isinstance(fi, dict):
                rows = fi.get("rowList", [])
                periods = fi.get("trTitleList", [])
                actuals = [p for p in periods if p.get("isConsensus") == "N"]
                if actuals:
                    key = actuals[-1]["key"]
                    result["fin_period"] = actuals[-1].get("title", "")
                    for row in rows:
                        eng = METRIC_MAP.get(row.get("title", ""))
                        if eng and eng not in result:
                            val = row.get("columns", {}).get(key, {}).get("value")
                            parsed = _parse(val)
                            if parsed is not None:
                                result[eng] = parsed

        await asyncio.sleep(0.2)  # small politeness delay
        return result


async def fetch_fundamentals_and_financials(
    tickers: list[str], workers: int = DEFAULT_WORKERS,
) -> pd.DataFrame:
    semaphore = asyncio.Semaphore(workers)
    connector = aiohttp.TCPConnector(limit=workers, keepalive_timeout=30, ssl=SSL_CTX)
    async with aiohttp.ClientSession(headers=HEADERS, connector=connector) as session:
        tasks = [_fetch_one_stock(session, t, semaphore) for t in tickers]
        results = []
        done = 0
        for coro in asyncio.as_completed(tasks):
            r = await coro
            results.append(r)
            done += 1
            if done % 100 == 0 or done == len(tickers):
                print(f"[Fund+Fin] {done}/{len(tickers)}")

    df = pd.DataFrame(results).set_index("ticker")
    print(f"[Fund+Fin] Completed {len(df)} stocks")
    return df


# ── Phase 4: Price history (async) ──────────────────────────────────

async def _fetch_price_one(session: aiohttp.ClientSession, ticker: str,
                           days: int, semaphore: asyncio.Semaphore) -> dict:
    async with semaphore:
        all_records = []
        page_size = 60
        max_pages = (days // page_size) + 2

        for page in range(1, max_pages + 1):
            data = await _fetch_json(
                session, f"{NAVER_API_BASE}/stock/{ticker}/price",
                params={"page": page, "pageSize": page_size},
            )
            if not data:
                break
            for item in data:
                all_records.append({
                    "close": _parse(item.get("closePrice")),
                    "volume": item.get("accumulatedTradingVolume"),
                })

        await asyncio.sleep(0.2)

        if len(all_records) < 5:
            return {"ticker": ticker}

        closes = pd.Series([r["close"] for r in all_records if r["close"]]).iloc[::-1].reset_index(drop=True)
        volumes = pd.Series([r["volume"] for r in all_records if r.get("volume")]).iloc[::-1].reset_index(drop=True)
        daily_ret = closes.pct_change().dropna()

        result = {"ticker": ticker}
        current = closes.iloc[-1]

        if len(daily_ret) >= 60:
            result["volatility_60d"] = round(daily_ret.iloc[-60:].std() * np.sqrt(252) * 100, 2)
        if len(daily_ret) >= 252:
            result["volatility_252d"] = round(daily_ret.iloc[-252:].std() * np.sqrt(252) * 100, 2)

        for label, lb in [("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252)]:
            if len(closes) > lb and closes.iloc[-lb - 1] != 0:
                result[f"return_{label}"] = round((current / closes.iloc[-lb - 1] - 1) * 100, 2)

        if len(volumes) >= 20:
            result["avg_volume_20d"] = int(volumes.iloc[-20:].mean())

        period = closes.iloc[-252:] if len(closes) >= 252 else closes
        h, l = period.max(), period.min()
        if h > 0:
            result["pct_of_52w_high"] = round(current / h * 100, 2)
        if l > 0:
            result["pct_of_52w_low"] = round(current / l * 100, 2)

        return result


async def fetch_prices_async(
    tickers: list[str], days: int = DEFAULT_PRICE_DAYS,
    workers: int = DEFAULT_WORKERS,
) -> pd.DataFrame:
    semaphore = asyncio.Semaphore(workers)
    connector = aiohttp.TCPConnector(limit=workers, keepalive_timeout=30, ssl=SSL_CTX)
    async with aiohttp.ClientSession(headers=HEADERS, connector=connector) as session:
        tasks = [_fetch_price_one(session, t, days, semaphore) for t in tickers]
        results = []
        done = 0
        for coro in asyncio.as_completed(tasks):
            r = await coro
            results.append(r)
            done += 1
            if done % 100 == 0 or done == len(tickers):
                print(f"[Prices] {done}/{len(tickers)}")

    df = pd.DataFrame(results).set_index("ticker")
    print(f"[Prices] Completed {len(df)} stocks")
    return df


# ── Orchestrator ─────────────────────────────────────────────────────

async def run_async(
    min_cap: int = MIN_MARKET_CAP,
    markets: list[str] | None = None,
    workers: int = DEFAULT_WORKERS,
    price_days: int = DEFAULT_PRICE_DAYS,
    skip_prices: bool = False,
    output_file: str | None = None,
) -> pd.DataFrame:
    start = time.time()

    print("=" * 60)
    print("PHASE 1: Screening")
    print("=" * 60)
    result = screen(min_cap, markets)
    if result.empty:
        return result
    tickers = result["ticker"].tolist()

    print("\n" + "=" * 60)
    print(f"PHASE 2+3: Fundamentals + Financials ({len(tickers)} stocks, {workers} workers)")
    print("=" * 60)
    combo = await fetch_fundamentals_and_financials(tickers, workers)
    result = result.merge(combo, left_on="ticker", right_index=True, how="left")

    if not skip_prices:
        print("\n" + "=" * 60)
        print(f"PHASE 4: Prices ({len(tickers)} stocks, {price_days}d, {workers} workers)")
        print("=" * 60)
        prices = await fetch_prices_async(tickers, price_days, workers)
        result = result.merge(prices, left_on="ticker", right_index=True, how="left")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if output_file is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"kr_stocks_fast_{ts}.csv"
    path = os.path.join(OUTPUT_DIR, output_file)
    result.to_csv(path, index=False, encoding="utf-8-sig")

    elapsed = time.time() - start
    print(f"\nDONE — {len(result)} stocks in {elapsed:.0f}s ({elapsed/60:.1f} min)")
    print(f"Output: {path}")
    return result


def main():
    parser = argparse.ArgumentParser(description="Fast Korean stock analyzer (async)")
    parser.add_argument("--min-cap", type=int, default=int(MIN_MARKET_CAP / 1e8),
                        help="Min market cap in 억 KRW (default: 1000)")
    parser.add_argument("--market", nargs="+", choices=["KOSPI", "KOSDAQ"], default=None)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"Concurrent workers (default: {DEFAULT_WORKERS})")
    parser.add_argument("--price-days", type=int, default=DEFAULT_PRICE_DAYS,
                        help=f"Price history days (default: {DEFAULT_PRICE_DAYS})")
    parser.add_argument("--skip-prices", action="store_true")
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()

    asyncio.run(run_async(
        min_cap=int(args.min_cap * 1e8),
        markets=args.market,
        workers=args.workers,
        price_days=args.price_days,
        skip_prices=args.skip_prices,
        output_file=args.output,
    ))


if __name__ == "__main__":
    main()
