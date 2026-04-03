"""Phase 3: Deep financials (margins, ROE, ROA, debt ratio) from Naver Finance API."""

import time
import pandas as pd
import requests

from config import NAVER_API_BASE, HEADERS, REQUEST_DELAY_SEC


# Mapping Korean metric names to English column names
METRIC_MAP = {
    "매출액": "revenue",
    "영업이익": "operating_profit",
    "당기순이익": "net_income",
    "지배주주순이익": "controlling_net_income",
    "비지배주주순이익": "minority_net_income",
    "영업이익률": "operating_margin",
    "순이익률": "net_margin",
    "ROE": "ROE",
    "부채비율": "debt_ratio",
    "당좌비율": "quick_ratio",
    "유보율": "reserve_ratio",
    "EPS": "EPS_fin",
    "PER": "PER_fin",
    "BPS": "BPS_fin",
    "PBR": "PBR_fin",
    "주당배당금": "DPS_fin",
}


def _parse_fin_value(val_str: str) -> float | None:
    """Parse a financial value string like '3,336,059' or '-1,234'."""
    if not val_str or val_str == "N/A":
        return None
    cleaned = val_str.replace(",", "").strip()
    try:
        return float(cleaned)
    except (ValueError, TypeError):
        return None


def fetch_stock_financials(
    ticker: str,
    period: str = "annual",
) -> dict:
    """Fetch financial statement data for one stock from Naver API.

    Args:
        ticker: 6-digit stock code
        period: "annual" or "quarter"

    Returns dict with most recent actual (non-consensus) period metrics.
    """
    url = f"{NAVER_API_BASE}/stock/{ticker}/finance/{period}"
    max_retries = 3
    resp = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            break
        except requests.RequestException as e:
            if attempt < max_retries - 1:
                wait = 2**attempt
                print(
                    f"[Financials] Retry {ticker} in {wait}s ({e}) "
                    f"[attempt {attempt + 1}/{max_retries}]"
                )
                time.sleep(wait)
            else:
                print(f"[Financials] Failed for {ticker}: {e}")
                return {}

    assert resp is not None
    try:
        data = resp.json()
    except ValueError:
        print(f"[Financials] Invalid JSON for {ticker}")
        return {}

    if not isinstance(data, dict):
        return {}

    # API may return "financeInfo": null; .get("financeInfo", {}) is still None then.
    finance_info = data.get("financeInfo")
    if finance_info is None:
        finance_info = {}
    elif not isinstance(finance_info, dict):
        return {}

    rows = finance_info.get("rowList", [])
    periods = finance_info.get("trTitleList", [])

    # Find the most recent non-consensus period
    actual_periods = [p for p in periods if p.get("isConsensus") == "N"]
    if not actual_periods:
        return {}
    latest_key = actual_periods[-1]["key"]

    result = {}
    for row in rows:
        title = row.get("title", "")
        eng_key = METRIC_MAP.get(title)
        if eng_key is None:
            continue

        columns = row.get("columns", {})
        period_data = columns.get(latest_key, {})
        val = _parse_fin_value(period_data.get("value"))
        if val is not None:
            result[eng_key] = val

    result["fin_period"] = actual_periods[-1].get("title", "")
    return result


def fetch_financials_batch(
    tickers: list[str],
    period: str = "annual",
) -> pd.DataFrame:
    """Fetch Naver financials for a list of tickers with rate limiting."""
    records = []
    total = len(tickers)

    for i, ticker in enumerate(tickers, 1):
        if i % 50 == 0 or i == 1:
            print(f"[Financials] Processing {i}/{total} ...")

        summary = fetch_stock_financials(ticker, period)
        summary["ticker"] = ticker
        records.append(summary)

        if i < total:
            time.sleep(REQUEST_DELAY_SEC)

    df = pd.DataFrame(records)
    if "ticker" in df.columns:
        df = df.set_index("ticker")

    print(f"[Financials] Completed {total} stocks")
    return df


if __name__ == "__main__":
    data = fetch_stock_financials("005930")
    for k, v in data.items():
        print(f"  {k}: {v}")
