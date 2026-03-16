"""
Optional Userbot Module for StarterBot.

This module provides a Pyrogram userbot client that can be used
for operations requiring a user account (not a bot account).

Enable by setting USERBOT_ENABLED=True in your .env file
and providing a valid STRING_SESSION.
"""

from pyrogram import Client
from config import API_ID, API_HASH, STRING_SESSION, BOT_NAME
from StarterBot.logging import LOGGER

logger = LOGGER(__name__)


class Userbot(Client):
    """Optional userbot client for StarterBot.

    Requires STRING_SESSION to be set in environment.
    Enable with USERBOT_ENABLED=True in config.
    """

    def __init__(self):
        if not STRING_SESSION:
            raise ValueError(
                "STRING_SESSION is required for the userbot. "
                "Set it in your .env file or disable the userbot "
                "by setting USERBOT_ENABLED=False."
            )
        super().__init__(
            name=f"{BOT_NAME}Userbot",
            api_id=API_ID,
            api_hash=API_HASH,
            session_string=STRING_SESSION,
            no_updates=True,
        )

    async def start(self):
        try:
            await super().start()
            logger.info(
                f"Userbot started as {self.me.first_name} "
                f"(ID: {self.me.id})"
            )
            return self
        except Exception as e:
            logger.error(f"Failed to start userbot: {e}")
            raise

    async def stop(self):
        try:
            await super().stop()
            logger.info("Userbot stopped successfully")
        except Exception as e:
            logger.warning(f"Error stopping userbot: {e}")
