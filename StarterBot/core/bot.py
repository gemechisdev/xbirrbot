"""
Bot Client Module for StarterBot.

Provides the main Pyrogram Client subclass used by the bot.
Connection retry logic is handled externally by the caller
(see ``_start_client_with_retry`` in ``__main__``).
"""

from pyrogram import Client, errors
from pyrogram.enums import ChatMemberStatus

import config

from ..logging import LOGGER

logger = LOGGER(__name__)


class Hotty(Client):
    """Main bot client for StarterBot (Pyrogram).

    Connects using BOT_TOKEN and sends a startup notification
    to the configured LOGGER_ID chat.
    """

    def __init__(self):
        if not config.BOT_TOKEN:
            raise SystemExit(
                "[ERROR] BOT_TOKEN is required for bot authorization. "
                "Set it in your .env file (get one from @BotFather)."
            )
        bot_name = config.BOT_NAME or "StarterBot"
        logger.info(f"Starting {bot_name}...")
        super().__init__(
            name=bot_name,
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            in_memory=True,
            max_concurrent_transmissions=7,
        )

    async def start(self):
        """Start the bot and initialise identity attributes.

        Connection errors, flood-waits, and retries are handled by the
        caller (``_start_client_with_retry``).  This method performs a
        single start attempt and lets exceptions propagate.
        """
        await super().start()
        self.id = self.me.id
        self.name = (
            self.me.first_name + " " + (self.me.last_name or "")
        ).strip()
        self.username = self.me.username
        self.mention = self.me.mention

        if not config.LOGGER_ID:
            logger.warning(
                "LOGGER_ID is not set — skipping log channel notifications."
            )
        else:
            # Resolve the log channel peer so Pyrogram can interact with it.
            # This is necessary when using in_memory sessions because there
            # is no persisted peer cache from previous runs.
            try:
                await self.get_chat(config.LOGGER_ID)
            except Exception as ex:
                logger.warning(
                    f"Could not resolve LOGGER_ID ({config.LOGGER_ID}): {ex}. "
                    "Make sure the bot has been added to the log channel/group."
                )

            # Send startup notification to the log channel/group.
            try:
                await self.send_message(
                    chat_id=config.LOGGER_ID,
                    text=(
                        f"<b>» {self.mention} started</b>\n\n"
                        f"ID: <code>{self.id}</code>\n"
                        f"Name: {self.name}\n"
                        f"Username: @{self.username}"
                    ),
                )
            except (errors.ChannelInvalid, errors.PeerIdInvalid):
                logger.error(
                    "Bot cannot access the log group/channel. "
                    "Make sure the bot has been added to LOGGER_ID."
                )
            except Exception as ex:
                logger.error(
                    f"Failed to send startup message to log channel: "
                    f"{type(ex).__name__}"
                )

            # Verify the bot is an admin in the log channel.
            try:
                member = await self.get_chat_member(config.LOGGER_ID, self.id)
                if member.status != ChatMemberStatus.ADMINISTRATOR:
                    logger.error(
                        "Please promote the bot as an admin in the log "
                        "group/channel."
                    )
            except Exception as ex:
                logger.error(
                    f"Could not verify admin status in LOGGER_ID "
                    f"({config.LOGGER_ID}): {ex}"
                )

        # Update config.BOT_NAME with the actual name from Telegram
        if not config.BOT_NAME:
            config.BOT_NAME = self.name
        logger.info(f"{self.name} started")

    async def stop(self):
        """Gracefully stop the bot client."""
        await super().stop()
        logger.info(f"{self.name} stopped.")
