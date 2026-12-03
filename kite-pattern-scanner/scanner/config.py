"""All tunable knobs in one place."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
OUTPUT_DIR = ROOT / "output"
SESSION_FILE = ROOT / ".kite_session.json"

# --- Zerodha API rate limits (requests / second), kept just under the published caps
HIST_RATE = 2.9      # historical candles: 3/s
QUOTE_RATE = 0.95    # quote: 1/s, 500 instruments per call
QUOTE_BATCH = 500
FETCH_WORKERS = 6

# --- Universe
HISTORY_DAYS = 1100              # ~3 years of daily candles: SMA200 + deep pattern history
MIN_TURNOVER_CR = 5.0            # median 20-day traded value, Rs crore
MIN_PRICE = 20.0
UNIVERSE_REFRESH_DAYS = 7        # re-check illiquid names for liquidity once a week

# --- Session timing (IST)
MARKET_OPEN = "09:15"
SCAN_AT = "09:25"                # first scan: lets the opening range form
MARKET_MINUTES = 375

# --- Funnel sizes
TA_SHORTLIST = 25                # survivors of technical stage that get news + intraday checks
TOP_N = 5

# --- Historical confirmation
TARGET_HIT_RATE = 0.60           # target set so the signal historically hit it ~60% of the time
PRIOR_STRENGTH = 10              # Bayesian shrink of a stock's own stats toward the universe's
MIN_POOLED_SAMPLES = 50
MIN_TARGET_ATR = 0.30            # target floor, in daily ATRs
MAX_TARGET_ATR = 1.50

# --- Live filters
MAX_GAP_UP = 0.04                # skip gap-ups beyond 4% (exhaustion)
MAX_GAP_DOWN = -0.025
MAX_CHASE = 0.5                  # skip if price already ran >50% of the target past the trigger

# --- News
NEWS_LOOKBACK_DAYS = 3
NEWS_TIMEOUT = 6
NEWS_VETO = -0.45                # drop a pick when its news sentiment is this negative
