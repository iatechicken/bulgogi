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

## CRITICAL: Pre-flight checks before running the pipeline

Before running `analyzer_fast.py`, ALWAYS perform these checks to avoid silent failures:

### 1. Validate SSL/aiohttp works
```bash
python3 -c "
import asyncio, aiohttp, ssl, certifi
async def t():
    ctx = ssl.create_default_context(cafile=certifi.where())
    conn = aiohttp.TCPConnector(ssl=ctx)
    async with aiohttp.ClientSession(connector=conn) as s:
        async with s.get('https://m.stock.naver.com/api/stock/005930/integration') as r:
            d = await r.json()
            assert len(d.get('totalInfos', [])) > 0, 'EMPTY RESPONSE — SSL or API broken'
            print(f'OK: {len(d[\"totalInfos\"])} fields returned')
asyncio.run(t())
"
```
If this fails with SSL errors, run: `pip install certifi` and ensure `src/analyzer_fast.py` uses `ssl.create_default_context(cafile=certifi.where())`.

### 2. Validate output after pipeline completes
After any pipeline run, ALWAYS check the output CSV has all 44 columns:
```bash
python3 -c "
import pandas as pd, sys
df = pd.read_csv('output/<filename>.csv')
assert df.shape[1] >= 40, f'INCOMPLETE: only {df.shape[1]} columns (expected 44). Phases 2-4 likely failed silently.'
assert df['PER'].notna().sum() > 0, 'PER column is all null — fundamentals fetch failed'
print(f'OK: {df.shape[0]} stocks, {df.shape[1]} columns, {df[\"PER\"].notna().sum()} with PER data')
"
```
**If only 7 columns exist, Phases 2-4 failed silently** — diagnose before re-running.

### 3. Check dependencies are installed in the active environment
```bash
python3 -c "import aiohttp, certifi, pandas, numpy; print('All deps OK')"
```
If using a `.venv`, make sure to `pip install -r requirements.txt` inside it first.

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

2. **Run pre-flight checks** (SSL, deps) before any data fetch

3. Apply the value screen and sleeve assignment from `rebalance.py`

4. **Validate the output CSV** has 44 columns before proceeding to analysis

5. Present results:
   - Total stocks screened and passing
   - Top 20 undervalued stocks with key metrics (PER, PBR, ROE, margin, div yield, sleeve)
   - Sleeve breakdown with stock lists
   - Portfolio statistics (median PER, PBR, ROE, yield)
   - Risk factors to watch (check recent news for oil prices, geopolitical events, Fed policy)

6. If comparing to a prior run, show:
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

### Output file naming convention
Files are named `YYYYMMDD_<market>_<type>.csv`:
- `YYYYMMDD_kospi_raw.csv` / `YYYYMMDD_kosdaq_raw.csv` — full per-market data
- `YYYYMMDD_all_raw.csv` — combined
- `YYYYMMDD_all_undervalued.csv` — value screen results
- `YYYYMMDD_all_portfolio.csv` — with sleeve assignments
- `YYYYMMDD_report.md` — investment report

### Rebalance schedule
- **Weekly (Sunday evening KST)**: quick `--skip-prices` screen for earnings surprises
- **Quarterly (after earnings season)**: full run with prices, rebalance portfolio
  - Korean earnings seasons: mid-Feb (Q4), mid-May (Q1), mid-Aug (Q2), mid-Nov (Q3)
- **On major events**: oil spike >10%, Fed rate decision, geopolitical shock

### Background command for user to prepare data before a Claude session
The user can run this in terminal before opening Claude Code:
```bash
cd /Users/richardryu/Desktop/cantwo/kr-stock-analyzer && \
DATE=$(date +%Y%m%d) && \
python3 src/analyzer_fast.py --market KOSPI --workers 5 --output ${DATE}_kospi_raw.csv && \
python3 src/analyzer_fast.py --market KOSDAQ --workers 5 --output ${DATE}_kosdaq_raw.csv && \
python3 -c "
import pandas as pd
d = '${DATE}'
kospi = pd.read_csv(f'output/{d}_kospi_raw.csv')
kosdaq = pd.read_csv(f'output/{d}_kosdaq_raw.csv')
assert kospi.shape[1] >= 40 and kosdaq.shape[1] >= 40
combined = pd.concat([kospi, kosdaq], ignore_index=True)
combined.to_csv(f'output/{d}_all_raw.csv', index=False, encoding='utf-8-sig')
print(f'OK: {len(combined)} stocks, {combined.shape[1]} columns')
"
```
Then: `/kr-stock-analyze report` to analyze without re-fetching.

### Known issues and fixes
- **SSL cert failure with aiohttp on macOS Python 3.14**: aiohttp doesn't use system certs. Fix: `pip install certifi` and use `ssl.create_default_context(cafile=certifi.where())` in TCPConnector. Already patched in `analyzer_fast.py`.
- **Silent failures**: aiohttp errors are caught and retried, but if SSL is broken ALL requests fail silently, producing a 7-column CSV (Phase 1 only). Always validate column count after a run.
- **Virtual environments**: The user uses `.venv` — always check deps are installed there, not just system Python.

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
