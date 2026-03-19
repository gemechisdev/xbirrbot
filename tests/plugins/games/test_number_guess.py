from __future__ import annotations

import ast
import asyncio
import logging as _stdlib_logging
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

NG_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "games"
    / "number_guess.py"
)


def _load_ng_module():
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

    spec = spec_from_file_location("ng_module_for_tests", NG_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fresh_state():
    return {"queue": [], "games": {}, "invites": {}}


def _make_active_game(state, game_id="ng_test01"):
    game = {
        "game_id": game_id,
        "player_a": {"user_id": 1, "name": "Alice", "use_xcoin": False},
        "player_b": {"user_id": 2, "name": "Bob", "use_xcoin": False},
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


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------


def test_determine_ng_winner_a_closer():
    ng = _load_ng_module()
    # secret=50, a guesses 48 (dist 2), b guesses 55 (dist 5)
    assert ng._determine_ng_winner(50, 48, 55) == "a"


def test_determine_ng_winner_b_closer():
    ng = _load_ng_module()
    # secret=50, a guesses 40 (dist 10), b guesses 52 (dist 2)
    assert ng._determine_ng_winner(50, 40, 52) == "b"


def test_determine_ng_winner_draw_equal_distance():
    ng = _load_ng_module()
    # secret=50, a guesses 47 (dist 3), b guesses 53 (dist 3)
    assert ng._determine_ng_winner(50, 47, 53) == "draw"


def test_determine_ng_winner_draw_same_guess():
    ng = _load_ng_module()
    # Both guess same number
    assert ng._determine_ng_winner(50, 45, 45) == "draw"


def test_determine_ng_winner_exact_secret():
    ng = _load_ng_module()
    # Both guess the exact secret
    assert ng._determine_ng_winner(50, 50, 50) == "draw"


def test_determine_ng_winner_one_exact():
    ng = _load_ng_module()
    # a guesses exact secret
    assert ng._determine_ng_winner(50, 50, 49) == "a"


def test_validate_guess_valid():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("47")
    assert valid is True
    assert value == 47
    assert err == ""


def test_validate_guess_boundary_min():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("1")
    assert valid is True
    assert value == 1


def test_validate_guess_boundary_max():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("100")
    assert valid is True
    assert value == 100


def test_validate_guess_not_a_number():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("hello")
    assert valid is False
    assert value is None
    assert "Please type a number" in err


def test_validate_guess_out_of_range_low():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("0")
    assert valid is False
    assert "Must be between" in err


def test_validate_guess_out_of_range_high():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("101")
    assert valid is False
    assert "Must be between" in err


def test_validate_guess_whitespace_trimmed():
    ng = _load_ng_module()
    valid, value, err = ng._validate_guess("  55  ")
    assert valid is True
    assert value == 55


def test_find_game_for_user_found():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    game_id, game = ng._find_game_for_user(1, state)
    assert game_id == "ng_test01"
    assert game["player_a"]["user_id"] == 1


def test_find_game_for_user_not_found():
    ng = _load_ng_module()
    state = _fresh_state()

    game_id, game = ng._find_game_for_user(99, state)
    assert game_id is None
    assert game is None


def test_find_game_for_user_already_guessed():
    ng = _load_ng_module()
    state = _fresh_state()
    g = _make_active_game(state)
    g["guess_a"] = 42  # player 1 already guessed

    game_id, game = ng._find_game_for_user(1, state)
    assert game_id is None


def test_find_game_for_user_b_can_guess():
    ng = _load_ng_module()
    state = _fresh_state()
    g = _make_active_game(state)
    g["guess_a"] = 42  # player A already guessed; player B can still guess

    game_id, game = ng._find_game_for_user(2, state)
    assert game_id == "ng_test01"


# ---------------------------------------------------------------------------
# Queue tests
# ---------------------------------------------------------------------------


def test_join_queue_insufficient_balance():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 0.0}

    result = asyncio.run(
        ng.join_ng_queue(
            user_id=1,
            name="Alice",
            state=state,
            get_profile_fn=get_profile,
        )
    )
    assert result == {"status": "failed", "reason": "Insufficient ETB balance."}
    assert state["queue"] == []


def test_join_queue_deduplication():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    asyncio.run(ng.join_ng_queue(1, "Alice", state=state, get_profile_fn=get_profile))
    result = asyncio.run(
        ng.join_ng_queue(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    assert result == {"status": "failed", "reason": "You are already in the queue."}
    assert len(state["queue"]) == 1


def test_join_queue_single_player():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    result = asyncio.run(
        ng.join_ng_queue(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    assert result["status"] == "queued"
    assert result["position"] == 1
    assert len(state["queue"]) == 1


def test_join_queue_match():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    asyncio.run(ng.join_ng_queue(1, "Alice", state=state, get_profile_fn=get_profile))
    result = asyncio.run(
        ng.join_ng_queue(2, "Bob", state=state, get_profile_fn=get_profile)
    )
    assert result["status"] == "matched"
    game = result["game"]
    assert game["player_a"]["user_id"] == 1
    assert game["player_b"]["user_id"] == 2
    assert game["status"] == "active"
    assert game["guess_a"] is None
    assert game["guess_b"] is None
    assert len(state["queue"]) == 0


def test_leave_queue():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    asyncio.run(ng.join_ng_queue(1, "Alice", state=state, get_profile_fn=get_profile))
    result = asyncio.run(ng.leave_ng_queue(1, state=state))
    assert result == {"status": "refunded"}
    assert state["queue"] == []


def test_leave_queue_not_in_queue():
    ng = _load_ng_module()
    state = _fresh_state()

    result = asyncio.run(ng.leave_ng_queue(99, state=state))
    assert result["status"] == "failed"


# ---------------------------------------------------------------------------
# Invite tests
# ---------------------------------------------------------------------------


def test_create_invite_insufficient_balance():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 0.0}

    result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    assert result == {"status": "failed", "reason": "Insufficient ETB balance."}


def test_create_invite_success():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    assert result["status"] == "success"
    token = result["token"]
    assert token.startswith("ng_")
    assert token in state["invites"]


def test_accept_invite_success():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    create_result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    token = create_result["token"]

    accept_result = asyncio.run(
        ng.accept_ng_invite(
            token, 2, "Bob", state=state, get_profile_fn=get_profile
        )
    )
    assert accept_result["status"] == "success"
    game = accept_result["game"]
    assert game["player_a"]["user_id"] == 1
    assert game["player_b"]["user_id"] == 2
    assert game["mode"] == "friend"
    assert state["invites"][token]["status"] == "accepted"


def test_accept_invite_own():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    create_result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    token = create_result["token"]
    result = asyncio.run(
        ng.accept_ng_invite(token, 1, "Alice", state=state, get_profile_fn=get_profile)
    )
    assert result == {"status": "failed", "reason": "You cannot accept your own invite."}


def test_accept_invite_expired():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    create_result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    token = create_result["token"]
    state["invites"][token]["timestamp"] = time.time() - ng.NG_INVITE_TIMEOUT - 1

    result = asyncio.run(
        ng.accept_ng_invite(token, 2, "Bob", state=state, get_profile_fn=get_profile)
    )
    assert result["status"] == "failed"
    assert "expired" in result["reason"].lower()


def test_cancel_invite():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    create_result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    token = create_result["token"]

    cancel_result = asyncio.run(ng.cancel_ng_invite(token, 1, state=state))
    assert cancel_result == {"status": "refunded"}
    assert state["invites"][token]["status"] == "cancelled"


def test_cancel_invite_wrong_user():
    ng = _load_ng_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    create_result = asyncio.run(
        ng.create_ng_invite(1, "Alice", state=state, get_profile_fn=get_profile)
    )
    token = create_result["token"]

    result = asyncio.run(ng.cancel_ng_invite(token, 99, state=state))
    assert result["status"] == "failed"


# ---------------------------------------------------------------------------
# Guess / game logic tests
# ---------------------------------------------------------------------------


def test_submit_guess_first_player_waits():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    result = ng.submit_ng_guess("ng_test01", 1, 42, state=state)
    assert result["status"] == "success"
    assert result["outcome"] == "waiting"
    assert result["opponent_name"] == "Bob"
    assert state["games"]["ng_test01"]["guess_a"] == 42


def test_submit_guess_second_player_resolves():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    ng.submit_ng_guess("ng_test01", 1, 42, state=state)
    result = ng.submit_ng_guess("ng_test01", 2, 60, state=state)
    assert result["status"] == "success"
    assert result["outcome"] in ("won", "draw")
    game = result["game"]
    assert game["secret"] is not None
    assert ng.NG_RANGE_MIN <= game["secret"] <= ng.NG_RANGE_MAX


def test_submit_guess_duplicate_rejected():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    ng.submit_ng_guess("ng_test01", 1, 42, state=state)
    result = ng.submit_ng_guess("ng_test01", 1, 50, state=state)
    assert result["status"] == "failed"
    assert "already submitted" in result["reason"]


def test_submit_guess_non_player_rejected():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    result = ng.submit_ng_guess("ng_test01", 99, 50, state=state)
    assert result["status"] == "failed"
    assert "not a player" in result["reason"]


def test_submit_guess_invalid_game():
    ng = _load_ng_module()
    state = _fresh_state()

    result = ng.submit_ng_guess("ng_missing", 1, 50, state=state)
    assert result["status"] == "failed"


def test_resolve_game_winner_determined():
    from unittest.mock import patch

    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["guess_a"] = 48  # dist 2 — wins
    game["guess_b"] = 55  # dist 5

    with patch("random.randint", return_value=50):
        result = ng._resolve_ng_game(game)

    assert result["status"] == "success"
    assert result["outcome"] == "won"
    assert game["winner_user_id"] == 1  # player_a was closer
    assert game["loser_user_id"] == 2


def test_resolve_game_draw():
    from unittest.mock import patch

    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["guess_a"] = 47  # dist 3
    game["guess_b"] = 53  # dist 3

    with patch("random.randint", return_value=50):
        result = ng._resolve_ng_game(game)

    assert result["status"] == "success"
    assert result["outcome"] == "draw"
    assert game["status"] == "draw"


# ---------------------------------------------------------------------------
# Payout tests
# ---------------------------------------------------------------------------


def test_payout_win_random():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "won"
    game["winner_user_id"] = 1
    game["loser_user_id"] = 2

    credits = {}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta + xcoin_delta

    result = asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "paid", "outcome": "won"}
    assert credits[1] == ng.NG_WIN_PRIZE_RANDOM
    assert credits[2] == ng.NG_LOSS_CASHBACK


def test_payout_win_friend_etb():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "won"
    game["mode"] = "friend"
    game["winner_user_id"] = 2
    game["loser_user_id"] = 1

    credits = {}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta + xcoin_delta

    asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert credits[2] == ng.NG_WIN_PRIZE_FRIEND
    assert credits[1] == ng.NG_LOSS_CASHBACK


def test_payout_win_friend_xcoin():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "won"
    game["mode"] = "friend"
    game["winner_user_id"] = 1
    game["loser_user_id"] = 2
    # Winner (player_a, user 1) paid with XCoin
    game["player_a"]["use_xcoin"] = True

    credits = {}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta + xcoin_delta

    asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert credits[1] == ng.NG_WIN_PRIZE_XCOIN
    assert credits[2] == ng.NG_LOSS_CASHBACK


def test_payout_draw_etb():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "draw"

    credits = {}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta + xcoin_delta

    asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert credits[1] == ng.NG_DRAW_PRIZE_ETB
    assert credits[2] == ng.NG_DRAW_PRIZE_ETB


def test_payout_draw_xcoin():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "draw"
    # Both players paid with XCoin
    game["player_a"]["use_xcoin"] = True
    game["player_b"]["use_xcoin"] = True

    credits = {}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta + xcoin_delta

    asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert credits[1] == ng.NG_DRAW_PRIZE_XCOIN
    assert credits[2] == ng.NG_DRAW_PRIZE_XCOIN


def test_payout_game_not_found():
    ng = _load_ng_module()
    state = _fresh_state()

    result = asyncio.run(ng.payout_ng_result("ng_missing", state=state))
    assert result == {"status": "failed", "reason": "Game not found."}


# ---------------------------------------------------------------------------
# Forfeit tests
# ---------------------------------------------------------------------------


def test_forfeit_game_player_a_times_out():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.forfeit_ng_game(
            "ng_test01",
            timed_out_user_id=1,
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert credits[2] == ng.NG_WIN_PRIZE_RANDOM  # player B wins
    assert credits[1] == ng.NG_LOSS_CASHBACK


def test_forfeit_game_player_b_times_out():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.forfeit_ng_game(
            "ng_test01",
            timed_out_user_id=2,
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert credits[1] == ng.NG_WIN_PRIZE_RANDOM  # player A wins
    assert credits[2] == ng.NG_LOSS_CASHBACK


def test_double_forfeit_refunds_both():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.double_forfeit_ng_game(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "refunded", "outcome": "cancelled"}
    assert credits[1] == ng.NG_ENTRY_FEE
    assert credits[2] == ng.NG_ENTRY_FEE


def test_forfeit_game_not_found():
    ng = _load_ng_module()
    state = _fresh_state()

    result = asyncio.run(
        ng.forfeit_ng_game("ng_missing", timed_out_user_id=1, state=state)
    )
    assert result == {"status": "failed", "reason": "Game not found."}


# ---------------------------------------------------------------------------
# Notification tests
# ---------------------------------------------------------------------------


def test_payout_win_sends_notifications():
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["status"] = "won"
    game["winner_user_id"] = 1
    game["loser_user_id"] = 2

    notifications = []

    async def notify(user_id, msg):
        notifications.append((user_id, msg))

    async def adjust(*a, **kw):
        pass

    asyncio.run(
        ng.payout_ng_result(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
            notify_user_fn=notify,
        )
    )
    assert any(uid == 1 and "won" in msg.lower() for uid, msg in notifications)
    assert any(uid == 2 and "cashback" in msg.lower() for uid, msg in notifications)


def test_double_forfeit_sends_notifications():
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)

    notifications = []

    async def notify(user_id, msg):
        notifications.append((user_id, msg))

    async def adjust(*a, **kw):
        pass

    asyncio.run(
        ng.double_forfeit_ng_game(
            "ng_test01",
            state=state,
            adjust_balance_fn=adjust,
            notify_user_fn=notify,
        )
    )
    notified_ids = [uid for uid, _ in notifications]
    assert 1 in notified_ids
    assert 2 in notified_ids


# ---------------------------------------------------------------------------
# Timeout task structural tests
# ---------------------------------------------------------------------------


def test_timeout_task_on_double_forfeit():
    """Simulate timeout when neither player guessed — both should be refunded."""
    ng = _load_ng_module()
    state = _fresh_state()
    _make_active_game(state)  # guess_a=None, guess_b=None

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.double_forfeit_ng_game("ng_test01", state=state, adjust_balance_fn=adjust)
    )
    assert result["status"] == "refunded"
    assert credits.get(1) == ng.NG_ENTRY_FEE
    assert credits.get(2) == ng.NG_ENTRY_FEE


def test_timeout_task_on_single_forfeit_player_a():
    """Simulate timeout when only player B guessed — player A forfeits."""
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["guess_b"] = 42  # player B already guessed; player A timed out

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.forfeit_ng_game(
            "ng_test01",
            timed_out_user_id=1,  # player A timed out
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert credits.get(2) == ng.NG_WIN_PRIZE_RANDOM  # player B wins
    assert credits.get(1) == ng.NG_LOSS_CASHBACK


def test_timeout_task_on_single_forfeit_player_b():
    """Simulate timeout when only player A guessed — player B forfeits."""
    ng = _load_ng_module()
    state = _fresh_state()
    game = _make_active_game(state)
    game["guess_a"] = 50  # player A already guessed; player B timed out

    credits = {}

    async def adjust(user_id, etb_delta=0, **kw):
        credits[user_id] = credits.get(user_id, 0) + etb_delta

    result = asyncio.run(
        ng.forfeit_ng_game(
            "ng_test01",
            timed_out_user_id=2,  # player B timed out
            state=state,
            adjust_balance_fn=adjust,
        )
    )
    assert result == {"status": "paid", "outcome": "forfeit"}
    assert credits.get(1) == ng.NG_WIN_PRIZE_RANDOM  # player A wins
    assert credits.get(2) == ng.NG_LOSS_CASHBACK


def test_timeout_task_create_task_in_ng_random_callback():
    """Verify asyncio.create_task is called in ng_random_pay_callback when a match is made."""
    module = ast.parse(NG_PATH.read_text())
    found = False
    for node in ast.walk(module):
        if not isinstance(node, ast.AsyncFunctionDef) or node.name != "ng_random_pay_callback":
            continue
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                func = child.func
                if (
                    isinstance(func, ast.Attribute)
                    and func.attr == "create_task"
                ) or (
                    isinstance(func, ast.Name)
                    and func.id == "create_task"
                ):
                    found = True
                    break
        break
    assert found, "asyncio.create_task must be called in ng_random_pay_callback to start the timeout task"


def test_timeout_task_create_task_in_handle_ng_invite_start():
    """Verify asyncio.create_task is called in handle_ng_invite_start."""
    module = ast.parse(NG_PATH.read_text())
    found = False
    for node in ast.walk(module):
        if not isinstance(node, ast.AsyncFunctionDef) or node.name != "handle_ng_invite_start":
            continue
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                func = child.func
                if (
                    isinstance(func, ast.Attribute)
                    and func.attr == "create_task"
                ) or (
                    isinstance(func, ast.Name)
                    and func.id == "create_task"
                ):
                    found = True
                    break
        break
    assert found, "asyncio.create_task must be called in handle_ng_invite_start to start the timeout task"
