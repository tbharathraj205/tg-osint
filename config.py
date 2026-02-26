"""
config.py — Loads credentials from .env and defines tool-wide constants.
"""

import os
import sys
from dotenv import load_dotenv

load_dotenv()

# ── Credentials ────────────────────────────────────────────────────────────────

def _require(var: str) -> str:
    value = os.getenv(var)
    if not value:
        print(f"[ERROR] Missing required environment variable: {var}")
        print(f"        Copy .env.example to .env and fill in your values.")
        sys.exit(1)
    return value

API_ID      = int(_require("TG_API_ID"))
API_HASH    = _require("TG_API_HASH")
PHONE       = _require("TG_PHONE")
SESSION     = os.getenv("TG_SESSION", "tg_osint_session")

# ── Tool Metadata ──────────────────────────────────────────────────────────────

TOOL_NAME    = "TG-OSINT"
TOOL_VERSION = "1.0.0"
DISCLAIMER   = "For authorized OSINT / law-enforcement use only."

# ── Keywords ───────────────────────────────────────────────────────────────────
# Keywords are loaded from keywords.txt (one per line, # = comment).
# Edit that file to add or remove search terms.
# Example entries: keyword1, keyword2, keyword3

KEYWORDS_FILE = os.path.join(os.path.dirname(__file__), "keywords.txt")

def load_keywords() -> list[str]:
    if not os.path.exists(KEYWORDS_FILE):
        print(f"[ERROR] keywords.txt not found at {KEYWORDS_FILE}")
        print(f"        Create it with one keyword per line.")
        sys.exit(1)
    keywords = []
    with open(KEYWORDS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                keywords.append(line)
    if not keywords:
        print(f"[ERROR] keywords.txt is empty. Add at least one keyword.")
        sys.exit(1)
    return keywords

DEFAULT_KEYWORDS = load_keywords()

# ── Defaults ───────────────────────────────────────────────────────────────────

DEFAULT_OUTPUT_DIR   = "output"
DEFAULT_MSG_LIMIT    = 100
DEFAULT_SEARCH_LIMIT = 10
RATE_SLEEP_SECONDS   = 1.5
