"""
main.py — TG-OSINT entry point. CLI, orchestration, banner.
"""

import argparse
import asyncio
import json
import os

from rich.console import Console
from rich.table import Table
from telethon import TelegramClient

import config
from utils import print_banner, log_info, log_success, log_warn, log_error
from scraper import search_targets, join_target, fetch_messages, fetch_admins, fetch_member_count
from reporter import (
    ensure_dirs, load_seen, save_seen,
    save_messages_txt, save_admins_csv, save_report_json, download_media,
)

console = Console()


# ── CLI ────────────────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="tg-osint",
        description="TG-OSINT — Telegram OSINT scraper for investigative use.",
    )
    parser.add_argument(
        "--keywords",
        type=str,
        default=None,
        help="Comma-separated keywords to search (overrides built-in list).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=config.DEFAULT_MSG_LIMIT,
        help=f"Messages to fetch per target (default: {config.DEFAULT_MSG_LIMIT}).",
    )
    parser.add_argument(
        "--search-limit",
        type=int,
        default=config.DEFAULT_SEARCH_LIMIT,
        dest="search_limit",
        help=f"Max results per keyword search (default: {config.DEFAULT_SEARCH_LIMIT}).",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=config.DEFAULT_OUTPUT_DIR,
        help=f"Base output directory (default: {config.DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--no-join",
        action="store_true",
        dest="no_join",
        help="Search only — do not join any group or channel.",
    )
    parser.add_argument(
        "--no-download",
        action="store_true",
        dest="no_download",
        help="Skip media downloads (text + JSON + CSV reports are still saved).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Ignore seen.json and re-scrape all discovered targets.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Show verbose/debug output.",
    )
    return parser.parse_args()


# ── Discovery Table ────────────────────────────────────────────────────────────

def print_discovery_table(targets: list[dict]) -> None:
    table = Table(title="Discovered Targets", border_style="cyan", show_lines=True)
    table.add_column("#",            style="dim",    width=4)
    table.add_column("Title",        style="bold white")
    table.add_column("ID",           style="cyan")
    table.add_column("Type",         style="magenta")
    table.add_column("Members",      style="green",  justify="right")
    table.add_column("Keyword Hits", style="yellow")

    for i, t in enumerate(targets, 1):
        table.add_row(
            str(i),
            t["title"],
            str(t["id"]),
            t["type"],
            str(t.get("member_count", 0)),
            ", ".join(t.get("keyword_hits", [])),
        )
    console.print(table)


# ── Summary ────────────────────────────────────────────────────────────────────

def print_summary(
    total_found: int,
    total_joined: int,
    total_skipped: int,
    total_messages: int,
    total_media: int,
    total_errors: int,
) -> None:
    from rich.panel import Panel
    summary = (
        f"[green]Targets found   : {total_found}[/green]\n"
        f"[green]Targets joined  : {total_joined}[/green]\n"
        f"[yellow]Targets skipped : {total_skipped}[/yellow]\n"
        f"[cyan]Messages scraped: {total_messages}[/cyan]\n"
        f"[cyan]Media downloaded: {total_media}[/cyan]\n"
        f"[{'red' if total_errors else 'dim'}]Errors          : {total_errors}[/{'red' if total_errors else 'dim'}]"
    )
    console.print(Panel(summary, title="[bold]Run Summary[/bold]", border_style="cyan"))


# ── Main ───────────────────────────────────────────────────────────────────────

async def run(args: argparse.Namespace) -> None:
    keywords = (
        [k.strip() for k in args.keywords.split(",") if k.strip()]
        if args.keywords
        else config.DEFAULT_KEYWORDS
    )

    client = TelegramClient(config.SESSION, config.API_ID, config.API_HASH)
    await client.start(phone=config.PHONE)

    # ── Search ──────────────────────────────────────────────────────────────────
    console.rule("[cyan]Phase 1 — Search[/cyan]")
    targets = await search_targets(client, keywords, search_limit=args.search_limit)

    if not targets:
        log_warn("No targets found. Exiting.")
        await client.disconnect()
        return

    # ── Fetch member counts ─────────────────────────────────────────────────────
    for t in targets:
        t["member_count"] = await fetch_member_count(client, t)

    print_discovery_table(targets)

    # ── Deduplication ───────────────────────────────────────────────────────────
    seen: set[int] = set() if args.reset else load_seen(args.output)
    new_targets = [t for t in targets if t["id"] not in seen]
    skipped = len(targets) - len(new_targets)
    if skipped:
        log_info(f"Skipping {skipped} already-seen target(s) (use --reset to re-scrape).")

    # ── Save target list ────────────────────────────────────────────────────────
    os.makedirs(args.output, exist_ok=True)
    groups_list_path = os.path.join(args.output, "targets.json")
    with open(groups_list_path, "w", encoding="utf-8") as f:
        json.dump(targets, f, ensure_ascii=False, indent=2)
    log_success(f"Target list saved → {groups_list_path}")

    # ── Join + Scrape ───────────────────────────────────────────────────────────
    stats = {"joined": 0, "messages": 0, "media": 0, "errors": 0}

    for i, target in enumerate(new_targets, 1):
        console.rule(f"[cyan]Target {i}/{len(new_targets)}: {target['title']}[/cyan]")

        # Join
        if not args.no_join:
            console.rule("[cyan]Phase 2 — Join[/cyan]", characters="·")
            joined = await join_target(client, target)
            if joined:
                stats["joined"] += 1
        else:
            log_info("--no-join flag set, skipping join.")

        # Fetch messages
        console.rule("[cyan]Phase 3 — Fetch Messages[/cyan]", characters="·")
        messages = await fetch_messages(client, target, limit=args.limit)
        stats["messages"] += sum(1 for m in messages if m.message)

        # Fetch admins
        console.rule("[cyan]Phase 4 — Fetch Admins[/cyan]", characters="·")
        admins = await fetch_admins(client, target)

        # Ensure output directories
        dirs = ensure_dirs(args.output, target)

        # Save text transcript
        txt_path = save_messages_txt(dirs, target, messages, admins)
        log_success(f"Transcript → {txt_path}")

        # Save admins CSV
        csv_path = save_admins_csv(dirs, admins)
        log_success(f"Admins CSV → {csv_path}")

        # Download media
        media_manifest: dict = {"photos": [], "videos": [], "documents": []}
        if not args.no_download:
            console.rule("[cyan]Phase 5 — Download Media[/cyan]", characters="·")
            media_manifest = await download_media(client, dirs, messages)
            stats["media"] += sum(len(v) for v in media_manifest.values())
        else:
            log_info("--no-download flag set, skipping media.")

        # Save JSON report
        report_path = save_report_json(dirs, target, admins, messages, media_manifest)
        log_success(f"Report JSON → {report_path}")

        # Mark as seen
        seen.add(target["id"])
        save_seen(args.output, seen)

    await client.disconnect()

    print_summary(
        total_found=len(targets),
        total_joined=stats["joined"],
        total_skipped=skipped,
        total_messages=stats["messages"],
        total_media=stats["media"],
        total_errors=stats["errors"],
    )


def main() -> None:
    print_banner()
    args = parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()