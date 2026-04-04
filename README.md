# Bulgogi - Korean Stock Value Analyzer

A Python tool that screens KOSPI/KOSDAQ-listed Korean companies for undervalued investment opportunities using data from Naver Finance APIs.

## What It Does

1. **Screens** all KOSPI/KOSDAQ stocks above a market cap threshold
2. **Fetches fundamentals** — PER, PBR, EPS, BPS, dividend yield, 52-week range, analyst consensus
3. **Fetches financial statements** — revenue, margins, ROE, debt ratio, cash flow
4. **Fetches price history** — computes volatility, period returns, 52-week position
5. **Applies a value screen** and assigns stocks to portfolio sleeves
6. **Generates reports** with portfolio recommendations

## Quick Start

```bash
pip install -r requirements.txt

# Fast async pipeline (~35 min for all KOSPI stocks above 100B KRW)
python src/analyzer_fast.py --market KOSPI

# Original sequential pipeline
python src/analyzer.py --market KOSPI

# Periodic rebalance with comparison to prior run
python src/rebalance.py --market KOSPI --compare output/prior_data.csv
```

## Pipelines

### `src/analyzer_fast.py` (recommended)

Async pipeline using `aiohttp` with concurrent workers. ~12x faster than the original.

```bash
python src/analyzer_fast.py                                  # both markets, default settings
python src/analyzer_fast.py --market KOSPI                   # KOSPI only
python src/analyzer_fast.py --market KOSPI --workers 10      # more concurrency
python src/analyzer_fast.py --min-cap 5000                   # 5000억 KRW minimum
python src/analyzer_fast.py --skip-prices                    # skip price history (~5 min)
python src/analyzer_fast.py --price-days 730                 # 2 years of price history
```

### `src/analyzer.py` (original)

Sequential pipeline, one request at a time with 1-second delays. Slower but simpler.

```bash
python src/analyzer.py --market KOSPI
python src/analyzer.py --market KOSPI --skip-prices --skip-financials  # screening + fundamentals only
```

### `src/rebalance.py`

Runs the fast pipeline, applies the value screen, assigns portfolio sleeves, and generates a report.

```bash
python src/rebalance.py --market KOSPI                          # full rebalance
python src/rebalance.py --dry-run                               # screen only, no prices
python src/rebalance.py --compare output/prior_data.csv         # diff vs previous run
```

## Value Screen Criteria

| Metric | Threshold | Rationale |
|--------|-----------|-----------|
| PER | 0 – 10 | Cheap relative to earnings |
| PBR | < 1.0 | Trading below book value |
| ROE | > 5% | Profitable (not a value trap) |
| Operating margin | > 3% | Real operating business |
| Debt ratio | < 200% | Not overleveraged |
| Dividend yield | > 0% | Returning cash to shareholders |
| Market cap | >= 3,000억 KRW | Minimum liquidity |

## Portfolio Sleeves

Stocks that pass the screen are assigned to one of three sleeves:

| Sleeve | Allocation | Criteria | Purpose |
|--------|-----------|----------|---------|
| **B: Quality Value** | 40% | Op margin >8%, debt <100%, ROE >8% | Core, downturn-resilient |
| **A: Value + Momentum** | 30% | Positive 3-month return, not in freefall | Tactical upside |
| **C: Dividend Fortress** | 30% | Dividend yield >4% | Income + downside buffer |

## Output

All results are saved to the `output/` directory:

- `kr_stocks_*.csv` — full dataset with 44 columns per stock
- `rebalance_portfolio_*.csv` — screened stocks with sleeve assignments
- `rebalance_report_*.txt` — human-readable portfolio report
- `portfolio_report_*.md` — detailed investment report with macro context

### Data columns (44)

**Screening:** ticker, name, market, close, market_cap, volume, change_pct

**Fundamentals:** PER, EPS, PBR, BPS, dividend_yield, DPS, consensus_PER, consensus_EPS, foreign_rate, high_52w, low_52w

**Financial Statements:** revenue, operating_profit, net_income, operating_margin, net_margin, ROE, debt_ratio, quick_ratio, reserve_ratio, EPS_fin, PER_fin, BPS_fin, PBR_fin, DPS_fin, fin_period

**Price Metrics:** volatility_60d, volatility_252d, return_1m, return_3m, return_6m, return_1y, avg_volume_20d, pct_of_52w_high, pct_of_52w_low

## Data Source

All data is sourced from [Naver Finance](https://finance.naver.com/) via their mobile API (`m.stock.naver.com/api`). No API key required.

**Endpoints used:**
- `/api/stocks/marketValue/{KOSPI|KOSDAQ}` — bulk ticker + market cap listing
- `/api/stock/{ticker}/integration` — fundamentals (PER, PBR, EPS, BPS, dividends, 52w)
- `/api/stock/{ticker}/finance/annual` — financial statements (margins, ROE, debt)
- `/api/stock/{ticker}/price` — daily OHLCV price history

## Performance

| Pipeline | KOSPI (1,125 stocks) | Both markets (~1,960 stocks) |
|----------|---------------------|------------------------------|
| `src/analyzer.py` (sequential) | ~3-7 hours | ~6-12 hours |
| `src/analyzer_fast.py` (async, 5 workers) | ~35 min | ~60 min |
| `src/analyzer_fast.py --skip-prices` | ~5 min | ~10 min |

## Project Structure

```
├── src/
│   ├── __init__.py          # Package init
│   ├── analyzer.py          # Original sequential pipeline
│   ├── analyzer_fast.py     # Fast async pipeline (recommended)
│   ├── rebalance.py         # Periodic rebalancer + report generator
│   ├── screener.py          # Phase 1: market cap screening
│   ├── fundamentals.py      # Phase 2: per-stock fundamentals
│   ├── financials.py        # Phase 3: financial statements
│   ├── prices.py            # Phase 4: price history + volatility
│   └── config.py            # Thresholds and API configuration
├── docs/
│   └── kr-stock-analyze.md  # Claude Code skill definition
├── output/                  # Generated CSVs and reports
│   ├── YYYYMMDD_kospi_raw.csv
│   ├── YYYYMMDD_kosdaq_raw.csv
│   ├── YYYYMMDD_all_raw.csv
│   ├── YYYYMMDD_all_undervalued.csv
│   ├── YYYYMMDD_all_portfolio.csv
│   └── YYYYMMDD_report.md
├── requirements.txt         # Python dependencies
└── README.md
```

### Output file naming convention

All output files are prefixed with `YYYYMMDD_` (date of data fetch):

| Pattern | Contents |
|---------|----------|
| `YYYYMMDD_kospi_raw.csv` | Full KOSPI dataset (44 columns) |
| `YYYYMMDD_kosdaq_raw.csv` | Full KOSDAQ dataset (44 columns) |
| `YYYYMMDD_all_raw.csv` | Combined KOSPI + KOSDAQ |
| `YYYYMMDD_all_undervalued.csv` | Stocks passing value screen |
| `YYYYMMDD_all_portfolio.csv` | Value picks with sleeve assignments |
| `YYYYMMDD_kosdaq_undervalued.csv` | KOSDAQ-only value picks |
| `YYYYMMDD_report.md` | Full investment report |

## Claude Code Skill

A custom `/kr-stock-analyze` skill is included for use with [Claude Code](https://claude.ai/code). It lets you run the full analysis pipeline conversationally from any Claude Code session.

### Setup

Copy the skill file to your Claude Code commands directory:

```bash
mkdir -p ~/.claude/commands
cp docs/kr-stock-analyze.md ~/.claude/commands/
```

### Usage

From any Claude Code session:

```
/kr-stock-analyze                    # analyze latest data or fetch fresh
/kr-stock-analyze KOSPI quick        # fast KOSPI-only screen (~5 min)
/kr-stock-analyze rebalance          # full rebalance with comparison to prior run
/kr-stock-analyze report             # re-analyze existing data without fetching
/kr-stock-analyze KOSPI KOSDAQ full  # both markets, all phases
```

### What the skill does

1. Checks for recent data in `output/` — reuses if less than 24 hours old, otherwise fetches fresh
2. Runs the fast async pipeline (`src/analyzer_fast.py`)
3. Applies the value screen and assigns portfolio sleeves (A: Momentum, B: Quality, C: Dividend)
4. Presents the top 20 undervalued stocks with key metrics (PER, PBR, ROE, margins, dividend yield)
5. Searches for current macro risk context (oil prices, geopolitical events, Fed policy, KRW/USD)
6. When rebalancing, compares to prior runs — shows stocks added, removed, and biggest metric changes

## Rebalance Schedule

### When to re-run

| Frequency | What to run | Why |
|-----------|-------------|-----|
| **Weekly (Sunday evening KST)** | `--skip-prices` quick screen | Catch earnings surprises, dividend changes |
| **Quarterly (after earnings season)** | Full run with prices | Financial statements update quarterly; rebalance portfolio |
| **On major events** | Full run | Oil spike >10%, Fed rate decision, geopolitical shock |

Korean earnings seasons: **mid-February** (Q4), **mid-May** (Q1), **mid-August** (Q2), **mid-November** (Q3). Run the full pipeline 1-2 weeks after each.

### Background command to prepare data for Claude Code analysis

Run this in your terminal before starting a Claude Code session. It fetches fresh data for both markets and leaves the CSVs ready for `/kr-stock-analyze report`:

```bash
cd /Users/richardryu/Desktop/cantwo/kr-stock-analyzer && \
DATE=$(date +%Y%m%d) && \
python3 src/analyzer_fast.py --market KOSPI --workers 5 --output ${DATE}_kospi_raw.csv && \
python3 src/analyzer_fast.py --market KOSDAQ --workers 5 --output ${DATE}_kosdaq_raw.csv && \
python3 -c "
import pandas as pd, os
d = '${DATE}'
kospi = pd.read_csv(f'output/{d}_kospi_raw.csv')
kosdaq = pd.read_csv(f'output/{d}_kosdaq_raw.csv')
assert kospi.shape[1] >= 40, f'KOSPI incomplete: {kospi.shape[1]} cols'
assert kosdaq.shape[1] >= 40, f'KOSDAQ incomplete: {kosdaq.shape[1]} cols'
combined = pd.concat([kospi, kosdaq], ignore_index=True)
combined.to_csv(f'output/{d}_all_raw.csv', index=False, encoding='utf-8-sig')
print(f'OK: {len(kospi)} KOSPI + {len(kosdaq)} KOSDAQ = {len(combined)} total, {combined.shape[1]} columns')
" && \
echo "Data ready. Open Claude Code and run: /kr-stock-analyze report"
```

Total time: ~10 minutes for both markets. Then open Claude Code and run `/kr-stock-analyze report` for analysis.

## Requirements

- Python 3.12+
- Dependencies: `pandas`, `requests`, `numpy`, `aiohttp`, `certifi`

## Disclaimer

This tool is for informational and educational purposes only. It is not financial advice. Data is sourced from Naver Finance and may differ from official exchange data. Always do your own research before making investment decisions.
