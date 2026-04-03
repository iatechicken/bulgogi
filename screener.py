"""Phase 1: Fetch all KOSPI/KOSDAQ tickers with market cap from Naver Finance API."""

import pandas as pd
import requests

from config import MIN_MARKET_CAP, NAVER_API_BASE, HEADERS


def _parse_market_value(val_str: str) -> int | None:
    """Parse Naver's marketValue string (in 억 KRW units) to raw KRW."""
    if not val_str or val_str == "N/A":
        return None
    try:
        return int(val_str.replace(",", "")) * 1_0000_0000  # 억 -> KRW
    except (ValueError, TypeError):
        return None


def _parse_number(val_str: str) -> float | None:
    """Parse a comma-formatted number string."""
    if not val_str or val_str == "N/A":
        return None
    try:
        return float(val_str.replace(",", ""))
    except (ValueError, TypeError):
        return None


def _fetch_market_stocks(market: str) -> list[dict]:
    """Fetch all stocks for a market (KOSPI or KOSDAQ) from Naver API.

    Paginates automatically through all pages.
    """
    page_size = 100
    page = 1
    all_stocks = []

    while True:
        url = f"{NAVER_API_BASE}/stocks/marketValue/{market}"
        params = {"page": page, "pageSize": page_size}
        resp = requests.get(url, params=params, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        stocks = data.get("stocks", [])
        if not stocks:
            break

        all_stocks.extend(stocks)
        total = data.get("totalCount", 0)

        if len(all_stocks) >= total:
            break
        page += 1

    return all_stocks


def fetch_all_tickers(markets: list[str] | None = None) -> pd.DataFrame:
    """Fetch tickers with market cap and basic info.

    Args:
        markets: List of markets to fetch, e.g. ["KOSPI"], ["KOSDAQ"],
                 or ["KOSPI", "KOSDAQ"]. Defaults to both.
    """
    if markets is None:
        markets = ["KOSPI", "KOSDAQ"]

    frames = []

    for market in markets:
        stocks = _fetch_market_stocks(market)
        print(f"[Screener] Fetched {len(stocks)} {market} stocks")

        for s in stocks:
            frames.append({
                "ticker": s["itemCode"],
                "name": s["stockName"],
                "market": market,
                "close": _parse_number(s.get("closePrice")),
                "market_cap": _parse_market_value(s.get("marketValue")),
                "volume": _parse_number(s.get("accumulatedTradingVolume")),
                "change_pct": _parse_number(s.get("fluctuationsRatio")),
            })

    result = pd.DataFrame(frames)
    result["ticker"] = result["ticker"].astype(str).str.zfill(6)
    return result


def screen_by_market_cap(
    min_cap: int = MIN_MARKET_CAP,
    markets: list[str] | None = None,
) -> pd.DataFrame:
    """Return tickers with market cap >= min_cap."""
    df = fetch_all_tickers(markets)
    filtered = df[df["market_cap"] >= min_cap].copy()
    filtered = filtered.sort_values("market_cap", ascending=False).reset_index(drop=True)
    print(
        f"[Screener] {len(filtered)} stocks with market cap >= "
        f"{min_cap / 1e8:,.0f}억 KRW (out of {len(df)} total)"
    )
    return filtered


if __name__ == "__main__":
    df = screen_by_market_cap()
    print(df.head(20).to_string(index=False))
