# 📦 StarterBot — Main Bot Package

This is the core package that powers the StarterBot Telegram bot. It contains the bot client, plugin system, utilities, and all command handlers.

---

## How It Works

### Bootstrap (`__init__.py`)

The `__init__.py` file is the package entry point. When `StarterBot` is imported, it:

1. **Initializes directories** — Creates `downloads/` and `cache/` folders via `dirr()`
2. **Loads database cache** — Pre-populates in-memory caches for sudo users via `dbb()`
3. **Creates the bot client** — Instantiates the `Hotty` class (Pyrogram Client subclass)
4. **Optionally creates a userbot** — If `USERBOT_ENABLED=True`, creates a `Userbot` client

```python
from StarterBot.core.bot import Hotty
from StarterBot.core.dir import dirr
from StarterBot.misc import dbb

# 1. Create required directories
dirr()

# 2. Initialize database caches
dbb()

# 3. Create the main bot client
app = Hotty()

# 4. Optional userbot
if USERBOT_ENABLED:
    from StarterBot.core.userbot import Userbot
    userbot = Userbot()
else:
    userbot = None
```

After this, `app` (the bot client) and `userbot` (optional) are available for import throughout the codebase:

```python
from StarterBot import app, userbot
```

---

### Entry Point (`__main__.py`)

Running `python -m StarterBot` executes `__main__.py`, which orchestrates the full bot lifecycle:

#### Startup Sequence

```
1. Setup crash signal handlers (SIGSEGV, SIGABRT)
2. Load sudo users from MongoDB into memory
3. Start the bot client with retry logic
   ├── Handles FloodWait (waits + buffer)
   ├── Handles AUTH_KEY_DUPLICATED (raises immediately)
   └── Retries on connection errors (exponential backoff)
4. Optionally start the userbot client
5. Auto-import all plugin modules from ALL_MODULES
6. Send startup notification to LOGGER_ID
7. Start background connection health monitor (every 60s)
8. Enter idle loop (listen for messages)
```

#### Graceful Shutdown

On receiving a stop signal, the bot:
- Stops the health monitor
- Disconnects the bot client
- Disconnects the userbot (if active)
- Logs the shutdown

#### Key Functions

| Function | Description |
|---|---|
| `init()` | Main async coroutine — runs the full startup sequence |
| `get_memory_usage()` | Returns RSS/VMS memory in MB + percentage |
| `get_disk_usage()` | Returns `downloads/` directory size in MB |
| `_start_client_with_retry()` | Starts a Pyrogram client with up to 3 retries |
| `_handle_flood_wait()` | Parses FloodWait errors and sleeps accordingly |
| `connection_health_monitor()` | Background task checking bot connectivity |

---

## Package Exports

```python
from StarterBot import app       # Main bot client (Hotty instance)
from StarterBot import userbot   # Optional userbot client (or None)
```

---

## Sub-Packages

| Directory | Description |
|---|---|
| [`core/`](core/README.md) | Bot client, database connections, directory setup, git operations |
| [`plugins/`](plugins/) | Auto-loaded command handlers organized by category |
| [`utils/`](utils/) | Utilities: rate limiters, decorators, database abstraction, formatters |
| [`assets/`](assets/README.md) | Static files: fonts, images, templates |
