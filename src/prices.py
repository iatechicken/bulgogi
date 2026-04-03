"""Phase 4: Historical prices, volatility, and trend computation via Naver API."""

import time
import numpy as np
import pandas as pd
import requests

from config import NAVER_API_BASE, HEADERS, PRICE_HISTORY_DAYS, REQUEST_DELAY_SEC


def fetch_price_history(
    ticker: str,
    days: int = PRICE_HISTORY_DAYS,
) -> pd.DataFrame:
    """Fetch daily OHLCV for a single ticker from Naver API.

    Returns DataFrame with columns: date, open, high, low, close, volume
    """
    all_records = []
    page = 1
    page_size = 60  # Naver returns ~60 days per page

    # Calculate how many pages we need
    max_pages = (days // page_size) + 2

    for _ in range(max_pages):
        url = f"{NAVER_API_BASE}/stock/{ticker}/price"
        params = {"page": page, "pageSize": page_size}

        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=10)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError):
            break

        if not data:
            break

        for item in data:
            all_records.append({
                "date": item.get("localTradedAt"),
                "open": _parse(item.get("openPrice")),
                "high": _parse(item.get("highPrice")),
                "low": _parse(item.get("lowPrice")),
                "close": _parse(item.get("closePrice")),
                "volume": item.get("accumulatedTradingVolume"),
                "change_pct": _parse(item.get("fluctuationsRatio")),
            })

        page += 1

    if not all_records:
        return pd.DataFrame()

    df = pd.DataFrame(all_records)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    # Trim to requested lookback
    cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
    df = df[df["date"] >= cutoff].reset_index(drop=True)

    return df


def _parse(val) -> float | None:
    if val is None or val == "N/A":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val).replace(",", ""))
    except (ValueError, TypeError):
        return None


def compute_metrics(ohlcv: pd.DataFrame) -> dict:
    """Compute volatility and trend metrics from OHLCV data."""
    if ohlcv.empty or len(ohlcv) < 5:
        return {}

    close = ohlcv["close"].dropna()
    volume = ohlcv["volume"].dropna()
    daily_ret = close.pct_change().dropna()

    result = {}

    # Volatility (annualized)
    if len(daily_ret) >= 60:
        result["volatility_60d"] = round(daily_ret.iloc[-60:].std() * np.sqrt(252) * 100, 2)
    if len(daily_ret) >= 252:
        result["volatility_252d"] = round(daily_ret.iloc[-252:].std() * np.sqrt(252) * 100, 2)

    # Period returns
    current = close.iloc[-1]
    for label, lookback in [("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252)]:
        if len(close) > lookback and close.iloc[-lookback - 1] != 0:
            result[f"return_{label}"] = round(
                (current / close.iloc[-lookback - 1] - 1) * 100, 2
            )

    # Average volume (20-day)
    if len(volume) >= 20:
        result["avg_volume_20d"] = int(volume.iloc[-20:].mean())

    # 52-week high/low
    period = close.iloc[-252:] if len(close) >= 252 else close
    high_52w = period.max()
    low_52w = period.min()
    if high_52w > 0:
        result["pct_of_52w_high"] = round(current / high_52w * 100, 2)
    if low_52w > 0:
        result["pct_of_52w_low"] = round(current / low_52w * 100, 2)

    return result


def fetch_price_metrics_batch(
    tickers: list[str],
    days: int = PRICE_HISTORY_DAYS,
) -> pd.DataFrame:
    """Fetch price history and compute metrics for a list of tickers."""
    records = []
    total = len(tickers)

    for i, ticker in enumerate(tickers, 1):
        if i % 50 == 0 or i == 1:
            print(f"[Prices] Processing {i}/{total} ...")

        try:
            ohlcv = fetch_price_history(ticker, days)
            metrics = compute_metrics(ohlcv)
        except Exception as e:
            print(f"[Prices] Error for {ticker}: {e}")
            metrics = {}

        metrics["ticker"] = ticker
        records.append(metrics)

        if i < total:
            time.sleep(REQUEST_DELAY_SEC)

    df = pd.DataFrame(records)
    if "ticker" in df.columns:
        df = df.set_index("ticker")

    print(f"[Prices] Completed {total} stocks")
    return df


if __name__ == "__main__":
    ohlcv = fetch_price_history("005930", days=365)
    print(f"Rows: {len(ohlcv)}")
    print(compute_metrics(ohlcv))
