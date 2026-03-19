"""Games lobby — entry point for all xbirr mini-games."""
from __future__ import annotations

from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.logging import LOGGER
from XbirrBot.utils.decorators.language import language, languageCB


def _games_keyboard(_: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["games_xo_btn"], callback_data="xo_main")],
            [InlineKeyboardButton(_["games_rps_btn"], callback_data="rps_main")],
            [InlineKeyboardButton(_["games_ng_btn"], callback_data="numguess_main")],
            [InlineKeyboardButton(_["games_soon_btn"], callback_data="games_coming_soon")],
            [InlineKeyboardButton(_["games_main_menu_btn"], callback_data="start_back")],
        ]
    )


@app.on_message(filters.command("games") & filters.private)
@language
async def games_private(client, message: Message, _):
    await message.reply_text(
        _["games_lobby"],
        reply_markup=_games_keyboard(_),
    )


@app.on_callback_query(filters.regex("^games_main$"))
@languageCB
async def games_main_callback(client, callback_query: CallbackQuery, _):
    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        _["games_lobby"],
        reply_markup=_games_keyboard(_),
    )


@app.on_callback_query(filters.regex("^games_coming_soon$"))
@languageCB
async def games_coming_soon_callback(client, callback_query: CallbackQuery, _):
    await callback_query.answer(_["games_coming_soon_alert"], show_alert=True)
