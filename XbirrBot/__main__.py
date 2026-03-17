"""
XbirrBot — Main entry point
==============================
Starts the Pyrogram bot (and optional userbot), loads all plugin modules,
and idles until a shutdown signal is received.
"""

import asyncio
import importlib
import json
import os
import signal
import sys
import traceback
from urllib.parse import urlencode
from urllib.request import urlopen

import psutil
from pyrogram import idle

import config
from config import USERBOT_ENABLED, LOGGER_ID, BOT_TOKEN
from XbirrBot import app, userbot, LOGGER
from XbirrBot.misc import sudo
from XbirrBot.plugins import ALL_MODULES


# ---------------------------------------------------------------------------
# Diagnostics helpers
# ---------------------------------------------------------------------------

def get_memory_usage():
    """Return current process memory usage in MB."""
    try:
        proc = psutil.Process(os.getpid())
        mem = proc.memory_info()
        return {
            "rss": mem.rss / 1024 / 1024,
            "vms": mem.vms / 1024 / 1024,
            "percent": proc.memory_percent(),
        }
    except Exception as e:
        LOGGER(__name__).error(f"Error reading memory usage: {e}")
        return {"rss": 0, "vms": 0, "percent": 0}


def get_disk_usage():
    """Return disk space consumed by the downloads directory."""
    try:
        downloads_dir = os.path.join(os.getcwd(), "downloads")
        total_size = 0
        if os.path.exists(downloads_dir):
            for root, _dirs, files in os.walk(downloads_dir):
                for f in files:
                    try:
                        total_size += os.path.getsize(os.path.join(root, f))
                    except OSError:
                        pass
        return {"downloads_mb": total_size / 1024 / 1024}
    except Exception as e:
        LOGGER(__name__).error(f"Error reading disk usage: {e}")
        return {"downloads_mb": 0}


# ---------------------------------------------------------------------------
# Flood-wait / retry helpers
# ---------------------------------------------------------------------------

async def _handle_flood_wait(error, attempt, max_retries, component):
    """Parse Telegram flood-wait errors and sleep accordingly."""
    import re

    msg = str(error)
    wait = None

    for pattern in [
        r"A wait of\s+(\d+)\s+seconds",
        r"FLOOD_WAIT_(\d+)",
        r"(\d+)\s*seconds?",
    ]:
        m = re.search(pattern, msg)
        if m:
            wait = int(m.group(1))
            break

    wait = (wait or 60) + 5  # small safety buffer

    LOGGER(__name__).warning(
        f"{component} flood-wait (attempt {attempt + 1}/{max_retries}), "
        f"sleeping {wait}s …"
    )
    if attempt < max_retries - 1:
        await asyncio.sleep(wait)
        return True
    return False


async def _start_client_with_retry(client, name, max_retries=3, base_delay=1,
                                   critical=True):
    """Start a Pyrogram client with retry logic for flood-wait and connection errors.

    Parameters
    ----------
    client : pyrogram.Client
        The Pyrogram client instance to start.
    name : str
        Human-readable label used in log messages (e.g. ``"Bot"``).
    max_retries : int
        Maximum number of start attempts before giving up.
    base_delay : int | float
        Base delay in seconds for exponential back-off between retries.
    critical : bool
        When *True* (default), AUTH_KEY_DUPLICATED raises ``SystemExit``.
        Set to *False* for non-essential clients (e.g. userbot) so that a
        failure only disables the client instead of killing the whole process.
    """
    for attempt in range(max_retries):
        try:
            await client.start()
            LOGGER(__name__).info(f"{name} started successfully!")
            return True
        except (OSError, ConnectionError) as e:
            LOGGER(__name__).error(
                f"Connection error starting {name} "
                f"(attempt {attempt + 1}/{max_retries}): {e}"
            )
            if attempt < max_retries - 1:
                wait = base_delay * (2 ** attempt)
                await asyncio.sleep(wait)
            else:
                raise
        except Exception as e:
            msg = str(e)
            if "AUTH_KEY_DUPLICATED" in msg or "406" in msg:
                LOGGER(__name__).critical(
                    f"AUTH_KEY_DUPLICATED for {name}! "
                    "Wait for the previous deployment to stop or use a new session."
                )
                if critical:
                    raise SystemExit(f"AUTH_KEY_DUPLICATED on {name}")
                raise
            if "FLOOD_WAIT" in msg or "420" in msg:
                if await _handle_flood_wait(e, attempt, max_retries, name):
                    continue
                raise
            LOGGER(__name__).error(
                f"Error starting {name} "
                f"(attempt {attempt + 1}/{max_retries}): {e}"
            )
            if attempt < max_retries - 1:
                wait = base_delay * (2 ** attempt)
                await asyncio.sleep(wait)
            else:
                raise
    return False


def _is_peer_id_invalid_error(error: Exception) -> bool:
    """Return True when an exception indicates an invalid/unresolved Telegram peer."""
    message = str(error).lower()
    return "peer id invalid" in message or "peer_id_invalid" in message


async def _send_startup_message_via_bot_api(chat_id: int, text: str) -> bool:
    """Fallback startup notification using Telegram Bot API."""
    if not BOT_TOKEN:
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = urlencode(
        {"chat_id": str(chat_id), "text": text, "parse_mode": "HTML"}
    ).encode()

    def _post():
        with urlopen(url, data=payload, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    result = await asyncio.to_thread(_post)
    if not result.get("ok"):
        description = result.get("description", "Unknown Telegram Bot API error")
        raise RuntimeError(description)

    return True


# ---------------------------------------------------------------------------
# Connection health monitor
# ---------------------------------------------------------------------------

async def connection_health_monitor():
    """Periodically verify the bot (and optional userbot) connection."""
    while True:
        await asyncio.sleep(60)
        try:
            if not app.is_connected:
                LOGGER(__name__).warning("Bot disconnected — reconnecting …")
                await _start_client_with_retry(app, "Bot")
        except Exception as e:
            LOGGER(__name__).error(f"Bot reconnect error: {e}")

        if USERBOT_ENABLED and userbot:
            try:
                if hasattr(userbot, "check_and_reconnect"):
                    await userbot.check_and_reconnect()
                elif not userbot.is_connected:
                    LOGGER(__name__).warning("Userbot disconnected — reconnecting …")
                    await _start_client_with_retry(
                        userbot, "Userbot", critical=False
                    )
            except Exception as e:
                LOGGER(__name__).error(f"Userbot reconnect error: {e}")


# ---------------------------------------------------------------------------
# Main initialisation
# ---------------------------------------------------------------------------

async def init():
    LOGGER(__name__).info("Starting bot initialisation …")

    # Load sudo users from the database
    await sudo()

    # Start bot client
    await _start_client_with_retry(app, "Bot")

    # Optionally start userbot
    if USERBOT_ENABLED and userbot:
        try:
            await _start_client_with_retry(
                userbot, "Userbot", critical=False
            )
        except Exception as e:
            LOGGER(__name__).warning(
                f"Userbot failed to start, continuing without it: {e}"
            )

    # Import all plugin modules
    for module in ALL_MODULES:
        importlib.import_module("XbirrBot.plugins" + module)
    LOGGER("XbirrBot.plugins").info("All plugin modules imported.")

    # Log diagnostics
    mem = get_memory_usage()
    disk = get_disk_usage()
    LOGGER(__name__).info(
        f"Memory: {mem['rss']:.1f} MB RSS ({mem['percent']:.1f}%%) | "
        f"Downloads disk: {disk['downloads_mb']:.1f} MB"
    )

    # Send startup notification to the log channel
    if LOGGER_ID:
        startup_text = f"<b>{app.mention}</b> started successfully!"
        try:
            await app.send_message(LOGGER_ID, startup_text)
        except Exception as e:
            LOGGER(__name__).warning(f"Could not send startup message: {e}")
            if _is_peer_id_invalid_error(e):
                try:
                    sent = await _send_startup_message_via_bot_api(
                        LOGGER_ID, startup_text
                    )
                    if sent:
                        LOGGER(__name__).info(
                            "Startup message sent via Bot API fallback."
                        )
                except Exception as fallback_error:
                    LOGGER(__name__).warning(
                        f"Bot API fallback for startup message failed: {fallback_error}"
                    )

    LOGGER(__name__).info(f"{app.name} started successfully!")

    # Background tasks
    asyncio.create_task(connection_health_monitor())

    await idle()

    # Graceful shutdown
    LOGGER(__name__).info("Shutting down …")
    await app.stop()
    if userbot and getattr(userbot, "is_connected", False):
        await userbot.stop()
    LOGGER(__name__).info("Bye.")


# ---------------------------------------------------------------------------
# Crash signal handlers
# ---------------------------------------------------------------------------

def _crash_signal_handler(sig, frame):
    """Log a stack trace on SIGSEGV / SIGABRT before re-raising."""
    names = {signal.SIGSEGV: "SIGSEGV", signal.SIGABRT: "SIGABRT"}
    name = names.get(sig, f"Signal {sig}")
    LOGGER(__name__).critical(f"CRASH — received {name}")
    for line in traceback.format_stack(frame):
        LOGGER(__name__).critical(line.strip())
    signal.signal(sig, signal.SIG_DFL)
    os.kill(os.getpid(), sig)


def _setup_signal_handlers():
    for sig in (signal.SIGSEGV, signal.SIGABRT):
        try:
            signal.signal(sig, _crash_signal_handler)
        except (ValueError, OSError):
            pass
    LOGGER(__name__).info("Crash signal handlers configured.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    _setup_signal_handlers()
    try:
        asyncio.get_event_loop().run_until_complete(init())
    except KeyboardInterrupt:
        LOGGER(__name__).info("Stopped by user (KeyboardInterrupt).")
    except SystemExit as e:
        LOGGER(__name__).critical(f"SystemExit: {e.code}")
        raise
    except Exception as e:
        LOGGER(__name__).critical(f"Unhandled exception: {type(e).__name__}: {e}")
        LOGGER(__name__).critical(traceback.format_exc())
        sys.exit(1)
