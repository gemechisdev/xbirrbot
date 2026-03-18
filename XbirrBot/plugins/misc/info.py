from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.utils.decorators.language import language
from config import BANNED_USERS


@app.on_message(filters.command("info") & ~BANNED_USERS)
@language
async def info_cmd(client, message: Message, _):
    reply = message.reply_to_message
    if reply and reply.from_user:
        user = reply.from_user
    elif len(message.command) > 1:
        try:
            user = await app.get_users(message.command[1])
        except Exception:
            return await message.reply_text(_["info_9"])
    elif message.from_user:
        user = message.from_user
    else:
        return await message.reply_text(_["info_10"])

    text = _["info_1"]
    text += _["info_2"].format(user.first_name)
    if user.last_name:
        text += _["info_3"].format(user.last_name)
    text += _["info_4"].format(user.id)
    if user.username:
        text += _["info_5"].format(user.username)
    text += _["info_6"].format(user.id)
    if user.is_bot:
        text += _["info_7"]
    if user.is_premium:
        text += _["info_8"]
    await message.reply_text(text, disable_web_page_preview=True)
