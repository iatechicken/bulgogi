# Korean Stock Value Analyzer

Analyze Korean KOSPI/KOSDAQ stocks for undervalued investment opportunities.

## What this skill does

Runs the kr-stock-analyzer pipeline in `/Users/richardryu/Desktop/cantwo/kr-stock-analyzer/` to:

1. **Screen** all KOSPI/KOSDAQ stocks above a market cap threshold using Naver Finance API
2. **Fetch fundamentals** (PER, PBR, EPS, BPS, dividend yield, 52w range, consensus estimates)
3. **Fetch financial statements** (revenue, margins, ROE, ROA, debt ratio, cash flow)
4. **Fetch price history** and compute volatility, period returns, 52w position
5. **Apply value screen**: PER <10, PBR <1.0, ROE >5%, operating margin >3%, debt <200%, paying dividends
6. **Assign portfolio sleeves**:
   - **A: Value + Momentum** (30%) — cheap + positive trend
   - **B: Quality Value** (40%) — high margins, low debt, strong ROE
   - **C: Dividend Fortress** (30%) — high yield, low volatility
7. **Generate report** with macro context (geopolitical risk, oil/inflation, US market conditions)

## Instructions

When this skill is invoked, do the following:

### If the user provides arguments (e.g., "KOSPI", "rebalance", "quick")

- `KOSPI` or `KOSDAQ` or `both` → set the market filter
- `rebalance` → run `rebalance.py` comparing to the most recent prior CSV in `output/`
- `quick` or `dry-run` → run with `--skip-prices` for a fast screen (~5 min)
- `full` → run all phases with `analyzer_fast.py`
- `report` → just re-analyze the most recent CSV without fetching new data

### Default behavior (no arguments)

1. Check if there's a recent CSV in `output/` (less than 24 hours old)
   - If yes: re-analyze it (apply value screen, assign sleeves, generate report)
   - If no: run `analyzer_fast.py --market KOSPI --workers 5` to fetch fresh data

2. Apply the value screen and sleeve assignment from `rebalance.py`

3. Present results:
   - Total stocks screened and passing
   - Top 20 undervalued stocks with key metrics (PER, PBR, ROE, margin, div yield, sleeve)
   - Sleeve breakdown with stock lists
   - Portfolio statistics (median PER, PBR, ROE, yield)
   - Risk factors to watch (check recent news for oil prices, geopolitical events, Fed policy)

4. If comparing to a prior run, show:
   - Stocks added/removed from the portfolio
   - Biggest metric changes in held stocks
   - Whether sleeve assignments shifted

### Key file locations
- Project: `/Users/richardryu/Desktop/cantwo/kr-stock-analyzer/`
- Fast pipeline: `src/analyzer_fast.py`
- Rebalancer: `src/rebalance.py`
- Original (slow): `src/analyzer.py`
- Output: `output/` directory
- Config: `src/config.py` (thresholds, rate limits)

### Value screen criteria (from our analysis)
- PER: 0–10 (cheap earnings)
- PBR: 0–1.0 (below book value)
- ROE: >5% (profitable, not a value trap)
- Operating margin: >3% (real business)
- Debt ratio: <200% (not overleveraged)
- Dividend yield: >0% (returning cash)
- Market cap: >=3,000억 KRW (liquidity)

### Macro context to always consider
- Korea imports ~70% of oil from Middle East — oil price spikes hurt KOSPI
- Semiconductor cycle drives KOSPI — monitor Samsung/SK Hynix
- KRW/USD exchange rate affects export competitiveness
- US Fed policy impacts global risk appetite
- Breadth narrowing = late cycle — favor defensive value over growth
