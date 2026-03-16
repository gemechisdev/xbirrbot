import logging

from pyrogram.enums import ParseMode

from StarterBot import app
from StarterBot.utils.database import is_on_off
from config import LOGGER_ID

logger = logging.getLogger(__name__)


async def activity_log(message, action: str):
    """Log generic bot activity to the configured logger chat."""
    if await is_on_off(2):
        logger_text = f"""<b>{app.mention} Activity Log</b>

<b>Chat ID:</b> <code>{message.chat.id}</code>
<b>Chat Name:</b> {message.chat.title}
<b>Chat Username:</b> @{message.chat.username}

<b>User ID:</b> <code>{message.from_user.id}</code>
<b>Name:</b> {message.from_user.mention}
<b>Username:</b> @{message.from_user.username}

<b>Action:</b> {action}"""
        if message.chat.id != LOGGER_ID:
            try:
                await app.send_message(
                    chat_id=LOGGER_ID,
                    text=logger_text,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            except Exception:
                pass
