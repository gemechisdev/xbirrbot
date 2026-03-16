import contextlib

from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.database import add_banned_user, remove_banned_user
from StarterBot.utils.decorators.language import language
from StarterBot.utils.extraction import extract_user
from config import BANNED_USERS
from StarterBot.logging import LOGGER


@app.on_message(filters.command(["block"]) & SUDOERS)
@language
async def block_user(client, message: Message, _):
    try:
        user = await extract_user(message)
    except Exception:
        return await message.reply_text(_["general_1"])
    if user.id in BANNED_USERS:
        return await message.reply_text(_["block_1"].format(user.mention))
    await add_banned_user(user.id)
    BANNED_USERS.add(user.id)
    await message.reply_text(_["block_2"].format(user.mention))


@app.on_message(filters.command(["unblock"]) & SUDOERS)
@language
async def unblock_user(client, message: Message, _):
    try:
        user = await extract_user(message)
    except Exception:
        return await message.reply_text(_["general_1"])
    if user.id not in BANNED_USERS:
        return await message.reply_text(_["block_3"].format(user.mention))
    await remove_banned_user(user.id)
    BANNED_USERS.remove(user.id)
    await message.reply_text(_["block_4"].format(user.mention))


@app.on_message(filters.command(["blocked", "blockedusers", "blusers"]) & SUDOERS)
@language
async def blocked_users_list(client, message: Message, _):
    if not BANNED_USERS:
        return await message.reply_text(_["block_5"])
    mystic = await message.reply_text(_["block_6"])
    msg = _["block_7"]
    count = 0
    for user_id in BANNED_USERS:
        try:
            user = await app.get_users(user_id)
            user = user.first_name if not user.mention else user.mention
            count += 1
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            continue
        msg += f"{count}➤ {user}\n"
    if count == 0:
        return await mystic.edit_text(_["block_5"])
    else:
        return await mystic.edit_text(msg)
