"""Restart command plugin.

Cleans up temporary ``downloads/`` and ``cache/`` directories, then exits
the process cleanly with code 0.  The host process manager (``main.py``)
detects the exit and automatically spawns a fresh bot instance.

Using ``os._exit(0)`` rather than ``os.system("kill -9 ...")`` ensures:
* The current process terminates immediately with no further updates
  processed, preventing duplicate responses on restart.
* The asyncio event loop is not given a chance to deliver pending callbacks.
* ``main.py`` sees a clean exit code 0 and restarts the bot normally.
"""
import os
import shutil

from pyrogram import filters

from XbirrBot import app
from XbirrBot.misc import SUDOERS
from XbirrBot.utils.decorators.language import language
from XbirrBot.logging import LOGGER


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
    """Clean up temp dirs and exit so the process manager restarts the bot."""
    await message.reply_text(_["server_8"].format(app.mention))
    for path in ("downloads", "cache"):
        try:
            shutil.rmtree(path, ignore_errors=True)
        except Exception as e:
            LOGGER(__name__).error(f"Cleanup error removing {path!r}: {e}")
    LOGGER(__name__).info("Restart requested — exiting cleanly.")
    # os._exit bypasses the asyncio event loop so no further Telegram updates
    # are processed after the reply above, preventing duplicate responses.
    os._exit(0)
