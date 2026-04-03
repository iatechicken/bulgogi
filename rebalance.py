#!/usr/bin/env python3
"""Periodic portfolio rebalancer — re-runs screening and generates updated recommendations.

Usage:
    python rebalance.py                          # full rebalance, all defaults
    python rebalance.py --market KOSPI           # KOSPI only
    python rebalance.py --compare output/kr_stocks_fast_20260402.csv  # compare to prior
    python rebalance.py --dry-run                # screen only, no price fetch
"""

import argparse
import asyncio
import os
import sys
import time
from datetime import datetime

import numpy as np
import pandas as pd

from config import MIN_MARKET_CAP, OUTPUT_DIR

# Use the fast async pipeline
from analyzer_fast import run_async, DEFAULT_WORKERS, DEFAULT_PRICE_DAYS


# ── Value Screening Logic ────────────────────────────────────────────

SCREEN_CRITERIA = {
    "PER": (0, 10),           # cheap earnings
    "PBR": (0, 1.0),          # below book
    "ROE": (5, None),         # profitable
    "operating_margin": (3, None),  # real business
    "debt_ratio": (None, 200),     # not overleveraged
    "dividend_yield": (0, None),   # pays dividends
}


def apply_value_screen(df: pd.DataFrame, min_mcap: int = 300_000_000_000) -> pd.DataFrame:
    """Apply value criteria and return filtered + scored DataFrame."""
    out = df[df["market_cap"] >= min_mcap].copy()

    for col, (lo, hi) in SCREEN_CRITERIA.items():
        if col not in out.columns:
            continue
        if lo is not None:
            out = out[out[col] > lo]
        if hi is not None:
            out = out[out[col] < hi]

    if out.empty:
        return out

    # Composite score (lower = more undervalued)
    def rpct(s):
        return s.rank(pct=True)

    out["score"] = (
        rpct(out["PER"]) * 0.25 +
        rpct(out["PBR"]) * 0.25 +
        (1 - rpct(out["ROE"])) * 0.20 +
        (1 - rpct(out["operating_margin"])) * 0.15 +
        (1 - rpct(out["dividend_yield"])) * 0.15
    )
    return out.sort_values("score").reset_index(drop=True)


# ── Sleeve Assignment ────────────────────────────────────────────────

def assign_sleeves(screened: pd.DataFrame) -> pd.DataFrame:
    """Assign each stock to a portfolio sleeve."""
    df = screened.copy()
    df["sleeve"] = "Unassigned"

    # Sleeve A: Value + Momentum (positive 3m trend, not in freefall)
    mom_mask = (
        df.get("return_3m", pd.Series(dtype=float)).fillna(-999) > 0
    ) & (
        df.get("return_1m", pd.Series(dtype=float)).fillna(-999) > -5
    )

    # Sleeve B: Quality Value (high margins, low debt, strong ROE)
    qual_mask = (
        (df["operating_margin"] > 8) &
        (df["debt_ratio"] < 100) &
        (df["ROE"] > 8)
    )

    # Sleeve C: Dividend Fortress (high yield)
    div_mask = df["dividend_yield"] > 4

    # Priority: B > C > A > Unassigned
    df.loc[mom_mask, "sleeve"] = "A: Value+Momentum"
    df.loc[div_mask, "sleeve"] = "C: Dividend Fortress"
    df.loc[qual_mask, "sleeve"] = "B: Quality Value"

    return df


# ── Comparison with Prior Portfolio ──────────────────────────────────

def compare_portfolios(current: pd.DataFrame, prior_path: str) -> str:
    """Generate a diff between current and prior screening results."""
    try:
        prior_full = pd.read_csv(prior_path)
    except FileNotFoundError:
        return f"Prior file not found: {prior_path}"

    # Apply same screen to prior data
    prior = apply_value_screen(prior_full)
    if prior.empty:
        return "Prior portfolio was empty after screening."

    curr_tickers = set(current["ticker"])
    prev_tickers = set(prior["ticker"])

    added = curr_tickers - prev_tickers
    removed = prev_tickers - curr_tickers
    kept = curr_tickers & prev_tickers

    lines = [
        f"=== Portfolio Comparison vs {os.path.basename(prior_path)} ===",
        f"Prior: {len(prev_tickers)} stocks | Current: {len(curr_tickers)} stocks",
        f"Kept: {len(kept)} | Added: {len(added)} | Removed: {len(removed)}",
    ]

    if added:
        lines.append(f"\n+ ADDED ({len(added)}):")
        added_df = current[current["ticker"].isin(added)][["ticker", "name", "PER", "PBR", "ROE", "sleeve"]]
        lines.append(added_df.to_string(index=False))

    if removed:
        lines.append(f"\n- REMOVED ({len(removed)}):")
        removed_df = prior[prior["ticker"].isin(removed)][["ticker", "name", "PER", "PBR", "ROE"]]
        lines.append(removed_df.to_string(index=False))

    # Check for metric changes in kept stocks
    if kept:
        lines.append(f"\n~ CHANGES in kept stocks (top movers):")
        curr_kept = current[current["ticker"].isin(kept)].set_index("ticker")
        prev_kept = prior[prior["ticker"].isin(kept)].set_index("ticker")
        for col in ["PER", "PBR", "ROE", "score"]:
            if col in curr_kept.columns and col in prev_kept.columns:
                diff = (curr_kept[col] - prev_kept[col]).dropna().abs().sort_values(ascending=False)
                if len(diff) > 0:
                    top = diff.head(5)
                    lines.append(f"  {col} biggest changes: {', '.join(top.index[:5])}")

    return "\n".join(lines)


# ── Report Generation ────────────────────────────────────────────────

def generate_report(screened: pd.DataFrame, output_dir: str) -> str:
    """Generate a summary report and save it."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(output_dir, f"rebalance_report_{ts}.txt")

    lines = [
        "=" * 70,
        f"PORTFOLIO REBALANCE REPORT — {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "=" * 70,
        f"\nUniverse: {len(screened)} stocks passing value screen",
        f"Criteria: PER<10, PBR<1, ROE>5%, OpMargin>3%, Debt<200%, Div>0%",
    ]

    # Sleeve breakdown
    lines.append("\n--- Sleeve Allocation ---")
    for sleeve in ["B: Quality Value", "A: Value+Momentum", "C: Dividend Fortress", "Unassigned"]:
        sub = screened[screened["sleeve"] == sleeve]
        if len(sub):
            lines.append(f"\n  {sleeve} ({len(sub)} stocks):")
            cols = ["name", "PER", "PBR", "ROE", "dividend_yield", "score"]
            avail = [c for c in cols if c in sub.columns]
            lines.append("  " + sub[avail].head(10).to_string(index=False).replace("\n", "\n  "))

    # Top 20 overall
    lines.append("\n\n--- TOP 20 Overall (by value score) ---")
    top_cols = ["name", "market", "PER", "PBR", "ROE", "operating_margin",
                "debt_ratio", "dividend_yield", "sleeve", "score"]
    avail = [c for c in top_cols if c in screened.columns]
    lines.append(screened[avail].head(20).to_string(index=False))

    # Portfolio stats
    lines.append("\n\n--- Portfolio Statistics ---")
    for col in ["PER", "PBR", "ROE", "operating_margin", "dividend_yield", "debt_ratio"]:
        if col in screened.columns:
            s = screened[col].dropna()
            lines.append(f"  {col:20s}  median={s.median():.2f}  mean={s.mean():.2f}")

    if "return_1y" in screened.columns:
        r = screened["return_1y"].dropna()
        lines.append(f"\n  1yr return:  mean={r.mean():+.1f}%  median={r.median():+.1f}%")
    if "volatility_60d" in screened.columns:
        v = screened["volatility_60d"].dropna()
        lines.append(f"  60d vol:     mean={v.mean():.1f}%  median={v.median():.1f}%")

    report = "\n".join(lines)

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print(report)
    print(f"\nReport saved to: {report_path}")
    return report_path


# ── Main ─────────────────────────────────────────────────────────────

async def rebalance(
    min_cap: int = MIN_MARKET_CAP,
    markets: list[str] | None = None,
    workers: int = DEFAULT_WORKERS,
    price_days: int = DEFAULT_PRICE_DAYS,
    skip_prices: bool = False,
    compare_path: str | None = None,
):
    """Run full rebalance cycle."""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    data_file = f"rebalance_data_{ts}.csv"

    # Step 1: Fetch fresh data
    full_df = await run_async(
        min_cap=min_cap,
        markets=markets,
        workers=workers,
        price_days=price_days,
        skip_prices=skip_prices,
        output_file=data_file,
    )

    # Step 2: Apply value screen
    screened = apply_value_screen(full_df)
    if screened.empty:
        print("No stocks passed the value screen.")
        return

    # Step 3: Assign sleeves
    screened = assign_sleeves(screened)

    # Step 4: Save screened results
    screened_path = os.path.join(OUTPUT_DIR, f"rebalance_portfolio_{ts}.csv")
    screened.to_csv(screened_path, index=False, encoding="utf-8-sig")
    print(f"\nScreened portfolio ({len(screened)} stocks) saved to: {screened_path}")

    # Step 5: Compare with prior if provided
    if compare_path:
        print("\n" + compare_portfolios(screened, compare_path))

    # Step 6: Generate report
    generate_report(screened, OUTPUT_DIR)


def main():
    parser = argparse.ArgumentParser(description="Periodic portfolio rebalancer")
    parser.add_argument("--min-cap", type=int, default=int(MIN_MARKET_CAP / 1e8),
                        help="Min market cap in 억 KRW (default: 1000)")
    parser.add_argument("--market", nargs="+", choices=["KOSPI", "KOSDAQ"], default=None)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--price-days", type=int, default=DEFAULT_PRICE_DAYS)
    parser.add_argument("--skip-prices", action="store_true",
                        help="Skip price history (faster, no volatility/returns)")
    parser.add_argument("--compare", type=str, default=None,
                        help="Path to prior data CSV for portfolio diff")
    parser.add_argument("--dry-run", action="store_true",
                        help="Screen only, skip prices")
    args = parser.parse_args()

    asyncio.run(rebalance(
        min_cap=int(args.min_cap * 1e8),
        markets=args.market,
        workers=args.workers,
        price_days=args.price_days,
        skip_prices=args.skip_prices or args.dry_run,
        compare_path=args.compare,
    ))


if __name__ == "__main__":
    main()
