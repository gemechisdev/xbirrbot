from __future__ import annotations

import logging

_log = logging.getLogger(__name__)

try:
    from pyrogram import filters
    from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

    from XbirrBot import app
except (ImportError, ModuleNotFoundError):
    app = None
    _log.warning("Pyrogram not available; games command and callback handlers are not registered.")


def _games_lobby_text() -> str:
    return (
        "🎲 xbirr Games\n\n"
        "Choose a game:\n\n"
        "🏆 Prize breakdown (all games):\n"
        "• Random match win: 9 ETB\n"
        "• Friend invite win: 8 ETB cash OR 10 XCoins 🪙\n"
        "• Draw: 4.50 ETB each (or 5 🪙)\n"
        "• Loss cashback: +0.50 ETB auto"
    )


def _games_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔴 XO (Tic-Tac-Toe) – 5 ETB", callback_data="xo_main")],
            [InlineKeyboardButton("✂️ Rock-Paper-Scissors – 5 ETB", callback_data="rps_main")],
            [InlineKeyboardButton("🔢 Number Guess (1–100) – 5 ETB", callback_data="numguess_main")],
            [InlineKeyboardButton("🚧 More games soon...", callback_data="games_coming_soon")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


if app is not None:

    @app.on_message(filters.command("games") & filters.private)
    async def games_private(client, message: Message):
        await message.reply_text(
            _games_lobby_text(),
            reply_markup=_games_keyboard(),
        )

    @app.on_callback_query(filters.regex("^games_main$"))
    async def games_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            _games_lobby_text(),
            reply_markup=_games_keyboard(),
        )

    @app.on_callback_query(filters.regex("^(rps_main|numguess_main|games_coming_soon)$"))
    async def games_coming_soon_callback(client, callback_query: CallbackQuery):
        await callback_query.answer("🚧 Coming soon! Stay tuned.", show_alert=True)
