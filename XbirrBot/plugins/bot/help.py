from pyrogram import filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from XbirrBot import app
from XbirrBot.plugins.bot.start_helpers import get_cached_bot_username
from XbirrBot.utils.decorators.language import LanguageStart, language, languageCB


# ── Help category definitions ────────────────────────────────────────────────
# Each entry maps a short slug to a human-readable button title and an en.yml key.
HELP_CATEGORIES = {
    "general":  {"title": "📌 General",  "key": "help_1"},
    "sudo":     {"title": "🔐 Sudo",     "key": "help_2"},
    "settings": {"title": "⚙️ Settings", "key": "help_3"},
    "about":    {"title": "ℹ️ About",    "key": "help_4"},
    "wallet":   {"title": "💰 Wallet",   "key": "help_5"},
    "games":    {"title": "🎲 Games",    "key": "help_6"},
}


def _help_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    HELP_CATEGORIES["general"]["title"],
                    callback_data="help_cat_general",
                ),
                InlineKeyboardButton(
                    HELP_CATEGORIES["sudo"]["title"],
                    callback_data="help_cat_sudo",
                ),
            ],
            [
                InlineKeyboardButton(
                    HELP_CATEGORIES["settings"]["title"],
                    callback_data="help_cat_settings",
                ),
                InlineKeyboardButton(
                    HELP_CATEGORIES["about"]["title"],
                    callback_data="help_cat_about",
                ),
            ],
            [
                InlineKeyboardButton(
                    HELP_CATEGORIES["wallet"]["title"],
                    callback_data="help_cat_wallet",
                ),
                InlineKeyboardButton(
                    HELP_CATEGORIES["games"]["title"],
                    callback_data="help_cat_games",
                ),
            ],
            [InlineKeyboardButton("🔙 Back", callback_data="start_back")],
        ]
    )


def _back_to_help_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Back to Help", callback_data="help_menu")]]
    )


@app.on_message(filters.command("help") & filters.private)
@LanguageStart
async def help_private(client, message: Message, _):
    await message.reply_text(
        _["help_menu_title"].format(app.mention),
        reply_markup=_help_menu_keyboard(),
    )


@app.on_message(filters.command("help") & filters.group)
@language
async def help_group(client, message: Message, _):
    bot_username = await get_cached_bot_username(client)
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "📚 Open Help in PM",
                    url=f"https://t.me/{bot_username}?start=help",
                )
            ]
        ]
    )
    await message.reply_text(_["help_group_msg"], reply_markup=keyboard)


@app.on_callback_query(filters.regex("help_menu"))
@languageCB
async def help_menu_callback(client, callback_query: CallbackQuery, _):
    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        _["help_menu_title"].format(app.mention),
        reply_markup=_help_menu_keyboard(),
    )


@app.on_callback_query(filters.regex(r"^help_cat_"))
@languageCB
async def help_category_callback(client, callback_query: CallbackQuery, _):
    category = callback_query.data.replace("help_cat_", "")
    info = HELP_CATEGORIES.get(category)

    if info is None:
        await callback_query.answer("Category not found.", show_alert=True)
        return

    text = _.get(info["key"], _["help_not_found"])

    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        text,
        reply_markup=_back_to_help_keyboard(),
    )
