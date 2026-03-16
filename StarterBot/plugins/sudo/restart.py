import os
import shutil

from pyrogram import filters

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.decorators.language import language
from StarterBot.logging import LOGGER


@app.on_message(
    filters.command(
        ["getlog", "logs", "getlogs"],
        prefixes=["/", "!", "%", ",", "", ".", "@", "#"],
    )
    & SUDOERS
)
@language
async def log_cmd(client, message, _):
    try:
        await message.reply_document(document="log.txt")
    except Exception as e:
        LOGGER(__name__).error(f"Error sending log file: {e}")
        await message.reply_text(_["server_1"])


@app.on_message(filters.command(["restart"]) & SUDOERS)
@language
async def restart_cmd(client, message, _):
    response = await message.reply_text(
        _["server_8"].format(app.mention)
    )
    try:
        shutil.rmtree("downloads", ignore_errors=True)
        shutil.rmtree("cache", ignore_errors=True)
    except Exception as e:
        LOGGER(__name__).error(f"Cleanup error: {e}")
    os.system(f"kill -9 {os.getpid()} && bash start")
