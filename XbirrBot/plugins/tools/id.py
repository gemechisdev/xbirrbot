from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.utils.decorators.language import language


@app.on_message(filters.command("id"))
@language
async def id_cmd(client, message: Message, _):
    reply = message.reply_to_message

    if reply and reply.from_user:
        text = _["id_1"].format(reply.from_user.first_name, reply.from_user.id)
    elif message.from_user:
        text = _["id_2"].format(message.from_user.id, message.chat.id)
    else:
        text = _["id_3"].format(message.chat.id)

    await message.reply_text(text)
