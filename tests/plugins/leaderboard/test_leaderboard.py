"""Tests for XbirrBot/plugins/leaderboard/leaderboard.py service functions."""
import asyncio
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

LEADERBOARD_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "leaderboard"
    / "leaderboard.py"
)


def _load_leaderboard_module():
    """Load the leaderboard module with all heavy dependencies stubbed out."""
    import logging as _stdlib_logging

    async def _noop(*args, **kwargs):
        return {}

    async def _weekly_stub():
        return []

    async def _weekly_active_stub():
        return []

    async def _monthly_stub():
        return []

    async def _rank_stub(user_id):
        return 1

    async def _streak_info_stub(user_id):
        return {"streak_days": 3, "best_streak": 7, "last_active_date": None, "claimed_today": False}

    async def _update_streak_stub(user_id):
        return {"streak_days": 3}

    async def _claim_stub(user_id):
        return {"status": "claimed", "xcoin_reward": 1, "streak_days": 1, "free_ticket": False}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.claim_streak_bonus = _claim_stub
    fake_db.get_monthly_leaderboard = _monthly_stub
    fake_db.get_streak_info = _streak_info_stub
    fake_db.get_user_rank_weekly = _rank_stub
    fake_db.get_weekly_leaderboard = _weekly_stub
    fake_db.get_weekly_leaderboard_by_activity = _weekly_active_stub
    fake_db.reset_monthly_stats = _noop
    fake_db.reset_weekly_stats = _noop
    fake_db.update_streak_activity = _update_streak_stub

    fake_xbirrbot = ModuleType("XbirrBot")
    fake_xbirrbot.app = None
    sys.modules.setdefault("XbirrBot", fake_xbirrbot)
    sys.modules["XbirrBot.utils.database"] = fake_db
    sys.modules.setdefault("config", ModuleType("config"))

    fake_xbirrbot_logging = ModuleType("XbirrBot.logging")
    fake_xbirrbot_logging.LOGGER = _stdlib_logging.getLogger
    sys.modules["XbirrBot.logging"] = fake_xbirrbot_logging

    spec = spec_from_file_location("leaderboard_test_module", LEADERBOARD_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── Helper unit tests ────────────────────────────────────────────────


def test_ordinal():
    mod = _load_leaderboard_module()
    assert mod._ordinal(1) == "1st"
    assert mod._ordinal(2) == "2nd"
    assert mod._ordinal(3) == "3rd"
    assert mod._ordinal(4) == "4th"
    assert mod._ordinal(11) == "11th"
    assert mod._ordinal(12) == "12th"
    assert mod._ordinal(21) == "21st"


def test_xcoin_reward_tiers():
    mod = _load_leaderboard_module()
    assert mod._xcoin_reward(1) == 1
    assert mod._xcoin_reward(3) == 1
    assert mod._xcoin_reward(4) == 3
    assert mod._xcoin_reward(6) == 3
    assert mod._xcoin_reward(7) == 5
    assert mod._xcoin_reward(10) == 5


def test_next_milestone():
    mod = _load_leaderboard_module()
    assert mod._next_milestone(0) == (4, 3)
    assert mod._next_milestone(3) == (4, 3)
    assert mod._next_milestone(4) == (7, 5)
    assert mod._next_milestone(6) == (7, 5)
    assert mod._next_milestone(7) == (14, 5)
    assert mod._next_milestone(8) == (14, 5)
    assert mod._next_milestone(14) == (21, 5)


def test_wl_str():
    mod = _load_leaderboard_module()
    entry = {"weekly_wins": 5, "weekly_losses": 2, "weekly_draws": 1}
    assert mod._wl_str(entry) == "5W / 2L / 1D"
    assert mod._wl_str({}) == "0W / 0L / 0D"


# ── Weekly leaderboard text ──────────────────────────────────────────


def test_get_weekly_board_text_empty():
    mod = _load_leaderboard_module()

    async def empty():
        return []

    text = asyncio.run(mod.get_weekly_board_text(get_weekly_fn=empty, get_weekly_active_fn=empty))
    assert "No activity this week yet" in text
    assert "Weekly Leaderboard" in text


def test_get_weekly_board_text_with_entries():
    mod = _load_leaderboard_module()

    async def board():
        return [
            {"user_id": 1, "display_name": "Alice", "weekly_etb_won": 500, "weekly_games_played": 10,
             "weekly_wins": 5, "weekly_losses": 1, "weekly_draws": 0},
            {"user_id": 2, "display_name": "Bob", "weekly_etb_won": 300, "weekly_games_played": 7,
             "weekly_wins": 3, "weekly_losses": 2, "weekly_draws": 0},
        ]

    async def active():
        return []

    text = asyncio.run(mod.get_weekly_board_text(get_weekly_fn=board, get_weekly_active_fn=active))
    assert "Alice" in text
    assert "Bob" in text
    assert "👑" in text  # crown on rank 1
    assert "500 ETB" in text
    assert "300 ETB" in text
    assert "5W / 1L / 0D" in text


def test_get_weekly_board_text_active_section():
    mod = _load_leaderboard_module()

    async def empty():
        return []

    async def active():
        return [
            {"user_id": 1, "display_name": "Charlie", "weekly_games_played": 15,
             "weekly_wins": 8, "weekly_losses": 5, "weekly_draws": 2},
        ]

    text = asyncio.run(mod.get_weekly_board_text(get_weekly_fn=empty, get_weekly_active_fn=active))
    assert "Charlie" in text
    assert "15 games" in text
    assert "Most Active" in text


# ── Monthly leaderboard text ─────────────────────────────────────────


def test_get_monthly_board_text_empty():
    mod = _load_leaderboard_module()

    async def empty():
        return []

    text = asyncio.run(mod.get_monthly_board_text(get_monthly_fn=empty))
    assert "No activity this month yet" in text
    assert "Monthly Leaderboard" in text


def test_get_monthly_board_text_with_entries():
    mod = _load_leaderboard_module()

    async def board():
        return [
            {"user_id": 1, "display_name": "Alice", "monthly_etb_volume": 10000,
             "monthly_wins": 12, "monthly_losses": 3},
        ]

    text = asyncio.run(mod.get_monthly_board_text(get_monthly_fn=board))
    assert "Alice" in text
    assert "10000 ETB" in text
    assert "12W" in text
    assert "👑" in text


# ── Streak text ──────────────────────────────────────────────────────


def test_get_streak_text_no_activity():
    mod = _load_leaderboard_module()

    async def streak_fn(user_id):
        return {"streak_days": 0, "best_streak": 0, "last_active_date": None, "claimed_today": False}

    text = asyncio.run(mod.get_streak_text(1, get_streak_fn=streak_fn))
    assert "0 days" in text
    assert "Never" in text
    assert "Miss one day" in text


def test_get_streak_text_active_today():
    mod = _load_leaderboard_module()
    from datetime import datetime, timezone

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    async def streak_fn(user_id):
        return {"streak_days": 5, "best_streak": 11, "last_active_date": today, "claimed_today": True}

    text = asyncio.run(mod.get_streak_text(1, get_streak_fn=streak_fn))
    assert "5 days" in text
    assert "Best ever: 11 days" in text
    assert "✅" in text


# ── Claim bonus text ─────────────────────────────────────────────────


def test_process_claim_bonus_success():
    mod = _load_leaderboard_module()

    async def claim_fn(user_id):
        return {"status": "claimed", "xcoin_reward": 3, "streak_days": 5, "free_ticket": False}

    text = asyncio.run(mod.process_claim_bonus(1, claim_streak_fn=claim_fn))
    assert "Streak bonus claimed" in text
    assert "+3 🪙" in text
    assert "Day 5" in text


def test_process_claim_bonus_already_claimed():
    mod = _load_leaderboard_module()

    async def claim_fn(user_id):
        return {"status": "already_claimed"}

    async def streak_fn(user_id):
        return {"streak_days": 4, "best_streak": 4, "last_active_date": None, "claimed_today": True}

    mod.get_streak_info = streak_fn
    text = asyncio.run(mod.process_claim_bonus(1, claim_streak_fn=claim_fn))
    assert "Already claimed today" in text


def test_process_claim_bonus_day7_warrior():
    mod = _load_leaderboard_module()

    async def claim_fn(user_id):
        return {"status": "claimed", "xcoin_reward": 5, "streak_days": 7, "free_ticket": True}

    text = asyncio.run(mod.process_claim_bonus(1, claim_streak_fn=claim_fn))
    assert "7-DAY WARRIOR" in text
    assert "FREE 10 ETB Lottery ticket" in text
    assert "+5 🪙 XCoins" in text


def test_process_claim_bonus_day7_no_play():
    """Day-7 milestone but user didn't play a game — no free ticket, gives warning."""
    mod = _load_leaderboard_module()

    async def claim_fn(user_id):
        return {"status": "claimed", "xcoin_reward": 5, "streak_days": 7, "free_ticket": False}

    text = asyncio.run(mod.process_claim_bonus(1, claim_streak_fn=claim_fn))
    # Should NOT show the full warrior message
    assert "7-DAY WARRIOR" not in text
    # Should give XCoin reward
    assert "+5 🪙 XCoins" in text
    # Should mention the no-play condition
    assert "Play a game" in text


# ── Hub text ─────────────────────────────────────────────────────────


def test_get_leaderboard_hub_text_structure():
    mod = _load_leaderboard_module()

    async def weekly_fn():
        return [
            {"user_id": 1, "display_name": "Alice", "weekly_etb_won": 1000, "weekly_games_played": 20,
             "weekly_wins": 8, "weekly_losses": 3, "weekly_draws": 1},
            {"user_id": 99, "display_name": "Eve", "weekly_etb_won": 200, "weekly_games_played": 5,
             "weekly_wins": 2, "weekly_losses": 1, "weekly_draws": 0},
        ]

    async def rank_fn(user_id):
        return 5

    async def streak_fn(user_id):
        return {"streak_days": 3, "best_streak": 7, "last_active_date": None, "claimed_today": False}

    text = asyncio.run(
        mod.get_leaderboard_hub_text(
            user_id=99,
            get_weekly_fn=weekly_fn,
            get_rank_fn=rank_fn,
            get_streak_fn=streak_fn,
        )
    )

    assert "xbirr Champions" in text
    assert "Alice" in text
    assert "👑" in text  # crown for rank 1
    assert "5th" in text  # user rank
    assert "3 days" in text  # streak
