"""Every cap and tunable number lives here."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FULLRIDE_DATA", ROOT / "data"))
PORT = int(os.environ.get("FULLRIDE_PORT", "8765"))

# AI engine
MODEL_WEB = "haiku"  # discovery calls, WebSearch only
MODEL_READ = "haiku"  # every other call, no tools at all
CALL_BUDGET_USD = 0.60  # hard cap for one call
CALL_TIMEOUT_S = 300
READ_CALLS_AT_ONCE = 4
SEARCH_CALLS_AT_ONCE = 3
QUERIES_PER_CALL = 3
LEADS_PER_RANKING = 60
PROGRAMMES_PER_SCHEME = 4  # looked at when a scholarship lets the user choose the programme

# Downloads
FETCHES_AT_ONCE = 4
FETCH_TIMEOUT_S = 20
FETCH_MAX_BYTES = 10 * 1024 * 1024
FETCH_DELAY_S = 1.0  # between two requests to the same site
EXTRA_PAGES_PER_LEAD = 4
CONTENT_PAGES_PER_LEAD = 1  # about what is taught, on top of the pages above
MIN_PAGE_CHARS = 200
PDF_MAX_PAGES = 60
PAGE_CHARS_TO_MODEL = 16_000  # the full text is still saved and used to check quotes

# CV
CV_MAX_BYTES = 5 * 1024 * 1024
CV_MAX_CHARS = 16_000
BACKGROUND_MAX_CHARS = 4000

# Judgement
SMALL_FEE_MAX = 1000  # a year, in euros, dollars or a similar currency; more than this is part of the tuition
HOURS_PER_MONTH = 160
TIGHT_DAYS = 60
NEAR_MISS_DAYS = 120
STIPEND_FAILS_BELOW = 0.5  # share of the official monthly living cost
STIPEND_PASSES_FROM = 0.8
MIN_NEW_LEADS = 3  # a round with fewer new leads counts as dry
DRY_ROUNDS_TO_STOP = 2

# cost_usd is what the CLI reports. On a subscription it is an estimate, not a bill.
MODES = {
    "quick": {"label": "Quick", "angles": [1, 3, 4, 6], "queries": 12, "rounds": 1, "leads": 14, "schemes": 4,
              "catalogue_pages": 12, "cost_usd": 1.5, "minutes": 20},
    "deep": {"label": "Deep", "angles": [1, 2, 3, 4, 5, 6, 7], "queries": 150, "rounds": 8, "leads": 150, "schemes": 15,
             "catalogue_pages": 60, "cost_usd": 10.0, "minutes": 150},
}

ANGLES = {
    1: "Host-government schemes open to the user's nationality",
    2: "Home-country, embassy and bilateral schemes",
    3: "Multi-country joint master's programmes and their official catalogue",
    4: "Universities that fund master's students themselves, by region",
    5: "Foundations and companies",
    6: "Specific programmes in the user's fields",
    7: "Departments that pay master's students (research or teaching assistant posts)",
}
