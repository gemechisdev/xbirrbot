import asyncio

from pyrogram import filters
from pyrogram.errors import FloodWait

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.decorators.language import language
from StarterBot.logging import LOGGER


async def _get_chat_title(chat_id):
    try:
        chat = await app.get_chat(chat_id)
        return chat.title or str(chat_id)
    except Exception:
        return str(chat_id)


async def _try_pin(m, loud=False):
    await m.pin(disable_notification=not loud)


def _strip_flags(query):
    pin = False
    pinloud = False
    if "-pinloud" in query:
        query = query.replace("-pinloud", "").strip()
        pinloud = True
    elif "-pin" in query:
        query = query.replace("-pin", "").strip()
        pin = True
    return query, pin, pinloud


@app.on_message(filters.command(["send", "gsend"]) & SUDOERS)
@language
async def send_to_chat(client, message, _):
    """Send a message to a specific group/chat by ID or @username.

    Usage:
      /send <chat_id|@username> <message text>
      /send <chat_id|@username>                (reply to a message)
      /send <chat_id|@username> <reply_msg_id> (reply to specific message)

    Optional flags: -pin, -pinloud
    """
    if len(message.command) < 2:
        return await message.reply_text(_["send_2"])

    target = message.command[1]
    try:
        chat_id = int(target)
    except ValueError:
        chat_id = target

    if message.reply_to_message:
        source_msg_id = message.reply_to_message.id
        source_chat_id = message.chat.id
        reply_to_id = None
        if len(message.command) >= 3:
            try:
                reply_to_id = int(message.command[2])
            except ValueError:
                pass
        try:
            await message.reply_text(_["send_1"])
            if reply_to_id:
                m = await app.copy_message(
                    chat_id=chat_id,
                    from_chat_id=source_chat_id,
                    message_id=source_msg_id,
                    reply_to_message_id=reply_to_id,
                )
            else:
                m = await app.forward_messages(chat_id, source_chat_id, source_msg_id)
            raw_text = message.text or ""
            _, pin, pinloud = _strip_flags(raw_text)
            if pin or pinloud:
                try:
                    await _try_pin(m, loud=pinloud)
                    chat_title = await _get_chat_title(chat_id)
                    return await message.reply_text(_["send_6"].format(chat_title))
                except Exception as e:
                    LOGGER(__name__).error(f"Pin error: {e}")
            chat_title = await _get_chat_title(chat_id)
            if reply_to_id:
                return await message.reply_text(_["send_7"].format(chat_title, reply_to_id))
            return await message.reply_text(_["send_3"].format(chat_title))
        except FloodWait as fw:
            await asyncio.sleep(int(fw.value))
            return await message.reply_text(_["send_4"].format(str(chat_id), "FloodWait"))
        except Exception as e:
            LOGGER(__name__).error(f"Send error: {e}")
            return await message.reply_text(_["send_4"].format(str(chat_id), str(e)))
    else:
        if len(message.command) < 3:
            return await message.reply_text(_["send_2"])
        reply_to_id = None
        try:
            maybe_reply_id = int(message.command[2])
            if len(message.command) >= 4:
                reply_to_id = maybe_reply_id
                query = message.text.split(None, 3)[3]
            else:
                query = message.text.split(None, 2)[2]
        except ValueError:
            query = message.text.split(None, 2)[2]
        query, pin, pinloud = _strip_flags(query)
        if not query:
            return await message.reply_text(_["send_5"])
        try:
            await message.reply_text(_["send_1"])
            if reply_to_id:
                m = await app.send_message(chat_id, text=query, reply_to_message_id=reply_to_id)
            else:
                m = await app.send_message(chat_id, text=query)
            if pin or pinloud:
                try:
                    await _try_pin(m, loud=pinloud)
                    chat_title = await _get_chat_title(chat_id)
                    return await message.reply_text(_["send_6"].format(chat_title))
                except Exception as e:
                    LOGGER(__name__).error(f"Pin error: {e}")
            chat_title = await _get_chat_title(chat_id)
            if reply_to_id:
                return await message.reply_text(_["send_7"].format(chat_title, reply_to_id))
            return await message.reply_text(_["send_3"].format(chat_title))
        except FloodWait as fw:
            await asyncio.sleep(int(fw.value))
            return await message.reply_text(_["send_4"].format(str(chat_id), "FloodWait"))
        except Exception as e:
            LOGGER(__name__).error(f"Send error: {e}")
            return await message.reply_text(_["send_4"].format(str(chat_id), str(e)))
