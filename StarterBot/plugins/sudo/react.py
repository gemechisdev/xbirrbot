import asyncio

from pyrogram import filters
from pyrogram.errors import FloodWait

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.decorators.language import language
from StarterBot.logging import LOGGER


@app.on_message(filters.command(["react"]) & SUDOERS)
@language
async def react_to_message(client, message, _):
    """React to a message in a specific group/chat with an emoji.

    Usage:
      /react <chat_id|@username> <message_id> <emoji>
    """
    if len(message.command) < 4:
        return await message.reply_text(_["react_1"])

    target = message.command[1]
    try:
        chat_id = int(target)
    except ValueError:
        chat_id = target

    try:
        msg_id = int(message.command[2])
    except ValueError:
        return await message.reply_text(_["react_1"])

    emoji = message.text.split(None, 3)[3]

    try:
        target_message = await app.get_messages(chat_id, msg_id)
        if not target_message:
            return await message.reply_text(_["react_3"].format(str(chat_id), "Message not found"))

        await target_message.react([emoji])
        return await message.reply_text(_["react_2"].format(emoji, msg_id, str(chat_id)))
    except FloodWait as fw:
        await asyncio.sleep(int(fw.value))
        return await message.reply_text(_["react_3"].format(str(chat_id), "FloodWait"))
    except Exception as e:
        LOGGER(__name__).error(f"React error: {e}")
        return await message.reply_text(_["react_3"].format(str(chat_id), str(e)))
