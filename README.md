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
python analyzer_fast.py --market KOSPI

# Original sequential pipeline
python analyzer.py --market KOSPI

# Periodic rebalance with comparison to prior run
python rebalance.py --market KOSPI --compare output/prior_data.csv
```

## Pipelines

### `analyzer_fast.py` (recommended)

Async pipeline using `aiohttp` with concurrent workers. ~12x faster than the original.

```bash
python analyzer_fast.py                                  # both markets, default settings
python analyzer_fast.py --market KOSPI                   # KOSPI only
python analyzer_fast.py --market KOSPI --workers 10      # more concurrency
python analyzer_fast.py --min-cap 5000                   # 5000억 KRW minimum
python analyzer_fast.py --skip-prices                    # skip price history (~5 min)
python analyzer_fast.py --price-days 730                 # 2 years of price history
```

### `analyzer.py` (original)

Sequential pipeline, one request at a time with 1-second delays. Slower but simpler.

```bash
python analyzer.py --market KOSPI
python analyzer.py --market KOSPI --skip-prices --skip-financials  # screening + fundamentals only
```

### `rebalance.py`

Runs the fast pipeline, applies the value screen, assigns portfolio sleeves, and generates a report.

```bash
python rebalance.py --market KOSPI                          # full rebalance
python rebalance.py --dry-run                               # screen only, no prices
python rebalance.py --compare output/prior_data.csv         # diff vs previous run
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
| `analyzer.py` (sequential) | ~3-7 hours | ~6-12 hours |
| `analyzer_fast.py` (async, 5 workers) | ~35 min | ~60 min |
| `analyzer_fast.py --skip-prices` | ~5 min | ~10 min |

## Project Structure

```
├── analyzer.py          # Original sequential pipeline
├── analyzer_fast.py     # Fast async pipeline (recommended)
├── rebalance.py         # Periodic rebalancer + report generator
├── screener.py          # Phase 1: market cap screening
├── fundamentals.py      # Phase 2: per-stock fundamentals
├── financials.py        # Phase 3: financial statements
├── prices.py            # Phase 4: price history + volatility
├── config.py            # Thresholds and API configuration
├── requirements.txt     # Python dependencies
└── output/              # Generated CSVs and reports
```

## Claude Code Skill

A custom `/kr-stock-analyze` skill is included for use with [Claude Code](https://claude.ai/code). It lets you run the full analysis pipeline conversationally.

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

- Checks for recent data in `output/` (reuses if <24 hours old, otherwise fetches fresh)
- Runs the fast async pipeline (`analyzer_fast.py`)
- Applies the value screen and assigns portfolio sleeves
- Presents top 20 undervalued stocks with key metrics
- Includes macro risk context (oil prices, geopolitical events, Fed policy)
- Compares to prior runs when rebalancing

## Requirements

- Python 3.12+
- Dependencies: `pandas`, `requests`, `numpy`, `aiohttp`

## Disclaimer

This tool is for informational and educational purposes only. It is not financial advice. Data is sourced from Naver Finance and may differ from official exchange data. Always do your own research before making investment decisions.
