from pyrogram import filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from StarterBot import app
from StarterBot.utils.decorators.language import LanguageStart
from config import START_IMG_URL, SUPPORT_CHAT


@app.on_message(filters.command("start") & filters.private)
@LanguageStart
async def start_private(client, message: Message, _):
    if len(message.command) > 1 and message.command[1] == "help":
        from StarterBot.plugins.bot.help import help_private

        return await help_private(client, message)

    bot_username = (await client.get_me()).username
    buttons = [
        [
            InlineKeyboardButton(
                "➕ Add to Group",
                url=f"https://t.me/{bot_username}?startgroup=true",
            )
        ],
        [InlineKeyboardButton("📚 Help", callback_data="help_menu")],
    ]
    if SUPPORT_CHAT:
        buttons[1].append(
            InlineKeyboardButton("💬 Support", url=SUPPORT_CHAT)
        )
    keyboard = InlineKeyboardMarkup(buttons)

    text = _["start_1"].format(
        message.from_user.first_name,
        app.mention,
    )
    if START_IMG_URL:
        await message.reply_photo(
            photo=START_IMG_URL,
            caption=text,
            reply_markup=keyboard,
        )
    else:
        await message.reply_text(text, reply_markup=keyboard)


@app.on_message(filters.command("start") & filters.group)
@LanguageStart
async def start_group(client, message: Message, _):
    await message.reply_text(
        _["start_2"].format(message.chat.title)
    )


@app.on_callback_query(filters.regex("start_back"))
async def start_back_callback(client, callback_query):
    bot_username = (await client.get_me()).username
    buttons = [
        [
            InlineKeyboardButton(
                "➕ Add to Group",
                url=f"https://t.me/{bot_username}?startgroup=true",
            )
        ],
        [InlineKeyboardButton("📚 Help", callback_data="help_menu")],
    ]
    if SUPPORT_CHAT:
        buttons[1].append(
            InlineKeyboardButton("💬 Support", url=SUPPORT_CHAT)
        )
    keyboard = InlineKeyboardMarkup(buttons)

    await callback_query.edit_message_text(
        text=(
            f"👋 <b>Welcome to {app.mention}!</b>\n\n"
            f"Use /help to see available commands."
        ),
        reply_markup=keyboard,
    )


@app.on_callback_query(filters.regex("close"))
async def close_callback(client, callback_query):
    try:
        await callback_query.message.delete()
    except Exception:
        pass


@app.on_callback_query(filters.regex("settingsback_helper"))
async def settingsback_helper_callback(client, callback_query):
    from StarterBot.plugins.bot.settings import show_settings_panel

    await show_settings_panel(client, callback_query)
