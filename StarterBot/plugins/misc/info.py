from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app
from config import BANNED_USERS


@app.on_message(filters.command(["info"]) & ~BANNED_USERS)
async def info_cmd(client, message: Message):
    reply = message.reply_to_message
    if reply and reply.from_user:
        user = reply.from_user
    elif len(message.command) > 1:
        try:
            user = await app.get_users(message.command[1])
        except Exception:
            return await message.reply_text("❌ User not found.")
    elif message.from_user:
        user = message.from_user
    else:
        return await message.reply_text("Reply to a user or provide a user ID/username.")

    text = (
        f"<b>ℹ️ User Info</b>\n\n"
        f"<b>First name:</b> {user.first_name}\n"
    )
    if user.last_name:
        text += f"<b>Last name:</b> {user.last_name}\n"
    text += f"<b>User ID:</b> <code>{user.id}</code>\n"
    if user.username:
        text += f"<b>Username:</b> @{user.username}\n"
    text += f"<b>User link:</b> <a href='tg://user?id={user.id}'>Link</a>\n"
    if user.is_bot:
        text += "<b>Is bot:</b> Yes\n"
    if user.is_premium:
        text += "<b>Premium:</b> Yes\n"
    await message.reply_text(text, disable_web_page_preview=True)
