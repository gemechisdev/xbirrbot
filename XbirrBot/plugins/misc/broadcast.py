"""Broadcast plugin — send messages to all served chats and/or users.

Supported flags (can be combined):
  -pin      Pin the broadcast message silently.
  -pinloud  Pin the broadcast message with notification.
  -nobot    Skip broadcasting to chats (only broadcast to users if -user is set).
  -user     Also broadcast to individual users in addition to chats.
"""
import asyncio
import re

from pyrogram import filters
from pyrogram.errors import FloodWait

from XbirrBot import app
from XbirrBot.misc import SUDOERS
from XbirrBot.utils.database import get_served_chats, get_served_users
from XbirrBot.utils.decorators.language import language
from XbirrBot.logging import LOGGER

IS_BROADCASTING = False

_FLAG_RE = re.compile(r"\s*-(?:pin(?:loud)?|nobot|user)\b")


@app.on_message(filters.command("broadcast") & SUDOERS)
@language
async def broadcast_message(client, message, _):
    global IS_BROADCASTING
    if message.reply_to_message:
        x = message.reply_to_message.id
        y = message.chat.id
        query = None
    else:
        if len(message.command) < 2:
            return await message.reply_text(_["broad_2"])
        raw = message.text.split(None, 1)[1]
        query = _FLAG_RE.sub("", raw).strip()
        if not query:
            return await message.reply_text(_["broad_8"])
        x = y = None

    skip_chats = "-nobot" in message.text
    send_users = "-user" in message.text

    if skip_chats and not send_users:
        return await message.reply_text(_["broad_8"])

    IS_BROADCASTING = True
    await message.reply_text(_["broad_1"])

    if not skip_chats:
        sent = 0
        pin = 0
        for chat in await get_served_chats():
            chat_id = int(chat["chat_id"])
            try:
                m = (
                    await app.forward_messages(chat_id, y, x)
                    if message.reply_to_message
                    else await app.send_message(chat_id, text=query)
                )
                if "-pinloud" in message.text:
                    try:
                        await m.pin(disable_notification=False)
                        pin += 1
                    except Exception as e:
                        LOGGER(__name__).error(f"Pin error: {e}")
                elif "-pin" in message.text:
                    try:
                        await m.pin(disable_notification=True)
                        pin += 1
                    except Exception as e:
                        LOGGER(__name__).error(f"Pin error: {e}")
                sent += 1
                await asyncio.sleep(0.2)
            except FloodWait as fw:
                flood_time = int(fw.value)
                if flood_time > 200:
                    continue
                await asyncio.sleep(flood_time)
            except Exception as e:
                LOGGER(__name__).error(f"Broadcast error: {e}")
        try:
            await message.reply_text(_["broad_3"].format(sent, pin))
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")

    if send_users:
        susr = 0
        for user in await get_served_users():
            user_id = int(user["user_id"])
            try:
                (
                    await app.forward_messages(user_id, y, x)
                    if message.reply_to_message
                    else await app.send_message(user_id, text=query)
                )
                susr += 1
                await asyncio.sleep(0.2)
            except FloodWait as fw:
                flood_time = int(fw.value)
                if flood_time > 200:
                    continue
                await asyncio.sleep(flood_time)
            except Exception as e:
                LOGGER(__name__).error(f"User broadcast error: {e}")
        try:
            await message.reply_text(_["broad_4"].format(susr))
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")

    IS_BROADCASTING = False
