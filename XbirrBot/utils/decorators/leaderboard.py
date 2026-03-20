"""leaderboard decorator — records streak activity when a user plays any game.

Applying ``@leaderboard`` to a game entry callback or command handler ensures
that opening or joining any game counts toward the user's daily streak, just
like opening /leaderboard directly does.

Usage::

    @app.on_callback_query(filters.regex("^rps_random:(etb|xcoin)$"))
    @leaderboard
    async def rps_random_pay_callback(client, callback_query, *args, **kwargs):
        ...

    # Can be combined with @languageCB (leaderboard must be outermost):
    @app.on_callback_query(filters.regex("^some_game$"))
    @leaderboard
    @languageCB
    async def some_game_handler(client, callback_query, _):
        ...
"""
from __future__ import annotations

from functools import wraps

from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import record_game_played, update_streak_activity


def leaderboard(mystic):
    """Decorator that transparently updates the user's daily streak activity.

    Extracts ``user_id`` from the second positional argument (``message`` or
    ``CallbackQuery``) via ``.from_user.id`` and calls
    :func:`update_streak_activity` and :func:`record_game_played` before
    delegating to the wrapped handler.  Failures are logged as warnings and
    never bubble up to the user.
    """
    @wraps(mystic)
    async def wrapper(client, msg_or_cb, *args, **kwargs):
        try:
            user_id = msg_or_cb.from_user.id
            await update_streak_activity(user_id)
            await record_game_played(user_id)
        except Exception as exc:
            LOGGER(__name__).warning(
                "leaderboard streak update failed for handler %s: %s",
                mystic.__name__,
                exc,
            )
        return await mystic(client, msg_or_cb, *args, **kwargs)

    return wrapper
