"""Leaderboard plugin for XbirrBot.

Provides weekly/monthly ETB leaderboards and a daily streak mechanic:

- **Weekly leaderboard**: ranks players by total ETB won and games played
  during the current week.
- **Monthly leaderboard**: ranks players by ETB volume for the current month.
- **Daily streak**: users earn XCoin bonuses for consecutive days of activity;
  claiming is idempotent within a calendar day (midnight EAT resets the day).
  Reward tiers: days 1–3 → +1 🪙, days 4–6 → +3 🪙, day 7+ → +5 🪙 (plus a
  free 10 ETB lottery ticket on every 7th day).
"""
from __future__ import annotations

from calendar import month_name
from datetime import datetime, timezone

from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import (
    claim_streak_bonus,
    get_monthly_leaderboard,
    get_streak_info,
    get_user_rank_weekly,
    get_weekly_leaderboard,
    reset_monthly_stats,
    reset_weekly_stats,
    update_streak_activity,
)

try:
    from pyrogram import filters
    from pyrogram.types import (
        CallbackQuery,
        InlineKeyboardButton,
        InlineKeyboardMarkup,
        Message,
    )

    from XbirrBot import app
    from XbirrBot.utils.decorators.language import language, languageCB
except (ImportError, ModuleNotFoundError):
    app = None
    LOGGER(__name__).warning("Pyrogram not available; leaderboard handlers are not registered.")

try:
    from config import OWNER_ID
except ImportError:
    OWNER_ID = 0


# ---------------------------------------------------------------------------
# Keyboard builders
# ---------------------------------------------------------------------------

def build_leaderboard_hub_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["lb_btn_weekly"], callback_data="lb_weekly")],
            [InlineKeyboardButton(_["lb_btn_monthly"], callback_data="lb_monthly")],
            [InlineKeyboardButton(_["lb_btn_streak"], callback_data="lb_streak")],
            [InlineKeyboardButton(_["lb_btn_claim_bonus"], callback_data="lb_claim_bonus")],
            [InlineKeyboardButton(_["lb_btn_main_menu"], callback_data="start_back")],
        ]
    )


def build_streak_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["lb_btn_claim_today"], callback_data="lb_claim_bonus")],
            [InlineKeyboardButton(_["lb_btn_leaderboard"], callback_data="lb_main")],
        ]
    )


def build_weekly_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["lb_btn_monthly"], callback_data="lb_monthly")],
            [InlineKeyboardButton(_["lb_btn_back"], callback_data="lb_main")],
        ]
    )


def build_monthly_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["lb_btn_weekly"], callback_data="lb_weekly")],
            [InlineKeyboardButton(_["lb_btn_back"], callback_data="lb_main")],
        ]
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ordinal(n: int) -> str:
    if 11 <= (n % 100) <= 13:
        return f"{n}th"
    suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _xcoin_reward(streak_days: int) -> int:
    """Return XCoin reward for the given streak day count."""
    if streak_days <= 3:
        return 1
    if streak_days <= 6:
        return 3
    return 5


def _next_milestone(streak: int) -> tuple:
    """Return (next_milestone_day, xcoin_reward)."""
    if streak < 4:
        return 4, 3
    if streak < 7:
        return 7, 5
    # Next multiple of 7 above current streak
    next_m = ((streak // 7) + 1) * 7
    return next_m, 5


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------

async def get_leaderboard_hub_text(
    user_id: int,
    get_weekly_fn=get_weekly_leaderboard,
    get_rank_fn=get_user_rank_weekly,
    get_streak_fn=get_streak_info,
) -> str:
    board = await get_weekly_fn() or []
    user_rank = await get_rank_fn(user_id)  # returns int
    streak_data = await get_streak_fn(user_id) or {}

    lines = ["🏆 xbirr Champions", "", "Weekly Top 10 — ETB won + games played", "━━━━━━━━━━━━━━━━━━━"]

    # find user's own stats from the board if present
    user_etb = 0.0
    user_games = 0
    for i, entry in enumerate(board[:10], start=1):
        name = entry.get("display_name") or f"User {entry.get('user_id', '')}"
        etb = float(entry.get("weekly_etb_won", 0))
        games = int(entry.get("weekly_games_played", 0))
        crown = " 👑" if i == 1 else ""
        lines.append(f"{i}. {name} – {etb:.0f} ETB │ {games} games{crown}")
        if entry.get("user_id") == user_id:
            user_etb, user_games = etb, games

    rank_str = _ordinal(user_rank) if user_rank else "unranked"
    lines.append(f"Your rank: {rank_str} ({user_etb:.0f} ETB, {user_games} games)")
    lines.append("━━━━━━━━━━━━━━━━━━━")

    streak_days = int(streak_data.get("streak_days", 0))
    next_m, next_reward = _next_milestone(streak_days)
    lines.append(f"🔥 Your streak: {streak_days} days")
    lines.append(f"Next milestone: Day {next_m} → +{next_reward} 🪙 XCoins")

    return "\n".join(lines)


async def get_weekly_board_text(
    get_weekly_fn=get_weekly_leaderboard,
) -> str:
    board = await get_weekly_fn() or []
    lines = [
        "📅 Weekly Leaderboard",
        "",
        "Top 10 by ETB won + games played:",
        "━━━━━━━━━━━━━━━━━━━",
    ]

    if not board:
        lines.append("No activity this week yet.")
        return "\n".join(lines)

    for i, entry in enumerate(board[:10], start=1):
        name = entry.get("display_name") or f"User {entry.get('user_id', '')}"
        etb = float(entry.get("weekly_etb_won", 0))
        games = int(entry.get("weekly_games_played", 0))
        crown = " 👑" if i == 1 else ""
        lines.append(f"{i}. {name} – {etb:.0f} ETB │ {games} games{crown}")

    return "\n".join(lines)


async def get_monthly_board_text(
    get_monthly_fn=get_monthly_leaderboard,
) -> str:
    board = await get_monthly_fn() or []
    now = datetime.now(timezone.utc)
    month_label = f"{month_name[now.month]} {now.year}"

    lines = [
        f"🗓 Monthly Leaderboard — {month_label}",
        "",
        "Top 10 by ETB volume:",
        "━━━━━━━━━━━━━━━━━━━",
    ]

    if not board:
        lines.append("No activity this month yet.")
    else:
        for i, entry in enumerate(board[:10], start=1):
            name = entry.get("display_name") or f"User {entry.get('user_id', '')}"
            volume = float(entry.get("monthly_etb_volume", 0))
            crown = " 👑" if i == 1 else ""
            lines.append(f"{i}. {name} – {volume:.0f} ETB volume{crown}")

    lines += [
        "━━━━━━━━━━━━━━━━━━━",
        "🏅 Prize pool: Top 3 earn XCoin bonuses at month end.",
        "🥇 1st: +50 🪙  🥈 2nd: +25 🪙  🥉 3rd: +10 🪙",
    ]

    return "\n".join(lines)


async def get_streak_text(
    user_id: int,
    get_streak_fn=get_streak_info,
) -> str:
    data = await get_streak_fn(user_id) or {}
    current = int(data.get("streak_days", 0))
    best = int(data.get("best_streak", 0))
    last_active = data.get("last_active_date")

    if last_active:
        try:
            last_dt = datetime.fromisoformat(str(last_active))
            last_active_str = last_dt.strftime("%Y-%m-%d")
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            active_today = last_dt.strftime("%Y-%m-%d") == today_str
        except (ValueError, TypeError):
            last_active_str = str(last_active)
            active_today = False
    else:
        last_active_str = "Never"
        active_today = False

    checkmark = " ✅" if active_today else ""

    return (
        "🔥 Your Daily Streak\n\n"
        f"Current: {current} days  │  Best ever: {best} days\n\n"
        "Reward tiers (in XCoins 🪙):\n"
        "• Days 1–3:   +1 🪙 per day\n"
        "• Days 4–6:   +3 🪙 per day\n"
        "• Day 7:      +5 🪙 + FREE 10 ETB lottery ticket 🎟\n"
        "• Day 7+:     +5 🪙/day, 7-day tickets stack weekly\n\n"
        "⚠️ Miss one day = streak resets to 0.\n"
        "Active = opening the bot OR playing any game.\n"
        "Midnight EAT resets the day counter.\n\n"
        f"Last active: {last_active_str}{checkmark}"
    )


async def process_claim_bonus(
    user_id: int,
    claim_streak_fn=claim_streak_bonus,
) -> str:
    result = await claim_streak_fn(user_id) or {}
    status = result.get("status")

    if status == "already_claimed":
        # streak_days not returned on already_claimed — fetch separately
        streak_data = await get_streak_info(user_id)
        day = int(streak_data.get("streak_days", 1))
        reward = _xcoin_reward(day)
        return (
            f"✅ Already claimed today!\n"
            f"Come back tomorrow for Day {day + 1} bonus (+{reward} 🪙)."
        )

    if status == "claimed":
        days = int(result.get("streak_days", 1))
        xcoin = int(result.get("xcoin_reward", 1))
        free_ticket = bool(result.get("free_ticket", False))

        if free_ticket:
            return (
                "🎉 7-DAY WARRIOR! ፈቃቅ ሆንህ!\n\n"
                f"Day {days} bonus:\n"
                f"• +{xcoin} 🪙 XCoins\n"
                "• FREE 10 ETB Lottery ticket added! 🎟\n"
                "• Badge earned: 🔥 \"7-Day Warrior\"\n"
                "• Spin reward unlocked (coming soon) 🎰"
            )

        next_day = days + 1
        next_reward = _xcoin_reward(next_day)

        return (
            f"🔥 Streak bonus claimed!\n\n"
            f"Day {days} → +{xcoin} 🪙 XCoins added\n"
            f"Come back tomorrow — Day {next_day} gives {next_reward} 🪙!"
        )

    reason = result.get("reason", "Could not claim bonus. Try again later.")
    return f"⚠️ {reason}"


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_message(filters.command("leaderboard") & filters.private)
    @language
    async def leaderboard_command(client, message: Message, _):
        user_id = message.from_user.id
        await update_streak_activity(user_id)
        text = await get_leaderboard_hub_text(user_id)
        await message.reply_text(text, reply_markup=build_leaderboard_hub_keyboard(_))

    @app.on_callback_query(filters.regex("^lb_main$"))
    @languageCB
    async def lb_main_callback(client, callback_query: CallbackQuery, _):
        user_id = callback_query.from_user.id
        await update_streak_activity(user_id)
        text = await get_leaderboard_hub_text(user_id)
        await callback_query.answer()
        await callback_query.edit_message_text(
            text,
            reply_markup=build_leaderboard_hub_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^lb_weekly$"))
    @languageCB
    async def lb_weekly_callback(client, callback_query: CallbackQuery, _):
        text = await get_weekly_board_text()
        await callback_query.answer()
        await callback_query.edit_message_text(
            text,
            reply_markup=build_weekly_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^lb_monthly$"))
    @languageCB
    async def lb_monthly_callback(client, callback_query: CallbackQuery, _):
        text = await get_monthly_board_text()
        await callback_query.answer()
        await callback_query.edit_message_text(
            text,
            reply_markup=build_monthly_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^lb_streak$"))
    @languageCB
    async def lb_streak_callback(client, callback_query: CallbackQuery, _):
        user_id = callback_query.from_user.id
        text = await get_streak_text(user_id)
        await callback_query.answer()
        await callback_query.edit_message_text(
            text,
            reply_markup=build_streak_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^lb_claim_bonus$"))
    @languageCB
    async def lb_claim_bonus_callback(client, callback_query: CallbackQuery, _):
        user_id = callback_query.from_user.id
        try:
            text = await process_claim_bonus(user_id)
        except Exception as exc:
            LOGGER(__name__).exception("Claim bonus error for user %s: %s", user_id, exc)
            await callback_query.answer(_["lb_error"], show_alert=True)
            return
        await callback_query.answer()
        await callback_query.edit_message_text(
            text,
            reply_markup=build_streak_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^lb_admin_reset_weekly$"))
    async def lb_admin_reset_weekly_callback(client, callback_query: CallbackQuery):
        if callback_query.from_user.id != OWNER_ID:
            await callback_query.answer("⛔ Admin only.")
            return
        await reset_weekly_stats()
        await callback_query.answer("Weekly stats reset.", show_alert=True)

    @app.on_callback_query(filters.regex("^lb_admin_reset_monthly$"))
    async def lb_admin_reset_monthly_callback(client, callback_query: CallbackQuery):
        if callback_query.from_user.id != OWNER_ID:
            await callback_query.answer("⛔ Admin only.")
            return
        await reset_monthly_stats()
        await callback_query.answer("Monthly stats reset.", show_alert=True)
