# Architecture Overview

## 1. Project Summary

XbirrBot is a Telegram bot built in Python. It runs as **two co-operative processes**:

| Process | Role |
|---|---|
| **Supervisor** (`main.py`) | Lightweight HTTP server (health/keep-alive) + subprocess manager that spawns and auto-restarts the bot |
| **Bot** (`XbirrBot/`) | Async Telegram client that connects to the platform, loads plugins, and handles incoming events |

The split keeps the HTTP keep-alive endpoint (required by some hosting platforms) independent from the bot logic, so a bot crash never takes down the health endpoint, and vice-versa.

---

## 2. Directory Tree

```
xbirrbot/
├── main.py                  # Process 1 – supervisor + HTTP server
├── config.py                # All runtime configuration (env → typed Python)
├── requirements.txt         # Python dependencies
├── Dockerfile               # Container image definition
├── .env.example             # Template for required environment variables
│
├── XbirrBot/                # Process 2 – the bot application package
│   ├── __init__.py          # Package bootstrap: dirs, DB, clients
│   ├── __main__.py          # Async entry point; loads plugins, idles
│   ├── logging.py           # Shared logging configuration
│   ├── misc.py              # Shared state (SUDOERS filter, boot time, in-memory DB)
│   │
│   ├── core/                # Infrastructure layer
│   │   ├── bot.py           # Primary Telegram client class (bot-account mode)
│   │   ├── userbot.py       # Optional secondary client (user-account mode)
│   │   ├── mongo.py         # MongoDB connection (async Motor + sync PyMongo)
│   │   └── dir.py           # Working-directory bootstrap
│   │
│   └── plugins/             # Feature modules – loaded dynamically at startup
│       ├── __init__.py      # Auto-discovers every .py file in subdirectories
│       └── <category>/      # One subdirectory per feature area
│           └── *.py         # Each file registers its own event handlers
│
├── strings/                 # Localisation / response string resources
├── tests/                   # Test suite
└── docs/                    # Project documentation
    └── IMPLEMENTATION/      # ← this document lives here
```

---

## 3. Configuration Loading

`config.py` is a plain Python module that is imported by every other module that needs settings.

**Flow:**

1. At import time, `python-dotenv` reads `.env` from the working directory and injects variables into `os.environ`.
2. Each setting is read with `os.getenv()` and cast to the appropriate Python type (e.g. `int`, `bool`, `str`).
3. Two runtime collections are initialised here as well: `BANNED_USERS` (a filter set) and `adminlist` (a dict). These are mutated at runtime by plugins without needing a DB round-trip for every check.
4. Validation of URL-format settings (support links) runs at import time and raises `SystemExit` immediately on bad input, failing fast before the network stack is touched.

**Key configuration groups:**

| Group | Variables |
|---|---|
| Messaging platform credentials | `API_ID`, `API_HASH`, `BOT_TOKEN` |
| Database | `MONGO_DB_URI` |
| Identity | `BOT_NAME`, `OWNER_ID`, `LOGGER_ID` |
| Optional user-account session | `STRING_SESSION`, `STRING_SESSION[2-5]`, `USERBOT_ENABLED` |
| AI integration | `AI_API_BASE_URL`, `AI_API_TOKEN` |
| Appearance | `START_IMG_URL`, `STATS_IMG_URL` |
| VCS / updates | `UPSTREAM_REPO`, `UPSTREAM_BRANCH`, `GIT_TOKEN` |

> In an aiogram + FastAPI project the equivalent pattern is a `Settings` class (using Pydantic `BaseSettings`) that reads from `.env` automatically and exposes all settings as typed attributes on a singleton instance.

---

## 4. Entry Point & Startup Sequence

### 4.1 Supervisor process (`main.py`)

```
python main.py
    │
    ├─► Start a background daemon thread running run_bot()
    │       └─► Loop forever:
    │               spawn  `python -m XbirrBot`  as a subprocess
    │               wait for exit / crash
    │               sleep 5 s  →  restart
    │
    └─► Start uvicorn (HTTP server) on 0.0.0.0:$PORT
            GET  /        → {"message": "XbirrBot is running"}
            GET  /health  → {"status": "healthy", "uptime_seconds": N}  or 503
            GET  /ping    → {"pong": "ok"}
            HEAD /ping    → 200
```

The HTTP server runs in the main thread; the bot subprocess runs in a daemon thread so that if uvicorn exits, the thread (and therefore the subprocess) is also torn down.

### 4.2 Bot process (`python -m XbirrBot`)

The `__main__.py` module is the async entry point. Execution order:

```
1.  Register crash signal handlers (SIGSEGV, SIGABRT → log stack trace)
2.  asyncio.get_event_loop().run_until_complete(init())
        │
        ├─ 2a.  await sudo()
        │           Read privileged user IDs from MongoDB → populate SUDOERS filter
        │
        ├─ 2b.  await _start_client_with_retry(bot_client, "Bot")
        │           Connect using bot-account credentials
        │           Resolve own identity (ID, name, username)
        │           Post startup notification to log channel
        │
        ├─ 2c.  [if USERBOT_ENABLED] await _start_client_with_retry(userbot, …)
        │           Connect using user-account session string
        │           Failure is non-fatal; bot continues without userbot
        │
        ├─ 2d.  for module in ALL_MODULES:
        │           importlib.import_module(module)
        │           (importing registers event handlers as a side-effect)
        │
        ├─ 2e.  Log memory and disk diagnostics
        │
        ├─ 2f.  Post "started successfully" to log channel
        │
        ├─ 2g.  asyncio.create_task(connection_health_monitor())
        │           Background coroutine; checks connectivity every 60 s
        │           and reconnects automatically if the connection dropped
        │
        └─ 2h.  await idle()   ← blocks until SIGTERM / KeyboardInterrupt
                    │
                    └─ Graceful shutdown:
                            await bot_client.stop()
                            await userbot.stop()   (if running)
```

### 4.3 Package bootstrap (`XbirrBot/__init__.py`)

`__init__.py` is executed the moment `import XbirrBot` runs (step 2b above triggers this). It performs synchronous pre-flight work so the async `init()` function starts with a clean environment:

```
dirr()          → ensure downloads/ and cache/ directories exist
dbb()           → initialise in-memory dict   (config.db = {})
app = Hotty()   → instantiate (but do NOT yet connect) the bot client
userbot = …     → instantiate optional user-account client (or None)
```

---

## 5. Bot Client vs Userbot Client

The project maintains **two distinct Telegram connection types**. Both subclass the same base messaging client, but they authenticate differently and serve different purposes.

### 5.1 Bot client (`core/bot.py` → `Hotty`)

| Attribute | Value |
|---|---|
| Authentication | Bot token (issued by the platform's bot-management service) |
| Permissions | Can only respond to events directed at the bot; cannot read arbitrary chats |
| Session storage | In-memory (no persistent session file needed) |
| Concurrency | Up to 7 simultaneous file transfers |
| Startup side-effect | Posts identity information to the configured log channel |

This is the **primary client** and is always required. A missing bot token causes an immediate `SystemExit`.

### 5.2 Userbot client (`core/userbot.py` → `Userbot`)

| Attribute | Value |
|---|---|
| Authentication | Serialised user-account session string (generated offline) |
| Permissions | Full user-account access — can join groups, read any message visible to that user, act as a member |
| Session storage | Decoded from the session string at runtime |
| Update handling | Disabled (`no_updates=True`) — used for outbound actions only |
| Enabled by | `USERBOT_ENABLED=True` **and** a non-empty `STRING_SESSION` in config |

The userbot is **optional**. A failure to start it is logged as a warning and the bot continues without it. The health monitor checks both connections every 60 s and reconnects if either drops.

> **aiogram equivalent:** aiogram uses only a single bot-token client. If you need a user-account session you would add a separate Telethon or Pyrogram client instance; the optional/non-fatal startup pattern shown here is a clean template for that.

---

## 6. Plugin Discovery and Loading

Plugins live under `XbirrBot/plugins/` and are organised into feature-area subdirectories (e.g. `admin/`, `utils/`, `fun/`). Each `.py` file in those subdirectories is one plugin.

### 6.1 Discovery (`plugins/__init__.py`)

At import time, the module uses `glob.glob` to find every `*.py` file one level below `plugins/`, converts the file paths to dotted module names, and stores the sorted list in `ALL_MODULES`.

```python
# Conceptual equivalent (pseudocode):
ALL_MODULES = sorted([
    path_to_dotted_module(f)
    for f in glob("plugins/*/*.py")
    if not f.endswith("__init__.py")
])
```

No explicit registration is needed; the glob is deterministic and re-runs on each cold start.

### 6.2 Loading (`__main__.py` step 2d)

During `init()`, each discovered module name is passed to `importlib.import_module()`. **Importing the module is the registration act**: each plugin file, at module scope, calls the client's decorator API to bind its handler functions to specific event types and filters. After the import returns, the handlers are permanently attached to the client's internal dispatch table.

```
importlib.import_module("XbirrBot.plugins.admin.ban")
    → executes module body
        → @app.on_message(filters.command("ban") & filters.group)
              async def ban_handler(client, message): …
                  # ↑ handler is now registered; import returns
```

### 6.3 Adding a new plugin

1. Create a new `.py` file inside any `plugins/<category>/` subdirectory.
2. Import `app` (and optionally `userbot`) from `XbirrBot`.
3. Decorate handler functions with the appropriate event decorator and filter combination.
4. Restart the bot — the new file is discovered and loaded automatically.

> **aiogram equivalent:** Register a `Router`, attach handlers to it with `@router.message(…)` decorators, then include the router in the main `Dispatcher` with `dp.include_router(router)`. The glob-based auto-discovery pattern here could be replicated by scanning subdirectories and calling `dp.include_router()` for each found router object.

---

## 7. MongoDB Initialisation (`core/mongo.py`)

The module creates **two client handles** to the same MongoDB cluster on import:

| Handle | Library | Use case |
|---|---|---|
| `motor_db` / `mongodb` | Motor (async) | All plugin code running inside the event loop |
| `pymongodb` | PyMongo (sync) | Blocking utility scripts, migrations, or sync context code |

Both handles point to a database named after `BOT_NAME` (defaulting to `"XbirrBot"`), making multi-bot deployments from the same cluster trivially separable.

Connection settings are tuned for cloud-hosted clusters (Atlas):

- Server selection timeout: 5 s
- Connection timeout: 10 s
- Socket timeout: 20 s
- Connection pool: 1–10 connections, idle connections recycled after 30 s
- Write concern: `majority` with `retryWrites: True`

If `MONGO_DB_URI` is empty, all three handles are set to `None` and a warning is logged. Plugins that require persistence must check for `None` and degrade gracefully.

---

## 8. Logging Setup (`logging.py`)

Logging is configured once, at import time, using Python's standard `logging` module.

| Setting | Value |
|---|---|
| Level | `INFO` (application code); `ERROR` for noisy third-party libraries |
| Format | `[DD-Mon-YY HH:MM:SS - LEVEL] - logger_name - message` |
| Handlers | `StreamHandler` (stdout) **and** `FileHandler` (`log.txt`) |
| Suppressed loggers | `httpx`, the Telegram client library, `pymongo` (all set to `ERROR`) |

The `LOGGER(name)` helper function is a thin wrapper that calls `logging.getLogger(name)`. Every module obtains its own logger with:

```python
from XbirrBot.logging import LOGGER
logger = LOGGER(__name__)
```

This preserves the full dotted module path in every log line, making it straightforward to filter or route logs per subsystem.

---

## 9. Request / Event Handling Lifecycle

```
Telegram platform
    │  (persistent encrypted TCP connection)
    ▼
Bot client  ──────────────────────────────────────────────
    │  1.  Incoming update (message, callback, inline query, …) received
    │  2.  Update type matched against registered handlers
    │      (each handler has an associated filter chain)
    │  3.  Filters evaluated in order:
    │          • Update-type filter    (e.g. "this is a text message")
    │          • Content filter        (e.g. "text starts with /ban")
    │          • Permission filter     (e.g. "sender is in SUDOERS set")
    │          • Context filter        (e.g. "message is in a group")
    │  4.  First matching handler's coroutine is awaited
    │          handler(client, update) → performs action → sends response(s)
    │  5.  If no handler matches, update is silently dropped
    │
    │  ┌─ Long-running operations (file downloads, AI calls, DB writes)
    │  │      run as coroutines inside the same event loop
    │  │      or offloaded with asyncio.to_thread() for blocking I/O
    │  └─────────────────────────────────────────────────────────────────
    │
    ▼
Response sent back to Telegram via the same connection
```

**Error handling within handlers:**

- Each handler is responsible for catching its own exceptions and responding with a user-facing error message.
- Flood-wait errors (rate-limiting by the platform) are caught at the client-start layer with exponential back-off; individual plugin handlers may implement their own retry logic.
- Unhandled exceptions inside a handler are caught by the client framework, logged, and do not crash the process.

---

## 10. Containerisation & Deployment

The `Dockerfile` describes a minimal runtime image:

```
Base image:  python:3.11-slim
System deps: git  (for the VCS-based update feature)
App user:    appuser (UID 10014) — non-root for security
Working dir: /app
Command:     python3 main.py
```

The container exposes port `$PORT` (default `8000`) for the health-check HTTP server. The bot itself requires no inbound ports; it maintains an outbound long-polling connection to the platform.

**Required environment variables at runtime** (see `.env.example`):

```
API_ID          Numeric API identifier
API_HASH        API secret hash
BOT_TOKEN       Bot authentication token
MONGO_DB_URI    MongoDB Atlas connection string
OWNER_ID        Numeric user ID of the bot owner
LOGGER_ID       Numeric chat/channel ID for operational log messages
```

All other variables are optional and enable or tune specific features.

---

## 11. Replication Guide (aiogram + FastAPI)

The table below maps each architectural component to its direct equivalent in an aiogram + FastAPI stack.

| XbirrBot component | aiogram + FastAPI equivalent |
|---|---|
| `main.py` supervisor + uvicorn | `main.py` running `asyncio.gather(start_bot(), uvicorn_serve())` or two processes managed by a process manager (e.g. Supervisor, Docker Compose) |
| `config.py` with `dotenv` | `pydantic_settings.BaseSettings` reading `.env` automatically |
| `Hotty(Client)` bot client | `aiogram.Bot` + `aiogram.Dispatcher` |
| `Userbot(Client)` user-account client | Separate `telethon.TelegramClient` or `pyrogram.Client` instance, started conditionally |
| `plugins/__init__.py` glob discovery | Scan `routers/` directory, `importlib.import_module()` each file, call `dp.include_router(module.router)` |
| Handler decorators at module scope | `@router.message(F.text.startswith("/"))` decorators; router included into dispatcher |
| `core/mongo.py` Motor + PyMongo | `motor.motor_asyncio.AsyncIOMotorClient` + `pymongo.MongoClient` (identical pattern) |
| `logging.py` single-call setup | Same Python `logging.basicConfig` call; one logger per module with `logging.getLogger(__name__)` |
| `SUDOERS` filter set | `aiogram.filters.BaseFilter` subclass that checks `message.from_user.id` against a set loaded from DB at startup |
| `connection_health_monitor` task | `asyncio.create_task(health_loop())` started after dispatcher polling begins |
| `idle()` blocking wait | `await dp.start_polling(bot)` (blocks until cancelled) |
| `dirr()` directory bootstrap | Same `os.makedirs(name, exist_ok=True)` calls before starting the event loop |
