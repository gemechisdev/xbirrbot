from pyrogram import filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from StarterBot import app
from StarterBot.utils.decorators.language import LanguageStart, languageCB
from strings import get_string
from StarterBot.utils.database import get_lang


# ── Help category keys mapped to localization string keys ─────────────────
HELP_CATEGORIES = {
    "general": {"title": "📌 General", "key": "help_1"},
    "sudo": {"title": "🔐 Sudo", "key": "help_2"},
    "settings": {"title": "⚙️ Settings", "key": "help_3"},
    "about": {"title": "ℹ️ About", "key": "help_4"},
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
            [InlineKeyboardButton("🔙 Back", callback_data="start_back")],
        ]
    )


def _back_to_help_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Back to Help", callback_data="help_menu")]]
    )


@app.on_message(filters.command("help") & filters.private)
@LanguageStart
async def help_private(client, message: Message, _=None):
    await message.reply_text(
        f"📚 <b>{app.mention} — Help Menu</b>\n\n"
        "Choose a category below to get started.",
        reply_markup=_help_menu_keyboard(),
    )


@app.on_message(filters.command("help") & filters.group)
async def help_group(client, message: Message):
    bot_me = await client.get_me()
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "📚 Open Help in PM",
                    url=f"https://t.me/{bot_me.username}?start=help",
                )
            ]
        ]
    )
    await message.reply_text(
        "Tap below to see the help menu in private chat.",
        reply_markup=keyboard,
    )


@app.on_callback_query(filters.regex("help_menu"))
async def help_menu_callback(client, callback_query: CallbackQuery):
    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        f"📚 <b>{app.mention} — Help Menu</b>\n\n"
        "Choose a category below to get started.",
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

    text = _.get(info["key"], "Help text not available.")

    try:
        await callback_query.answer()
    except Exception:
        pass
    await callback_query.edit_message_text(
        text,
        reply_markup=_back_to_help_keyboard(),
    )
