from datetime import datetime

from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.utils.decorators.language import language


@app.on_message(filters.command("ping") & filters.private)
@language
async def ping_cmd(client, message: Message, _):
    start = datetime.now()
    sent = await message.reply_text(_["ping_2"])
    latency_ms = (datetime.now() - start).microseconds / 1000
    await sent.edit_text(_["ping_1"].format(f"{latency_ms:.2f}"))
