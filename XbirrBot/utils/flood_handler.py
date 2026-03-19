import asyncio
from typing import Any, Callable

from pyrogram.errors import FloodWait

import config
from XbirrBot.logging import LOGGER


class FloodWaitHandler:
    def __init__(self, max_retries: int = None, base_delay: float = None):
        self.max_retries = max_retries or getattr(config, 'MAX_RETRIES_ON_FLOODWAIT', 3)
        self.base_delay = base_delay or getattr(config, 'FLOODWAIT_BASE_DELAY', 1.0)
        self._last_request_time = 0
        self._min_interval = getattr(config, 'MIN_INTERVAL_BETWEEN_REQUESTS', 0.1)

    async def execute_with_flood_protection(
        self,
        func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """Execute a function with FloodWait protection and retry logic."""
        for attempt in range(self.max_retries):
            try:
                await asyncio.sleep(self._min_interval)
                result = await func(*args, **kwargs)
                return result

            except FloodWait as fw:
                wait_time = int(fw.value)
                LOGGER(__name__).warning(
                    f"FloodWait detected: waiting {wait_time}s "
                    f"(attempt {attempt + 1}/{self.max_retries})"
                )

                if wait_time > 300:
                    LOGGER(__name__).error(f"FloodWait too long ({wait_time}s), skipping request")
                    raise fw

                await asyncio.sleep(wait_time)

            except Exception as e:
                if attempt == self.max_retries - 1:
                    LOGGER(__name__).error(f"Function failed after {self.max_retries} attempts: {e}")
                    raise e
                LOGGER(__name__).warning(f"Attempt {attempt + 1} failed: {e}, retrying...")
                await asyncio.sleep(self.base_delay * (2 ** attempt))

        raise Exception(f"Function failed after {self.max_retries} attempts")


# Global instance
flood_handler = FloodWaitHandler()


async def safe_execute(func: Callable, *args, **kwargs) -> Any:
    """Convenience function to execute any function with FloodWait protection."""
    return await flood_handler.execute_with_flood_protection(func, *args, **kwargs)


async def safe_send_photo(client, chat_id: int, photo: str, **kwargs) -> Any:
    """Safely send a photo with FloodWait protection."""
    return await safe_execute(client.send_photo, chat_id, photo, **kwargs)


async def safe_send_message(client, chat_id: int, text: str, **kwargs) -> Any:
    """Safely send a message with FloodWait protection."""
    return await safe_execute(client.send_message, chat_id, text, **kwargs)


async def safe_edit_message_text(client, chat_id: int, message_id: int, text: str, **kwargs) -> Any:
    """Safely edit a message with FloodWait protection."""
    return await safe_execute(client.edit_message_text, chat_id, message_id, text, **kwargs)
