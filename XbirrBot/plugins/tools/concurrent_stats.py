from pyrogram import filters
from pyrogram.types import Message

from XbirrBot import app
from XbirrBot.misc import SUDOERS
from XbirrBot.utils.decorators.language import language
from XbirrBot.utils.simple_concurrent_wrapper import simple_concurrent_manager


@app.on_message(filters.command("concurrent") & SUDOERS)
@language
async def concurrent_stats_cmd(client, message: Message, _):
    stats = simple_concurrent_manager.get_stats()
    text = _["concurrent_stats_1"].format(
        stats["active_tasks"],
        stats["total_commands"],
        stats["max_concurrent"],
    )
    if stats["command_stats"]:
        text += _["concurrent_stats_2"]
        for cmd, count in sorted(
            stats["command_stats"].items(), key=lambda x: x[1], reverse=True
        )[:10]:
            text += _["concurrent_stats_3"].format(cmd, count)
    await message.reply_text(text)
