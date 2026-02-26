"""
scraper.py — All Telethon logic: search, join, fetch messages and admins.
"""

import asyncio
from typing import Any

from telethon import TelegramClient, functions
from telethon.tl.functions.contacts import SearchRequest
from telethon.tl.functions.messages import GetHistoryRequest
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.types import ChannelParticipantsAdmins
from telethon.errors import (
    ChatAdminRequiredError,
    FloodWaitError,
    UserAlreadyParticipantError,
    ChannelPrivateError,
)

from config import RATE_SLEEP_SECONDS
from utils import console, rate_sleep, handle_flood_wait, log_info, log_success, log_warn, log_error


# ── Search ─────────────────────────────────────────────────────────────────────

async def search_targets(
    client: TelegramClient,
    keywords: list[str],
    search_limit: int = 10,
) -> list[dict]:
    """Search Telegram for groups/channels matching each keyword.
    Returns a deduplicated list of target dicts."""
    seen_ids: set[int] = set()
    targets: list[dict] = []

    for keyword in keywords:
        log_info(f"Searching keyword: [bold]{keyword}[/bold]")
        try:
            result = await client(SearchRequest(q=keyword, limit=search_limit))
            for chat in result.chats:
                if chat.id in seen_ids:
                    continue
                if hasattr(chat, "megagroup") and chat.megagroup:
                    t = {"title": chat.title, "id": chat.id, "type": "Group",
                         "username": getattr(chat, "username", None),
                         "keyword_hits": [keyword], "member_count": 0}
                    seen_ids.add(chat.id)
                    targets.append(t)
                    log_success(f"Found Group: {chat.title} (ID: {chat.id})")
                elif hasattr(chat, "broadcast") and chat.broadcast:
                    t = {"title": chat.title, "id": chat.id, "type": "Channel",
                         "username": getattr(chat, "username", None),
                         "keyword_hits": [keyword], "member_count": 0}
                    seen_ids.add(chat.id)
                    targets.append(t)
                    log_success(f"Found Channel: {chat.title} (ID: {chat.id})")
            # Track additional keyword hits for already-seen targets
            for t in targets:
                if t["id"] in seen_ids and keyword not in t["keyword_hits"]:
                    t["keyword_hits"].append(keyword)
        except FloodWaitError as e:
            await handle_flood_wait(e)
        except Exception as e:
            log_error(f"Search failed for '{keyword}': {e}")

        await rate_sleep(RATE_SLEEP_SECONDS)

    return targets


# ── Member Count ───────────────────────────────────────────────────────────────

async def fetch_member_count(client: TelegramClient, target: dict) -> int:
    try:
        entity = await client.get_entity(target["id"])
        full = await client(GetFullChannelRequest(channel=entity))
        return getattr(full.full_chat, "participants_count", 0)
    except Exception:
        return 0


# ── Join ───────────────────────────────────────────────────────────────────────

async def join_target(client: TelegramClient, target: dict) -> bool:
    """Join a public group or channel. Returns True on success."""
    try:
        entity = await client.get_entity(target["id"])
        await client(functions.channels.JoinChannelRequest(channel=entity))
        log_success(f"Joined {target['type']}: {target['title']}")
        await rate_sleep(RATE_SLEEP_SECONDS)
        return True
    except UserAlreadyParticipantError:
        log_info(f"Already a member of: {target['title']}")
        return True
    except ChannelPrivateError:
        log_warn(f"Private — cannot join: {target['title']}")
        return False
    except FloodWaitError as e:
        await handle_flood_wait(e)
        return False
    except Exception as e:
        log_error(f"Failed to join {target['title']}: {e}")
        return False


# ── Fetch Messages ─────────────────────────────────────────────────────────────

async def fetch_messages(
    client: TelegramClient,
    target: dict,
    limit: int = 100,
) -> list[Any]:
    try:
        entity = await client.get_entity(target["id"])
        history = await client(GetHistoryRequest(
            peer=entity,
            limit=limit,
            offset_date=None,
            offset_id=0,
            max_id=0,
            min_id=0,
            add_offset=0,
            hash=0,
        ))
        log_info(f"Fetched {len(history.messages)} messages from {target['title']}")
        return history.messages
    except ChatAdminRequiredError:
        log_error(f"Admin rights required to read: {target['title']}")
        return []
    except FloodWaitError as e:
        await handle_flood_wait(e)
        return []
    except Exception as e:
        log_error(f"Error fetching messages from {target['title']}: {e}")
        return []


# ── Fetch Admins ───────────────────────────────────────────────────────────────

async def fetch_admins(client: TelegramClient, target: dict) -> list[dict]:
    try:
        entity = await client.get_entity(target["id"])
        result = await client(functions.channels.GetParticipantsRequest(
            channel=entity,
            filter=ChannelParticipantsAdmins(),
            offset=0,
            limit=100,
            hash=0,
        ))

        # Build user map from the users list returned in the same response
        user_map = {u.id: u for u in result.users}

        admins = []
        for participant in result.participants:
            user = user_map.get(participant.user_id)
            if user is None:
                continue
            admin_rights = getattr(participant, "admin_rights", None)
            rights_dict: dict = {}
            if admin_rights:
                rights_dict = {
                    "can_change_info":      getattr(admin_rights, "change_info", False),
                    "can_delete_messages":  getattr(admin_rights, "delete_messages", False),
                    "can_invite_users":     getattr(admin_rights, "invite_users", False),
                    "can_ban_users":        getattr(admin_rights, "ban_users", False),
                    "can_pin_messages":     getattr(admin_rights, "pin_messages", False),
                    "can_manage_call":      getattr(admin_rights, "manage_call", False),
                    "is_anonymous":         getattr(admin_rights, "anonymous", False),
                }
            admins.append({
                "id":         user.id,
                "username":   getattr(user, "username", None) or "",
                "first_name": getattr(user, "first_name", None) or "",
                "last_name":  getattr(user, "last_name", None) or "",
                "phone":      getattr(user, "phone", None) or "",
                **rights_dict,
            })

        log_info(f"Found {len(admins)} admin(s) in {target['title']}")
        return admins

    except FloodWaitError as e:
        await handle_flood_wait(e)
        return []
    except Exception as e:
        log_error(f"Error fetching admins for {target['title']}: {e}")
        return []
