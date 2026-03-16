from StarterBot.core.bot import Hotty
from StarterBot.core.dir import dirr
from StarterBot.misc import dbb
from .logging import LOGGER

dirr()
dbb()

app = Hotty()

# Optional userbot — only loaded if USERBOT_ENABLED=True in config
from config import USERBOT_ENABLED

if USERBOT_ENABLED:
    try:
        from StarterBot.core.userbot import Userbot

        userbot = Userbot()
    except Exception as exc:
        LOGGER(__name__).warning(
            f"Failed to initialise userbot, disabling: {exc}"
        )
        userbot = None
else:
    userbot = None
