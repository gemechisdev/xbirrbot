"""XO (Tic-Tac-Toe) game plugin — queue-based matchmaking, invite, and payout logic."""
from __future__ import annotations

import random
import secrets
import time
from datetime import datetime, timezone

from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import (
    add_user_transaction,
    add_weekly_activity,
    adjust_user_balances,
    get_user_profile,
)

try:
    from pyrogram import filters
    from pyrogram.types import (
        CallbackQuery,
        InlineKeyboardButton,
        InlineKeyboardMarkup,
    )

    from XbirrBot import app
    from XbirrBot.utils.decorators.leaderboard import leaderboard
except (ImportError, ModuleNotFoundError):
    app = None
    leaderboard = None

# ---------------------------------------------------------------------------
# Game configuration
# ---------------------------------------------------------------------------

XO_ENTRY_FEE = 5.0
XO_XCOIN_ENTRY_FEE = 15.0  # 1 ETB = 3 XCoins → 5 ETB = 15 XCoins
XO_WIN_PRIZE_RANDOM = 8.0
XO_WIN_PRIZE_FRIEND = 9.0
XO_WIN_PRIZE_XCOIN = 10.0
XO_DRAW_PRIZE_ETB = 4.50
XO_DRAW_PRIZE_XCOIN = 5.0
XO_LOSS_CASHBACK = 0.50
XO_LOSS_CASHBACK_XCOIN = 1.5  # 0.50 ETB × 3 XCoins/ETB
XO_QUEUE_TIMEOUT = 300    # seconds; enforced by asyncio cleanup task
XO_MOVE_TIMEOUT = 60      # seconds per turn; enforced by asyncio timeout task
XO_INVITE_TIMEOUT = 1800  # 30 minutes; checked on accept

WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]

# ---------------------------------------------------------------------------
# In-memory state
# ---------------------------------------------------------------------------

XO_STATE: dict = {
    "queue": [],
    "games": {},
    "invites": {},
}

# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def _check_win(board: list, mark: str) -> bool:
    return any(
        board[a] == mark and board[b] == mark and board[c] == mark
        for a, b, c in WIN_LINES
    )


def _board_text(board: list) -> str:
    symbols = {None: "⚫️", "X": "❌", "O": "⭕"}
    rows = []
    for row in range(3):
        cells = [symbols[board[row * 3 + col]] for col in range(3)]
        rows.append(" ".join(cells))
    return "\n".join(rows)


def _board_keyboard(game_id: str, board: list):
    try:
        symbols = {None: "⚫️", "X": "❌", "O": "⭕"}
        buttons = []
        for row in range(3):
            row_buttons = []
            for col in range(3):
                pos = row * 3 + col
                row_buttons.append(
                    InlineKeyboardButton(
                        symbols[board[pos]],
                        callback_data=f"xo_move:{game_id}:{pos}",
                    )
                )
            buttons.append(row_buttons)
        return InlineKeyboardMarkup(buttons)
    except (ImportError, NameError):
        return None


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------

async def join_xo_queue(
    user_id: int,
    name: str,
    state: dict = XO_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    use_xcoin: bool = False,
) -> dict:
    queue = state.setdefault("queue", [])

    if any(entry["user_id"] == user_id for entry in queue):
        return {"status": "failed", "reason": "You are already in the queue."}

    profile = await get_profile_fn(user_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < XO_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-XO_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO entry fee (random)", XO_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < XO_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-XO_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO entry fee (random)", XO_ENTRY_FEE, "ETB", "completed")

    queue.append({"user_id": user_id, "name": name, "timestamp": time.time(), "use_xcoin": use_xcoin})

    if len(queue) >= 2:
        game = _match_from_queue(state)
        return {"status": "matched", "game": game}

    return {"status": "queued", "position": len(queue)}


def _match_from_queue(state: dict) -> dict:
    queue = state["queue"]
    entry1 = queue.pop(0)
    entry2 = queue.pop(0)

    players = [entry1, entry2]
    random.shuffle(players)
    player_x, player_o = players[0], players[1]

    game_id = "xo_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_x": {"user_id": player_x["user_id"], "name": player_x["name"], "use_xcoin": player_x.get("use_xcoin", False)},
        "player_o": {"user_id": player_o["user_id"], "name": player_o["name"], "use_xcoin": player_o.get("use_xcoin", False)},
        "board": [None] * 9,
        "current_turn": "X",
        "status": "active",
        "mode": "random",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state["games"][game_id] = game
    return game


async def leave_xo_queue(
    user_id: int,
    state: dict = XO_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    queue = state.setdefault("queue", [])
    entry = next((e for e in queue if e["user_id"] == user_id), None)
    if entry is None:
        return {"status": "failed", "reason": "You are not in the queue."}

    queue.remove(entry)
    if entry.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+XO_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO queue refund", XO_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        await adjust_balance_fn(user_id, etb_delta=+XO_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO queue refund", XO_ENTRY_FEE, "ETB", "completed")
    return {"status": "refunded"}


async def create_xo_invite(
    user_id: int,
    name: str,
    state: dict = XO_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    use_xcoin: bool = False,
) -> dict:
    profile = await get_profile_fn(user_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < XO_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-XO_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO entry fee (invite)", XO_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < XO_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-XO_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO entry fee (invite)", XO_ENTRY_FEE, "ETB", "completed")

    token = "xo_" + secrets.token_hex(4)
    invite = {
        "token": token,
        "inviter_id": user_id,
        "inviter_name": name,
        "timestamp": time.time(),
        "status": "pending",
        "use_xcoin": use_xcoin,
    }
    state.setdefault("invites", {})[token] = invite
    return {"status": "success", "token": token}


async def accept_xo_invite(
    token: str,
    friend_id: int,
    friend_name: str,
    state: dict = XO_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    use_xcoin: bool = False,
) -> dict:
    invites = state.setdefault("invites", {})
    invite = invites.get(token)

    if invite is None or invite["status"] in ("cancelled", "accepted"):
        return {"status": "failed", "reason": "This game invite is no longer active."}

    if invite["inviter_id"] == friend_id:
        return {"status": "failed", "reason": "You cannot accept your own invite."}

    now = time.time()
    if invite["timestamp"] + XO_INVITE_TIMEOUT < now:
        invite["status"] = "expired"
        return {"status": "failed", "reason": "This invite link has expired."}

    if invite["status"] != "pending":
        return {"status": "failed", "reason": "This game invite is no longer active."}

    profile = await get_profile_fn(friend_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < XO_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(friend_id, xcoin_delta=-XO_XCOIN_ENTRY_FEE)
        await add_transaction_fn(friend_id, "XO entry fee (invite)", XO_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < XO_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(friend_id, etb_delta=-XO_ENTRY_FEE)
        await add_transaction_fn(friend_id, "XO entry fee (invite)", XO_ENTRY_FEE, "ETB", "completed")

    inviter = {"user_id": invite["inviter_id"], "name": invite["inviter_name"], "use_xcoin": invite.get("use_xcoin", False)}
    friend = {"user_id": friend_id, "name": friend_name, "use_xcoin": use_xcoin}
    players = [inviter, friend]
    random.shuffle(players)
    player_x, player_o = players[0], players[1]

    game_id = "xo_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_x": {"user_id": player_x["user_id"], "name": player_x["name"], "use_xcoin": player_x.get("use_xcoin", False)},
        "player_o": {"user_id": player_o["user_id"], "name": player_o["name"], "use_xcoin": player_o.get("use_xcoin", False)},
        "board": [None] * 9,
        "current_turn": "X",
        "status": "active",
        "mode": "friend",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state.setdefault("games", {})[game_id] = game
    invite["status"] = "accepted"
    return {"status": "success", "game": game}


async def cancel_xo_invite(
    token: str,
    user_id: int,
    state: dict = XO_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    invites = state.setdefault("invites", {})
    invite = invites.get(token)

    if invite is None or invite["inviter_id"] != user_id or invite["status"] != "pending":
        return {"status": "failed", "reason": "Invite not found or cannot be cancelled."}

    invite["status"] = "cancelled"
    if invite.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+XO_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO invite cancelled (refund)", XO_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        await adjust_balance_fn(user_id, etb_delta=+XO_ENTRY_FEE)
        await add_transaction_fn(user_id, "XO invite cancelled (refund)", XO_ENTRY_FEE, "ETB", "completed")
    return {"status": "refunded"}


def make_xo_move(
    game_id: str,
    user_id: int,
    position: int,
    state: dict = XO_STATE,
) -> dict:
    games = state.get("games", {})
    game = games.get(game_id)

    if game is None or game["status"] != "active":
        return {"status": "failed", "reason": "Game not found or already finished."}

    if game["player_x"]["user_id"] == user_id:
        mark = "X"
    elif game["player_o"]["user_id"] == user_id:
        mark = "O"
    else:
        return {"status": "failed", "reason": "You are not a player in this game."}

    if game["current_turn"] != mark:
        return {"status": "failed", "reason": "It is not your turn."}

    if not (0 <= position <= 8):
        return {"status": "failed", "reason": "Invalid board position."}

    board = game["board"]
    if board[position] is not None:
        return {"status": "failed", "reason": "That cell is already taken."}

    board[position] = mark

    if _check_win(board, mark):
        game["status"] = "won"
        game["winner_user_id"] = user_id
        other = game["player_o"] if mark == "X" else game["player_x"]
        game["loser_user_id"] = other["user_id"]
        return {"status": "success", "outcome": "won", "game": game}

    if all(cell is not None for cell in board):
        game["status"] = "draw"
        return {"status": "success", "outcome": "draw", "game": game}

    game["current_turn"] = "O" if mark == "X" else "X"
    return {"status": "success", "outcome": "ongoing", "game": game}


async def payout_xo_result(
    game_id: str,
    state: dict = XO_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
    add_leaderboard_fn=add_weekly_activity,
) -> dict:
    game = state.get("games", {}).get(game_id)
    if game is None:
        return {"status": "failed", "reason": "Game not found."}

    mode = game["mode"]

    if game["status"] == "won":
        winner_id = game["winner_user_id"]
        loser_id = game["loser_user_id"]

        if game["player_x"]["user_id"] == winner_id:
            winner_player = game["player_x"]
            loser_player = game["player_o"]
        else:
            winner_player = game["player_o"]
            loser_player = game["player_x"]

        winner_name = winner_player["name"]
        winner_used_xcoin = winner_player.get("use_xcoin", False)
        loser_used_xcoin = loser_player.get("use_xcoin", False)

        if winner_used_xcoin:
            await adjust_balance_fn(winner_id, xcoin_delta=XO_WIN_PRIZE_XCOIN)
            await add_transaction_fn(winner_id, "XO win prize", XO_WIN_PRIZE_XCOIN, "XCOIN", "completed")
            prize_label = f"{XO_WIN_PRIZE_XCOIN:.0f} XCoin"
            etb_won = 0.0
        else:
            prize_etb = XO_WIN_PRIZE_RANDOM if mode == "random" else XO_WIN_PRIZE_FRIEND
            await adjust_balance_fn(winner_id, etb_delta=prize_etb)
            await add_transaction_fn(winner_id, "XO win prize", prize_etb, "ETB", "completed")
            prize_label = f"{prize_etb:.2f} ETB"
            etb_won = prize_etb

        if loser_used_xcoin:
            await adjust_balance_fn(loser_id, xcoin_delta=XO_LOSS_CASHBACK_XCOIN)
            await add_transaction_fn(loser_id, "XO loss cashback", XO_LOSS_CASHBACK_XCOIN, "XCOIN", "completed")
            cashback_label = f"{XO_LOSS_CASHBACK_XCOIN:.1f} XCoin"
        else:
            await adjust_balance_fn(loser_id, etb_delta=XO_LOSS_CASHBACK)
            await add_transaction_fn(loser_id, "XO loss cashback", XO_LOSS_CASHBACK, "ETB", "completed")
            cashback_label = f"{XO_LOSS_CASHBACK:.2f} ETB"

        if add_leaderboard_fn:
            winner_etb_spent = 0.0 if winner_used_xcoin else XO_ENTRY_FEE
            loser_etb_spent = 0.0 if loser_used_xcoin else XO_ENTRY_FEE
            await add_leaderboard_fn(winner_id, etb_won=etb_won, games_played=1, wins=1, etb_spent=winner_etb_spent)
            await add_leaderboard_fn(loser_id, etb_won=0.0, games_played=1, losses=1, etb_spent=loser_etb_spent)

        if notify_user_fn:
            await notify_user_fn(winner_id, f"🏆 You won! Prize: {prize_label}")
            await notify_user_fn(
                loser_id,
                f"😔 {winner_name} won. You get {cashback_label} cashback.",
            )

    elif game["status"] == "draw":
        for player in (game["player_x"], game["player_o"]):
            pid = player["user_id"]
            if player.get("use_xcoin", False):
                await adjust_balance_fn(pid, xcoin_delta=XO_DRAW_PRIZE_XCOIN)
                await add_transaction_fn(pid, "XO draw prize", XO_DRAW_PRIZE_XCOIN, "XCOIN", "completed")
                prize_label = f"{XO_DRAW_PRIZE_XCOIN:.0f} XCoin"
            else:
                await adjust_balance_fn(pid, etb_delta=XO_DRAW_PRIZE_ETB)
                await add_transaction_fn(pid, "XO draw prize", XO_DRAW_PRIZE_ETB, "ETB", "completed")
                prize_label = f"{XO_DRAW_PRIZE_ETB:.2f} ETB"
            if add_leaderboard_fn:
                pid_used_xcoin = player.get("use_xcoin", False)
                await add_leaderboard_fn(
                    pid, etb_won=0.0, games_played=1, draws=1,
                    etb_spent=0.0 if pid_used_xcoin else XO_ENTRY_FEE,
                )
            if notify_user_fn:
                await notify_user_fn(pid, f"🤝 It's a draw! You get {prize_label}.")

    return {"status": "paid", "outcome": game["status"]}


async def forfeit_xo_game(
    game_id: str,
    timed_out_user_id: int,
    state: dict = XO_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
    add_leaderboard_fn=add_weekly_activity,
) -> dict:
    game = state.get("games", {}).get(game_id)
    if game is None:
        return {"status": "failed", "reason": "Game not found."}

    if game["player_x"]["user_id"] == timed_out_user_id:
        loser = game["player_x"]
        winner = game["player_o"]
    else:
        loser = game["player_o"]
        winner = game["player_x"]

    game["status"] = "forfeit"
    game["winner_user_id"] = winner["user_id"]
    game["loser_user_id"] = loser["user_id"]

    mode = game["mode"]
    winner_used_xcoin = winner.get("use_xcoin", False)
    loser_used_xcoin = loser.get("use_xcoin", False)

    if winner_used_xcoin:
        prize = XO_WIN_PRIZE_XCOIN
        currency = "XCOIN"
        await adjust_balance_fn(winner["user_id"], xcoin_delta=prize)
        prize_label = f"{prize:.0f} XCoin"
        etb_won = 0.0
    else:
        prize = XO_WIN_PRIZE_RANDOM if mode == "random" else XO_WIN_PRIZE_FRIEND
        currency = "ETB"
        await adjust_balance_fn(winner["user_id"], etb_delta=prize)
        prize_label = f"{prize:.2f} ETB"
        etb_won = prize

    await add_transaction_fn(winner["user_id"], "XO win prize (forfeit)", prize, currency, "completed")

    if loser_used_xcoin:
        await adjust_balance_fn(loser["user_id"], xcoin_delta=XO_LOSS_CASHBACK_XCOIN)
        await add_transaction_fn(loser["user_id"], "XO loss cashback (forfeit)", XO_LOSS_CASHBACK_XCOIN, "XCOIN", "completed")
        cashback_label = f"{XO_LOSS_CASHBACK_XCOIN:.1f} XCoin"
    else:
        await adjust_balance_fn(loser["user_id"], etb_delta=XO_LOSS_CASHBACK)
        await add_transaction_fn(loser["user_id"], "XO loss cashback (forfeit)", XO_LOSS_CASHBACK, "ETB", "completed")
        cashback_label = f"{XO_LOSS_CASHBACK:.2f} ETB"

    if add_leaderboard_fn:
        winner_etb_spent = 0.0 if winner_used_xcoin else XO_ENTRY_FEE
        loser_etb_spent = 0.0 if loser_used_xcoin else XO_ENTRY_FEE
        await add_leaderboard_fn(winner["user_id"], etb_won=etb_won, games_played=1, wins=1, etb_spent=winner_etb_spent)
        await add_leaderboard_fn(loser["user_id"], etb_won=0.0, games_played=1, losses=1, etb_spent=loser_etb_spent)

    if notify_user_fn:
        await notify_user_fn(
            winner["user_id"],
            f"🏆 Your opponent timed out. You win {prize_label}!",
        )
        await notify_user_fn(
            loser["user_id"],
            f"⏰ You ran out of time. {cashback_label} cashback added.",
        )

    return {"status": "paid", "outcome": "forfeit"}


# ---------------------------------------------------------------------------
# Pyrogram handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_callback_query(filters.regex("^xo_main$"))
    async def xo_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "❌⭕ <b>XO (Tic-Tac-Toe)</b>\n\n"
            f"Entry fee: {XO_ENTRY_FEE:.0f} ETB or {XO_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            f"🎲 <b>Random match</b> — win <b>{XO_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{XO_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"👥 <b>Friend invite</b> — win <b>{XO_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{XO_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"🤝 Draw — <b>{XO_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{XO_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"😔 Loss — <b>{XO_LOSS_CASHBACK:.2f} ETB</b> or <b>{XO_LOSS_CASHBACK_XCOIN:.1f} 🪙</b> cashback\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("🎲 Random match", callback_data="xo_random")],
                    [InlineKeyboardButton("👥 Invite a friend", callback_data="xo_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )

    def _xo_balance_keyboard(action: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"💵 ETB Balance ({XO_ENTRY_FEE:.0f} ETB)",
                        callback_data=f"xo_{action}:etb",
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"🪙 XCoin Balance ({XO_XCOIN_ENTRY_FEE:.0f} 🪙)",
                        callback_data=f"xo_{action}:xcoin",
                    )
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="xo_main")],
            ]
        )

    @app.on_callback_query(filters.regex("^xo_random$"))
    async def xo_random_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "❌⭕ <b>XO — Random Match</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_xo_balance_keyboard("random"),
        )

    @app.on_callback_query(filters.regex("^xo_random:(etb|xcoin)$"))
    @leaderboard
    async def xo_random_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await join_xo_queue(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        if result["status"] == "matched":
            game = result["game"]
            board_txt = _board_text(game["board"])
            keyboard = _board_keyboard(game["game_id"], game["board"])
            turn_name = game["player_x"]["name"]
            msg = (
                f"❌⭕ Game started!\n\n{board_txt}\n\n"
                f"⏱ {turn_name}'s turn (❌)"
            )
            await callback_query.answer("Match found!")
            # Edit the current player's callback message and track its ID
            game.setdefault("messages", {})[user.id] = callback_query.message.id
            await callback_query.edit_message_text(msg, reply_markup=keyboard)
            # Send initial board to opponent and track their message ID
            opponent_id = (
                game["player_o"]["user_id"]
                if user.id == game["player_x"]["user_id"]
                else game["player_x"]["user_id"]
            )
            try:
                sent = await client.send_message(opponent_id, msg, reply_markup=keyboard)
                game["messages"][opponent_id] = sent.id
            except Exception as exc:
                LOGGER(__name__).warning("Could not send game start to %s: %s", opponent_id, exc)
        else:
            await callback_query.answer("Joined queue!")
            await callback_query.edit_message_text(
                f"⏳ Finding an opponent… (position {result['position']})\n\n"
                "You'll be matched automatically when another player joins.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("❌ Leave queue", callback_data="xo_leave_queue")]]
                ),
            )

    @app.on_callback_query(filters.regex("^xo_invite$"))
    async def xo_invite_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "❌⭕ <b>XO — Invite a Friend</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_xo_balance_keyboard("invite"),
        )

    @app.on_callback_query(filters.regex("^xo_invite:(etb|xcoin)$"))
    @leaderboard
    async def xo_invite_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await create_xo_invite(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        token = result["token"]
        bot_info = await client.get_me()
        invite_link = f"https://t.me/{bot_info.username}?start={token}"

        await callback_query.answer("Invite created!")
        await callback_query.edit_message_text(
            f"👥 <b>Friend Invite</b>\n\n"
            f"Share this link with your friend:\n{invite_link}\n\n"
            f"Expires in 30 minutes.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "❌ Cancel invite",
                            callback_data=f"xo_cancel_invite:{token}",
                        )
                    ],
                    [InlineKeyboardButton("🔙 XO menu", callback_data="xo_main")],
                ]
            ),
        )

    @app.on_callback_query(filters.regex("^xo_leave_queue$"))
    async def xo_leave_queue_callback(client, callback_query: CallbackQuery):
        user_id = callback_query.from_user.id
        result = await leave_xo_queue(user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Left queue. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ You left the queue. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 XO menu", callback_data="xo_main")]]
            ),
        )

    @app.on_callback_query(filters.regex("^xo_cancel_invite:"))
    async def xo_cancel_invite_callback(client, callback_query: CallbackQuery):
        token = callback_query.data.split(":", 1)[1]
        user_id = callback_query.from_user.id
        result = await cancel_xo_invite(token, user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Invite cancelled. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ Invite cancelled. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 XO menu", callback_data="xo_main")]]
            ),
        )

    @app.on_callback_query(filters.regex("^xo_move:"))
    async def xo_move_callback(client, callback_query: CallbackQuery):
        parts = callback_query.data.split(":")
        if len(parts) != 3:
            await callback_query.answer("Invalid move.", show_alert=True)
            return

        _, game_id, pos_str = parts
        try:
            position = int(pos_str)
        except ValueError:
            await callback_query.answer("Invalid position.", show_alert=True)
            return

        user_id = callback_query.from_user.id
        result = make_xo_move(game_id, user_id, position)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        game = result["game"]
        board = game["board"]
        outcome = result["outcome"]
        board_txt = _board_text(board)

        if outcome == "ongoing":
            turn_player = game["player_x"] if game["current_turn"] == "X" else game["player_o"]
            keyboard = _board_keyboard(game_id, board)
            msg = f"❌⭕ <b>XO Game</b>\n\n{board_txt}\n\n⏱ {turn_player['name']}'s turn"
            # Track current player's message ID and update their board
            game.setdefault("messages", {})[user_id] = callback_query.message.id
            await callback_query.answer()
            await callback_query.edit_message_text(msg, reply_markup=keyboard)
            # Update opponent's board — edit their stored message or send a new one
            opponent_id = (
                game["player_o"]["user_id"]
                if user_id == game["player_x"]["user_id"]
                else game["player_x"]["user_id"]
            )
            opp_msg_id = game.get("messages", {}).get(opponent_id)
            try:
                if opp_msg_id:
                    await client.edit_message_text(
                        opponent_id, opp_msg_id, msg, reply_markup=keyboard
                    )
                else:
                    sent = await client.send_message(
                        opponent_id, msg, reply_markup=keyboard
                    )
                    game["messages"][opponent_id] = sent.id
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)

        elif outcome == "won":
            winner_id = game["winner_user_id"]
            loser_id = game["loser_user_id"]
            winner_name = (
                game["player_x"]["name"]
                if game["player_x"]["user_id"] == winner_id
                else game["player_o"]["name"]
            )

            await payout_xo_result(game_id)

            mode = game["mode"]
            prize_label = (
                f"{XO_WIN_PRIZE_RANDOM:.0f} ETB"
                if mode == "random"
                else f"{XO_WIN_PRIZE_FRIEND:.0f} ETB"
            )

            win_msg = f"❌⭕ <b>Game Over</b>\n\n{board_txt}\n\n🏆 You won! +{prize_label}"
            loss_msg = (
                f"❌⭕ <b>Game Over</b>\n\n{board_txt}\n\n"
                f"😔 {winner_name} won. You get {XO_LOSS_CASHBACK:.2f} ETB cashback."
            )

            if user_id == winner_id:
                await callback_query.answer("🏆 You won!")
                await callback_query.edit_message_text(win_msg)
                opponent_id, opponent_msg = loser_id, loss_msg
            else:
                await callback_query.answer("😔 You lost.")
                await callback_query.edit_message_text(loss_msg)
                opponent_id, opponent_msg = winner_id, win_msg

            opponent_msg_id = game.get("messages", {}).get(opponent_id)
            try:
                if opponent_msg_id:
                    await client.edit_message_text(opponent_id, opponent_msg_id, opponent_msg)
                else:
                    await client.send_message(opponent_id, opponent_msg)
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify player %s: %s", opponent_id, exc)

        elif outcome == "draw":
            await payout_xo_result(game_id)

            prize_label = f"{XO_DRAW_PRIZE_ETB:.2f} ETB"
            draw_msg = (
                f"❌⭕ <b>Game Over</b>\n\n{board_txt}\n\n"
                f"🤝 It's a draw! You each get {prize_label}."
            )
            await callback_query.answer("🤝 Draw!")
            await callback_query.edit_message_text(draw_msg)

            opponent_id = (
                game["player_o"]["user_id"]
                if user_id == game["player_x"]["user_id"]
                else game["player_x"]["user_id"]
            )
            opp_msg_id = game.get("messages", {}).get(opponent_id)
            try:
                if opp_msg_id:
                    await client.edit_message_text(opponent_id, opp_msg_id, draw_msg)
                else:
                    await client.send_message(opponent_id, draw_msg)
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)

    async def handle_xo_invite_start(client, message, token: str):
        """Handle a deep-link /start with an xo_ invite token."""
        user = message.from_user
        result = await accept_xo_invite(token, user.id, user.first_name)

        if result["status"] == "failed":
            return await message.reply_text(
                f"❌ {result['reason']}",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("🎮 XO menu", callback_data="xo_main")]]
                ),
            )

        game = result["game"]
        board_txt = _board_text(game["board"])
        keyboard = _board_keyboard(game["game_id"], game["board"])
        turn_name = game["player_x"]["name"]
        msg = (
            f"❌⭕ <b>Game started!</b>\n\n{board_txt}\n\n"
            f"⏱ {turn_name}'s turn (❌)"
        )
        game.setdefault("messages", {})

        # Send the board to the accepting friend and track their message ID
        try:
            sent_friend = await message.reply_text(msg, reply_markup=keyboard)
            game["messages"][user.id] = sent_friend.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not send game start to %s: %s", user.id, exc)

        # Notify the inviter and track their message ID
        inviter_id = (
            game["player_x"]["user_id"]
            if game["player_x"]["user_id"] != user.id
            else game["player_o"]["user_id"]
        )
        try:
            sent_inviter = await client.send_message(inviter_id, msg, reply_markup=keyboard)
            game["messages"][inviter_id] = sent_inviter.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not notify inviter %s: %s", inviter_id, exc)

    @app.on_message(filters.command(["xo", "tictactoe"]) & filters.private)
    async def xo_command(client, message):
        """Handle /xo and /tictactoe commands — show the XO game menu."""
        await message.reply_text(
            "❌⭕ <b>XO (Tic-Tac-Toe)</b>\n\n"
            f"Entry fee: {XO_ENTRY_FEE:.0f} ETB or {XO_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            f"🎲 <b>Random match</b> — win <b>{XO_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{XO_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"👥 <b>Friend invite</b> — win <b>{XO_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{XO_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"🤝 Draw — <b>{XO_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{XO_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"😔 Loss — <b>{XO_LOSS_CASHBACK:.2f} ETB</b> or <b>{XO_LOSS_CASHBACK_XCOIN:.1f} 🪙</b> cashback\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("🎲 Random match", callback_data="xo_random")],
                    [InlineKeyboardButton("👥 Invite a friend", callback_data="xo_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )
