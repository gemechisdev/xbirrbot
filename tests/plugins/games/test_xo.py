import asyncio
import logging as _stdlib_logging
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType


XO_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "games"
    / "xo.py"
)


def _load_xo_module():
    async def _noop(*args, **kwargs):
        return {}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.get_user_profile = _noop
    fake_db.add_weekly_activity = _noop
    sys.modules["XbirrBot.utils.database"] = fake_db

    # Provide XbirrBot.logging so LOGGER can be imported outside try/except
    fake_xbirrbot = sys.modules.setdefault("XbirrBot", ModuleType("XbirrBot"))
    fake_xbirrbot_logging = ModuleType("XbirrBot.logging")
    fake_xbirrbot_logging.LOGGER = lambda name: _stdlib_logging.getLogger(name)
    sys.modules["XbirrBot.logging"] = fake_xbirrbot_logging

    spec = spec_from_file_location("xo_module_for_tests", XO_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fresh_state():
    return {"queue": [], "games": {}, "invites": {}}


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------


def test_check_win_detects_row():
    xo = _load_xo_module()
    board = ["X", "X", "X", None, None, None, None, None, None]
    assert xo._check_win(board, "X") is True
    assert xo._check_win(board, "O") is False


def test_check_win_detects_column():
    xo = _load_xo_module()
    board = ["O", None, None, "O", None, None, "O", None, None]
    assert xo._check_win(board, "O") is True


def test_check_win_detects_diagonal():
    xo = _load_xo_module()
    board = ["X", None, None, None, "X", None, None, None, "X"]
    assert xo._check_win(board, "X") is True


def test_check_win_no_winner():
    xo = _load_xo_module()
    board = [None] * 9
    assert xo._check_win(board, "X") is False
    assert xo._check_win(board, "O") is False


def test_board_text_empty():
    xo = _load_xo_module()
    text = xo._board_text([None] * 9)
    assert text.count("⚫️") == 9
    lines = text.split("\n")
    assert len(lines) == 3


def test_board_text_mixed():
    xo = _load_xo_module()
    board = ["X", "O", None, None, None, None, None, None, None]
    text = xo._board_text(board)
    assert "❌" in text
    assert "⭕" in text
    assert "⚫️" in text


# ---------------------------------------------------------------------------
# Queue tests
# ---------------------------------------------------------------------------


def test_join_queue_insufficient_balance():
    xo = _load_xo_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 0.0}

    result = asyncio.run(
        xo.join_xo_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result == {"status": "failed", "reason": "Insufficient ETB balance."}
    assert state["queue"] == []


def test_join_queue_adds_entry_and_deducts_fee():
    xo = _load_xo_module()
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
        xo.join_xo_queue(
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
    assert transactions[0] == (1, "XO entry fee (random)", 5.0, "ETB", "completed")
    assert len(state["queue"]) == 1


def test_join_queue_already_in_queue():
    xo = _load_xo_module()
    state = _fresh_state()
    state["queue"].append({"user_id": 1, "name": "Alice", "timestamp": time.time()})

    async def get_profile(user_id):
        return {"etb_balance": 50.0}

    result = asyncio.run(
        xo.join_xo_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "already in the queue" in result["reason"]


def test_join_queue_matched_when_two_players():
    xo = _load_xo_module()
    state = _fresh_state()
    # Pre-add one player in queue
    state["queue"].append({"user_id": 1, "name": "Alice", "timestamp": time.time()})

    async def get_profile(user_id):
        return {"etb_balance": 50.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        pass

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xo.join_xo_queue(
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
    assert game["current_turn"] == "X"
    # Queue should be empty after match
    assert state["queue"] == []
    # Game stored in state
    assert game["game_id"] in state["games"]


def test_leave_queue_refunds():
    xo = _load_xo_module()
    state = _fresh_state()
    state["queue"].append({"user_id": 7, "name": "Carol", "timestamp": time.time()})
    refunds = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        refunds.append((user_id, etb_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        xo.leave_xo_queue(
            user_id=7,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "refunded"}
    assert refunds == [(7, 5.0)]
    assert transactions[0][1] == "XO queue refund"
    assert state["queue"] == []


def test_leave_queue_not_in_queue():
    xo = _load_xo_module()
    state = _fresh_state()

    async def adjust(*a, **k):
        pass

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xo.leave_xo_queue(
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
    xo = _load_xo_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 2.0}

    result = asyncio.run(
        xo.create_xo_invite(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"


def test_create_invite_success():
    xo = _load_xo_module()
    state = _fresh_state()
    deductions = []

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        deductions.append((user_id, etb_delta))

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xo.create_xo_invite(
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
    assert token in state["invites"]
    assert state["invites"][token]["inviter_id"] == 1
    assert deductions == [(1, -5.0)]


def test_accept_invite_success():
    xo = _load_xo_module()
    state = _fresh_state()
    state["invites"]["xo_abc12345"] = {
        "token": "xo_abc12345",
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
        xo.accept_xo_invite(
            token="xo_abc12345",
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
    assert state["invites"]["xo_abc12345"]["status"] == "accepted"


def test_accept_invite_expired():
    xo = _load_xo_module()
    state = _fresh_state()
    state["invites"]["xo_expired"] = {
        "token": "xo_expired",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time() - (xo.XO_INVITE_TIMEOUT + 1),
        "status": "pending",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        xo.accept_xo_invite(
            token="xo_expired",
            friend_id=20,
            friend_name="Bob",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "expired" in result["reason"]


def test_accept_invite_cancelled():
    xo = _load_xo_module()
    state = _fresh_state()
    state["invites"]["xo_cancelled"] = {
        "token": "xo_cancelled",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time(),
        "status": "cancelled",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        xo.accept_xo_invite(
            token="xo_cancelled",
            friend_id=20,
            friend_name="Bob",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "no longer active" in result["reason"]


def test_accept_own_invite_rejected():
    xo = _load_xo_module()
    state = _fresh_state()
    state["invites"]["xo_self"] = {
        "token": "xo_self",
        "inviter_id": 10,
        "inviter_name": "Alice",
        "timestamp": time.time(),
        "status": "pending",
    }

    async def get_profile(user_id):
        return {"etb_balance": 20.0}

    result = asyncio.run(
        xo.accept_xo_invite(
            token="xo_self",
            friend_id=10,
            friend_name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "own invite" in result["reason"]


def test_cancel_invite_refunds_inviter():
    xo = _load_xo_module()
    state = _fresh_state()
    state["invites"]["xo_tok1"] = {
        "token": "xo_tok1",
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
        xo.cancel_xo_invite(
            token="xo_tok1",
            user_id=5,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "refunded"}
    assert refunds == [(5, 5.0)]
    assert state["invites"]["xo_tok1"]["status"] == "cancelled"


# ---------------------------------------------------------------------------
# Move logic tests
# ---------------------------------------------------------------------------


def _make_active_game(xo, game_id="xo_test1", mode="random"):
    game = {
        "game_id": game_id,
        "player_x": {"user_id": 100, "name": "Alice", "use_xcoin": False},
        "player_o": {"user_id": 200, "name": "Bob", "use_xcoin": False},
        "board": [None] * 9,
        "current_turn": "X",
        "status": "active",
        "mode": mode,
        "winner_user_id": None,
        "loser_user_id": None,
    }
    return game


def test_make_move_places_mark_and_toggles_turn():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game

    result = xo.make_xo_move("xo_test1", 100, 4, state=state)

    assert result["status"] == "success"
    assert result["outcome"] == "ongoing"
    assert game["board"][4] == "X"
    assert game["current_turn"] == "O"


def test_make_move_wrong_turn():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game

    # O player tries to move when it's X's turn
    result = xo.make_xo_move("xo_test1", 200, 4, state=state)
    assert result["status"] == "failed"
    assert "not your turn" in result["reason"]


def test_make_move_cell_taken():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game
    game["board"][0] = "X"

    result = xo.make_xo_move("xo_test1", 100, 0, state=state)
    assert result["status"] == "failed"
    assert "already taken" in result["reason"]


def test_make_move_win_condition():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game
    # Set up near-win: X has positions 0,1 — needs 2
    game["board"][0] = "X"
    game["board"][1] = "X"

    result = xo.make_xo_move("xo_test1", 100, 2, state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "won"
    assert game["status"] == "won"
    assert game["winner_user_id"] == 100
    assert game["loser_user_id"] == 200


def test_make_move_draw_condition():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game
    # Fill board with no winner: X O X / O X O / O X O — draw
    # X=100, O=200; X's turn
    game["board"] = ["X", "O", "X", "O", "X", "O", "O", None, "O"]
    # Position 7 is None, X's turn → X plays 7
    # After: X O X / O X O / O X O → row 2 col 1 = X
    # Check: no win for X at 0,1,2? X O X no; 3,4,5? O X O no; 6,7,8? O X O no
    # cols: 0,3,6 X O O no; 1,4,7 O X X no; 2,5,8 X O O no
    # diags: 0,4,8 X X O no; 2,4,6 X X O no → no win
    result = xo.make_xo_move("xo_test1", 100, 7, state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "draw"
    assert game["status"] == "draw"


# ---------------------------------------------------------------------------
# Payout tests
# ---------------------------------------------------------------------------


def test_payout_win_random_credits_winner_and_cashback():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    state["games"]["xo_test1"] = game
    adjustments = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        xo.payout_xo_result(
            "xo_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "won"}
    # Winner gets 8 ETB (random)
    assert (100, 8.0, 0) in adjustments
    # Loser gets 0.50 cashback
    assert (200, 0.5, 0) in adjustments


def test_payout_win_friend_xcoin():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo, mode="friend")
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    # Winner paid with XCoin
    game["player_x"]["use_xcoin"] = True
    state["games"]["xo_test1"] = game
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*a, **k):
        pass

    asyncio.run(
        xo.payout_xo_result(
            "xo_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    # Winner gets 10 XCoin
    assert (100, 0, 10.0) in adjustments
    # Loser (ETB payer) gets 0.50 ETB cashback
    assert (200, 0.5, 0) in adjustments


def test_payout_draw_etb():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    game["status"] = "draw"
    state["games"]["xo_test1"] = game
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xo.payout_xo_result(
            "xo_test1",
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "draw"}
    # Both players get 4.50 ETB
    assert (100, 4.5, 0) in adjustments
    assert (200, 4.5, 0) in adjustments


def test_payout_notifies_players():
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    game["status"] = "won"
    game["winner_user_id"] = 100
    game["loser_user_id"] = 200
    state["games"]["xo_test1"] = game
    notifications = []

    async def adjust(*a, **k):
        pass

    async def add_tx(*a, **k):
        pass

    async def notify(user_id, text):
        notifications.append((user_id, text))

    asyncio.run(
        xo.payout_xo_result(
            "xo_test1",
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
    xo = _load_xo_module()
    state = _fresh_state()
    game = _make_active_game(xo)
    state["games"]["xo_test1"] = game
    adjustments = []
    transactions = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        xo.forfeit_xo_game(
            "xo_test1",
            timed_out_user_id=100,  # X player forfeits
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert game["status"] == "forfeit"
    assert game["winner_user_id"] == 200
    assert game["loser_user_id"] == 100
    # Winner (O, user 200) gets 8 ETB for random mode
    assert (200, 8.0) in adjustments
    # Loser (X, user 100) gets cashback
    assert (100, 0.5) in adjustments
