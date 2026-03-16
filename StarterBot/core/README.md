# ⚙️ StarterBot Core

The `core/` package contains the foundational infrastructure that powers the bot — client initialization, database connections, directory management, and git operations.

---

## Modules

### `bot.py` — Hotty Class

The main bot client. `Hotty` extends `pyrogram.Client` (provided by pyrotgfork) with robust startup logic, retry mechanisms, and FloodWait handling.

```python
class Hotty(Client):
    def __init__(self):
        super().__init__(
            name="StarterBot",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            in_memory=True,
            max_concurrent_transmissions=7,
        )

    async def start(self):
        # Starts with up to 3 retries and exponential backoff
        # On success, populates: self.id, self.name, self.username, self.mention
        # Sends startup notification to LOGGER_ID
        # Verifies bot is admin in log channel
```

**Error Handling:**
- **FloodWait** — Waits for the specified duration + 30s buffer, then retries
- **AUTH_KEY_DUPLICATED / 406** — Session active elsewhere; raises immediately
- **Connection Errors (OSError, ConnectionError)** — Retries with exponential backoff

---

### `dir.py` — Directory Initialization

Creates required directories on startup.

```python
REQUIRED_DIRS = ["downloads", "cache"]

def dirr():
    """Create all required directories if they don't exist."""
    for name in REQUIRED_DIRS:
        os.makedirs(name, exist_ok=True)
```

Called during package initialization in `StarterBot/__init__.py`.

---

### `git.py` — Git Operations

Provides git utilities for auto-updates and dependency installation.

```python
def install_req(cmd: str):
    """Run a shell command (e.g., pip install) via subprocess."""

# Used for:
# - Pulling updates from UPSTREAM_REPO
# - Installing new dependencies after updates
```

---

### `mongo.py` — MongoDB Connection Setup

Establishes both async (Motor) and sync (PyMongo) database connections.

```python
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import MongoClient

# Async client (for handlers and async code)
_mongo_async_ = AsyncIOMotorClient(
    MONGO_DB_URI,
    serverSelectionTimeoutMS=5000,
    connectTimeoutMS=10000,
    socketTimeoutMS=20000,
    retryWrites=True,
    maxPoolSize=10,
    minPoolSize=1,
)
motor_db = _mongo_async_[BOT_NAME]

# Sync client (for startup/initialization code)
_mongo_sync_ = MongoClient(MONGO_DB_URI)
pymongodb = _mongo_sync_[BOT_NAME]

# Default alias
mongodb = motor_db
```

**Connection Settings:**
| Setting | Value | Purpose |
|---|---|---|
| `serverSelectionTimeoutMS` | 5000 | Max wait for server selection |
| `connectTimeoutMS` | 10000 | Max wait for initial connection |
| `socketTimeoutMS` | 20000 | Max wait for socket operations |
| `retryWrites` | True | Auto-retry failed writes |
| `maxPoolSize` | 10 | Max concurrent connections |
| `minPoolSize` | 1 | Min connections kept alive |

---

### `userbot.py` — Optional Userbot Client

A secondary Pyrogram client that uses a user account (string session) instead of a bot token. Useful for operations that require user-level access.

```python
class Userbot(Client):
    def __init__(self):
        super().__init__(
            name="StarterBotUserbot",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=config.STRING_SESSION,
            no_updates=True,  # Don't listen for incoming updates
        )

    async def start(self):
        # Start the userbot client

    async def stop(self):
        # Gracefully disconnect
```

**Requirements:**
- `STRING_SESSION` must be set in environment
- `USERBOT_ENABLED` must be `true`

The userbot is only instantiated when enabled. Access it via:

```python
from StarterBot import userbot

if userbot:
    await userbot.send_message(chat_id, "Message from userbot")
```

---

## Adding a New Core Module

To add a new core component (e.g., a Redis connection):

### 1. Create the module

Create `StarterBot/core/redis.py`:

```python
"""Redis connection setup for caching."""

import redis.asyncio as redis

from config import REDIS_URL


redis_client = None


async def init_redis():
    """Initialize the Redis connection."""
    global redis_client
    redis_client = redis.from_url(
        REDIS_URL,
        decode_responses=True,
    )
    await redis_client.ping()
    print("Connected to Redis")


async def close_redis():
    """Close the Redis connection."""
    if redis_client:
        await redis_client.close()
```

### 2. Export from `core/__init__.py`

```python
from .redis import redis_client, init_redis, close_redis
```

### 3. Initialize during startup

In `StarterBot/__main__.py`, call `init_redis()` during the `init()` coroutine:

```python
from StarterBot.core import init_redis, close_redis

async def init():
    # ... existing startup code ...
    await init_redis()
    # ... rest of startup ...
```

### 4. Add the config variable

In `config.py`:

```python
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
```

And in `.env.example`:

```env
REDIS_URL=redis://localhost:6379
```
