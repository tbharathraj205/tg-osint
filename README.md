# TG-OSINT

A Telegram OSINT tool built with [Telethon](https://docs.telethon.dev/) for investigative and law-enforcement use.  
Searches Telegram groups and channels using configurable keywords, optionally joins them, scrapes messages and media, profiles admins, and produces structured reports.

> **For authorized OSINT / law-enforcement use only.**

---

## Features

- Keyword-based search across Telegram groups and channels
- Configurable keywords stored in `keywords.txt` (never hardcoded)
- Optionally joins discovered public groups/channels
- Fetches messages, photos, videos, and documents
- Collects and resolves full admin profiles (username, name, rights)
- Rich terminal UI — color-coded output, discovery table, progress bars, run summary
- Per-target structured output:
  - `report.json` — full metadata, admin list, message count, media manifest
  - `admins.csv` — flat admin table for spreadsheet analysis
  - `messages.txt` — plain-text transcript with admin header
  - `photos/`, `videos/`, `documents/` — downloaded media
- Deduplication via `seen.json` — skips already-scraped targets on re-runs
- Rate limiting and automatic `FloodWaitError` handling
- CLI with flags for full control over every run

---

## Project Structure

```
tg-osint/
 main.py          # CLI entry point — argparse, banner, orchestration
 config.py        # .env loader, constants, keyword loader
 scraper.py       # Telethon logic — search, join, fetch messages & admins
 reporter.py      # File I/O — JSON, CSV, txt, media downloads, deduplication
 utils.py         # Banner, filename sanitizer, rate-limit helpers, loggers
 keywords.txt     # Search keywords (one per line, # = comment) — gitignored
 .env             # Credentials — gitignored, copy from .env.example
 .env.example     # Credential template
 requirements.txt
 .gitignore
```

---

## Installation

**Requirements:** Python 3.10+

```bash
git clone https://github.com/tbharathraj205/tg-osint.git
cd tg-osint

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows
# source .venv/bin/activate        # macOS/Linux

pip install -r requirements.txt
```

---

## Configuration

**1. Credentials** — copy `.env.example` to `.env` and fill in your values from [my.telegram.org/apps](https://my.telegram.org/apps):

```env
TG_API_ID=your_api_id
TG_API_HASH=your_api_hash
TG_PHONE=+12223334444
TG_SESSION=tg_osint_session
```

**2. Keywords** — edit `keywords.txt` (one per line, `#` lines are comments):

```
# examples
keyword1
keyword2
keyword3
```

---

## Usage

```bash
python main.py --help
```

```
options:
  --keywords TEXT        Comma-separated keywords (overrides keywords.txt)
  --limit INT            Messages to fetch per target (default: 100)
  --search-limit INT     Max results per keyword search (default: 10)
  --output PATH          Base output directory (default: ./output)
  --no-join              Search only — do not join any group or channel
  --no-download          Skip media downloads (reports still saved)
  --reset                Ignore seen.json and re-scrape all targets
  -v, --verbose          Verbose output
  -h, --help             Show help and exit
```

### Examples

```bash
# Dry run — search only, no joins, no downloads
python main.py --no-join --no-download --limit 5

# Full run with default keywords
python main.py --limit 100

# Override keywords on the fly
python main.py --keywords "keyword1,keyword2" --limit 50

# Re-scrape targets already seen in a previous run
python main.py --reset
```

---

## Output

Each discovered target gets its own folder under `output/`:

```
output/
 targets.json                   # All discovered targets for this run
 seen.json                      # Deduplication state across runs
 <GroupName>_<ID>/
     report.json                # Full structured report
     admins.csv                 # Admin details (id, username, rights, ...)
     messages.txt               # Plain-text transcript
     photos/
     videos/
     documents/
```

---

## First Run — Authentication

On the first run Telethon will prompt for:

1. **Verification code** — Telegram sends this to your account; enter it in the terminal immediately (valid ~2 min)
2. **2FA password** — only if you have Two-Step Verification enabled in Telegram; press Enter to skip if not set

A `.session` file is saved after authentication — subsequent runs will not prompt again.