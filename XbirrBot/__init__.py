from XbirrBot.core.bot import Hotty
from XbirrBot.core.dir import dirr
from XbirrBot.misc import dbb
from .logging import LOGGER

dirr()
dbb()

app = Hotty()

# Optional userbot — only loaded if USERBOT_ENABLED=True in config
from config import USERBOT_ENABLED

if USERBOT_ENABLED:
    try:
        from XbirrBot.core.userbot import Userbot

        userbot = Userbot()
    except Exception as exc:
        LOGGER(__name__).warning(
            f"Failed to initialise userbot, disabling: {exc}"
        )
        userbot = None
else:
    userbot = None
