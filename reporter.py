"""
reporter.py — File I/O: JSON reports, CSV, plain-text transcripts, media downloads.
"""

import csv
import json
import os
from datetime import datetime, timezone
from typing import Any

from telethon import TelegramClient
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto
from rich.progress import Progress, BarColumn, TextColumn, TimeRemainingColumn

from utils import console, sanitize_filename, log_info, log_success, log_warn, log_error


# ── Directory Helpers ──────────────────────────────────────────────────────────

def target_dir(base_output: str, target: dict) -> str:
    safe_title = sanitize_filename(target["title"])
    folder = f"{safe_title}_{target['id']}"
    return os.path.join(base_output, folder)


def ensure_dirs(base_output: str, target: dict) -> dict[str, str]:
    root = target_dir(base_output, target)
    dirs = {
        "root":      root,
        "photos":    os.path.join(root, "photos"),
        "videos":    os.path.join(root, "videos"),
        "documents": os.path.join(root, "documents"),
    }
    for path in dirs.values():
        os.makedirs(path, exist_ok=True)
    return dirs


# ── Seen / Deduplication ───────────────────────────────────────────────────────

def _seen_path(base_output: str) -> str:
    os.makedirs(base_output, exist_ok=True)
    return os.path.join(base_output, "seen.json")


def load_seen(base_output: str) -> set[int]:
    path = _seen_path(base_output)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_seen(base_output: str, seen: set[int]) -> None:
    with open(_seen_path(base_output), "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, indent=2)


# ── Messages Text ──────────────────────────────────────────────────────────────

def save_messages_txt(dirs: dict, target: dict, messages: list[Any], admins: list[dict]) -> str:
    path = os.path.join(dirs["root"], "messages.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"Group/Channel Name : {target['title']}\n")
        f.write(f"ID                 : {target['id']}\n")
        f.write(f"Type               : {target['type']}\n")
        f.write(f"Members            : {target.get('member_count', 0)}\n")
        f.write(f"Keyword Hits       : {', '.join(target.get('keyword_hits', []))}\n")
        f.write(f"Scraped At         : {datetime.now(timezone.utc).isoformat()}\n")
        f.write("\n── Admins ──────────────────────────────────────────────\n")
        for a in admins:
            f.write(f"  @{a['username'] or '(no username)'}  |  {a['first_name']} {a['last_name']}  |  ID: {a['id']}\n")
        f.write("\n── Messages ────────────────────────────────────────────\n\n")
        for msg in messages:
            if msg.message:
                f.write(f"[{msg.id}] {msg.message}\n\n")
    return path


# ── Admins CSV ─────────────────────────────────────────────────────────────────

ADMIN_CSV_FIELDS = [
    "id", "username", "first_name", "last_name", "phone",
    "is_anonymous", "can_change_info", "can_delete_messages",
    "can_invite_users", "can_ban_users", "can_pin_messages", "can_manage_call",
]

def save_admins_csv(dirs: dict, admins: list[dict]) -> str:
    path = os.path.join(dirs["root"], "admins.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ADMIN_CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for a in admins:
            writer.writerow({field: a.get(field, "") for field in ADMIN_CSV_FIELDS})
    return path


# ── JSON Report ────────────────────────────────────────────────────────────────

def save_report_json(
    dirs: dict,
    target: dict,
    admins: list[dict],
    messages: list[Any],
    media_manifest: dict[str, list[str]],
) -> str:
    report = {
        "title":        target["title"],
        "id":           target["id"],
        "type":         target["type"],
        "username":     target.get("username"),
        "member_count": target.get("member_count", 0),
        "scraped_at":   datetime.now(timezone.utc).isoformat(),
        "keyword_hits": target.get("keyword_hits", []),
        "admins":       admins,
        "message_count": sum(1 for m in messages if m.message),
        "media": media_manifest,
    }
    path = os.path.join(dirs["root"], "report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return path


# ── Media Downloads ────────────────────────────────────────────────────────────

async def download_media(
    client: TelegramClient,
    dirs: dict,
    messages: list[Any],
) -> dict[str, list[str]]:
    manifest: dict[str, list[str]] = {"photos": [], "videos": [], "documents": []}

    media_messages = [
        m for m in messages
        if isinstance(m.media, (MessageMediaPhoto, MessageMediaDocument))
    ]

    if not media_messages:
        return manifest

    with Progress(
        TextColumn("[cyan]{task.description}"),
        BarColumn(),
        "[progress.percentage]{task.percentage:>3.0f}%",
        TimeRemainingColumn(),
        console=console,
        transient=True,
    ) as progress:
        task = progress.add_task("Downloading media...", total=len(media_messages))

        for msg in media_messages:
            try:
                if isinstance(msg.media, MessageMediaPhoto):
                    path = os.path.join(dirs["photos"], f"photo_{msg.id}.jpg")
                    await client.download_media(msg, file=path)
                    manifest["photos"].append(path)

                elif isinstance(msg.media, MessageMediaDocument):
                    mime = msg.media.document.mime_type or ""
                    if mime.startswith("video/"):
                        path = os.path.join(dirs["videos"], f"video_{msg.id}.mp4")
                        await client.download_media(msg, file=path)
                        manifest["videos"].append(path)
                    else:
                        ext = ".dat"
                        for attr in msg.media.document.attributes:
                            if hasattr(attr, "file_name") and attr.file_name:
                                ext = os.path.splitext(attr.file_name)[-1]
                                break
                        path = os.path.join(dirs["documents"], f"document_{msg.id}{ext}")
                        await client.download_media(msg, file=path)
                        manifest["documents"].append(path)

            except Exception as e:
                log_warn(f"Failed to download media from message {msg.id}: {e}")

            progress.advance(task)

    total = sum(len(v) for v in manifest.values())
    log_success(f"Downloaded {total} media file(s)")
    return manifest
