import asyncio
import logging as _stdlib_logging
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType


RPS_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "games"
    / "rps.py"
)


def _load_rps_module():
    async def _noop(*args, **kwargs):
        return {}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.get_user_profile = _noop
    fake_db.add_weekly_activity = _noop
    sys.modules["XbirrBot.utils.database"] = fake_db

    # Provide XbirrBot.logging so LOGGER can be imported outside try/except
    sys.modules.setdefault("XbirrBot", ModuleType("XbirrBot"))
    fake_xbirrbot_logging = ModuleType("XbirrBot.logging")
    fake_xbirrbot_logging.LOGGER = lambda name: _stdlib_logging.getLogger(name)
    sys.modules["XbirrBot.logging"] = fake_xbirrbot_logging

    spec = spec_from_file_location("rps_module_for_tests", RPS_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fresh_state():
    return {"queue": [], "games": {}, "invites": {}}


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------


def test_determine_winner_draw():
    rps = _load_rps_module()
    assert rps._determine_winner("rock", "rock") == "draw"
    assert rps._determine_winner("paper", "paper") == "draw"
    assert rps._determine_winner("scissors", "scissors") == "draw"


def test_determine_winner_a_wins():
    rps = _load_rps_module()
    assert rps._determine_winner("rock", "scissors") == "a"
    assert rps._determine_winner("scissors", "paper") == "a"
    assert rps._determine_winner("paper", "rock") == "a"


def test_determine_winner_b_wins():
    rps = _load_rps_module()
    assert rps._determine_winner("scissors", "rock") == "b"
    assert rps._determine_winner("paper", "scissors") == "b"
    assert rps._determine_winner("rock", "paper") == "b"


def test_result_flavor_rock_scissors():
    rps = _load_rps_module()
    assert rps._result_flavor("rock", "scissors") == "Rock crushes Scissors"


def test_result_flavor_scissors_paper():
    rps = _load_rps_module()
    assert rps._result_flavor("scissors", "paper") == "Scissors cuts Paper"


def test_result_flavor_paper_rock():
    rps = _load_rps_module()
    assert rps._result_flavor("paper", "rock") == "Paper covers Rock"


# ---------------------------------------------------------------------------
# Queue tests
# ---------------------------------------------------------------------------


def test_join_queue_insufficient_balance():
    rps = _load_rps_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 0.0}

    result = asyncio.run(
        rps.join_rps_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result == {"status": "failed", "reason": "Insufficient ETB balance."}
    assert state["queue"] == []


def test_join_queue_adds_entry_and_deducts_fee():
    rps = _load_rps_module()
    state = _fresh_state()
    adjustments = []
    transactions = []

    async def get_profile(user_id):
        return {"etb_balance": 10.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        rps.join_rps_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "queued"
    assert result["position"] == 1
    assert adjustments == [(1, -5.0)]
    assert transactions[0] == (1, "RPS entry fee (random)", 5.0, "ETB", "completed")
    assert len(state["queue"]) == 1


def test_join_queue_already_in_queue():
    rps = _load_rps_module()
    state = _fresh_state()
    state["queue"].append({"user_id": 1, "name": "Alice", "timestamp": time.time()})

    async def get_profile(user_id):
        return {"etb_balance": 50.0}

    result = asyncio.run(
        rps.join_rps_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "already in the queue" in result["reason"]


def test_join_queue_matched_when_two_players():
    rps = _load_rps_module()
    state = _fresh_state()
    state["queue"].append({"user_id": 1, "name": "Alice", "timestamp": time.time()})

    async def get_profile(user_id):
        return {"etb_balance": 50.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        pass

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.join_rps_queue(
            user_id=2,
            name="Bob",
            state=state,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "matched"
    game = result["game"]
    assert "game_id" in game
    assert game["status"] == "active"
    assert game["mode"] == "random"
    assert game["move_a"] is None
    assert game["move_b"] is None
    assert state["queue"] == []
    assert game["game_id"] in state["games"]


def test_leave_queue_refunds():
    rps = _load_rps_module()
    state = _fresh_state()
    state["queue"].append({"user_id": 7, "name": "Carol", "timestamp": time.time()})
    refunds = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        refunds.append((user_id, etb_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        rps.leave_rps_queue(
            user_id=7,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "refunded"}
    assert refunds == [(7, 5.0)]
    assert transactions[0][1] == "RPS queue refund"
    assert state["queue"] == []


def test_leave_queue_not_in_queue():
    rps = _load_rps_module()
    state = _fresh_state()

    async def adjust(*a, **k):
        pass

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.leave_rps_queue(
            user_id=99,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "failed"
    assert "not in the queue" in result["reason"]


# ---------------------------------------------------------------------------
# Invite tests
# ---------------------------------------------------------------------------


def test_create_invite_insufficient_balance():
    rps = _load_rps_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 2.0}

    result = asyncio.run(
        rps.create_rps_invite(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"


def test_create_invite_success():
    rps = _load_rps_module()
    state = _fresh_state()
    deductions = []

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        deductions.append((user_id, etb_delta))

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.create_rps_invite(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    token = result["token"]
    assert token.startswith("rps_")
    assert token in state["invites"]
    assert state["invites"][token]["inviter_id"] == 1
    assert deductions == [(1, -5.0)]


def test_accept_invite_success():
    rps = _load_rps_module()
    state = _fresh_state()
    state["invites"]["rps_abc12345"] = {
        "token": "rps_abc12345",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time(),
        "status": "pending",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        pass

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.accept_rps_invite(
            token="rps_abc12345",
            friend_id=20,
            friend_name="Bob",
            state=state,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    game = result["game"]
    assert game["mode"] == "friend"
    assert game["status"] == "active"
    assert game["move_a"] is None
    assert game["move_b"] is None
    assert state["invites"]["rps_abc12345"]["status"] == "accepted"


def test_accept_invite_expired():
    rps = _load_rps_module()
    state = _fresh_state()
    state["invites"]["rps_expired"] = {
        "token": "rps_expired",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time() - (rps.RPS_INVITE_TIMEOUT + 1),
        "status": "pending",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        rps.accept_rps_invite(
            token="rps_expired",
            friend_id=20,
            friend_name="Bob",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "expired" in result["reason"]


def test_accept_invite_cancelled():
    rps = _load_rps_module()
    state = _fresh_state()
    state["invites"]["rps_cancelled"] = {
        "token": "rps_cancelled",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time(),
        "status": "cancelled",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        rps.accept_rps_invite(
            token="rps_cancelled",
            friend_id=20,
            friend_name="Bob",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "no longer active" in result["reason"]


def test_accept_own_invite_rejected():
    rps = _load_rps_module()
    state = _fresh_state()
    state["invites"]["rps_self"] = {
        "token": "rps_self",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time(),
        "status": "pending",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        rps.accept_rps_invite(
            token="rps_self",
            friend_id=10,
            friend_name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "own invite" in result["reason"]


def test_cancel_invite_refunds_inviter():
    rps = _load_rps_module()
    state = _fresh_state()
    state["invites"]["rps_tok1"] = {
        "token": "rps_tok1",
        "inviter_id": 5,
        "inviter_name": "Dave",
        "timestamp": time.time(),
        "status": "pending",
    }
    refunds = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        refunds.append((user_id, etb_delta))

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.cancel_rps_invite(
            token="rps_tok1",
            user_id=5,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "refunded"}
    assert refunds == [(5, 5.0)]
    assert state["invites"]["rps_tok1"]["status"] == "cancelled"


# ---------------------------------------------------------------------------
# Move logic tests
# ---------------------------------------------------------------------------


def _make_active_game(rps, game_id="rps_test1", mode="random"):
    return {
        "game_id": game_id,
        "player_a": {"user_id": 100, "name": "Alice", "use_xcoin": False},
        "player_b": {"user_id": 200, "name": "Bob", "use_xcoin": False},
        "move_a": None,
        "move_b": None,
        "status": "active",
        "mode": mode,
        "winner_user_id": None,
        "loser_user_id": None,
    }


def test_make_move_invalid_move():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 100, "spock", state=state)
    assert result["status"] == "failed"
    assert "Invalid move" in result["reason"]


def test_make_move_not_a_player():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 999, "rock", state=state)
    assert result["status"] == "failed"
    assert "not a player" in result["reason"]


def test_make_move_first_player_waits():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 100, "rock", state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "waiting"
    assert game["move_a"] == "rock"
    assert game["move_b"] is None
    assert game["status"] == "active"


def test_make_move_duplicate_move_rejected():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["move_a"] = "rock"
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 100, "paper", state=state)
    assert result["status"] == "failed"
    assert "already made" in result["reason"]


def test_make_move_win_condition():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["move_a"] = "rock"  # player_a picks rock first
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 200, "scissors", state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "won"
    assert game["status"] == "won"
    assert game["winner_user_id"] == 100   # rock beats scissors
    assert game["loser_user_id"] == 200


def test_make_move_draw_condition():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["move_a"] = "paper"
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 200, "paper", state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "draw"
    assert game["status"] == "draw"


def test_make_move_b_wins():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["move_a"] = "rock"
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 200, "paper", state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "won"
    assert game["winner_user_id"] == 200   # paper beats rock
    assert game["loser_user_id"] == 100


def test_make_move_on_finished_game():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["status"] = "won"
    state["games"]["rps_test1"] = game

    result = rps.make_rps_move("rps_test1", 100, "rock", state=state)
    assert result["status"] == "failed"
    assert "already finished" in result["reason"]


# ---------------------------------------------------------------------------
# Payout tests
# ---------------------------------------------------------------------------


def test_payout_win_random_credits_winner_and_cashback():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    state["games"]["rps_test1"] = game
    adjustments = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        rps.payout_rps_result(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "won"}
    assert (100, 8.0, 0) in adjustments   # winner gets 8 ETB (random)
    assert (200, 0.5, 0) in adjustments   # loser gets 0.50 cashback


def test_payout_win_friend_etb():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps, mode="friend")
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    state["games"]["rps_test1"] = game
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*a, **k):
        pass

    asyncio.run(
        rps.payout_rps_result(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert (100, 9.0, 0) in adjustments   # winner gets 9 ETB (friend)
    assert (200, 0.5, 0) in adjustments


def test_payout_win_friend_xcoin():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps, mode="friend")
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    # Winner paid with XCoin
    game["player_a"]["use_xcoin"] = True
    state["games"]["rps_test1"] = game
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*a, **k):
        pass

    asyncio.run(
        rps.payout_rps_result(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert (100, 0, 10.0) in adjustments  # winner gets 10 XCoin
    assert (200, 0.5, 0) in adjustments   # loser (ETB payer) gets ETB cashback


def test_payout_draw_etb():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["status"] = "draw"
    state["games"]["rps_test1"] = game
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        rps.payout_rps_result(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "draw"}
    assert (100, 4.5, 0) in adjustments
    assert (200, 4.5, 0) in adjustments


def test_payout_notifies_players():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    state["games"]["rps_test1"] = game
    notifications = []

    async def adjust(*a, **k):
        pass

    async def add_tx(*a, **k):
        pass

    async def notify(user_id, text):
        notifications.append((user_id, text))

    asyncio.run(
        rps.payout_rps_result(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            notify_user_fn=notify,
        )
    )
    assert any("won" in text.lower() for uid, text in notifications if uid == 100)
    assert any("cashback" in text.lower() for uid, text in notifications if uid == 200)


# ---------------------------------------------------------------------------
# Forfeit tests
# ---------------------------------------------------------------------------


def test_forfeit_pays_winner_and_cashback_to_loser():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    state["games"]["rps_test1"] = game
    adjustments = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        rps.forfeit_rps_game(
            "rps_test1",
            timed_out_user_id=100,  # player_a forfeits
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert game["status"] == "forfeit"
    assert game["winner_user_id"] == 200
    assert game["loser_user_id"] == 100
    # Winner (player_b, user 200) gets 8 ETB for random mode
    assert (200, 8.0) in adjustments
    # Loser (player_a, user 100) gets cashback
    assert (100, 0.5) in adjustments


def test_double_forfeit_refunds_both():
    rps = _load_rps_module()
    state = _fresh_state()
    game = _make_active_game(rps)
    state["games"]["rps_test1"] = game
    adjustments = []
    notifications = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta))

    async def add_tx(*a, **k):
        pass

    async def notify(user_id, text):
        notifications.append((user_id, text))

    result = asyncio.run(
        rps.double_forfeit_rps_game(
            "rps_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            notify_user_fn=notify,
        )
    )
    assert result == {"status": "refunded", "outcome": "cancelled"}
    assert game["status"] == "cancelled"
    # Both players refunded 5 ETB
    assert (100, 5.0) in adjustments
    assert (200, 5.0) in adjustments
    # Both notified
    assert any(uid == 100 for uid, _ in notifications)
    assert any(uid == 200 for uid, _ in notifications)
