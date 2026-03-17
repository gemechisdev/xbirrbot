"""
File operations with connection error handling and retry logic.
"""
import asyncio
import logging
from typing import Optional, Any
from pyrogram.errors import FloodWait

logger = logging.getLogger(__name__)


async def safe_download_media(client, file_id: str, file_name: Optional[str] = None, max_retries: int = 3) -> Optional[str]:
    if not file_id:
        logger.error("Invalid file_id: file_id is None or empty")
        return None
    retry_delay = 2
    for attempt in range(max_retries):
        try:
            result = await client.download_media(file_id, file_name=file_name)
            return result
        except TypeError as e:
            logger.error(f"TypeError during download: {e}.")
            return None
        except OSError as e:
            if "Connection lost" in str(e) or "socket" in str(e).lower():
                logger.warning(f"Connection lost during download (attempt {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    await asyncio.sleep(wait_time)
                else:
                    return None
            else:
                logger.error(f"OSError during download: {e}")
                return None
        except FloodWait as fw:
            await asyncio.sleep(int(fw.value))
        except Exception as e:
            logger.error(f"Download error (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_delay * (2 ** attempt))
            else:
                return None
    return None


async def safe_send_photo(client, chat_id: int, photo: str, **kwargs) -> Optional[Any]:
    max_retries = 3
    retry_delay = 2
    for attempt in range(max_retries):
        try:
            return await client.send_photo(chat_id, photo, **kwargs)
        except FloodWait as fw:
            await asyncio.sleep(int(fw.value))
        except Exception as e:
            logger.error(f"Send photo error (attempt {attempt + 1}/{max_retries}): {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(retry_delay * (2 ** attempt))
            else:
                return None
    return None
