from pyrogram import filters
from pyrogram.types import Message

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.simple_concurrent_wrapper import simple_concurrent_manager


@app.on_message(filters.command(["concurrent"]) & SUDOERS)
async def concurrent_stats_cmd(client, message: Message):
    stats = simple_concurrent_manager.get_stats()
    text = (
        "<b>⚡ Concurrent Task Stats</b>\n\n"
        f"<b>Active tasks:</b> <code>{stats['active_tasks']}</code>\n"
        f"<b>Total commands processed:</b> <code>{stats['total_commands']}</code>\n"
        f"<b>Max concurrent:</b> <code>{stats['max_concurrent']}</code>\n"
    )
    if stats["command_stats"]:
        text += "\n<b>Command breakdown:</b>\n"
        for cmd, count in sorted(stats["command_stats"].items(), key=lambda x: x[1], reverse=True)[:10]:
            text += f"  • <code>{cmd}</code>: {count}\n"
    await message.reply_text(text)
