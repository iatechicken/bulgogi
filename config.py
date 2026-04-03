"""Configuration for Korean stock analyzer."""

# Minimum market cap filter (in KRW)
MIN_MARKET_CAP = 100_000_000_000  # 100 billion KRW (1000억)

# Rate limiting
REQUEST_DELAY_SEC = 1.0  # Polite delay between per-stock requests

# Naver Finance API
NAVER_API_BASE = "https://m.stock.naver.com/api"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}

# Historical price lookback
PRICE_HISTORY_DAYS = 365 * 3  # 3 years for volatility/trend analysis

# Output
OUTPUT_DIR = "output"
