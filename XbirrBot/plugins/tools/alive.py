from datetime import datetime

from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.misc import _boot_
from XbirrBot.utils.decorators.language import language
from XbirrBot.utils.formatters import get_readable_time
from config import BANNED_USERS


@app.on_message(filters.command("alive") & ~BANNED_USERS)
@language
async def alive_cmd(client, message: Message, _):
    uptime = get_readable_time(int(datetime.now().timestamp() - _boot_))
    await message.reply_text(_["alive_1"].format(app.mention, uptime))
