from asyncio import get_running_loop

from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app
from StarterBot.utils.external.ai_api_client import get_ai_api_client
from config import BANNED_USERS, AI_API_TOKEN


@app.on_message(filters.command(["ask"]) & ~BANNED_USERS)
async def ask_cmd(client, message: Message):
    if not AI_API_TOKEN:
        return await message.reply_text(
            "⚠️ AI API is not configured. Set <code>AI_API_TOKEN</code> to enable this feature."
        )
    if len(message.command) < 2:
        return await message.reply_text(
            "<b>Usage:</b> <code>/ask [your question]</code>"
        )
    question = message.text.split(None, 1)[1]
    waiting = await message.reply_text("🤔 Thinking…")
    try:
        loop = get_running_loop()
        ai_client = get_ai_api_client()
        response = await loop.run_in_executor(None, ai_client.get_response, question)
        await waiting.edit_text(response)
    except Exception as e:
        await waiting.edit_text(f"❌ Error: <code>{e}</code>")
