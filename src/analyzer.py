#!/usr/bin/env python3
"""Korean Stock Analyzer — main orchestrator and CLI.

Pulls financial data for KOSPI/KOSDAQ stocks above a market cap threshold
using Naver Finance APIs: screening, fundamentals, financial statements,
and historical price metrics.

Usage:
    python analyzer.py                          # defaults: 100B KRW, all phases
    python analyzer.py --min-cap 5000           # 5000억 (500B KRW) threshold
    python analyzer.py --skip-prices            # skip slow price history phase
    python analyzer.py --skip-financials        # skip financial statements phase
    python analyzer.py --skip-fundamentals      # skip per-stock fundamentals
    python analyzer.py --output results.csv     # custom output filename
"""

import argparse
import os
import time
from datetime import datetime

import pandas as pd

from config import MIN_MARKET_CAP, OUTPUT_DIR
from screener import screen_by_market_cap
from fundamentals import fetch_fundamentals_batch
from financials import fetch_financials_batch
from prices import fetch_price_metrics_batch


def run(
    min_cap: int = MIN_MARKET_CAP,
    markets: list[str] | None = None,
    skip_fundamentals: bool = False,
    skip_financials: bool = False,
    skip_prices: bool = False,
    output_file: str | None = None,
) -> pd.DataFrame:
    """Run the full analysis pipeline."""
    start_time = time.time()

    # --- Phase 1: Screen by market cap ---
    mkt_label = ", ".join(markets) if markets else "KOSPI, KOSDAQ"
    print("=" * 60)
    print(f"PHASE 1: Screening {mkt_label} stocks by market cap")
    print("=" * 60)
    result = screen_by_market_cap(min_cap, markets)

    if result.empty:
        print("No stocks found matching criteria.")
        return result

    tickers = result["ticker"].tolist()

    # --- Phase 2: Per-stock fundamentals (PER, PBR, 52w, etc.) ---
    if not skip_fundamentals:
        print("\n" + "=" * 60)
        print(f"PHASE 2: Fetching fundamentals for {len(tickers)} stocks")
        print(f"         Estimated time: ~{len(tickers)} seconds")
        print("=" * 60)
        fund_df = fetch_fundamentals_batch(tickers)
        result = result.merge(fund_df, left_on="ticker", right_index=True, how="left")
    else:
        print("\n[Skipping Phase 2: Fundamentals]")

    # --- Phase 3: Deep financials (margins, ROE, debt ratio, etc.) ---
    if not skip_financials:
        print("\n" + "=" * 60)
        print(f"PHASE 3: Fetching financial statements for {len(tickers)} stocks")
        print(f"         Estimated time: ~{len(tickers)} seconds")
        print("=" * 60)
        fin_df = fetch_financials_batch(tickers)
        result = result.merge(
            fin_df, left_on="ticker", right_index=True, how="left",
            suffixes=("", "_fin"),
        )
    else:
        print("\n[Skipping Phase 3: Financial statements]")

    # --- Phase 4: Historical prices + volatility ---
    if not skip_prices:
        print("\n" + "=" * 60)
        print(f"PHASE 4: Fetching price history for {len(tickers)} stocks")
        print(f"         Estimated time: ~{len(tickers) * 3} seconds")
        print("=" * 60)
        price_df = fetch_price_metrics_batch(tickers)
        result = result.merge(price_df, left_on="ticker", right_index=True, how="left")
    else:
        print("\n[Skipping Phase 4: Price history]")

    # --- Save output ---
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if output_file is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"kr_stocks_{timestamp}.csv"
    output_path = os.path.join(OUTPUT_DIR, output_file)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")

    elapsed = time.time() - start_time
    print("\n" + "=" * 60)
    print(f"DONE — {len(result)} stocks analyzed in {elapsed:.0f}s")
    print(f"Output saved to: {output_path}")
    print("=" * 60)

    # Print column summary
    print(f"\nColumns ({len(result.columns)}):")
    for col in result.columns:
        non_null = result[col].notna().sum()
        print(f"  {col:30s} {non_null}/{len(result)} values")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Analyze Korean KOSPI/KOSDAQ stocks by financial metrics."
    )
    parser.add_argument(
        "--min-cap",
        type=int,
        default=int(MIN_MARKET_CAP / 1e8),
        help="Minimum market cap in 억 KRW (default: 1000 = 100B KRW)",
    )
    parser.add_argument(
        "--market",
        type=str,
        nargs="+",
        choices=["KOSPI", "KOSDAQ"],
        default=None,
        help="Market(s) to analyze (default: both). E.g. --market KOSPI",
    )
    parser.add_argument(
        "--skip-fundamentals",
        action="store_true",
        help="Skip Phase 2 (per-stock fundamentals: PER, PBR, 52w, consensus)",
    )
    parser.add_argument(
        "--skip-financials",
        action="store_true",
        help="Skip Phase 3 (financial statements: margins, ROE, debt ratio)",
    )
    parser.add_argument(
        "--skip-prices",
        action="store_true",
        help="Skip Phase 4 (historical price/volatility)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output CSV filename (saved in output/ directory)",
    )

    args = parser.parse_args()
    min_cap = args.min_cap * 1e8  # convert 억 to KRW

    run(
        min_cap=int(min_cap),
        markets=args.market,
        skip_fundamentals=args.skip_fundamentals,
        skip_financials=args.skip_financials,
        skip_prices=args.skip_prices,
        output_file=args.output,
    )


if __name__ == "__main__":
    main()
