from __future__ import annotations

import logging
from datetime import datetime, timezone
from urllib.parse import quote

from XbirrBot.utils.database import (
    complete_referral,
    get_referral_info,
    get_referral_stats,
    get_top_referrers,
    record_referral,
    update_streak_activity,
)

_log = logging.getLogger(__name__)

XCOIN_REFERRAL_REWARD = 5

try:
    from pyrogram import filters
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    from XbirrBot import app
except (ImportError, ModuleNotFoundError):
    app = None
    _log.warning("Pyrogram not available; referral handlers are not registered.")

# CopyTextButton is only available in newer versions of pyrogram/pyrotgfork;
# keep it optional so handler registration is never blocked by a missing type.
try:
    from pyrogram.types import CopyTextButton as _CopyTextButton
except (ImportError, ModuleNotFoundError):
    _CopyTextButton = None


# ── Keyboard builders ────────────────────────────────────────────────


def build_referral_home_keyboard(user_id: int) -> "InlineKeyboardMarkup":
    referral_link = f"https://t.me/xbirrbot?start=ref_{user_id}"
    _share_text = (
        "🎲 Join xbirr — Ethiopia's gaming bot! Win real birr."
        " Get +5 XCoins free when you play your first entry!"
    )
    share_url = (
        f"tg://msg_url?url={quote(referral_link, safe='')}"
        f"&text={quote(_share_text, safe='')}"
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
            [InlineKeyboardButton("📊 My referral list", callback_data="referral_list")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


def build_referral_list_keyboard() -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔄 Refresh", callback_data="referral_list")],
            [InlineKeyboardButton("🔙 Referrals", callback_data="referral_main")],
        ]
    )


# ── Service functions ────────────────────────────────────────────────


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

    top = await get_top_referrers_fn(limit=1)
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


async def _default_get_referral_list(user_id: int) -> list:
    from XbirrBot.utils.database.database import referralsdb

    results = []
    async for doc in referralsdb.find({"referrer_user_id": user_id}).sort("created_at", -1):
        results.append(doc)
    return results


async def get_referral_list_text(
    user_id: int,
    referrals_fn=_default_get_referral_list,
) -> str:
    referrals = await referrals_fn(user_id)
    if not referrals:
        return "📊 Your Referrals\n\nNo referrals yet. Share your link to start earning!"

    lines = ["📊 Your Referrals\n"]
    for i, ref in enumerate(referrals, 1):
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
    return "\n".join(lines)


# ── Deep-link handler ────────────────────────────────────────────────


async def handle_referral_start(client, message, referrer_id_str: str) -> None:
    """Called from /start handler when param starts with 'ref_'."""
    try:
        referrer_id = int(referrer_id_str)
    except (ValueError, TypeError):
        return

    user_id = message.from_user.id
    result = await record_referral(user_id, referrer_id)
    if result["status"] == "recorded":
        _log.info("Referral recorded: referred=%s referrer=%s", user_id, referrer_id)


# ── Pyrogram handlers ────────────────────────────────────────────────


if app is not None:

    @app.on_message(filters.command(["invite", "refer", "referral"]) & filters.private)
    async def referral_command(client, message):
        user_id = message.from_user.id
        await update_streak_activity(user_id)
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id)
        await message.reply_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_main$"))
    async def referral_main_callback(client, callback_query):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        await update_streak_activity(user_id)
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id)
        await callback_query.edit_message_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_list$"))
    async def referral_list_callback(client, callback_query):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        text = await get_referral_list_text(user_id)
        keyboard = build_referral_list_keyboard()
        await callback_query.edit_message_text(text, reply_markup=keyboard)

    @app.on_callback_query(filters.regex("^referral_back$"))
    async def referral_back_callback(client, callback_query):
        user_id = callback_query.from_user.id
        await callback_query.answer()
        text = await get_referral_home_text(user_id)
        keyboard = build_referral_home_keyboard(user_id)
        await callback_query.edit_message_text(text, reply_markup=keyboard)
