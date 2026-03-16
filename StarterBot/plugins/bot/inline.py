from pyrogram.types import (
    InlineQueryResultArticle,
    InputTextMessageContent,
)

from StarterBot import app


@app.on_inline_query()
async def inline_query_handler(client, query):
    """Simple inline query handler — returns bot info or a no-results hint."""
    bot_me = await client.get_me()

    if query.query.strip():
        content = InputTextMessageContent(
            message_text=(
                f"🔍 Inline search is not configured yet.\n"
                f"Use @{bot_me.username} with no query to share bot info."
            ),
        )
        result = InlineQueryResultArticle(
            id="no_results",
            title="No results",
            description="Inline search is not configured in this template",
            input_message_content=content,
        )
    else:
        content = InputTextMessageContent(
            message_text=(
                f"👋 **{app.mention}**\n\n"
                f"A modular Telegram bot built with Pyrogram.\n"
                f"Use @{bot_me.username} inline to share this card."
            ),
        )
        result = InlineQueryResultArticle(
            id="bot_info",
            title=f"ℹ️ About {bot_me.first_name}",
            description="Tap to share bot info",
            input_message_content=content,
        )

    await client.answer_inline_query(query.id, results=[result], cache_time=300)
