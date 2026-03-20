"""Number Guess game plugin — queue-based matchmaking, invite, and payout logic."""
from __future__ import annotations

import asyncio
import random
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
        Message,
    )

    from XbirrBot import app
    from XbirrBot.utils.decorators.leaderboard import leaderboard
except (ImportError, ModuleNotFoundError):
    app = None
    leaderboard = None

# ---------------------------------------------------------------------------
# Game configuration
# ---------------------------------------------------------------------------

NG_ENTRY_FEE = 5.0
NG_XCOIN_ENTRY_FEE = 15.0  # 1 ETB = 3 XCoins → 5 ETB = 15 XCoins
NG_WIN_PRIZE_RANDOM = 8.0
NG_WIN_PRIZE_FRIEND = 9.0
NG_WIN_PRIZE_XCOIN = 10.0
NG_DRAW_PRIZE_ETB = 4.50
NG_DRAW_PRIZE_XCOIN = 5.0
NG_LOSS_CASHBACK = 0.50
NG_LOSS_CASHBACK_XCOIN = 1.5  # 0.50 ETB × 3 XCoins/ETB
NG_GUESS_TIMEOUT = 60      # seconds; enforced by asyncio timeout task
NG_INVITE_TIMEOUT = 1800   # 30 minutes; checked on accept
NG_RANGE_MIN = 1
NG_RANGE_MAX = 100

# ---------------------------------------------------------------------------
# In-memory state
# ---------------------------------------------------------------------------

NG_STATE: dict = {
    "queue": [],
    "games": {},
    "invites": {},
}

# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _determine_ng_winner(secret: int, guess_a: int, guess_b: int) -> str:
    """Return 'a' if player_a is closer, 'b' if player_b is closer, or 'draw'."""
    dist_a = abs(secret - guess_a)
    dist_b = abs(secret - guess_b)
    if dist_a < dist_b:
        return "a"
    if dist_b < dist_a:
        return "b"
    return "draw"


def _validate_guess(text: str) -> tuple[bool, int | None, str]:
    """
    Validate the user's text input as a guess.

    Returns (valid, value, error_message).
    """
    try:
        value = int(text.strip())
    except ValueError:
        return False, None, "⚠️ Please type a number between 1 and 100."
    if not (NG_RANGE_MIN <= value <= NG_RANGE_MAX):
        return False, None, f"⚠️ Must be between {NG_RANGE_MIN} and {NG_RANGE_MAX}."
    return True, value, ""


def _find_game_for_user(user_id: int, state: dict) -> tuple[str | None, dict | None]:
    """Return (game_id, game) for an active game where user hasn't guessed yet."""
    for game_id, game in state.get("games", {}).items():
        if game["status"] != "active":
            continue
        if game["player_a"]["user_id"] == user_id and game["guess_a"] is None:
            return game_id, game
        if game["player_b"]["user_id"] == user_id and game["guess_b"] is None:
            return game_id, game
    return None, None


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------


async def join_ng_queue(
    user_id: int,
    name: str,
    state: dict = NG_STATE,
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
        if float(profile.get("xcoin_balance", 0)) < NG_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-NG_XCOIN_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess entry fee (random)", NG_XCOIN_ENTRY_FEE, "XCoin", "completed"
        )
    else:
        if float(profile.get("etb_balance", 0)) < NG_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-NG_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess entry fee (random)", NG_ENTRY_FEE, "ETB", "completed"
        )

    queue.append({"user_id": user_id, "name": name, "timestamp": time.time(), "use_xcoin": use_xcoin})

    if len(queue) >= 2:
        game = _match_from_queue(state)
        return {"status": "matched", "game": game}

    return {"status": "queued", "position": len(queue)}


def _match_from_queue(state: dict) -> dict:
    queue = state["queue"]
    entry1 = queue.pop(0)
    entry2 = queue.pop(0)

    game_id = "ng_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_a": {"user_id": entry1["user_id"], "name": entry1["name"], "use_xcoin": entry1.get("use_xcoin", False)},
        "player_b": {"user_id": entry2["user_id"], "name": entry2["name"], "use_xcoin": entry2.get("use_xcoin", False)},
        "guess_a": None,
        "guess_b": None,
        "secret": None,
        "status": "active",
        "mode": "random",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state["games"][game_id] = game
    return game


async def leave_ng_queue(
    user_id: int,
    state: dict = NG_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    queue = state.setdefault("queue", [])
    entry = next((e for e in queue if e["user_id"] == user_id), None)
    if entry is None:
        return {"status": "failed", "reason": "You are not in the queue."}

    queue.remove(entry)
    if entry.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+NG_XCOIN_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess queue refund", NG_XCOIN_ENTRY_FEE, "XCoin", "completed"
        )
    else:
        await adjust_balance_fn(user_id, etb_delta=+NG_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess queue refund", NG_ENTRY_FEE, "ETB", "completed"
        )
    return {"status": "refunded"}


async def create_ng_invite(
    user_id: int,
    name: str,
    state: dict = NG_STATE,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    use_xcoin: bool = False,
) -> dict:
    profile = await get_profile_fn(user_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < NG_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(user_id, xcoin_delta=-NG_XCOIN_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess entry fee (invite)", NG_XCOIN_ENTRY_FEE, "XCoin", "completed"
        )
    else:
        if float(profile.get("etb_balance", 0)) < NG_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(user_id, etb_delta=-NG_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess entry fee (invite)", NG_ENTRY_FEE, "ETB", "completed"
        )

    token = "ng_" + secrets.token_hex(4)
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


async def accept_ng_invite(
    token: str,
    friend_id: int,
    friend_name: str,
    state: dict = NG_STATE,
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
    if invite["timestamp"] + NG_INVITE_TIMEOUT < now:
        invite["status"] = "expired"
        return {"status": "failed", "reason": "This invite link has expired."}

    if invite["status"] != "pending":
        return {"status": "failed", "reason": "This game invite is no longer active."}

    profile = await get_profile_fn(friend_id)
    if use_xcoin:
        if float(profile.get("xcoin_balance", 0)) < NG_XCOIN_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient XCoin balance."}
        await adjust_balance_fn(friend_id, xcoin_delta=-NG_XCOIN_ENTRY_FEE)
        await add_transaction_fn(
            friend_id, "Number Guess entry fee (invite)", NG_XCOIN_ENTRY_FEE, "XCoin", "completed"
        )
    else:
        if float(profile.get("etb_balance", 0)) < NG_ENTRY_FEE:
            return {"status": "failed", "reason": "Insufficient ETB balance."}
        await adjust_balance_fn(friend_id, etb_delta=-NG_ENTRY_FEE)
        await add_transaction_fn(
            friend_id, "Number Guess entry fee (invite)", NG_ENTRY_FEE, "ETB", "completed"
        )

    game_id = "ng_" + secrets.token_hex(4)
    game = {
        "game_id": game_id,
        "player_a": {"user_id": invite["inviter_id"], "name": invite["inviter_name"], "use_xcoin": invite.get("use_xcoin", False)},
        "player_b": {"user_id": friend_id, "name": friend_name, "use_xcoin": use_xcoin},
        "guess_a": None,
        "guess_b": None,
        "secret": None,
        "status": "active",
        "mode": "friend",
        "winner_user_id": None,
        "loser_user_id": None,
    }
    state.setdefault("games", {})[game_id] = game
    invite["status"] = "accepted"
    return {"status": "success", "game": game}


async def cancel_ng_invite(
    token: str,
    user_id: int,
    state: dict = NG_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    invites = state.setdefault("invites", {})
    invite = invites.get(token)

    if invite is None or invite["inviter_id"] != user_id or invite["status"] != "pending":
        return {"status": "failed", "reason": "Invite not found or cannot be cancelled."}

    invite["status"] = "cancelled"
    if invite.get("use_xcoin", False):
        await adjust_balance_fn(user_id, xcoin_delta=+NG_XCOIN_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess invite cancelled (refund)", NG_XCOIN_ENTRY_FEE, "XCoin", "completed"
        )
    else:
        await adjust_balance_fn(user_id, etb_delta=+NG_ENTRY_FEE)
        await add_transaction_fn(
            user_id, "Number Guess invite cancelled (refund)", NG_ENTRY_FEE, "ETB", "completed"
        )
    return {"status": "refunded"}


def submit_ng_guess(
    game_id: str,
    user_id: int,
    guess: int,
    state: dict = NG_STATE,
) -> dict:
    """Record a player's guess. Resolves the game when both players have guessed."""
    games = state.get("games", {})
    game = games.get(game_id)

    if game is None or game["status"] != "active":
        return {"status": "failed", "reason": "Game not found or already finished."}

    if game["player_a"]["user_id"] == user_id:
        player_key = "guess_a"
        opponent = game["player_b"]
    elif game["player_b"]["user_id"] == user_id:
        player_key = "guess_b"
        opponent = game["player_a"]
    else:
        return {"status": "failed", "reason": "You are not a player in this game."}

    if game[player_key] is not None:
        return {"status": "failed", "reason": "You have already submitted your guess."}

    game[player_key] = guess

    if game["guess_a"] is not None and game["guess_b"] is not None:
        return _resolve_ng_game(game)

    return {
        "status": "success",
        "outcome": "waiting",
        "game": game,
        "opponent_name": opponent["name"],
    }


def _resolve_ng_game(game: dict) -> dict:
    """Generate the secret number and determine the winner."""
    secret = random.randint(NG_RANGE_MIN, NG_RANGE_MAX)
    game["secret"] = secret

    guess_a = game["guess_a"]
    guess_b = game["guess_b"]
    winner_side = _determine_ng_winner(secret, guess_a, guess_b)

    if winner_side == "draw":
        game["status"] = "draw"
    else:
        game["status"] = "won"
        if winner_side == "a":
            game["winner_user_id"] = game["player_a"]["user_id"]
            game["loser_user_id"] = game["player_b"]["user_id"]
        else:
            game["winner_user_id"] = game["player_b"]["user_id"]
            game["loser_user_id"] = game["player_a"]["user_id"]

    return {"status": "success", "outcome": game["status"], "game": game}


async def payout_ng_result(
    game_id: str,
    state: dict = NG_STATE,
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
            await adjust_balance_fn(winner_id, xcoin_delta=NG_WIN_PRIZE_XCOIN)
            await add_transaction_fn(
                winner_id, "Number Guess win prize", NG_WIN_PRIZE_XCOIN, "XCOIN", "completed"
            )
            prize_label = f"{NG_WIN_PRIZE_XCOIN:.0f} XCoin"
            etb_won = 0.0
        else:
            prize_etb = NG_WIN_PRIZE_RANDOM if mode == "random" else NG_WIN_PRIZE_FRIEND
            await adjust_balance_fn(winner_id, etb_delta=prize_etb)
            await add_transaction_fn(
                winner_id, "Number Guess win prize", prize_etb, "ETB", "completed"
            )
            prize_label = f"{prize_etb:.2f} ETB"
            etb_won = prize_etb

        if loser_used_xcoin:
            await adjust_balance_fn(loser_id, xcoin_delta=NG_LOSS_CASHBACK_XCOIN)
            await add_transaction_fn(
                loser_id, "Number Guess loss cashback", NG_LOSS_CASHBACK_XCOIN, "XCOIN", "completed"
            )
            cashback_label = f"{NG_LOSS_CASHBACK_XCOIN:.1f} XCoin"
        else:
            await adjust_balance_fn(loser_id, etb_delta=NG_LOSS_CASHBACK)
            await add_transaction_fn(
                loser_id, "Number Guess loss cashback", NG_LOSS_CASHBACK, "ETB", "completed"
            )
            cashback_label = f"{NG_LOSS_CASHBACK:.2f} ETB"

        if add_leaderboard_fn:
            winner_etb_spent = 0.0 if winner_used_xcoin else NG_ENTRY_FEE
            loser_etb_spent = 0.0 if loser_used_xcoin else NG_ENTRY_FEE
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
                await adjust_balance_fn(pid, xcoin_delta=NG_DRAW_PRIZE_XCOIN)
                await add_transaction_fn(
                    pid, "Number Guess draw prize", NG_DRAW_PRIZE_XCOIN, "XCOIN", "completed"
                )
                prize_label = f"{NG_DRAW_PRIZE_XCOIN:.0f} XCoin"
            else:
                await adjust_balance_fn(pid, etb_delta=NG_DRAW_PRIZE_ETB)
                await add_transaction_fn(
                    pid, "Number Guess draw prize", NG_DRAW_PRIZE_ETB, "ETB", "completed"
                )
                prize_label = f"{NG_DRAW_PRIZE_ETB:.2f} ETB"
            if add_leaderboard_fn:
                pid_used_xcoin = player.get("use_xcoin", False)
                await add_leaderboard_fn(
                    pid, etb_won=0.0, games_played=1, draws=1,
                    etb_spent=0.0 if pid_used_xcoin else NG_ENTRY_FEE,
                )
            if notify_user_fn:
                await notify_user_fn(pid, f"🤝 It's a draw! You get {prize_label}.")

    return {"status": "paid", "outcome": game["status"]}


async def forfeit_ng_game(
    game_id: str,
    timed_out_user_id: int,
    state: dict = NG_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
    add_leaderboard_fn=add_weekly_activity,
) -> dict:
    """One player timed out — the other wins by forfeit."""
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
        prize = NG_WIN_PRIZE_XCOIN
        currency = "XCOIN"
        await adjust_balance_fn(winner["user_id"], xcoin_delta=prize)
        prize_label = f"{prize:.0f} XCoin"
        etb_won = 0.0
    else:
        prize = NG_WIN_PRIZE_RANDOM if mode == "random" else NG_WIN_PRIZE_FRIEND
        currency = "ETB"
        await adjust_balance_fn(winner["user_id"], etb_delta=prize)
        prize_label = f"{prize:.2f} ETB"
        etb_won = prize

    await add_transaction_fn(
        winner["user_id"], "Number Guess win prize (forfeit)", prize, currency, "completed"
    )

    if loser_used_xcoin:
        await adjust_balance_fn(loser["user_id"], xcoin_delta=NG_LOSS_CASHBACK_XCOIN)
        await add_transaction_fn(
            loser["user_id"], "Number Guess loss cashback (forfeit)", NG_LOSS_CASHBACK_XCOIN, "XCOIN", "completed"
        )
        cashback_label = f"{NG_LOSS_CASHBACK_XCOIN:.1f} XCoin"
    else:
        await adjust_balance_fn(loser["user_id"], etb_delta=NG_LOSS_CASHBACK)
        await add_transaction_fn(
            loser["user_id"], "Number Guess loss cashback (forfeit)", NG_LOSS_CASHBACK, "ETB", "completed"
        )
        cashback_label = f"{NG_LOSS_CASHBACK:.2f} ETB"

    if add_leaderboard_fn:
        winner_etb_spent = 0.0 if winner_used_xcoin else NG_ENTRY_FEE
        loser_etb_spent = 0.0 if loser_used_xcoin else NG_ENTRY_FEE
        await add_leaderboard_fn(winner["user_id"], etb_won=etb_won, games_played=1, wins=1, etb_spent=winner_etb_spent)
        await add_leaderboard_fn(loser["user_id"], etb_won=0.0, games_played=1, losses=1, etb_spent=loser_etb_spent)

    if notify_user_fn:
        await notify_user_fn(winner["user_id"], f"🏆 Your opponent timed out. You win {prize_label}!")
        await notify_user_fn(loser["user_id"], f"⏰ You ran out of time. {cashback_label} cashback added.")

    return {"status": "paid", "outcome": "forfeit"}


async def double_forfeit_ng_game(
    game_id: str,
    state: dict = NG_STATE,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    notify_user_fn=None,
) -> dict:
    """Both players timed out without guessing — full refund in their payment currency."""
    game = state.get("games", {}).get(game_id)
    if game is None:
        return {"status": "failed", "reason": "Game not found."}

    game["status"] = "cancelled"

    for player_key in ("player_a", "player_b"):
        player = game[player_key]
        pid = player["user_id"]
        if player.get("use_xcoin", False):
            await adjust_balance_fn(pid, xcoin_delta=NG_XCOIN_ENTRY_FEE)
            await add_transaction_fn(pid, "Number Guess refund (both timed out)", NG_XCOIN_ENTRY_FEE, "XCoin", "completed")
            if notify_user_fn:
                await notify_user_fn(pid, f"⏱ Both players ran out of time. Full refund: {NG_XCOIN_ENTRY_FEE:.0f} 🪙.")
        else:
            await adjust_balance_fn(pid, etb_delta=NG_ENTRY_FEE)
            await add_transaction_fn(pid, "Number Guess refund (both timed out)", NG_ENTRY_FEE, "ETB", "completed")
            if notify_user_fn:
                await notify_user_fn(pid, f"⏱ Both players ran out of time. Full refund: {NG_ENTRY_FEE:.0f} ETB.")

    return {"status": "refunded", "outcome": "cancelled"}


# ---------------------------------------------------------------------------
# Pyrogram handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_callback_query(filters.regex("^numguess_main$"))
    async def ng_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "🔢 <b>Number Guess (1–100)</b>\n\n"
            f"Entry fee: {NG_ENTRY_FEE:.0f} ETB or {NG_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            "Rules:\n"
            "• Both players guess a number 1–100 simultaneously\n"
            "• Closest to the secret number wins\n"
            "• Neither player sees the other's guess until revealed\n"
            f"• {NG_GUESS_TIMEOUT} seconds to guess\n\n"
            "Prize:\n"
            f"🎲 <b>Random match</b> — win <b>{NG_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{NG_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"👥 <b>Friend invite</b> — win <b>{NG_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{NG_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"🤝 Draw — <b>{NG_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{NG_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"😔 Loss — <b>{NG_LOSS_CASHBACK:.2f} ETB</b> or <b>{NG_LOSS_CASHBACK_XCOIN:.1f} 🪙</b> cashback\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("👤 Random opponent", callback_data="ng_random")],
                    [InlineKeyboardButton("🔗 Invite a friend", callback_data="ng_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )

    def _ng_balance_keyboard(action: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"💵 ETB Balance ({NG_ENTRY_FEE:.0f} ETB)",
                        callback_data=f"ng_{action}:etb",
                    )
                ],
                [
                    InlineKeyboardButton(
                        f"🪙 XCoin Balance ({NG_XCOIN_ENTRY_FEE:.0f} 🪙)",
                        callback_data=f"ng_{action}:xcoin",
                    )
                ],
                [InlineKeyboardButton("🔙 Back", callback_data="numguess_main")],
            ]
        )

    @app.on_callback_query(filters.regex("^ng_random$"))
    async def ng_random_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "🔢 <b>Number Guess — Random Opponent</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_ng_balance_keyboard("random"),
        )

    @app.on_callback_query(filters.regex("^ng_random:(etb|xcoin)$"))
    @leaderboard
    async def ng_random_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await join_ng_queue(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        if result["status"] == "matched":
            game = result["game"]
            game_id = game["game_id"]
            opponent_id = (
                game["player_b"]["user_id"]
                if user.id == game["player_a"]["user_id"]
                else game["player_a"]["user_id"]
            )
            opponent_name = (
                game["player_b"]["name"]
                if user.id == game["player_a"]["user_id"]
                else game["player_a"]["name"]
            )

            your_msg = (
                f"🔢 <b>Number Guess vs {opponent_name}</b>\n\n"
                f"Type a number between {NG_RANGE_MIN} and {NG_RANGE_MAX}.\n"
                "Closest to the secret number wins!\n"
                f"You have {NG_GUESS_TIMEOUT} seconds — opponent can't see your guess."
            )
            opp_name = user.first_name
            opp_msg = (
                f"🔢 <b>Number Guess vs {opp_name}</b>\n\n"
                f"Type a number between {NG_RANGE_MIN} and {NG_RANGE_MAX}.\n"
                "Closest to the secret number wins!\n"
                f"You have {NG_GUESS_TIMEOUT} seconds — opponent can't see your guess."
            )

            game.setdefault("messages", {})
            await callback_query.answer("Match found!")
            game["messages"][user.id] = callback_query.message.id
            await callback_query.edit_message_text(your_msg)

            try:
                sent_opp = await client.send_message(opponent_id, opp_msg)
                game["messages"][opponent_id] = sent_opp.id
            except Exception as exc:
                LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)
            game["timeout_task"] = asyncio.create_task(_ng_timeout_task(client, game_id))
            return
        await callback_query.answer("Added to queue!")
        await callback_query.edit_message_text(
            f"⏳ Looking for an opponent…\n\nPosition in queue: {result['position']}",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("❌ Leave queue", callback_data="ng_leave_queue")]]
            ),
        )

    @app.on_callback_query(filters.regex("^ng_invite$"))
    async def ng_invite_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "🔢 <b>Number Guess — Invite a Friend</b>\n\n"
            "Choose which balance to use for the entry fee:",
            reply_markup=_ng_balance_keyboard("invite"),
        )

    @app.on_callback_query(filters.regex("^ng_invite:(etb|xcoin)$"))
    @leaderboard
    async def ng_invite_pay_callback(client, callback_query: CallbackQuery):
        use_xcoin = callback_query.data.endswith(":xcoin")
        user = callback_query.from_user
        result = await create_ng_invite(user.id, user.first_name, use_xcoin=use_xcoin)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        token = result["token"]
        bot_username = (await client.get_me()).username
        invite_link = f"https://t.me/{bot_username}?start={token}"

        await callback_query.answer("Invite link created!")
        await callback_query.edit_message_text(
            f"🔗 <b>Invite a friend</b>\n\n"
            f"Share this link with your friend:\n{invite_link}\n\n"
            "<i>Entry fee has been reserved. "
            "Refunded if invite is cancelled.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "❌ Cancel invite",
                            callback_data=f"ng_cancel_invite:{token}",
                        )
                    ],
                    [InlineKeyboardButton("🔙 Number Guess", callback_data="numguess_main")],
                ]
            ),
        )

    @app.on_callback_query(filters.regex("^ng_leave_queue$"))
    async def ng_leave_queue_callback(client, callback_query: CallbackQuery):
        user_id = callback_query.from_user.id
        result = await leave_ng_queue(user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Left queue. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ You left the queue. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Number Guess", callback_data="numguess_main")]]
            ),
        )

    @app.on_callback_query(filters.regex("^ng_cancel_invite:"))
    async def ng_cancel_invite_callback(client, callback_query: CallbackQuery):
        token = callback_query.data.split(":", 1)[1]
        user_id = callback_query.from_user.id
        result = await cancel_ng_invite(token, user_id)

        if result["status"] == "failed":
            await callback_query.answer(result["reason"], show_alert=True)
            return

        await callback_query.answer("Invite cancelled. Entry fee refunded.")
        await callback_query.edit_message_text(
            "✅ Invite cancelled. Your entry fee has been refunded.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Number Guess", callback_data="numguess_main")]]
            ),
        )

    @app.on_message(filters.private & filters.text & ~filters.regex(r"^/"), group=4)
    async def ng_guess_text_handler(client, message: Message):
        """Handle text messages from players who are in an active Number Guess game."""
        user_id = message.from_user.id
        game_id, game = _find_game_for_user(user_id, NG_STATE)

        if game is None:
            return

        valid, value, error_msg = _validate_guess(message.text)
        if not valid:
            await message.reply_text(error_msg)
            return

        result = submit_ng_guess(game_id, user_id, value)

        if result["status"] == "failed":
            await message.reply_text(f"⚠️ {result['reason']}")
            return

        outcome = result["outcome"]

        if outcome == "waiting":
            opponent_name = result["opponent_name"]
            await message.reply_text(
                f"✅ Your guess: <b>{value}</b> — locked in.\n"
                f"Waiting for {opponent_name}…"
            )
            return

        # Both guessed — game resolved; cancel the timeout task
        game = result["game"]
        timeout_task = game.pop("timeout_task", None)
        if timeout_task is not None:
            timeout_task.cancel()
        secret = game["secret"]
        guess_a = game["guess_a"]
        guess_b = game["guess_b"]
        player_a = game["player_a"]
        player_b = game["player_b"]

        await payout_ng_result(game_id)

        dist_a = abs(secret - guess_a)
        dist_b = abs(secret - guess_b)

        # Build result messages for both players
        def _build_win_msg(your_guess, your_dist, opp_name, opp_guess, opp_dist, prize_label):
            closer_marker = "← Closer!" if your_dist < opp_dist else ""
            opp_closer_marker = "← Closer" if opp_dist < your_dist else ""
            return (
                f"🔢 <b>Results!</b>\n\n"
                f"Secret number: <b>{secret}</b>\n"
                f"Your guess:    <b>{your_guess}</b>  (difference: {your_dist})  {closer_marker}\n"
                f"{opp_name}:    <b>{opp_guess}</b>  (difference: {opp_dist})  {opp_closer_marker}\n\n"
                f"You were closer — You win! 🏆\n+{prize_label}"
            )

        def _build_loss_msg(your_guess, your_dist, opp_name, opp_guess, opp_dist):
            return (
                f"🔢 <b>Results!</b>\n\n"
                f"Secret number: <b>{secret}</b>\n"
                f"Your guess:    <b>{your_guess}</b>  (difference: {your_dist})\n"
                f"{opp_name}:    <b>{opp_guess}</b>  (difference: {opp_dist})  ← Closer\n\n"
                f"{opp_name} was closer — you lose.\n"
                f"Cashback: +{NG_LOSS_CASHBACK:.2f} ETB added 🪙"
            )

        def _build_draw_msg(your_guess, opp_name, opp_guess, dist, same_guess=False):
            if same_guess:
                return (
                    f"🔢 <b>Results!</b>\n\n"
                    f"Secret number: <b>{secret}</b>\n"
                    f"You both guessed: <b>{your_guess}</b>\n\n"
                    f"Same guess — It's a draw! 🤝\n"
                    f"Draw payout: {NG_DRAW_PRIZE_ETB:.2f} ETB each"
                )
            return (
                f"🔢 <b>Results!</b>\n\n"
                f"Secret number: <b>{secret}</b>\n"
                f"Your guess:    <b>{your_guess}</b>  (difference: {dist})\n"
                f"{opp_name}:    <b>{opp_guess}</b>  (difference: {dist})\n\n"
                f"Equal distance — It's a draw! 🤝\n"
                f"Draw payout: {NG_DRAW_PRIZE_ETB:.2f} ETB each"
            )

        mode = game["mode"]
        prize_label = (
            f"{NG_WIN_PRIZE_RANDOM:.0f} ETB"
            if mode == "random"
            else f"{NG_WIN_PRIZE_FRIEND:.0f} ETB"
        )

        if outcome == "won":
            winner_id = game["winner_user_id"]
            loser_id = game["loser_user_id"]

            if player_a["user_id"] == winner_id:
                winner_guess, winner_dist = guess_a, dist_a
                loser_guess, loser_dist = guess_b, dist_b
                winner_name = player_a["name"]
                loser_name = player_b["name"]
            else:
                winner_guess, winner_dist = guess_b, dist_b
                loser_guess, loser_dist = guess_a, dist_a
                winner_name = player_b["name"]
                loser_name = player_a["name"]

            if user_id == winner_id:
                your_msg = _build_win_msg(
                    winner_guess, winner_dist, loser_name, loser_guess, loser_dist, prize_label
                )
                opp_msg = _build_loss_msg(
                    loser_guess, loser_dist, winner_name, winner_guess, winner_dist
                )
                opponent_id = loser_id
            else:
                your_msg = _build_loss_msg(
                    loser_guess, loser_dist, winner_name, winner_guess, winner_dist
                )
                opp_msg = _build_win_msg(
                    winner_guess, winner_dist, loser_name, loser_guess, loser_dist, prize_label
                )
                opponent_id = winner_id

        else:  # draw
            same_guess = guess_a == guess_b
            if user_id == player_a["user_id"]:
                your_guess, opp_guess = guess_a, guess_b
                opp_name = player_b["name"]
                opponent_id = player_b["user_id"]
            else:
                your_guess, opp_guess = guess_b, guess_a
                opp_name = player_a["name"]
                opponent_id = player_a["user_id"]

            # In a draw the distances are equal; use dist_a for both messages
            draw_dist = dist_a
            your_msg = _build_draw_msg(your_guess, opp_name, opp_guess, draw_dist, same_guess)
            opp_msg = _build_draw_msg(opp_guess, message.from_user.first_name, your_guess, draw_dist, same_guess)

        await message.reply_text(your_msg)

        opp_msg_id = game.get("messages", {}).get(opponent_id)
        try:
            if opp_msg_id:
                await client.edit_message_text(opponent_id, opp_msg_id, opp_msg)
            else:
                await client.send_message(opponent_id, opp_msg)
        except Exception as exc:
            LOGGER(__name__).warning("Could not notify opponent %s: %s", opponent_id, exc)

    async def _ng_timeout_task(client, game_id: str) -> None:
        """Wait NG_GUESS_TIMEOUT seconds, then forfeit any player who hasn't guessed."""
        await asyncio.sleep(NG_GUESS_TIMEOUT)

        game = NG_STATE.get("games", {}).get(game_id)
        if game is None or game["status"] != "active":
            return

        a_guessed = game["guess_a"] is not None
        b_guessed = game["guess_b"] is not None

        if a_guessed and b_guessed:
            return

        async def _notify(user_id: int, msg: str) -> None:
            try:
                await client.send_message(user_id, msg)
            except Exception as exc:
                LOGGER(__name__).warning("Timeout notify failed for %s: %s", user_id, exc)

        if not a_guessed and not b_guessed:
            await double_forfeit_ng_game(game_id, notify_user_fn=_notify)
        elif not a_guessed:
            await forfeit_ng_game(
                game_id,
                timed_out_user_id=game["player_a"]["user_id"],
                notify_user_fn=_notify,
            )
        else:
            await forfeit_ng_game(
                game_id,
                timed_out_user_id=game["player_b"]["user_id"],
                notify_user_fn=_notify,
            )

    async def handle_ng_invite_start(client, message: Message, token: str):
        """Handle a deep-link /start with an ng_ invite token."""
        user = message.from_user
        result = await accept_ng_invite(token, user.id, user.first_name)

        if result["status"] == "failed":
            return await message.reply_text(
                f"❌ {result['reason']}",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("🎮 Number Guess", callback_data="numguess_main")]]
                ),
            )

        game = result["game"]
        game_id = game["game_id"]
        inviter_id = game["player_a"]["user_id"]
        inviter_name = game["player_a"]["name"]

        msg_friend = (
            f"🔢 <b>Number Guess vs {inviter_name}</b>\n\n"
            f"Type a number between {NG_RANGE_MIN} and {NG_RANGE_MAX}.\n"
            "Closest to the secret number wins!\n"
            f"You have {NG_GUESS_TIMEOUT} seconds — opponent can't see your guess."
        )
        msg_inviter = (
            f"🔢 <b>Number Guess vs {user.first_name}</b>\n\n"
            f"Type a number between {NG_RANGE_MIN} and {NG_RANGE_MAX}.\n"
            "Closest to the secret number wins!\n"
            f"You have {NG_GUESS_TIMEOUT} seconds — opponent can't see your guess."
        )

        game.setdefault("messages", {})

        try:
            sent_friend = await message.reply_text(msg_friend)
            game["messages"][user.id] = sent_friend.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not send game start to %s: %s", user.id, exc)

        try:
            sent_inviter = await client.send_message(inviter_id, msg_inviter)
            game["messages"][inviter_id] = sent_inviter.id
        except Exception as exc:
            LOGGER(__name__).warning("Could not notify inviter %s: %s", inviter_id, exc)

        game["timeout_task"] = asyncio.create_task(_ng_timeout_task(client, game_id))

    @app.on_message(filters.command(["ng", "numberguess"]) & filters.private)
    async def ng_command(client, message):
        """Handle /ng and /numberguess commands — show the Number Guess game menu."""
        await message.reply_text(
            "🔢 <b>Number Guess (1–100)</b>\n\n"
            f"Entry fee: {NG_ENTRY_FEE:.0f} ETB or {NG_XCOIN_ENTRY_FEE:.0f} 🪙\n\n"
            "Rules:\n"
            "• Both players guess a number 1–100 simultaneously\n"
            "• Closest to the secret number wins\n"
            "• Neither player sees the other's guess until revealed\n"
            f"• {NG_GUESS_TIMEOUT} seconds to guess\n\n"
            "Prize:\n"
            f"🎲 <b>Random match</b> — win <b>{NG_WIN_PRIZE_RANDOM:.0f} ETB</b> "
            f"or <b>{NG_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"👥 <b>Friend invite</b> — win <b>{NG_WIN_PRIZE_FRIEND:.0f} ETB</b> "
            f"or <b>{NG_WIN_PRIZE_XCOIN:.0f} XCoin 🪙</b>\n"
            f"🤝 Draw — <b>{NG_DRAW_PRIZE_ETB:.2f} ETB</b> or <b>{NG_DRAW_PRIZE_XCOIN:.0f} 🪙</b> each\n"
            f"😔 Loss — <b>{NG_LOSS_CASHBACK:.2f} ETB</b> or <b>{NG_LOSS_CASHBACK_XCOIN:.1f} 🪙</b> cashback\n\n"
            "<i>💡 Payout currency matches your entry fee currency.</i>",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("👤 Random opponent", callback_data="ng_random")],
                    [InlineKeyboardButton("🔗 Invite a friend", callback_data="ng_invite")],
                    [
                        InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                        InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
                    ],
                ]
            ),
        )
