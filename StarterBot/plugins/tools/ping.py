from datetime import datetime

from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app


@app.on_message(filters.command(["ping", "alive"]))
async def ping_cmd(client, message: Message):
    start = datetime.now()
    sent = await message.reply_text("⏳ Pinging…")
    latency_ms = (datetime.now() - start).microseconds / 1000
    await sent.edit_text(f"🏓 **Pong!**\nLatency: `{latency_ms:.2f} ms`")
