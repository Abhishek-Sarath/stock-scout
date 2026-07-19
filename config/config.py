# ── Universe ──────────────────────────────────────────
UNIVERSE_PATH = "data/universe/ind_nifty500list.csv"
RESULTS_PATH = "data/results/"

# ── Market Regime ─────────────────────────────────────
NIFTY50_TICKER = "^NSEI"
NIFTY50_DMA_PERIOD = 50
REGIME_RSI_BULL = 35
REGIME_RSI_CORRECTION = 25

# ── Liquidity Gate ────────────────────────────────────
MIN_MARKET_CAP_CR = 1000
MIN_ADTV_CR = 5

# ── Technical Screen ──────────────────────────────────
RSI_PERIOD = 14
DMA_PERIOD = 200
DMA_SLOPE_LOOKBACK = 20
PCT_FROM_52W_LOW_MAX = 15
ATH_DROP_MIN_PCT = 20
ATH_DROP_AUTO_BORDERLINE = 35
ATH_DROP_MAX_HARD = 55
TECHNICAL_MIN_SIGNALS = 2

# ── Fundamental Gate ──────────────────────────────────
ROE_MIN_STRICT = 15
ROE_MIN_BORDERLINE = 10
DE_MAX_DEFAULT = 0.5
DE_MAX_CAPEX_HEAVY = 2.0
PLEDGING_MAX_STRICT = 10
PLEDGING_MAX_BORDERLINE = 20
FUNDAMENTAL_MIN_STRICT = 5
FUNDAMENTAL_MIN_BORDERLINE = 4

# ── Scoring ───────────────────────────────────────────
SWING_TAG_THRESHOLD = 4
LT_TAG_THRESHOLD = 4
MAX_STOCKS_PER_SECTOR = 3

# ── LLM ──────────────────────────────────────────────
GEMINI_MODEL = "gemini-3.1-flash-lite-preview"
GEMINI_FALLBACK = "gemini-2.5-flash-lite"
LLM_MAX_TOKENS = 800
LLM_TEMPERATURE = 0.2
LLM_DELAY_SECONDS = 2

# ── APIs ─────────────────────────────────────────────
YFINANCE_DELAY = 0.5
NEWS_HEADLINES_PER_STOCK = 5
NEWS_LOOKBACK_DAYS = 7