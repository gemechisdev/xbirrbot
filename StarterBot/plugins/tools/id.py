from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app


@app.on_message(filters.command("id"))
async def id_cmd(client, message: Message):
    reply = message.reply_to_message

    if reply and reply.from_user:
        text = (
            f"👤 **User:** {reply.from_user.first_name}\n"
            f"🆔 **User ID:** `{reply.from_user.id}`"
        )
    else:
        lines = [f"💬 **Chat ID:** `{message.chat.id}`"]
        if message.from_user:
            lines.insert(
                0,
                f"👤 **Your ID:** `{message.from_user.id}`",
            )
        text = "\n".join(lines)

    await message.reply_text(text)
