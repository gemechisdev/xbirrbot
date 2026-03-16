from pyrogram import filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from StarterBot import app
from StarterBot.utils.database import get_lang
from StarterBot.utils.decorators.language import language, languageCB
from StarterBot.logging import LOGGER
from config import BANNED_USERS
from strings import get_string


def _settings_keyboard(_) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🌐 Language", callback_data="LG")],
            [InlineKeyboardButton(_["CLOSE_BUTTON"], callback_data="close")],
        ]
    )


def _chat_display_name(chat, from_user=None) -> str:
    """Return a human-readable name for the current chat."""
    if chat.title:
        return chat.title
    if from_user:
        return from_user.first_name or str(chat.id)
    return str(chat.id)


async def show_settings_panel(client, callback_query: CallbackQuery):
    """Re-display the settings panel when navigating back from a sub-menu."""
    try:
        lang = await get_lang(callback_query.message.chat.id)
        _ = get_string(lang)
    except Exception as e:
        LOGGER(__name__).error(f"Language lookup error in show_settings_panel: {e}")
        _ = get_string("en")
    chat_name = _chat_display_name(
        callback_query.message.chat, callback_query.from_user
    )
    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        _["settings_1"].format(chat_name),
        reply_markup=_settings_keyboard(_),
    )


@app.on_message(filters.command(["settings", "setting"]) & ~BANNED_USERS)
@language
async def settings_cmd(client, message: Message, _):
    chat_name = _chat_display_name(message.chat, message.from_user)
    await message.reply_text(
        _["settings_1"].format(chat_name),
        reply_markup=_settings_keyboard(_),
    )


@app.on_callback_query(filters.regex("^settings_panel$") & ~BANNED_USERS)
@languageCB
async def settings_panel_callback(client, callback_query: CallbackQuery, _):
    chat_name = _chat_display_name(
        callback_query.message.chat, callback_query.from_user
    )
    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        _["settings_1"].format(chat_name),
        reply_markup=_settings_keyboard(_),
    )
