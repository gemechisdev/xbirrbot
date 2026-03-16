# 📂 StarterBot/plugins/tools/

## Purpose

Utility command handlers — lightweight, standalone tools that enhance the bot's functionality.

## Modules

| File | Command(s) | Description |
|------|-----------|-------------|
| `ping.py` | `/ping`, `/alive` | Measures and displays bot response latency |
| `id.py` | `/id` | Shows user ID, chat ID, or replied-to user's ID |

## Adding New Tools

This is the recommended directory for adding new utility commands. Examples:

```python
# StarterBot/plugins/tools/info.py
from pyrogram import filters
from StarterBot import app

@app.on_message(filters.command("info"))
async def info_cmd(client, message):
    if not message.reply_to_message:
        return await message.reply("Reply to a user to get their info.")

    user = message.reply_to_message.from_user
    await message.reply_text(
        f"👤 **{user.first_name}**\n"
        f"🆔 `{user.id}`\n"
        f"📛 @{user.username or 'N/A'}"
    )
```

### With Language Support

```python
from pyrogram import filters
from StarterBot import app
from StarterBot.utils.decorators import language

@app.on_message(filters.command("greet"))
@language
async def greet_cmd(client, message, _):
    await message.reply(_["greet_1"].format(message.from_user.first_name))
```

## Best Practices

- Keep tools self-contained — minimal cross-dependencies.
- Use `filters.command(["cmd1", "cmd2"])` for command aliases.
- Add `& ~BANNED_USERS` filter for public commands that need ban protection.
