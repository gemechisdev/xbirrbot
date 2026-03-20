"""Tests for XbirrBot/utils/decorators/leaderboard.py — @leaderboard decorator."""
import asyncio
import logging as _stdlib_logging
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock

DECORATOR_PATH = (
    Path(__file__).resolve().parents[2]
    / "XbirrBot"
    / "utils"
    / "decorators"
    / "leaderboard.py"
)


def _load_leaderboard_decorator(streak_stub=None, game_played_stub=None):
    """Load the leaderboard decorator module with all heavy deps stubbed."""
    if streak_stub is None:
        async def streak_stub(user_id):
            return {"streak_days": 1}

    if game_played_stub is None:
        async def game_played_stub(user_id):
            return None

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.update_streak_activity = streak_stub
    fake_db.record_game_played = game_played_stub
    sys.modules["XbirrBot.utils.database"] = fake_db

    fake_xbirrbot = ModuleType("XbirrBot")
    fake_xbirrbot.app = None
    sys.modules["XbirrBot"] = fake_xbirrbot

    fake_logging = ModuleType("XbirrBot.logging")
    fake_logging.LOGGER = lambda name: _stdlib_logging.getLogger(name)
    sys.modules["XbirrBot.logging"] = fake_logging

    spec = spec_from_file_location("lb_decorator_under_test", DECORATOR_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Basic decorator behaviour
# ---------------------------------------------------------------------------


def test_decorator_calls_update_streak_activity():
    """@leaderboard calls update_streak_activity with the correct user_id."""
    called_with = []

    async def fake_streak(user_id):
        called_with.append(user_id)
        return {"streak_days": 3}

    mod = _load_leaderboard_decorator(streak_stub=fake_streak)

    mock_cb = MagicMock()
    mock_cb.from_user.id = 42

    @mod.leaderboard
    async def _handler(client, cb):
        return "ok"

    result = asyncio.run(_handler(None, mock_cb))
    assert result == "ok"
    assert called_with == [42], f"Expected streak call with user_id=42, got {called_with}"


def test_decorator_calls_record_game_played():
    """@leaderboard calls record_game_played with the correct user_id."""
    game_played_calls = []

    async def fake_game_played(user_id):
        game_played_calls.append(user_id)

    mod = _load_leaderboard_decorator(game_played_stub=fake_game_played)

    mock_cb = MagicMock()
    mock_cb.from_user.id = 77

    @mod.leaderboard
    async def _handler(client, cb):
        return "ok"

    asyncio.run(_handler(None, mock_cb))
    assert game_played_calls == [77]


def test_decorator_passes_args_through():
    """@leaderboard does not swallow extra positional/keyword args."""
    received = {}

    mod = _load_leaderboard_decorator()

    mock_cb = MagicMock()
    mock_cb.from_user.id = 7

    @mod.leaderboard
    async def _handler(client, cb, extra_pos, *, kw_arg):
        received["extra_pos"] = extra_pos
        received["kw_arg"] = kw_arg
        return "done"

    asyncio.run(_handler("client", mock_cb, "extra", kw_arg="value"))
    assert received["extra_pos"] == "extra"
    assert received["kw_arg"] == "value"


def test_decorator_streak_error_does_not_raise():
    """@leaderboard swallows streak update errors and still calls the handler."""
    async def failing_streak(user_id):
        raise RuntimeError("DB is down")

    mod = _load_leaderboard_decorator(streak_stub=failing_streak)

    mock_cb = MagicMock()
    mock_cb.from_user.id = 99

    handler_called = []

    @mod.leaderboard
    async def _handler(client, cb):
        handler_called.append(True)
        return "still_ok"

    result = asyncio.run(_handler(None, mock_cb))
    assert result == "still_ok", "Handler must be called even when streak update fails"
    assert handler_called, "Handler must be called even when streak update fails"


def test_decorator_preserves_function_name():
    """@leaderboard uses @wraps so the wrapped function name is preserved."""
    mod = _load_leaderboard_decorator()

    @mod.leaderboard
    async def my_game_handler(client, cb):
        return "noop"

    assert my_game_handler.__name__ == "my_game_handler"


def test_decorator_works_with_message_handler():
    """@leaderboard extracts user_id from message.from_user.id (not just callbacks)."""
    called_with = []

    async def fake_streak(user_id):
        called_with.append(user_id)

    mod = _load_leaderboard_decorator(streak_stub=fake_streak)

    mock_message = MagicMock()
    mock_message.from_user.id = 123

    @mod.leaderboard
    async def _handler(client, message):
        return "message_ok"

    asyncio.run(_handler(None, mock_message))
    assert called_with == [123]


def test_decorator_missing_from_user_does_not_raise():
    """@leaderboard swallows AttributeError if from_user is None/missing."""
    mod = _load_leaderboard_decorator()

    mock_cb = MagicMock()
    mock_cb.from_user = None  # simulate missing from_user

    handler_called = []

    @mod.leaderboard
    async def _handler(client, cb):
        handler_called.append(True)
        return "safe"

    result = asyncio.run(_handler(None, mock_cb))
    assert result == "safe"
    assert handler_called


# ---------------------------------------------------------------------------
# Stacking with @languageCB-style decorators
# ---------------------------------------------------------------------------


def test_decorator_compatible_with_language_style_injection():
    """@leaderboard is compatible with decorators that inject an extra arg."""
    called_with_streak = []

    async def fake_streak(user_id):
        called_with_streak.append(user_id)

    mod = _load_leaderboard_decorator(streak_stub=fake_streak)

    # Simulate @languageCB: injects `_` as last positional arg
    def fake_languageCB(mystic):
        from functools import wraps

        @wraps(mystic)
        async def wrapper(client, cb, **kwargs):
            strings = {"key": "value"}
            return await mystic(client, cb, strings)

        return wrapper

    mock_cb = MagicMock()
    mock_cb.from_user.id = 55

    injected_strings = []

    @mod.leaderboard
    @fake_languageCB
    async def _handler(client, cb, _):
        injected_strings.append(_)
        return "stacked_ok"

    result = asyncio.run(_handler(None, mock_cb))
    assert result == "stacked_ok"
    assert called_with_streak == [55]
    assert injected_strings == [{"key": "value"}]
