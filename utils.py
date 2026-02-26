"""
utils.py — Banner, filename sanitization, rate-limit helpers.
"""

import asyncio
import re
from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from config import TOOL_NAME, TOOL_VERSION, DISCLAIMER

console = Console()


# ── Banner ─────────────────────────────────────────────────────────────────────

BANNER_ART = r"""
 _____ ____      ___  ____ ___ _   _ _____ 
|_   _/ ___|    / _ \/ ___|_ _| \ | |_   _|
  | || |  _    | | | \___ \| ||  \| | | |  
  | || |_| |   | |_| |___) | || |\  | | |  
  |_| \____|    \___/|____/___|_| \_| |_|  
"""

def print_banner() -> None:
    title = Text(BANNER_ART, style="bold cyan", justify="center")
    subtitle = Text(
        f"v{TOOL_VERSION}  |  {datetime.utcnow().strftime('%Y-%m-%d')}  |  {DISCLAIMER}",
        style="dim",
        justify="center",
    )
    panel_content = Text.assemble(title, "\n", subtitle)
    console.print(Panel(panel_content, border_style="cyan", padding=(0, 2)))


# ── Filename Sanitization ──────────────────────────────────────────────────────

_ILLEGAL_CHARS = re.compile(r'[\\/:*?"<>|]')

def sanitize_filename(name: str, max_len: int = 64) -> str:
    """Strip characters illegal on Windows/Linux filesystems; truncate to max_len."""
    sanitized = _ILLEGAL_CHARS.sub("_", name)
    sanitized = sanitized.strip(". ")
    return sanitized[:max_len] if len(sanitized) > max_len else sanitized


# ── Rate Limiting ──────────────────────────────────────────────────────────────

async def rate_sleep(seconds: float) -> None:
    console.print(f"  [dim]Waiting {seconds}s (rate limit)...[/dim]")
    await asyncio.sleep(seconds)


async def handle_flood_wait(exc) -> None:
    wait = exc.seconds + 5
    console.print(f"  [yellow]FloodWaitError — waiting {wait}s before retrying...[/yellow]")
    await asyncio.sleep(wait)


# ── Logging Helpers ────────────────────────────────────────────────────────────

def log_info(msg: str)    -> None: console.print(f"  [cyan][*][/cyan] {msg}")
def log_success(msg: str) -> None: console.print(f"  [green][+][/green] {msg}")
def log_warn(msg: str)    -> None: console.print(f"  [yellow][!][/yellow] {msg}")
def log_error(msg: str)   -> None: console.print(f"  [red][-][/red] {msg}")
