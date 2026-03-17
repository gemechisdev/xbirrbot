# 📂 XbirrBot/plugins/bot/

## Purpose

Core bot command handlers — the essential user-facing commands that every bot needs.

## Modules

| File | Command(s) | Description |
|------|-----------|-------------|
| `start.py` | `/start` | Welcome message with inline keyboard buttons |
| `help.py` | `/help` | Modular help menu with category navigation via callbacks |
| `inline.py` | Inline queries | Responds to `@bot_username` inline queries |
| `settings.py` | `/settings` | Group settings panel (language, clean mode, welcome) |
| `profile.py` | `/profile` | User profile panel (payout methods, stats, badges, history) |

## Design Pattern

Each module follows the same pattern:

```python
from pyrogram import filters
from pyrogram.types import Message
from XbirrBot import app
from config import BOT_NAME

@app.on_message(filters.command("example") & filters.private)
async def example_handler(client, message: Message):
    await message.reply_text(f"Hello from {BOT_NAME}!")
```

### Callback Queries

For inline keyboard interactions, use `@app.on_callback_query()`:

```python
from pyrogram import filters

@app.on_callback_query(filters.regex("^my_prefix_"))
async def my_callback(client, callback_query):
    await callback_query.answer("Button pressed!")
    await callback_query.message.edit_text("Updated text")
```

## Adding a New Bot Command

Create a new file in this directory:

```python
# XbirrBot/plugins/bot/about.py
from pyrogram import filters
from XbirrBot import app
from config import BOT_NAME

@app.on_message(filters.command("about"))
async def about_cmd(client, message):
    await message.reply_text(
        f"**{BOT_NAME}** v1.0\n"
        "A modular Telegram bot template."
    )
```
