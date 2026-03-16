# 📂 StarterBot/utils/decorators/

## Purpose

Reusable **handler decorators** that wrap Pyrogram command handlers with common functionality like admin checks, language loading, and maintenance mode enforcement.

## Modules

| File | Decorators | Description |
|------|-----------|-------------|
| `language.py` | `@language`, `@languageCB`, `@LanguageStart` | Loads the chat's language strings and passes them to the handler |
| `admins.py` | `@AdminRightsCheck`, `@AdminActual`, `@ActualAdminCB` | Verifies the user has admin rights before executing |

## How They Work

### `@language` — Multi-Language Support

Wraps a message handler to:
1. Check maintenance mode (blocks non-sudo users if active)
2. Auto-delete the command message if clean mode is on
3. Load the chat's language strings
4. Pass the language dict `_` as the third argument

```python
from pyrogram import filters
from StarterBot import app
from StarterBot.utils.decorators.language import language

@app.on_message(filters.command("greet"))
@language
async def greet_cmd(client, message, _):
    # _ is a dict of language strings from en.yml (or the chat's language)
    await message.reply(_["start_1"].format(message.from_user.first_name, "Bot"))
```

### `@languageCB` — For Callback Queries

Same as `@language` but for callback query handlers:

```python
from StarterBot.utils.decorators.language import languageCB

@app.on_callback_query(filters.regex("^greet_"))
@languageCB
async def greet_cb(client, callback, _):
    await callback.answer(_["start_1"])
```

### `@AdminRightsCheck` / `@AdminActual` — Admin Verification

Ensures the user is either a SUDOER or has `can_restrict_members` privileges:

```python
from StarterBot.utils.decorators.admins import AdminActual

@app.on_message(filters.command("ban") & filters.group)
@AdminActual
async def ban_cmd(client, message, _):
    # Only reaches here if user is admin
    ...
```

### `@ActualAdminCB` — Admin Check for Callbacks

```python
from StarterBot.utils.decorators.admins import ActualAdminCB

@app.on_callback_query(filters.regex("^admin_action_"))
@ActualAdminCB
async def admin_cb(client, callback, _):
    ...
```

## Decorator Stacking

You can stack decorators. The outermost runs first:

```python
@app.on_message(filters.command("admin_greet"))
@AdminActual     # Checks admin rights first
async def admin_greet(client, message, _):
    await message.reply(_["admin_1"])
```

## Creating a New Decorator

```python
# StarterBot/utils/decorators/my_decorator.py
def my_check(func):
    async def wrapper(client, message, **kwargs):
        if some_condition:
            return await message.reply("Not allowed!")
        return await func(client, message, **kwargs)
    return wrapper
```
