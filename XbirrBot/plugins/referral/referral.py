"""Referral plugin for XbirrBot.

Game mechanics
--------------
* Each user gets a unique deep-link: ``https://t.me/xbirrbot?start=ref_<user_id>``.
* When a new user clicks the link and starts the bot, a *pending* referral
  record is created in the database.
* Once the referred user makes their **first ETB deposit** (≥ 5 ETB), the
  referral is *completed*:
  - The **referred user** receives ``XCOIN_REFERRAL_REWARD`` XCoins as a
    welcome bonus.
  - The **referrer** receives ``XCOIN_REFERRAL_REWARD`` XCoins as a reward.
  - Both parties are notified via a Telegram message.

Weekly leaderboard bonus
------------------------
The user with the most successful referrals in a rolling weekly window earns
an additional 50 XCoin bonus (surfaced via ``get_referral_home_text``).

Security
--------
Before recording a referral the handler validates that:
* The referral code is a valid integer.
* The user is not referring themselves.
* The referred user is brand-new (not already in the system).
* The referrer actually exists in the system (``is_served_user`` check).

Performance
-----------
``get_top_referrers`` results are cached for ``_TOP_REFERRERS_TTL`` seconds
(default 60) to avoid a database hit on every ``/referral`` command.
"""
from __future__ import annotations

import time
from datetime import datetime
from urllib.parse import quote

from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import (
    complete_referral,
    get_referral_info,
    get_referral_list_page,
    get_referral_stats,
    get_top_referrers,
    is_served_user,
    record_referral,
    update_streak_activity,
)

XCOIN_REFERRAL_REWARD = 5
REFERRAL_LIST_PER_PAGE = 10

# TTL cache for get_top_referrers (60 s)
_TOP_REFERRERS_TTL = 60
_top_referrers_cache: dict = {"data": None, "ts": 0.0}

try:
    from pyrogram import filters
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    from XbirrBot import app
    from XbirrBot.utils.decorators.language import language, languageCB
except (ImportError, ModuleNotFoundError):
    app = None
    LOGGER(__name__).warning("Pyrogram not available; referral handlers are not registered.")

# CopyTextButton is only available in newer versions of pyrogram/pyrotgfork;
# keep it optional so handler registration is never blocked by a missing type.
try:
    from pyrogram.types import CopyTextButton as _CopyTextButton
except (ImportError, ModuleNotFoundError):
    _CopyTextButton = None


# ── Keyboard builders ────────────────────────────────────────────────


def build_referral_home_keyboard(user_id: int, _: dict | None = None) -> "InlineKeyboardMarkup":
    referral_link = f"https://t.me/xbirrbot?start=ref_{user_id}"
    share_text = (
        (_ or {}).get("referral_share_text")
        or "🎲 Join xbirr — Ethiopia's gaming bot! Win real birr. Get +5 XCoins free when you play your first entry!"
    )
    share_url = (
        f"tg://msg_url?url={quote(referral_link, safe='')}"
        f"&text={quote(share_text, safe='')}"
    )
    share_btn = InlineKeyboardButton("📤 Share link", url=share_url)
    if _CopyTextButton is not None:
        top_row = [
            InlineKeyboardButton("📋 Copy link", copy_text=_CopyTextButton(text=referral_link)),
            share_btn,
        ]
    else:
        top_row = [share_btn]
    return InlineKeyboardMarkup(
        [
            top_row,
            [InlineKeyboardButton("📊 My referral list", callback_data="referral_list_0")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


def build_referral_list_keyboard(page: int = 0, total_pages: int = 1) -> "InlineKeyboardMarkup":
    """Build the referral-list keyboard with pagination navigation."""
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton("◀ Prev", callback_data=f"referral_list_{page - 1}"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton("Next ▶", callback_data=f"referral_list_{page + 1}"))

    rows = []
    if nav_row:
        rows.append(nav_row)
    rows.append([InlineKeyboardButton("🔄 Refresh", callback_data=f"referral_list_{page}")])
    rows.append([InlineKeyboardButton("🔙 Referrals", callback_data="referral_main")])
    return InlineKeyboardMarkup(rows)


# ── Service functions ────────────────────────────────────────────────


async def _get_cached_top_referrers(
    limit: int = 1,
    get_top_referrers_fn=None,
) -> list:
    """Return top referrers, using a 60-second in-memory TTL cache."""
    if get_top_referrers_fn is None:
        get_top_referrers_fn = get_top_referrers
    now = time.monotonic()
    if _top_referrers_cache["data"] is None or now - _top_referrers_cache["ts"] > _TOP_REFERRERS_TTL:
        _top_referrers_cache["data"] = await get_top_referrers_fn(limit=limit)
        _top_referrers_cache["ts"] = now
    return _top_referrers_cache["data"]


async def get_referral_home_text(
    user_id: int,
    get_referral_stats_fn=get_referral_stats,
    get_top_referrers_fn=get_top_referrers,
    get_user_profile_fn=None,
) -> str:
    stats = await get_referral_stats_fn(user_id)
    total = stats.get("total", 0)
    successful = stats.get("successful", 0)
    pending = stats.get("pending", 0)
    earned = successful * XCOIN_REFERRAL_REWARD

    top = await _get_cached_top_referrers(limit=1, get_top_referrers_fn=get_top_referrers_fn)
    top_line = ""
    if top:
        top_entry = top[0]
        top_name = top_entry.get("display_name") or f"User {top_entry.get('user_id', 'Unknown')}"
        top_count = top_entry.get("successful_count", 0)
        bonus = 50 if top_count > 0 else 0
        top_line = f"\nThis week's top referrer:\n{top_name} – {top_count} successful → +{bonus} 🪙 bonus!"

    return (
        f"👥 Refer & Earn\n"
        f"ጓደኞችህን ጋብዘው XCoins አግኝ! 🪙\n\n"
        f"Your referral link:\n"
        f"https://t.me/xbirrbot?start=ref_{user_id}\n\n"
        f"Reward (in XCoins 🪙):\n"
        f"• Friend joins via your link\n"
        f"• Friend makes ≥5 ETB first payment\n"
        f"→ You: +5 🪙 XCoins\n"
        f"→ Friend: +5 🪙 XCoins — automatically!\n\n"
        f"Pending (not yet paid): don't count.\n\n"
        f"Your stats:\n"
        f"Total referred:    {total}\n"
        f"Successful (paid): {successful}   → +{earned} 🪙 earned\n"
        f"Pending:           {pending}   (waiting for first play)"
        f"{top_line}"
    )


async def _default_get_referral_list_page(user_id: int, page: int, per_page: int) -> dict:
    return await get_referral_list_page(user_id, page=page, per_page=per_page)


async def get_referral_list_text(
    user_id: int,
    page: int = 0,
    get_page_fn=None,
) -> tuple:
    """Return (text, page, total_pages) for the referral list at the given page."""
    if get_page_fn is None:
        get_page_fn = _default_get_referral_list_page

    result = await get_page_fn(user_id, page, REFERRAL_LIST_PER_PAGE)
    referrals = result["referrals"]
    total = result["total"]
    total_pages = result["total_pages"]
    page = result["page"]

    if total == 0:
        return (
            "📊 Your Referrals\n\nNo referrals yet. Share your link to start earning!",
            0,
            1,
        )

    start_idx = page * REFERRAL_LIST_PER_PAGE + 1
    lines = [f"📊 Your Referrals  (Page {page + 1}/{total_pages} · Total: {total})\n"]
    for i, ref in enumerate(referrals, start_idx):
        name = ref.get("display_name") or f"User {ref.get('referred_user_id', '?')}"
        created_at = ref.get("created_at", "")
        try:
            dt = datetime.fromisoformat(created_at)
            date_str = f"{dt.strftime('%b')} {dt.day}, {dt.strftime('%I:%M %p').lstrip('0')}"
        except (ValueError, TypeError):
            date_str = "—"
        status = ref.get("status", "pending")
        if status == "completed":
            status_str = f"✅ Paid → +{XCOIN_REFERRAL_REWARD} 🪙"
        else:
            status_str = "⏳ Pending first play"
        lines.append(f"{i}. {name}  │ Joined {date_str}  │ {status_str}")

    lines.append(f"\nPending users: need to make ≥5 ETB payment to unlock reward.")
    return "\n".join(lines), page, total_pages


# ── Deep-link handler ────────────────────────────────────────────────


async def handle_referral_start(
    client,
    message,
    referrer_id_str: str,
    is_served_fn=None,
    record_referral_fn=None,
) -> None:
    """Called from /start handler when param starts with 'ref_'.

    Records a *pending* referral in the database when all of the following
    conditions are met:

    * The referral code is a valid integer.
    * The user is not referring themselves.
    * The referred user is brand-new (not already served by the bot).
    * The referrer actually exists in the system (``is_served_user`` check).

    The referral is later *completed* (XCoins credited to both parties) by
    :func:`~XbirrBot.plugins.wallet.service.process_deposit` when the referred
    user makes their first ETB deposit.
    """
    if is_served_fn is None:
        is_served_fn = is_served_user
    if record_referral_fn is None:
        record_referral_fn = record_referral

    try:
        referrer_id = int(referrer_id_str)
    except (ValueError, TypeError):
        LOGGER(__name__).debug("Referral ignored: invalid referrer_id %r", referrer_id_str)
        return

    user_id = message.from_user.id

    # Reject self-referral early (before any DB call)
    if user_id == referrer_id:
        LOGGER(__name__).debug("Referral ignored: self-referral user_id=%s", user_id)
        return

    # Existing users are not eligible for the referral reward
    if await is_served_fn(user_id):
        LOGGER(__name__).debug(
            "Referral ignored: user %s already exists (existing_user), referrer=%s",
            user_id,
            referrer_id,
        )
        return

    # Validate that the referrer actually exists to prevent abuse of crafted links.
    if not await is_served_fn(referrer_id):
        LOGGER(__name__).debug(
            "Referral ignored: referrer %s does not exist in system",
            referrer_id,
        )
        return

    # Build display name from Telegram profile
    user = message.from_user
    display_name = (
        f"{user.first_name} {user.last_name}".strip()
        if user.last_name
        else user.first_name or f"User {user_id}"
    )

    result = await record_referral_fn(
        user_id,
        referrer_id,
        display_name=display_name,
        is_served_fn=is_served_fn,
    )
    status = result["status"]
    if status == "recorded":
        LOGGER(__name__).info(
            "Referral recorded: referred=%s (%r) referrer=%s",
            user_id,
            display_name,
            referrer_id,
        )
    else:
        LOGGER(__name__).debug(
            "Referral not recorded: referred=%s referrer=%s status=%s",
            user_id,
            referrer_id,
            status,
        )


# ── Pyrogram handlers ────────────────────────────────────────────────


if app is not None:

    @app.on_message(filters.command(["invite", "refer", "referral"]) & filters.private)
    @language
    async def referral_command(client, message, _):
        user_id = message.from_user.id
        await update_streak_activity(user_id)
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id, _)
        await message.reply_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_main$"))
    @languageCB
    async def referral_main_callback(client, callback_query, _):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        await update_streak_activity(user_id)
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id, _)
        await callback_query.edit_message_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_list_(\\d+)$"))
    @languageCB
    async def referral_list_callback(client, callback_query, _):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        page = int(callback_query.data.split("_")[-1])
        text, page, total_pages = await get_referral_list_text(user_id, page=page)
        keyboard = build_referral_list_keyboard(page=page, total_pages=total_pages)
        await callback_query.edit_message_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_back$"))
    @languageCB
    async def referral_back_callback(client, callback_query, _):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id, _)
        await callback_query.edit_message_text(text, reply_markup=keyboard)
