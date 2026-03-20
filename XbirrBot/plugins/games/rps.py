"""Rock-Paper-Scissors game plugin — queue-based matchmaking, invite, and payout logic."""
from __future__ import annotations

import secrets
import time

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

RPS_ENTRY_FEE = 5.0
RPS_XCOIN_ENTRY_FEE = 15.0  # 1 ETB = 3 XCoins → 5 ETB = 15 XCoins
RPS_WIN_PRIZE_RANDOM = 8.0
RPS_WIN_PRIZE_FRIEND = 9.0
RPS_WIN_PRIZE_XCOIN = 10.0
RPS_DRAW_PRIZE_ETB = 4.50
RPS_DRAW_PRIZE_XCOIN = 5.0
RPS_LOSS_CASHBACK = 0.50
RPS_LOSS_CASHBACK_XCOIN = 1.5  # 0.50 ETB × 3 XCoins/ETB
RPS_MOVE_TIMEOUT = 30      # seconds; enforced by asyncio timeout task
RPS_INVITE_TIMEOUT = 1800  # 30 minutes; checked on accept

MOVES = ("rock", "paper", "scissors")
MOVE_EMOJI = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
# Maps each move to the move it beats
MOVE_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}

# ---------------------------------------------------------------------------
# In-memory state
# ---------------------------------------------------------------------------

RPS_STATE: dict = {
    "queue": [],
    "games": {},
    "invites": {},
}

# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _determine_winner(move_a: str, move_b: str) -> str:
    """Return 'a' if move_a wins, 'b' if move_b wins, or 'draw'."""
    if move_a == move_b:
        return "draw"
    if MOVE_BEATS[move_a] == move_b:
        return "a"
    return "b"


def _result_flavor(winner_move: str, loser_move: str) -> str:
    """Return a flavorful description such as 'Rock crushes Scissors'."""
    combos = {
        ("rock", "scissors"): "Rock crushes Scissors",
        ("scissors", "paper"): "Scissors cuts Paper",
        ("paper", "rock"): "Paper covers Rock",
    }
    return combos.get((winner_move, loser_move), "You win")


def _move_keyboard(game_id: str):
    """Return an InlineKeyboardMarkup with the three move buttons."""
    try:
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "🪨 Rock", callback_data=f"rps_move:{game_id}:rock"
                    ),
                    InlineKeyboardButton(
                        "📄 Paper", callback_data=f"rps_move:{game_id}:paper"
                    ),
                    InlineKeyboardButton(
                        "✂️ Scissors", callback_data=f"rps_move:{game_id}:scissors"
                    ),
                ]
            ]
        )
    except (ImportError, NameError):
        return None


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------


async def join_rps_queue(
    user_id: int,
    name: str,
    state: dict = RPS_STATE,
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
        if float(profile.get("xcoin_balance", 0)) < RPS_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-RPS_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS entry fee (random)", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < RPS_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-RPS_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS entry fee (random)", RPS_ENTRY_FEE, "ETB", "completed")

    queue.append({"user_id": user_id, "name": name, "timestamp": time.time(), "use_xcoin": use_xcoin})

    if len(queue) >= 2:
        game = _match_from_queue(state)
        return {"status": "matched", "game": game}

    return {"status": "queued", "position": len(queue)}


def _match_from_queue(state: dict) -> dict:
    queue = state["queue"]
    entry1 = queue.pop(0)
    entry2 = queue.pop(0)

    game_id = "rps_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_a": {"user_id": entry1["user_id"], "name": entry1["name"], "use_xcoin": entry1.get("use_xcoin", False)},
        "player_b": {"user_id": entry2["user_id"], "name": entry2["name"], "use_xcoin": entry2.get("use_xcoin", False)},
        "move_a": None,
        "move_b": None,
        "status": "active",
        "mode": "random",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state["games"][game_id] = game
    return game


async def leave_rps_queue(
    user_id: int,
    state: dict = RPS_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    queue = state.setdefault("queue", [])
    entry = next((e for e in queue if e["user_id"] == user_id), None)
    if entry is None:
        return {"status": "failed", "reason": "You are not in the queue."}

    queue.remove(entry)
    if entry.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+RPS_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS queue refund", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        await adjust_balance_fn(user_id, etb_delta=+RPS_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS queue refund", RPS_ENTRY_FEE, "ETB", "completed")
    return {"status": "refunded"}


async def create_rps_invite(
    user_id: int,
    name: str,
    state: dict = RPS_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    use_xcoin: bool = False,
) -> dict:
    profile = await get_profile_fn(user_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < RPS_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-RPS_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS entry fee (invite)", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < RPS_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-RPS_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS entry fee (invite)", RPS_ENTRY_FEE, "ETB", "completed")

    token = "rps_" + secrets.token_hex(4)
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


async def accept_rps_invite(
    token: str,
    friend_id: int,
    friend_name: str,
    state: dict = RPS_STATE,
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
    if invite["timestamp"] + RPS_INVITE_TIMEOUT < now:
        invite["status"] = "expired"
        return {"status": "failed", "reason": "This invite link has expired."}

    if invite["status"] != "pending":
        return {"status": "failed", "reason": "This game invite is no longer active."}

    profile = await get_profile_fn(friend_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < RPS_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(friend_id, xcoin_delta=-RPS_XCOIN_ENTRY_FEE)
        await add_transaction_fn(friend_id, "RPS entry fee (invite)", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        if float(profile.get("etb_balance", 0)) < RPS_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(friend_id, etb_delta=-RPS_ENTRY_FEE)
        await add_transaction_fn(friend_id, "RPS entry fee (invite)", RPS_ENTRY_FEE, "ETB", "completed")

    inviter = {"user_id": invite["inviter_id"], "name": invite["inviter_name"], "use_xcoin": invite.get("use_xcoin", False)}
    friend = {"user_id": friend_id, "name": friend_name, "use_xcoin": use_xcoin}

    game_id = "rps_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_a": inviter,
        "player_b": friend,
        "move_a": None,
        "move_b": None,
        "status": "active",
        "mode": "friend",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state.setdefault("games", {})[game_id] = game
    invite["status"] = "accepted"
    return {"status": "success", "game": game}


async def cancel_rps_invite(
    token: str,
    user_id: int,
    state: dict = RPS_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    invites = state.setdefault("invites", {})
    invite = invites.get(token)

    if invite is None or invite["inviter_id"] != user_id or invite["status"] != "pending":
        return {"status": "failed", "reason": "Invite not found or cannot be cancelled."}

    invite["status"] = "cancelled"
    if invite.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+RPS_XCOIN_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS invite cancelled (refund)", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
    else:
        await adjust_balance_fn(user_id, etb_delta=+RPS_ENTRY_FEE)
        await add_transaction_fn(user_id, "RPS invite cancelled (refund)", RPS_ENTRY_FEE, "ETB", "completed")
    return {"status": "refunded"}


def make_rps_move(
    game_id: str,
    user_id: int,
    move: str,
    state: dict = RPS_STATE,
) -> dict:
    games = state.get("games", {})
    game = games.get(game_id)

    if game is None or game["status"] != "active":
        return {"status": "failed", "reason": "Game not found or already finished."}

    if move not in MOVES:
        return {"status": "failed", "reason": f"Invalid move. Choose from: {', '.join(MOVES)}."}

    if game["player_a"]["user_id"] == user_id:
        player_key = "move_a"
    elif game["player_b"]["user_id"] == user_id:
        player_key = "move_b"
    else:
        return {"status": "failed", "reason": "You are not a player in this game."}

    if game[player_key] is not None:
        return {"status": "failed", "reason": "You have already made your move."}

    game[player_key] = move

    if game["move_a"] is not None and game["move_b"] is not None:
        return _resolve_rps_game(game)

    return {"status": "success", "outcome": "waiting", "game": game}


def _resolve_rps_game(game: dict) -> dict:
    move_a = game["move_a"]
    move_b = game["move_b"]
    winner_side = _determine_winner(move_a, move_b)

    if winner_side == "draw":
        game["status"] = "draw"
        return {"status": "success", "outcome": "draw", "game": game}

    if winner_side == "a":
        game["status"] = "won"
        game["winner_user_id"] = game["player_a"]["user_id"]
        game["loser_user_id"] = game["player_b"]["user_id"]
    else:
        game["status"] = "won"
        game["winner_user_id"] = game["player_b"]["user_id"]
        game["loser_user_id"] = game["player_a"]["user_id"]

    return {"status": "success", "outcome": "won", "game": game}


async def payout_rps_result(
    game_id: str,
    state: dict = RPS_STATE,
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

        if game["player_a"]["user_id"] == winner_id:
            winner_player = game["player_a"]
            loser_player = game["player_b"]
        else:
            winner_player = game["player_b"]
            loser_player = game["player_a"]

        winner_name = winner_player["name"]
        winner_used_xcoin = winner_player.get("use_xcoin", False)
        loser_used_xcoin = loser_player.get("use_xcoin", False)

        if winner_used_xcoin:
            await adjust_balance_fn(winner_id, xcoin_delta=RPS_WIN_PRIZE_XCOIN)
            await add_transaction_fn(winner_id, "RPS win prize", RPS_WIN_PRIZE_XCOIN, "XCOIN", "completed")
            prize_label = f"{RPS_WIN_PRIZE_XCOIN:.0f} XCoin"
            etb_won = 0.0
        else:
            prize_etb = RPS_WIN_PRIZE_RANDOM if mode == "random" else RPS_WIN_PRIZE_FRIEND
            await adjust_balance_fn(winner_id, etb_delta=prize_etb)
            await add_transaction_fn(winner_id, "RPS win prize", prize_etb, "ETB", "completed")
            prize_label = f"{prize_etb:.2f} ETB"
            etb_won = prize_etb

        if loser_used_xcoin:
            await adjust_balance_fn(loser_id, xcoin_delta=RPS_LOSS_CASHBACK_XCOIN)
            await add_transaction_fn(loser_id, "RPS loss cashback", RPS_LOSS_CASHBACK_XCOIN, "XCOIN", "completed")
            cashback_label = f"{RPS_LOSS_CASHBACK_XCOIN:.1f} XCoin"
        else:
            await adjust_balance_fn(loser_id, etb_delta=RPS_LOSS_CASHBACK)
            await add_transaction_fn(loser_id, "RPS loss cashback", RPS_LOSS_CASHBACK, "ETB", "completed")
            cashback_label = f"{RPS_LOSS_CASHBACK:.2f} ETB"

        if add_leaderboard_fn:
            winner_etb_spent = 0.0 if winner_used_xcoin else RPS_ENTRY_FEE
            loser_etb_spent = 0.0 if loser_used_xcoin else RPS_ENTRY_FEE
            await add_leaderboard_fn(winner_id, etb_won=etb_won, games_played=1, wins=1, etb_spent=winner_etb_spent)
            await add_leaderboard_fn(loser_id, etb_won=0.0, games_played=1, losses=1, etb_spent=loser_etb_spent)

        if notify_user_fn:
            await notify_user_fn(winner_id, f"🏆 You won! Prize: {prize_label}")
            await notify_user_fn(
                loser_id,
                f"😔 {winner_name} won. You get {cashback_label} cashback.",
            )

    elif game["status"] == "draw":
        for player in (game["player_a"], game["player_b"]):
            pid = player["user_id"]
            if player.get("use_xcoin", False):
                await adjust_balance_fn(pid, xcoin_delta=RPS_DRAW_PRIZE_XCOIN)
                await add_transaction_fn(pid, "RPS draw prize", RPS_DRAW_PRIZE_XCOIN, "XCOIN", "completed")
                prize_label = f"{RPS_DRAW_PRIZE_XCOIN:.0f} XCoin"
            else:
                await adjust_balance_fn(pid, etb_delta=RPS_DRAW_PRIZE_ETB)
                await add_transaction_fn(pid, "RPS draw prize", RPS_DRAW_PRIZE_ETB, "ETB", "completed")
                prize_label = f"{RPS_DRAW_PRIZE_ETB:.2f} ETB"
            if add_leaderboard_fn:
                pid_used_xcoin = player.get("use_xcoin", False)
                await add_leaderboard_fn(
                    pid, etb_won=0.0, games_played=1, draws=1,
                    etb_spent=0.0 if pid_used_xcoin else RPS_ENTRY_FEE,
                )
            if notify_user_fn:
                await notify_user_fn(pid, f"🤝 It's a draw! You get {prize_label}.")

    return {"status": "paid", "outcome": game["status"]}


async def forfeit_rps_game(
    game_id: str,
    timed_out_user_id: int,
    state: dict = RPS_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
    add_leaderboard_fn=add_weekly_activity,
) -> dict:
    game = state.get("games", {}).get(game_id)
    if game is None:
        return {"status": "failed", "reason": "Game not found."}

    if game["player_a"]["user_id"] == timed_out_user_id:
        loser = game["player_a"]
        winner = game["player_b"]
    else:
        loser = game["player_b"]
        winner = game["player_a"]

    game["status"] = "forfeit"
    game["winner_user_id"] = winner["user_id"]
    game["loser_user_id"] = loser["user_id"]

    mode = game["mode"]
    winner_used_xcoin = winner.get("use_xcoin", False)
    loser_used_xcoin = loser.get("use_xcoin", False)

    if winner_used_xcoin:
        prize = RPS_WIN_PRIZE_XCOIN
        currency = "XCOIN"
        await adjust_balance_fn(winner["user_id"], xcoin_delta=prize)
        prize_label = f"{prize:.0f} XCoin"
        etb_won = 0.0
    else:
        prize = RPS_WIN_PRIZE_RANDOM if mode == "random" else RPS_WIN_PRIZE_FRIEND
        currency = "ETB"
        await adjust_balance_fn(winner["user_id"], etb_delta=prize)
        prize_label = f"{prize:.2f} ETB"
        etb_won = prize

    await add_transaction_fn(winner["user_id"], "RPS win prize (forfeit)", prize, currency, "completed")

    if loser_used_xcoin:
        await adjust_balance_fn(loser["user_id"], xcoin_delta=RPS_LOSS_CASHBACK_XCOIN)
        await add_transaction_fn(loser["user_id"], "RPS loss cashback (forfeit)", RPS_LOSS_CASHBACK_XCOIN, "XCOIN", "completed")
        cashback_label = f"{RPS_LOSS_CASHBACK_XCOIN:.1f} XCoin"
    else:
        await adjust_balance_fn(loser["user_id"], etb_delta=RPS_LOSS_CASHBACK)
        await add_transaction_fn(loser["user_id"], "RPS loss cashback (forfeit)", RPS_LOSS_CASHBACK, "ETB", "completed")
        cashback_label = f"{RPS_LOSS_CASHBACK:.2f} ETB"

    if add_leaderboard_fn:
        winner_etb_spent = 0.0 if winner_used_xcoin else RPS_ENTRY_FEE
        loser_etb_spent = 0.0 if loser_used_xcoin else RPS_ENTRY_FEE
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


async def double_forfeit_rps_game(
    game_id: str,
    state: dict = RPS_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
) -> dict:
    """Both players timed out without picking — full refund to each in their payment currency."""
    game = state.get("games", {}).get(game_id)
    if game is None:
        return {"status": "failed", "reason": "Game not found."}

    game["status"] = "cancelled"

    for player_key in ("player_a", "player_b"):
        player = game[player_key]
        pid = player["user_id"]
        if player.get("use_xcoin", False):
            await adjust_balance_fn(pid, xcoin_delta=RPS_XCOIN_ENTRY_FEE)
            await add_transaction_fn(pid, "RPS refund (both timed out)", RPS_XCOIN_ENTRY_FEE, "XCoin", "completed")
            if notify_user_fn:
                await notify_user_fn(pid, f"⏱ Both players ran out of time. Full refund: {RPS_XCOIN_ENTRY_FEE:.0f} 🪙.")
        else:
            await adjust_balance_fn(pid, etb_delta=RPS_ENTRY_FEE)
            await add_transaction_fn(pid, "RPS refund (both timed out)", RPS_ENTRY_FEE, "ETB", "completed")
            if notify_user_fn:
                await notify_user_fn(pid, f"⏱ Both players ran out of time. Full refund: {RPS_ENTRY_FEE:.0f} ETB.")

    return {"status": "refunded", "outcome": "cancelled"}


# ---------------------------------------------------------------------------
# Pyrogram handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_callback_query(filters.regex("^rps_main$"))
    async def rps_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "✂️ <b>Rock-Paper-Scissors</b>\n\n"
            f"Entry fee: {RPS_ENTRY_FEE:.0f} ETB or {RPS_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            "Prize:\n"
            f"• 🎲 Random match — win <b>{RPS_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{RPS_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"• 👥 Friend invite — win <b>{RPS_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{RPS_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"• 🤝 Draw: <b>{RPS_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{RPS_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"• 😔 Loss cashback: <b>+{RPS_LOSS_CASHBACK:.2f} ETB</b> or <b>+{RPS_LOSS_CASHBACK_XCOIN:.1f} 🪙</b>\n\n"
            "How to play:\n"
            "• Both players pick simultaneously (30 sec)\n"
            "• Neither sees the other's choice until both have picked\n"
            "• If one player doesn't pick in 30s — forfeit (opponent wins)\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("👤 Random opponent", callback_data="rps_random")],
                    [InlineKeyboardButton("🔗 Invite a friend", callback_data="rps_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )

    def _rps_balance_keyboard(action: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"💵 ETB Balance ({RPS_ENTRY_FEE:.0f} ETB)",
                        callback_data=f"rps_{action}:etb",
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"🪙 XCoin Balance ({RPS_XCOIN_ENTRY_FEE:.0f} 🪙)",
                        callback_data=f"rps_{action}:xcoin",
                    )
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="rps_main")],
            ]
        )

    @app.on_callback_query(filters.regex("^rps_random$"))
    async def rps_random_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "✂️ <b>RPS — Random Opponent</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_rps_balance_keyboard("random"),
        )

    @app.on_callback_query(filters.regex("^rps_random:(etb|xcoin)$"))
    @leaderboard
    async def rps_random_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await join_rps_queue(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        if result["status"] == "matched":
            game = result["game"]
            keyboard = _move_keyboard(game["game_id"])
            msg = (
                f"✂️ <b>RPS Match vs {game['player_b']['name'] if user.id == game['player_a']['user_id'] else game['player_a']['name']}</b>\n\n"
                "Make your move — 30 seconds!\n"
                "Neither of you can see each other's choice yet."
            )
            await callback_query.answer("Match found!")
            game.setdefault("messages", {})[user.id] = callback_query.message.id
            await callback_query.edit_message_text(msg, reply_markup=keyboard)
            opponent_id = (
                game["player_b"]["user_id"]
                if user.id == game["player_a"]["user_id"]
                else game["player_a"]["user_id"]
            )
            opp_msg = (
                f"✂️ <b>RPS Match vs {user.first_name}</b>\n\n"
                "Make your move — 30 seconds!\n"
                "Neither of you can see each other's choice yet."
            )
            opp_keyboard = _move_keyboard(game["game_id"])
            try:
                sent = await client.send_message(opponent_id, opp_msg, reply_markup=opp_keyboard)
                game["messages"][opponent_id] = sent.id
            except Exception as exc:
                LOGGER(__name__).warning("Could not send game start to %s: %s", opponent_id, exc)
        else:
            await callback_query.answer("Joined queue!")
            await callback_query.edit_message_text(
                f"⏳ Finding an opponent… (position {result['position']})\n\n"
                "You'll be matched automatically when another player joins.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("❌ Leave queue", callback_data="rps_leave_queue")]]
                ),
            )

    @app.on_callback_query(filters.regex("^rps_invite$"))
    async def rps_invite_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "✂️ <b>RPS — Invite a Friend</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_rps_balance_keyboard("invite"),
        )

    @app.on_callback_query(filters.regex("^rps_invite:(etb|xcoin)$"))
    @leaderboard
    async def rps_invite_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await create_rps_invite(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        token = result["token"]
        bot_info = await client.get_me()
        invite_link = f"https://t.me/{bot_info.username}?start={token}"

        await callback_query.answer("Invite created!")
        await callback_query.edit_message_text(
            "🔗 <b>Friend Invite — RPS</b>\n\n"
            f"Share this link with your friend:\n{invite_link}\n\n"
            "Expires in 30 minutes.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "❌ Cancel invite",
                            callback_data=f"rps_cancel_invite:{token}",
                        )
                    ],
                    [InlineKeyboardButton("🔙 RPS menu", callback_data="rps_main")],
                ]
            ),
        )

    @app.on_callback_query(filters.regex("^rps_leave_queue$"))
    async def rps_leave_queue_callback(client, callback_query: CallbackQuery):
        user_id = callback_query.from_user.id
        result = await leave_rps_queue(user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Left queue. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ You left the queue. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 RPS menu", callback_data="rps_main")]]
            ),
        )

    @app.on_callback_query(filters.regex("^rps_cancel_invite:"))
    async def rps_cancel_invite_callback(client, callback_query: CallbackQuery):
        token = callback_query.data.split(":", 1)[1]
        user_id = callback_query.from_user.id
        result = await cancel_rps_invite(token, user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Invite cancelled. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ Invite cancelled. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 RPS menu", callback_data="rps_main")]]
            ),
        )

    @app.on_callback_query(filters.regex("^rps_move:"))
    async def rps_move_callback(client, callback_query: CallbackQuery):
        parts = callback_query.data.split(":")
        if len(parts) != 3:
            await callback_query.answer("Invalid move.", show_alert=True)
            return

        _, game_id, move = parts
        user_id = callback_query.from_user.id
        result = make_rps_move(game_id, user_id, move)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        game = result["game"]
        outcome = result["outcome"]

        if outcome == "waiting":
            move_label = f"{MOVE_EMOJI[move]} {move.capitalize()}"
            await callback_query.answer(f"✅ Locked in: {move_label}")
            await callback_query.edit_message_text(
                f"✅ Your choice: {move_label}\n\nWaiting for your opponent…"
            )
            return

        # Both players have picked — resolve
        winner_id = game.get("winner_user_id")
        loser_id = game.get("loser_user_id")

        player_a = game["player_a"]
        player_b = game["player_b"]
        move_a = game["move_a"]
        move_b = game["move_b"]

        await payout_rps_result(game_id)

        if outcome == "won":
            winner_move = move_a if player_a["user_id"] == winner_id else move_b
            loser_move = move_b if player_a["user_id"] == winner_id else move_a
            flavor = _result_flavor(winner_move, loser_move)

            mode = game["mode"]
            prize_label = (
                f"{RPS_WIN_PRIZE_RANDOM:.0f} ETB"
                if mode == "random"
                else f"{RPS_WIN_PRIZE_FRIEND:.0f} ETB"
            )

            winner_name = (
                player_a["name"] if player_a["user_id"] == winner_id else player_b["name"]
            )

            if user_id == winner_id:
                opponent_id = loser_id
                opponent_move = loser_move
                your_move = winner_move
                your_msg = (
                    f"{MOVE_EMOJI[your_move]} You played: {your_move.capitalize()}\n"
                    f"{MOVE_EMOJI[opponent_move]} Opponent played: {opponent_move.capitalize()}\n\n"
                    f"{flavor} — You win! 🏆\n+{prize_label}"
                )
                opp_msg = (
                    f"{MOVE_EMOJI[opponent_move]} You played: {opponent_move.capitalize()}\n"
                    f"{MOVE_EMOJI[your_move]} {winner_name} played: {your_move.capitalize()}\n\n"
                    f"{flavor} — you lose.\n"
                    f"Cashback: +{RPS_LOSS_CASHBACK:.2f} ETB added 🪙"
                )
                await callback_query.answer("🏆 You won!")
            else:
                opponent_id = winner_id
                opponent_move = winner_move
                your_move = loser_move
                your_msg = (
                    f"{MOVE_EMOJI[your_move]} You played: {your_move.capitalize()}\n"
                    f"{MOVE_EMOJI[opponent_move]} {winner_name} played: {opponent_move.capitalize()}\n\n"
                    f"{flavor} — you lose.\n"
                    f"Cashback: +{RPS_LOSS_CASHBACK:.2f} ETB added 🪙"
                )
                opp_msg = (
                    f"{MOVE_EMOJI[opponent_move]} You played: {opponent_move.capitalize()}\n"
                    f"{MOVE_EMOJI[your_move]} Opponent played: {your_move.capitalize()}\n\n"
                    f"{flavor} — You win! 🏆\n+{prize_label}"
                )
                await callback_query.answer("😔 You lost.")

            await callback_query.edit_message_text(f"✂️ <b>Game Over</b>\n\n{your_msg}")

            opp_msg_id = game.get("messages", {}).get(opponent_id)
            try:
                if opp_msg_id:
                    await client.edit_message_text(
                        opponent_id, opp_msg_id, f"✂️ <b>Game Over</b>\n\n{opp_msg}"
                    )
                else:
                    await client.send_message(
                        opponent_id, f"✂️ <b>Game Over</b>\n\n{opp_msg}"
                    )
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)

        elif outcome == "draw":
            your_move = move_a if player_a["user_id"] == user_id else move_b
            opponent_id = (
                player_b["user_id"] if player_a["user_id"] == user_id else player_a["user_id"]
            )
            draw_msg = (
                f"{MOVE_EMOJI[your_move]} You both played: {your_move.capitalize()}\n\n"
                f"It's a draw! 🤝\nDraw payout: {RPS_DRAW_PRIZE_ETB:.2f} ETB each"
            )
            await callback_query.answer("🤝 Draw!")
            await callback_query.edit_message_text(f"✂️ <b>Game Over</b>\n\n{draw_msg}")

            opp_msg_id = game.get("messages", {}).get(opponent_id)
            try:
                if opp_msg_id:
                    await client.edit_message_text(
                        opponent_id, opp_msg_id, f"✂️ <b>Game Over</b>\n\n{draw_msg}"
                    )
                else:
                    await client.send_message(
                        opponent_id, f"✂️ <b>Game Over</b>\n\n{draw_msg}"
                    )
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)

    async def handle_rps_invite_start(client, message, token: str):
        """Handle a deep-link /start with an rps_ invite token."""
        user = message.from_user
        result = await accept_rps_invite(token, user.id, user.first_name)

        if result["status"] == "failed":
            return await message.reply_text(
                f"❌ {result['reason']}",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("🎮 RPS menu", callback_data="rps_main")]]
                ),
            )

        game = result["game"]
        keyboard = _move_keyboard(game["game_id"])
        inviter_id = game["player_a"]["user_id"]
        inviter_name = game["player_a"]["name"]

        msg_friend = (
            f"✂️ <b>RPS Match vs {inviter_name}</b>\n\n"
            "Make your move — 30 seconds!\n"
            "Neither of you can see each other's choice yet."
        )
        msg_inviter = (
            f"✂️ <b>RPS Match vs {user.first_name}</b>\n\n"
            "Make your move — 30 seconds!\n"
            "Neither of you can see each other's choice yet."
        )

        game.setdefault("messages", {})

        try:
            sent_friend = await message.reply_text(msg_friend, reply_markup=keyboard)
            game["messages"][user.id] = sent_friend.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not send game start to %s: %s", user.id, exc)

        try:
            sent_inviter = await client.send_message(inviter_id, msg_inviter, reply_markup=keyboard)
            game["messages"][inviter_id] = sent_inviter.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not notify inviter %s: %s", inviter_id, exc)

    @app.on_message(filters.command(["rps", "rockpaperscissors"]) & filters.private)
    async def rps_command(client, message):
        """Handle /rps and /rockpaperscissors commands — show the RPS game menu."""
        from pyrogram.types import Message as _Message
        await message.reply_text(
            "✂️ <b>Rock-Paper-Scissors</b>\n\n"
            f"Entry fee: {RPS_ENTRY_FEE:.0f} ETB or {RPS_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            "Prize:\n"
            f"• 🎲 Random match — win <b>{RPS_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{RPS_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"• 👥 Friend invite — win <b>{RPS_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{RPS_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"• 🤝 Draw: <b>{RPS_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{RPS_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"• 😔 Loss cashback: <b>+{RPS_LOSS_CASHBACK:.2f} ETB</b> or <b>+{RPS_LOSS_CASHBACK_XCOIN:.1f} 🪙</b>\n\n"
            "How to play:\n"
            "• Both players pick simultaneously (30 sec)\n"
            "• Neither sees the other's choice until both have picked\n"
            "• If one player doesn't pick in 30s — forfeit (opponent wins)\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("👤 Random opponent", callback_data="rps_random")],
                    [InlineKeyboardButton("🔗 Invite a friend", callback_data="rps_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )
