"""Lottery plugin — pool-based lottery with ETB and XCoin entry."""
from __future__ import annotations

import random
from datetime import datetime, timezone

from pyrogram import filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from XbirrBot import app
from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import (
    add_user_transaction,
    adjust_user_balances,
    get_served_users,
    get_user_profile,
    record_lottery_ticket_purchase,
    record_lottery_win,
)
from XbirrBot.utils.decorators.language import language, languageCB
from XbirrBot.utils.decorators.leaderboard import leaderboard

XCOIN_PER_ETB = 2
MAX_TICKETS_PER_USER = 3
MIN_PLAYERS_FOR_DRAW = 3
PRIZE_PAYOUT_RATE = 0.9
PAYMENT_METHOD_ETB = "ETB"
PAYMENT_METHOD_XCOIN = "XCOIN"

LOTTERY_POOLS = {
    # draw_time stored in 12-hour AM/PM EAT format for display
    "pool_5":  {"entry_fee_etb": 5.0,  "draw_time": "6:00 PM EAT",  "xcoin_per_etb": XCOIN_PER_ETB},
    "pool_10": {"entry_fee_etb": 10.0, "draw_time": "9:20 PM EAT",  "xcoin_per_etb": XCOIN_PER_ETB},
    "pool_25": {"entry_fee_etb": 25.0, "draw_time": "10:55 PM EAT", "xcoin_per_etb": XCOIN_PER_ETB},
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


def _lottery_lobby_text(_, state: dict | None = None) -> str:
    state = state or LOTTERY_STATE
    lines = [_["lottery_lobby_title"], ""]
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        players, pot_etb = _pool_stats(pool_id, state=state)
        draw_time = state["pools"][pool_id]["config"]["draw_time"]
        lines.append(
            _["lottery_pool_row"].format(_pool_label(pool_id, state=state), players, pot_etb, draw_time)
        )
    return "\n".join(lines)


def _lottery_lobby_keyboard(_: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["lottery_join_btn_5"], callback_data="lottery_join:pool_5")],
            [InlineKeyboardButton(_["lottery_join_btn_10"], callback_data="lottery_join:pool_10")],
            [InlineKeyboardButton(_["lottery_join_btn_25"], callback_data="lottery_join:pool_25")],
            [
                InlineKeyboardButton(_["lottery_my_tickets_btn"], callback_data="lottery_tickets"),
                InlineKeyboardButton(_["lottery_past_results_btn"], callback_data="lottery_results"),
            ],
            [InlineKeyboardButton(_["lottery_rules_btn"], callback_data="lottery_rules")],
            [
                InlineKeyboardButton(_["lottery_back_games_btn"], callback_data="games_main"),
                InlineKeyboardButton(_["lottery_main_menu_btn"], callback_data="start_back"),
            ],
        ]
    )


def _lottery_entry_keyboard(_: dict, pool_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    _["lottery_pay_etb_btn"],
                    callback_data=f"lottery_pay:{pool_id}:{PAYMENT_METHOD_ETB}",
                )
            ],
            [
                InlineKeyboardButton(
                    _["lottery_pay_xcoin_btn"],
                    callback_data=f"lottery_pay:{pool_id}:{PAYMENT_METHOD_XCOIN}",
                )
            ],
            [InlineKeyboardButton(_["lottery_back_lobby_btn"], callback_data="lottery_main")],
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
    record_ticket_fn=record_lottery_ticket_purchase,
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

    # Track lifetime stats
    etb_spent_for_ticket = entry_fee_etb if payment_mode != "XCOIN" else 0.0
    if record_ticket_fn:
        await record_ticket_fn(user_id, etb_spent=etb_spent_for_ticket)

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
    record_win_fn=record_lottery_win,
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
        if record_win_fn:
            await record_win_fn(winner_user_id)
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


@app.on_message(filters.command("lottery") & filters.private)
@language
async def lottery_private(client, message: Message, _):
    await message.reply_text(
        _lottery_lobby_text(_),
        reply_markup=_lottery_lobby_keyboard(_),
    )


@app.on_callback_query(filters.regex("^lottery_main$"))
@languageCB
async def lottery_main_callback(client, callback_query: CallbackQuery, _):
    try:
        await callback_query.answer()
    except Exception as exc:
        LOGGER(__name__).debug("callback_query.answer() failed: %s", exc)
    await callback_query.edit_message_text(
        _lottery_lobby_text(_),
        reply_markup=_lottery_lobby_keyboard(_),
    )


@app.on_callback_query(filters.regex("^lottery_join:"))
@languageCB
async def lottery_join_callback(client, callback_query: CallbackQuery, _):
    pool_id = callback_query.data.split(":", 1)[1]
    if pool_id not in LOTTERY_POOLS:
        await callback_query.answer(_["lottery_unsupported_pool"], show_alert=True)
        return

    players, pot_etb = _pool_stats(pool_id)
    fee = LOTTERY_POOLS[pool_id]["entry_fee_etb"]
    next_pot = round(pot_etb + fee, 2)
    draw_time = LOTTERY_STATE["pools"][pool_id]["config"]["draw_time"]

    try:
        await callback_query.answer()
    except Exception as exc:
        LOGGER(__name__).debug("callback_query.answer() failed: %s", exc)
    await callback_query.edit_message_text(
        _["lottery_join_header"].format(
            _pool_label(pool_id),
            pot_etb,
            next_pot,
            draw_time,
            MIN_PLAYERS_FOR_DRAW,
            MAX_TICKETS_PER_USER,
        ),
        reply_markup=_lottery_entry_keyboard(_, pool_id),
    )


@app.on_callback_query(filters.regex("^lottery_pay:"))
@leaderboard
@languageCB
async def lottery_pay_callback(client, callback_query: CallbackQuery, _):
    _callback_prefix, pool_id, pay_with = callback_query.data.split(":", 2)
    if pool_id not in LOTTERY_POOLS:
        await callback_query.answer(_["lottery_unsupported_pool"], show_alert=True)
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
    await callback_query.answer(_["lottery_ticket_purchased"])
    await callback_query.edit_message_text(
        _["lottery_ticket_confirmed"].format(
            result["ticket_number"],
            _pool_label(pool_id),
            pot_etb,
            players,
            result["draw_time"],
        ),
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        _["lottery_add_ticket_btn"].format(LOTTERY_POOLS[pool_id]["entry_fee_etb"]),
                        callback_data=f"lottery_join:{pool_id}",
                    )
                ],
                [InlineKeyboardButton(_["lottery_my_tickets_btn2"], callback_data="lottery_tickets")],
                [InlineKeyboardButton(_["lottery_back_lobby_btn"], callback_data="lottery_main")],
            ]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_tickets$"))
@languageCB
async def lottery_tickets_callback(client, callback_query: CallbackQuery, _):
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
        text = _["lottery_active_tickets_none"]
    else:
        text = _["lottery_active_tickets_header"] + "\n".join(rows)

    try:
        await callback_query.answer()
    except Exception as exc:
        LOGGER(__name__).debug("callback_query.answer() failed: %s", exc)
    await callback_query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["lottery_back_lobby_btn"], callback_data="lottery_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_results$"))
@languageCB
async def lottery_results_callback(client, callback_query: CallbackQuery, _):
    lines = [_["lottery_results_header"], ""]
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        history = LOTTERY_STATE["pools"][pool_id]["history"]
        if not history:
            continue
        latest = history[-1]
        if latest["draw_status"] == "cancelled":
            lines.append(
                _["lottery_results_cancelled"].format(_pool_label(pool_id), MIN_PLAYERS_FOR_DRAW)
            )
        else:
            lines.append(
                _["lottery_results_winner"].format(
                    _pool_label(pool_id),
                    latest["winner_ticket_number"],
                    latest["prize_etb"],
                )
            )

    if len(lines) == 2:
        lines.append(_["lottery_results_none"])

    try:
        await callback_query.answer()
    except Exception as exc:
        LOGGER(__name__).debug("callback_query.answer() failed: %s", exc)
    await callback_query.edit_message_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["lottery_back_lobby_btn"], callback_data="lottery_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^lottery_rules$"))
@languageCB
async def lottery_rules_callback(client, callback_query: CallbackQuery, _):
    try:
        await callback_query.answer()
    except Exception as exc:
        LOGGER(__name__).debug("callback_query.answer() failed: %s", exc)
    await callback_query.edit_message_text(
        _["lottery_rules_text"].format(MAX_TICKETS_PER_USER, MIN_PLAYERS_FOR_DRAW),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["lottery_back_lobby_btn"], callback_data="lottery_main")]]
        ),
    )
