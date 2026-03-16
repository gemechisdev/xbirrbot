from datetime import datetime

from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app
from StarterBot.misc import _boot_
from StarterBot.utils.formatters import get_readable_time
from config import BANNED_USERS


@app.on_message(filters.command(["alive"]) & ~BANNED_USERS)
async def alive_cmd(client, message: Message):
    uptime = get_readable_time(int(datetime.now().timestamp() - _boot_))
    await message.reply_text(
        f"✅ <b>{app.mention}</b> is alive!\n\n"
        f"<b>Uptime:</b> <code>{uptime}</code>",
    )
