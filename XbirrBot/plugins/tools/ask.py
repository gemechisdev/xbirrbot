"""AI question-answering command.

Requires ``AI_API_TOKEN`` to be set in config.  Calls the external AI API
via :func:`XbirrBot.utils.external.ai_api_client.get_ai_api_client` and
streams the response back to the user.
"""
from asyncio import get_running_loop

from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.utils.decorators.language import language
from XbirrBot.utils.external.ai_api_client import get_ai_api_client
from config import AI_API_TOKEN, BANNED_USERS


@app.on_message(filters.command("ask") & ~BANNED_USERS)
@language
async def ask_cmd(client, message: Message, _):
    if not AI_API_TOKEN:
        return await message.reply_text(_["ask_1"])
    if len(message.command) < 2:
        return await message.reply_text(_["ask_2"])
    question = message.text.split(None, 1)[1]
    waiting = await message.reply_text(_["ask_3"])
    try:
        loop = get_running_loop()
        ai_client = get_ai_api_client()
        response = await loop.run_in_executor(None, ai_client.get_response, question)
        await waiting.edit_text(response)
    except Exception as e:
        await waiting.edit_text(_["ask_4"].format(e))
