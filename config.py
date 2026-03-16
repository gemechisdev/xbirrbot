"""
Bot Configuration
=================
Central configuration loaded from environment variables.
All secrets must be set via .env or environment — never hardcode them.

BOT_NAME is optional; when empty the bot's display name is read from the
Telegram token at startup (via ``app.get_me()``).
"""

import os
import re
from os import getenv

from pyrogram import filters
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Telegram API credentials (from https://my.telegram.org/apps)
# ---------------------------------------------------------------------------
API_ID = int(getenv("API_ID", "0"))
API_HASH = getenv("API_HASH", "")

# Bot token from @BotFather
BOT_TOKEN = getenv("BOT_TOKEN", "")

# ---------------------------------------------------------------------------
# MongoDB connection string (from https://cloud.mongodb.com)
# ---------------------------------------------------------------------------
MONGO_DB_URI = getenv("MONGO_DB_URI", "")

# ---------------------------------------------------------------------------
# Bot identity — leave empty to auto-detect from the bot token
# ---------------------------------------------------------------------------
BOT_NAME = getenv("BOT_NAME", "")

# ---------------------------------------------------------------------------
# Owner & logging
# ---------------------------------------------------------------------------
OWNER_ID = int(getenv("OWNER_ID", "0"))
LOGGER_ID = int(getenv("LOGGER_ID", "0"))

# ---------------------------------------------------------------------------
# Optional userbot / assistant sessions (Pyrogram v2 string sessions)
# ---------------------------------------------------------------------------
STRING_SESSION = getenv("STRING_SESSION", None)
STRING1 = getenv("STRING_SESSION", None)
STRING2 = getenv("STRING_SESSION2", None)
STRING3 = getenv("STRING_SESSION3", None)
STRING4 = getenv("STRING_SESSION4", None)
STRING5 = getenv("STRING_SESSION5", None)
USERBOT_ENABLED = os.environ.get("USERBOT_ENABLED", "").lower() in (
    "true",
    "1",
    "yes",
)

# Disable userbot automatically when no session string is provided
if USERBOT_ENABLED and not STRING_SESSION:
    USERBOT_ENABLED = False

# ---------------------------------------------------------------------------
# Support links
# ---------------------------------------------------------------------------
SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL", "")
SUPPORT_CHAT = getenv("SUPPORT_CHAT", "")

# ---------------------------------------------------------------------------
# Git-based updates
# ---------------------------------------------------------------------------
UPSTREAM_REPO = getenv("UPSTREAM_REPO", "")
UPSTREAM_BRANCH = getenv("UPSTREAM_BRANCH", "main")
GIT_TOKEN = getenv("GIT_TOKEN", None)

# ---------------------------------------------------------------------------
# Appearance
# ---------------------------------------------------------------------------
START_IMG_URL = getenv("START_IMG_URL", "")
STATS_IMG_URL = getenv("STATS_IMG_URL", "")

# ---------------------------------------------------------------------------
# AI / Ask command (optional)
# ---------------------------------------------------------------------------
AI_API_BASE_URL = getenv(
    "AI_API_BASE_URL",
    "https://api.cloudflare.com/client/v4/accounts/76337e1f19ba4c9ce04ad20784b80ab7/ai/run/",
)
AI_API_TOKEN = getenv("AI_API_TOKEN", "")

# ---------------------------------------------------------------------------
# Assistant behaviour
# ---------------------------------------------------------------------------
AUTO_LEAVING_ASSISTANT = bool(getenv("AUTO_LEAVING_ASSISTANT", False))

# ---------------------------------------------------------------------------
# Runtime sets — populated at startup
# ---------------------------------------------------------------------------
BANNED_USERS = filters.user()
adminlist = {}

# ---------------------------------------------------------------------------
# URL validation helpers
# ---------------------------------------------------------------------------
if SUPPORT_CHANNEL:
    if not re.match("(?:http|https)://", SUPPORT_CHANNEL):
        raise SystemExit(
            "[ERROR] - SUPPORT_CHANNEL must start with https://"
        )

if SUPPORT_CHAT:
    if not re.match("(?:http|https)://", SUPPORT_CHAT):
        raise SystemExit(
            "[ERROR] - SUPPORT_CHAT must start with https://"
        )
