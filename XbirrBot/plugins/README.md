# 📂 XbirrBot/plugins/

## Purpose

This directory contains all **command handler plugins** for XbirrBot. Plugins are organized into subdirectories by category and are **auto-discovered** at startup.

## Architecture

The `__init__.py` uses Python's `glob` module to scan all subdirectories for `.py` files, building a list of importable module paths (`ALL_MODULES`). During bot startup in `__main__.py`, each module is imported via `importlib.import_module()`, which triggers Pyrogram's decorator registration.

```
plugins/
├── __init__.py      # Auto-discovery logic
├── bot/             # Core bot commands (start, help, settings, inline)
├── tools/           # Utility commands (ping, id)
└── wallet/          # Wallet flows (balance, deposit, withdraw)
```

## How Auto-Discovery Works

```python
# From __init__.py — simplified
from glob import glob
from os.path import dirname, basename, isfile

ALL_MODULES = sorted([
    "." + path.replace("/", ".").replace(".py", "")
    for path in glob("XbirrBot/plugins/**/*.py", recursive=True)
    if isfile(path) and not path.endswith("__init__.py")
])
```

## Adding a New Plugin

1. **Create a new `.py` file** in the appropriate subdirectory (e.g., `tools/`).
2. **Use Pyrogram decorators** to register handlers.
3. **Restart the bot** — the plugin is auto-loaded.

```python
# XbirrBot/plugins/tools/weather.py
from pyrogram import filters
from XbirrBot import app

@app.on_message(filters.command("weather"))
async def weather_cmd(client, message):
    await message.reply_text("☀️ Weather feature coming soon!")
```

## Adding a New Category

Create a new subdirectory with an `__init__.py`:

```bash
mkdir XbirrBot/plugins/custom/
touch XbirrBot/plugins/custom/__init__.py
```

Then add `.py` files — they will be auto-discovered.

## Best Practices

- **One handler per file** for clarity (multiple are fine for related commands).
- **Import `app` from `XbirrBot`** — not from `XbirrBot.core.bot`.
- **Use `@language` decorator** for multi-language support.
- **Use filter combinators** (e.g., `filters.command("x") & filters.group`).
