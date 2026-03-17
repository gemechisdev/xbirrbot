from __future__ import annotations

import logging
import random
from datetime import datetime, timezone

from XbirrBot.utils.database import (
    add_user_transaction,
    adjust_user_balances,
    get_served_users,
    get_user_profile,
)

_log = logging.getLogger(__name__)

try:
    from pyrogram import filters
    from pyrogram.types import (
        CallbackQuery,
        InlineKeyboardButton,
        InlineKeyboardMarkup,
        Message,
    )

    from XbirrBot import app
except (ImportError, ModuleNotFoundError):
    app = None
    _log.warning("Pyrogram not available; lottery command and callback handlers are not registered.")

XCOIN_PER_ETB = 2
MAX_TICKETS_PER_USER = 3
MIN_PLAYERS_FOR_DRAW = 3
PRIZE_PAYOUT_RATE = 0.9
PAYMENT_METHOD_ETB = "ETB"
PAYMENT_METHOD_XCOIN = "XCOIN"

LOTTERY_POOLS = {
    "pool_5": {"entry_fee_etb": 5.0, "draw_time": "18:00 EAT", "xcoin_per_etb": XCOIN_PER_ETB},
    "pool_10": {"entry_fee_etb": 10.0, "draw_time": "21:20 EAT", "xcoin_per_etb": XCOIN_PER_ETB},
    "pool_25": {"entry_fee_etb": 25.0, "draw_time": "22:55 EAT", "xcoin_per_etb": XCOIN_PER_ETB},
}

LOTTERY_STATE = {
    "pools": {
        pool_id: {
            "config": config,
            "tickets": [],
            "history": [],
            "pending_result": None,
        }
        for pool_id, config in LOTTERY_POOLS.items()
    }
}


def _pool_label(pool_id: str, state: dict | None = None) -> str:
    state = state or LOTTERY_STATE
    pool = _pool(pool_id, state)
    return f"{pool['config']['entry_fee_etb']:.0f} ETB Pool"


def _pool_stats(pool_id: str, state: dict | None = None) -> tuple[int, float]:
    state = state or LOTTERY_STATE
    pool = _pool(pool_id, state)
    tickets = pool["tickets"]
    players = len({ticket["user_id"] for ticket in tickets})
    pot_etb = round(sum(float(ticket["entry_fee_etb"]) for ticket in tickets), 2)
    return players, pot_etb


def _lottery_lobby_text(state: dict | None = None) -> str:
    state = state or LOTTERY_STATE
    lines = ["🎟 <b>xbirr Lottery</b>", "", "Active pools:", ""]
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        players, pot_etb = _pool_stats(pool_id, state=state)
        draw_time = state["pools"][pool_id]["config"]["draw_time"]
        lines.append(
            f"🟢 {_pool_label(pool_id, state=state)} │ {players} players │ Pot: {pot_etb:.2f} ETB │ Closes {draw_time}"
        )
    return "\n".join(lines)


def _lottery_lobby_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Join 5 ETB Pool", callback_data="lottery_join:pool_5")],
            [InlineKeyboardButton("Join 10 ETB Pool", callback_data="lottery_join:pool_10")],
            [InlineKeyboardButton("Join 25 ETB Pool", callback_data="lottery_join:pool_25")],
            [
                InlineKeyboardButton("🎫 My Tickets", callback_data="lottery_tickets"),
                InlineKeyboardButton("📜 Past Results", callback_data="lottery_results"),
            ],
            [InlineKeyboardButton("📋 Rules", callback_data="lottery_rules")],
            [
                InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
            ],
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


def _pool(pool_id: str, state: dict) -> dict:
    pools = state.setdefault("pools", {})
    if pool_id not in pools:
        raise ValueError("Unknown lottery pool")
    return pools[pool_id]


def _ticket_count_for_user(tickets: list, user_id: int) -> int:
    return sum(1 for ticket in tickets if ticket["user_id"] == user_id)


async def enter_lottery(
    user_id: int,
    pool_id: str,
    pay_with: str = "ETB",
    state: dict = LOTTERY_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
) -> dict:
    pool = _pool(pool_id, state)
    tickets = pool["tickets"]
    user_ticket_count = _ticket_count_for_user(tickets, user_id)
    if user_ticket_count >= MAX_TICKETS_PER_USER:
        return {
            "status": "failed",
            "reason": (
                f"You already have {user_ticket_count} ticket(s) in this pool. "
                f"Maximum is {MAX_TICKETS_PER_USER} per draw."
            ),
        }

    profile = await get_profile_fn(user_id)
    entry_fee_etb = float(pool["config"]["entry_fee_etb"])
    payment_mode = (pay_with or "ETB").upper()

    if payment_mode == "XCOIN":
        xcoin_cost = round(
            entry_fee_etb * float(pool["config"].get("xcoin_per_etb", XCOIN_PER_ETB)),
            2,
        )
        if float(profile.get("xcoin_balance", 0)) < xcoin_cost:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-xcoin_cost)
        await add_transaction_fn(
            user_id,
            f"Lottery ticket ({pool_id})",
            xcoin_cost,
            "XCOIN",
            "completed",
        )
        paid_amount = xcoin_cost
        paid_currency = "XCOIN"
    else:
        if float(profile.get("etb_balance", 0)) < entry_fee_etb:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-entry_fee_etb)
        await add_transaction_fn(
            user_id,
            f"Lottery ticket ({pool_id})",
            entry_fee_etb,
            "ETB",
            "completed",
        )
        paid_amount = entry_fee_etb
        paid_currency = "ETB"

    ticket_number = len(tickets) + 1
    ticket = {
        "ticket_number": ticket_number,
        "user_id": user_id,
        "paid_currency": paid_currency,
        "paid_amount": paid_amount,
        "entry_fee_etb": entry_fee_etb,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    tickets.append(ticket)

    if notify_user_fn:
        await notify_user_fn(
            user_id,
            (
                f"🎟 You're in! Ticket #{ticket_number}\n"
                f"{pool_id} draw: {pool['config']['draw_time']}"
            ),
        )

    return {
        "status": "success",
        "ticket_number": ticket_number,
        "pool_id": pool_id,
        "draw_time": pool["config"]["draw_time"],
    }


def prepare_draw_result(
    pool_id: str,
    seed: int = None,
    state: dict = LOTTERY_STATE,
) -> dict:
    pool = _pool(pool_id, state)
    tickets = pool["tickets"]
    if not tickets:
        return {"status": "failed", "reason": "No tickets in this pool."}

    participants = {ticket["user_id"] for ticket in tickets}
    if len(participants) < MIN_PLAYERS_FOR_DRAW:
        result = {
            "status": "pending",
            "pool_id": pool_id,
            "draw_status": "cancelled",
            "reason": "Not enough players",
            "requires_refund": True,
            "participant_ids": sorted(participants),
            "ticket_count": len(tickets),
            "seed": seed,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        pool["pending_result"] = result
        return result

    draw_seed = int(seed if seed is not None else datetime.now(timezone.utc).timestamp())
    rng = random.Random(draw_seed)
    winner_index = rng.randrange(len(tickets))
    winner_ticket = tickets[winner_index]
    pot_etb = round(sum(float(ticket["entry_fee_etb"]) for ticket in tickets), 2)
    prize_etb = round(pot_etb * PRIZE_PAYOUT_RATE, 2)

    result = {
        "status": "pending",
        "pool_id": pool_id,
        "draw_status": "winner_selected",
        "winner_user_id": winner_ticket["user_id"],
        "winner_ticket_number": winner_ticket["ticket_number"],
        "ticket_count": len(tickets),
        "seed": draw_seed,
        "winner_index": winner_index,
        "pot_etb": pot_etb,
        "prize_etb": prize_etb,
        "participant_ids": sorted(participants),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    pool["pending_result"] = result
    return result


async def approve_draw_result(
    pool_id: str,
    admin_id: int,
    approved: bool = True,
    state: dict = LOTTERY_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
) -> dict:
    pool = _pool(pool_id, state)
    pending = pool.get("pending_result")
    if not pending:
        return {"status": "failed", "reason": "No pending result for this pool."}

    if not approved:
        pending["status"] = "rejected"
        pending["approved_by"] = admin_id
        pending["approved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return pending

    if pending["draw_status"] == "cancelled":
        for ticket in pool["tickets"]:
            if ticket["paid_currency"] == "XCOIN":
                await adjust_balance_fn(ticket["user_id"], xcoin_delta=ticket["paid_amount"])
            else:
                await adjust_balance_fn(ticket["user_id"], etb_delta=ticket["paid_amount"])
            await add_transaction_fn(
                ticket["user_id"],
                f"Lottery refund ({pool_id})",
                ticket["paid_amount"],
                ticket["paid_currency"],
                "completed",
            )
            if notify_user_fn:
                await notify_user_fn(
                    ticket["user_id"],
                    f"⚠️ Draw cancelled — {pool_id}. Your ticket was refunded.",
                )
    else:
        winner_user_id = pending["winner_user_id"]
        prize_etb = pending["prize_etb"]
        await adjust_balance_fn(winner_user_id, etb_delta=prize_etb)
        await add_transaction_fn(
            winner_user_id,
            f"Lottery prize ({pool_id})",
            prize_etb,
            "ETB",
            "completed",
        )
        if notify_user_fn:
            for ticket in pool["tickets"]:
                if ticket["user_id"] == winner_user_id:
                    await notify_user_fn(
                        ticket["user_id"],
                        (
                            f"🎉 You won {pool_id}!\n"
                            f"Ticket #{pending['winner_ticket_number']} won {prize_etb:.2f} ETB."
                        ),
                    )
                else:
                    await notify_user_fn(
                        ticket["user_id"],
                        (
                            f"🎲 Result — {pool_id}\n"
                            f"Winner ticket: #{pending['winner_ticket_number']}."
                        ),
                    )

    pending["status"] = "approved"
    pending["approved_by"] = admin_id
    pending["approved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    pool["history"].append(pending.copy())
    pool["pending_result"] = None
    pool["tickets"].clear()
    return pending


async def notify_upcoming_draw(
    pool_id: str,
    notify_user_fn,
    state: dict = LOTTERY_STATE,
) -> int:
    pool = _pool(pool_id, state)
    pot_etb = round(sum(float(ticket["entry_fee_etb"]) for ticket in pool["tickets"]), 2)
    notified = 0
    for user_id in sorted({ticket["user_id"] for ticket in pool["tickets"]}):
        await notify_user_fn(
            user_id,
            (
                f"⏰ {pool_id} closes in 10 minutes.\n"
                f"Current pot: {pot_etb:.2f} ETB."
            ),
        )
        notified += 1
    return notified


async def broadcast_latest_result(
    pool_id: str,
    send_message_fn,
    get_recipients_fn=get_served_users,
    state: dict = LOTTERY_STATE,
) -> int:
    pool = _pool(pool_id, state)
    if not pool["history"]:
        return 0

    latest = pool["history"][-1]
    if latest["draw_status"] == "cancelled":
        message = f"⚠️ {pool_id} draw was cancelled (<3 players). All entries refunded."
    else:
        message = (
            f"🏆 {pool_id} winner ticket #{latest['winner_ticket_number']}.\n"
            f"Prize: {latest['prize_etb']:.2f} ETB."
        )

    recipients = await get_recipients_fn()
    sent = 0
    for recipient in recipients:
        user_id = recipient["user_id"] if isinstance(recipient, dict) else int(recipient)
        await send_message_fn(user_id, message)
        sent += 1
    return sent


if app is not None:

    @app.on_message(filters.command("lottery") & filters.private)
    async def lottery_private(client, message: Message):
        await message.reply_text(
            _lottery_lobby_text(),
            reply_markup=_lottery_lobby_keyboard(),
        )

    @app.on_callback_query(filters.regex("^lottery_main$"))
    async def lottery_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            _lottery_lobby_text(),
            reply_markup=_lottery_lobby_keyboard(),
        )

    @app.on_callback_query(filters.regex("^lottery_join:"))
    async def lottery_join_callback(client, callback_query: CallbackQuery):
        pool_id = callback_query.data.split(":", 1)[1]
        if pool_id not in LOTTERY_POOLS:
            await callback_query.answer("Unsupported pool", show_alert=True)
            return

        players, pot_etb = _pool_stats(pool_id)
        fee = LOTTERY_POOLS[pool_id]["entry_fee_etb"]
        next_pot = round(pot_etb + fee, 2)
        draw_time = LOTTERY_STATE["pools"][pool_id]["config"]["draw_time"]

        await callback_query.answer()
        await callback_query.edit_message_text(
            f"🎟 <b>{_pool_label(pool_id)}</b>\n\n"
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
            await callback_query.answer(
                result.get("reason", "Could not buy ticket."),
                show_alert=True,
            )
            return

        players, pot_etb = _pool_stats(pool_id)
        await callback_query.answer("Ticket purchased")
        await callback_query.edit_message_text(
            f"🎟 You're in! Ticket #{result['ticket_number']}\n"
            f"{_pool_label(pool_id)} │ Pot: {pot_etb:.2f} ETB │ {players} players\n"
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
            rows.append(
                f"{_pool_label(pool_id)}: {', '.join(f'#{num}' for num in user_tickets)}"
            )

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
                    f"{_pool_label(pool_id)} — Cancelled (under {MIN_PLAYERS_FOR_DRAW} players)"
                )
            else:
                lines.append(
                    f"{_pool_label(pool_id)} — Winner ticket #{latest['winner_ticket_number']} │ Prize: {latest['prize_etb']:.2f} ETB"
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
