"""Phase 2: Fetch per-stock fundamentals (PER, PBR, EPS, BPS, etc.) from Naver integration API."""

import time
import pandas as pd
import requests

from config import NAVER_API_BASE, HEADERS, REQUEST_DELAY_SEC


# Mapping from Naver's code field to our column names
INFO_CODE_MAP = {
    "per": "PER",
    "eps": "EPS",
    "pbr": "PBR",
    "bps": "BPS",
    "dividendYieldRatio": "dividend_yield",
    "dividend": "DPS",
    "cnsPer": "consensus_PER",
    "cnsEps": "consensus_EPS",
    "foreignRate": "foreign_rate",
    "highPriceOf52Weeks": "high_52w",
    "lowPriceOf52Weeks": "low_52w",
}


def _parse_value(val_str: str) -> float | None:
    """Parse a Korean-formatted value like '27.30배', '6,564원', '48.43%'."""
    if not val_str or val_str == "N/A":
        return None
    cleaned = val_str.replace(",", "").replace("배", "").replace("원", "").replace("%", "").strip()
    try:
        return float(cleaned)
    except (ValueError, TypeError):
        return None


def fetch_stock_fundamentals(ticker: str) -> dict:
    """Fetch fundamental metrics for a single stock from Naver's integration API."""
    url = f"{NAVER_API_BASE}/stock/{ticker}/integration"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"[Fundamentals] Failed for {ticker}: {e}")
        return {}

    data = resp.json()
    result = {}

    for info in data.get("totalInfos", []):
        code = info.get("code")
        if code in INFO_CODE_MAP:
            result[INFO_CODE_MAP[code]] = _parse_value(info.get("value", ""))

    return result


def fetch_fundamentals_batch(tickers: list[str]) -> pd.DataFrame:
    """Fetch fundamentals for a list of tickers with rate limiting."""
    records = []
    total = len(tickers)

    for i, ticker in enumerate(tickers, 1):
        if i % 50 == 0 or i == 1:
            print(f"[Fundamentals] Processing {i}/{total} ...")

        metrics = fetch_stock_fundamentals(ticker)
        metrics["ticker"] = ticker
        records.append(metrics)

        if i < total:
            time.sleep(REQUEST_DELAY_SEC)

    df = pd.DataFrame(records)
    if "ticker" in df.columns:
        df = df.set_index("ticker")

    print(f"[Fundamentals] Completed {total} stocks")
    return df


if __name__ == "__main__":
    data = fetch_stock_fundamentals("005930")
    print(data)
