# 🚀 StarterBot

A professional, modular Telegram bot template built with [pyrotgfork](https://github.com/TelegramPlayGround/pyrogram). StarterBot provides a clean, extensible architecture with auto-loading plugins, MongoDB integration, rate limiting, multi-language support, and optional userbot capabilities — everything you need to build a production-ready Telegram bot.

---

## ✨ Features

- **Auto-Loading Plugin System** — Drop a `.py` file in `plugins/` and it's automatically discovered and loaded
- **MongoDB Integration** — Async (Motor) and sync (PyMongo) database support with connection pooling
- **Rate Limiting & Flood Protection** — Per-chat, per-user, and Telegram API rate limiters with FloodWait handling
- **Admin Decorators** — Permission-based decorators for admin-only commands
- **Multi-Language Support** — YAML-based localization with runtime language switching per chat
- **Optional Userbot** — Secondary pyrotgfork client using a string session for user-account operations
- **Health Check Server** — Built-in FastAPI server with `/health` and `/ping` endpoints
- **Auto-Restart** — Bot subprocess management with automatic crash recovery
- **Connection Health Monitoring** — Background task monitors bot connectivity every 60 seconds
- **Built-in Commands** — `/start`, `/help`, `/ping`, `/id`, `/settings`, and inline query support

---

## 📦 Project Structure

```
.
├── config.py              # Bot configuration (env vars)
├── main.py                # FastAPI health wrapper + subprocess manager
├── requirements.txt       # Python dependencies
├── .env.example             # Environment variable template
├── Dockerfile             # Docker deployment
├── strings/               # Language / localization
│   ├── __init__.py        # YAML loader & language management
│   ├── helpers.py         # Help message templates
│   └── langs/en.yml       # English strings
└── StarterBot/            # Main bot package
    ├── __init__.py         # Package bootstrap (creates bot client)
    ├── __main__.py         # Async entry point (starts bot, loads plugins)
    ├── logging.py          # Centralized logging configuration
    ├── misc.py             # Miscellaneous utilities (sudo loading)
    ├── assets/             # Fonts & images for image generation
    ├── core/               # Core bot infrastructure
    │   ├── bot.py          # Hotty class (Pyrogram Client with retry)
    │   ├── dir.py          # Directory initialization
    │   ├── git.py          # Git operations & dependency install
    │   ├── mongo.py        # MongoDB connection setup
    │   └── userbot.py      # Optional userbot client
    ├── plugins/            # Auto-loaded command handlers
    │   ├── bot/            # Core bot commands (start, help, settings, inline)
    │   └── tools/          # Utility commands (ping, id)
    └── utils/              # Utilities & helpers
        ├── errors.py       # Error capture decorator
        ├── formatters.py   # Byte/time conversion helpers
        ├── rate_limiter.py # Per-chat/user rate limiting
        ├── flood_handler.py# FloodWait protection
        ├── admin_check.py  # Admin permission verification
        ├── database/       # MongoDB abstraction layer
        │   ├── database.py # Core DB operations (language, bans, settings)
        │   └── clonedb.py  # Clone bot DB operations
        └── decorators/     # Handler decorators
            ├── admins.py   # Admin rights check decorators
            └── language.py # Language-aware handler decorators
```

---

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/StarterBot.git
cd StarterBot
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Set Environment Variables

Copy the example environment file and fill in your values:

```bash
cp .env.example .env
```

Edit `.env` with your credentials (see [Configuration](#-configuration) below).

### 4. Run the Bot

```bash
# Run with FastAPI health server (recommended for production)
python main.py

# Or run the bot directly
python -m StarterBot
```

---

## ⚙️ Configuration

All configuration is managed through environment variables. See `.env.example` for the full template.

| Variable | Required | Description |
|---|---|---|
| `API_ID` | ✅ | Telegram API ID from [my.telegram.org](https://my.telegram.org) |
| `API_HASH` | ✅ | Telegram API Hash from [my.telegram.org](https://my.telegram.org) |
| `BOT_TOKEN` | ✅ | Bot token from [@BotFather](https://t.me/BotFather) |
| `MONGO_DB_URI` | ✅ | MongoDB connection string (e.g. `mongodb+srv://...`) |
| `BOT_NAME` | ❌ | Bot display name (default: `StarterBot`) |
| `OWNER_ID` | ✅ | Your Telegram user ID |
| `LOGGER_ID` | ✅ | Chat ID for logging (bot must be admin) |
| `STRING_SESSION` | ❌ | pyrotgfork string session for userbot |
| `USERBOT_ENABLED` | ❌ | Enable userbot (`true`/`false`, default: `false`) |
| `SUPPORT_CHANNEL` | ❌ | Support channel URL (must start with `https://`) |
| `SUPPORT_CHAT` | ❌ | Support group URL (must start with `https://`) |
| `UPSTREAM_REPO` | ❌ | Git repo URL for auto-updates |
| `UPSTREAM_BRANCH` | ❌ | Git branch for auto-updates (default: `main`) |
| `GIT_TOKEN` | ❌ | GitHub token for private repo updates |
| `START_IMG_URL` | ❌ | Image URL displayed on `/start` command |
| `AUTO_LEAVING_ASSISTANT` | ❌ | Auto-leave assistant flag |

---

## 🔌 How to Add New Plugins

Plugins are auto-discovered from `StarterBot/plugins/` subdirectories. Simply create a new `.py` file and it will be loaded on startup.

### Example: Adding a `/weather` command

Create `StarterBot/plugins/tools/weather.py`:

```python
from pyrogram import Client, filters
from pyrogram.types import Message

from StarterBot.utils.decorators import language


@Client.on_message(filters.command("weather"))
@language
async def weather_cmd(client: Client, message: Message, _):
    """Get current weather for a city."""
    if len(message.command) < 2:
        return await message.reply_text(_["provide_city"])

    city = " ".join(message.command[1:])
    # Your weather API logic here
    await message.reply_text(f"🌤 Weather in {city}: Sunny, 25°C")
```

That's it — the plugin system will find and load it automatically on the next restart.

### Plugin Organization

- **`plugins/bot/`** — Core bot functionality (start, help, settings, inline)
- **`plugins/tools/`** — Utility commands (ping, id, and your custom tools)

You can also create new subdirectories under `plugins/` for additional categories.

---

## 🛠 How to Add New Commands

### Basic Command

```python
from pyrogram import Client, filters
from pyrogram.types import Message


@Client.on_message(filters.command("hello"))
async def hello_cmd(client: Client, message: Message):
    await message.reply_text("👋 Hello! I'm StarterBot.")
```

### Command with Language Support

```python
from pyrogram import Client, filters
from pyrogram.types import Message

from StarterBot.utils.decorators import language


@Client.on_message(filters.command("greet"))
@language
async def greet_cmd(client: Client, message: Message, _):
    # `_` is the language dictionary for the chat's configured language
    await message.reply_text(_["greeting_message"])
```

Then add `greeting_message` to `strings/langs/en.yml`:

```yaml
greeting_message: "👋 Welcome! How can I help you?"
```

### Admin-Only Command

```python
from pyrogram import Client, filters
from pyrogram.types import Message

from StarterBot.utils.decorators import AdminActual, language


@Client.on_message(filters.command("ban") & filters.group)
@AdminActual
async def ban_cmd(client: Client, message: Message):
    # Only group admins with appropriate permissions can use this
    if not message.reply_to_message:
        return await message.reply_text("Reply to a user to ban them.")
    await client.ban_chat_member(message.chat.id, message.reply_to_message.from_user.id)
    await message.reply_text("✅ User banned.")
```

### Command with Rate Limiting

```python
from pyrogram import Client, filters
from pyrogram.types import Message

from StarterBot.utils.rate_limiter import rate_limit_by_user


@Client.on_message(filters.command("expensive"))
@rate_limit_by_user(max_calls=3, time_window=5.0)
async def expensive_cmd(client: Client, message: Message):
    # Max 3 calls per user every 5 seconds
    await message.reply_text("Processing your request...")
```

---

## 🤖 Optional Userbot

StarterBot supports an optional userbot (user-account client) for operations that require a user account rather than a bot account.

### Setup

1. Generate a pyrotgfork string session
2. Set `STRING_SESSION` in your environment
3. Set `USERBOT_ENABLED=true`

The userbot client is available as:

```python
from StarterBot import userbot

if userbot:
    # userbot is a pyrotgfork Client instance
    await userbot.send_message(chat_id, "Hello from userbot!")
```

---

## 🌐 Multi-Language Support

Languages are defined as YAML files in `strings/langs/`. Each file represents a complete language pack.

### Adding a New Language

Create `strings/langs/fr.yml`:

```yaml
name: 🇫🇷 Français
greeting_message: "👋 Bienvenue ! Comment puis-je vous aider ?"
# ... add all string keys
```

The language system automatically loads all `.yml` files from the `langs/` directory. Users can switch languages per chat via the `/settings` command.

---

## 🐳 Deployment

### Docker

```bash
# Build the image
docker build -t starterbot .

# Run with environment file
docker run -d --env-file .env --name starterbot starterbot
```

### Docker Compose

```yaml
version: "3.8"
services:
  starterbot:
    build: .
    env_file: .env
    restart: unless-stopped
```

### Health Checks

When running via `main.py`, the bot exposes:

- `GET /` — `{"message": "StarterBot is running"}`
- `GET /health` — `{"status": "healthy", "uptime_seconds": ...}` (503 if unhealthy)
- `GET /ping` or `HEAD /ping` — Quick liveness probe

These endpoints are useful for container orchestration and uptime monitoring services.

---

## 📄 License

This project is licensed under the terms specified in the [LICENSE](LICENSE) file.

---

## 🙏 Acknowledgments

Built with [pyrotgfork](https://github.com/TelegramPlayGround/pyrogram) • Database powered by [MongoDB](https://www.mongodb.com/) • Health server by [FastAPI](https://fastapi.tiangolo.com/)
