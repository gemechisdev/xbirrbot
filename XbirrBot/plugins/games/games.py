import logging

_log = logging.getLogger(__name__)

try:
    from pyrogram import filters
    from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

    from XbirrBot import app
except (ImportError, ModuleNotFoundError):
    app = None
    _log.warning("Pyrogram not available; games command and callback handlers are not registered.")


def _games_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎟 Open Lottery", callback_data="lottery_main")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


if app is not None:

    @app.on_message(filters.command("games") & filters.private)
    async def games_private(client, message: Message):
        await message.reply_text(
            "🎲 <b>xbirr Games</b>\n\nGames mode is coming soon.\nUse Lottery for now.",
            reply_markup=_games_keyboard(),
        )

    @app.on_callback_query(filters.regex("^games_main$"))
    async def games_main_callback(client, callback_query: CallbackQuery):
        await callback_query.answer()
        await callback_query.edit_message_text(
            "🎲 <b>xbirr Games</b>\n\nGames mode is coming soon.\nUse Lottery for now.",
            reply_markup=_games_keyboard(),
        )
