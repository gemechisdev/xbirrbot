from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.games.lobby import (
    lottery_lobby_keyboard,
    lottery_lobby_text,
    pool_label,
    pool_stats,
)
from XbirrBot.plugins.games.lottery import (
    LOTTERY_POOLS,
    LOTTERY_STATE,
    MAX_TICKETS_PER_USER,
    MIN_PLAYERS_FOR_DRAW,
    enter_lottery,
)

PAYMENT_METHOD_ETB = "ETB"
PAYMENT_METHOD_XCOIN = "XCOIN"


def _games_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎟 Open Lottery", callback_data="lottery_main")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


def _lottery_entry_keyboard(pool_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "💵 Pay with ETB",
                    callback_data=f"lottery_pay:{pool_id}:{PAYMENT_METHOD_ETB}",
                )
            ],
            [
                InlineKeyboardButton(
                    "🪙 Pay with XCoin",
                    callback_data=f"lottery_pay:{pool_id}:{PAYMENT_METHOD_XCOIN}",
                )
            ],
            [InlineKeyboardButton("🔙 Lottery lobby", callback_data="lottery_main")],
        ]
    )


@app.on_message(filters.command("games") & filters.private)
async def games_private(client, message: Message):
    await message.reply_text(
        "🎲 <b>xbirr Games</b>\n\nGames mode is coming soon.\nUse Lottery for now.",
        reply_markup=_games_keyboard(),
    )


@app.on_callback_query(filters.regex("^games_main$"))
async def games_main_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    await callback_query.edit_message_text(
        "🎲 <b>xbirr Games</b>\n\nGames mode is coming soon.\nUse Lottery for now.",
        reply_markup=_games_keyboard(),
    )


@app.on_callback_query(filters.regex("^lottery_main$"))
async def lottery_main_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    await callback_query.edit_message_text(
        lottery_lobby_text(),
        reply_markup=lottery_lobby_keyboard(),
    )


@app.on_callback_query(filters.regex("^lottery_join:"))
async def lottery_join_callback(client, callback_query: CallbackQuery):
    pool_id = callback_query.data.split(":", 1)[1]
    if pool_id not in LOTTERY_POOLS:
        await callback_query.answer("Unsupported pool", show_alert=True)
        return

    players, pot_etb = pool_stats(pool_id)
    fee = LOTTERY_POOLS[pool_id]["entry_fee_etb"]
    next_pot = round(pot_etb + fee, 2)
    draw_time = LOTTERY_STATE["pools"][pool_id]["config"]["draw_time"]

    await callback_query.answer()
    await callback_query.edit_message_text(
        f"🎟 <b>{pool_label(pool_id)}</b>\n\n"
        f"Pot now: {pot_etb:.2f} ETB\n"
        f"After you: {next_pot:.2f} ETB\n"
        f"Draw time: {draw_time}\n\n"
        f"Minimum {MIN_PLAYERS_FOR_DRAW} players required.\n"
        f"Max {MAX_TICKETS_PER_USER} tickets per user per draw.",
        reply_markup=_lottery_entry_keyboard(pool_id),
    )


@app.on_callback_query(filters.regex("^lottery_pay:"))
async def lottery_pay_callback(client, callback_query: CallbackQuery):
    _, pool_id, pay_with = callback_query.data.split(":", 2)
    if pool_id not in LOTTERY_POOLS:
        await callback_query.answer("Unsupported pool", show_alert=True)
        return

    result = await enter_lottery(
        user_id=callback_query.from_user.id,
        pool_id=pool_id,
        pay_with=pay_with,
    )
    if result.get("status") != "success":
        await callback_query.answer(result.get("reason", "Could not buy ticket."), show_alert=True)
        return

    players, pot_etb = pool_stats(pool_id)
    await callback_query.answer("Ticket purchased")
    await callback_query.edit_message_text(
        f"🎟 You're in! Ticket #{result['ticket_number']}\n"
        f"{pool_label(pool_id)} │ Pot: {pot_etb:.2f} ETB │ {players} players\n"
        f"Draw: {result['draw_time']}\n\n"
        "Good luck! 🍀",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"➕ Add another ticket (+{LOTTERY_POOLS[pool_id]['entry_fee_etb']:.0f} ETB)",
                        callback_data=f"lottery_join:{pool_id}",
                    )
                ],
                [InlineKeyboardButton("🎫 My tickets", callback_data="lottery_tickets")],
                [InlineKeyboardButton("🔙 Lottery lobby", callback_data="lottery_main")],
            ]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_tickets$"))
async def lottery_tickets_callback(client, callback_query: CallbackQuery):
    user_id = callback_query.from_user.id
    rows = []
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        user_tickets = [
            ticket["ticket_number"]
            for ticket in LOTTERY_STATE["pools"][pool_id]["tickets"]
            if ticket["user_id"] == user_id
        ]
        if not user_tickets:
            continue
        rows.append(f"{pool_label(pool_id)}: " + ", ".join(f"#{num}" for num in user_tickets))

    if not rows:
        text = "🎫 <b>Active Tickets</b>\n\nYou don't have active tickets yet."
    else:
        text = "🎫 <b>Active Tickets</b>\n\n" + "\n".join(rows)

    await callback_query.answer()
    await callback_query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Lottery lobby", callback_data="lottery_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_results$"))
async def lottery_results_callback(client, callback_query: CallbackQuery):
    lines = ["📜 <b>Past Lottery Results</b>", ""]
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        history = LOTTERY_STATE["pools"][pool_id]["history"]
        if not history:
            continue
        latest = history[-1]
        if latest["draw_status"] == "cancelled":
            lines.append(
                f"{pool_label(pool_id)} — Cancelled (under {MIN_PLAYERS_FOR_DRAW} players)"
            )
        else:
            lines.append(
                f"{pool_label(pool_id)} — Winner ticket #{latest['winner_ticket_number']} │ Prize: {latest['prize_etb']:.2f} ETB"
            )

    if len(lines) == 2:
        lines.append("No results yet.")

    await callback_query.answer()
    await callback_query.edit_message_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Lottery lobby", callback_data="lottery_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_rules$"))
async def lottery_rules_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    await callback_query.edit_message_text(
        "📋 <b>Lottery Rules</b>\n\n"
        f"1) Entry fee paid = 1 ticket. Max {MAX_TICKETS_PER_USER} tickets per pool per draw.\n"
        "2) Draw runs at scheduled time or when admin triggers it.\n"
        f"3) Minimum {MIN_PLAYERS_FOR_DRAW} players required; otherwise draw is cancelled and refunded.\n"
        "4) Prize = 90% of total pot.\n"
        "5) Winner is selected randomly using a transparent seed.\n"
        "6) Payout is processed and announced by admin.",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Lottery lobby", callback_data="lottery_main")]]
        ),
    )
