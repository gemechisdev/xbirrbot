# 📂 StarterBot/utils/database/

## Purpose

MongoDB abstraction layer providing async read/write functions for all bot data. Uses **Motor** (async MongoDB driver) under the hood.

## Modules

| File | Description |
|------|-------------|
| `database.py` | All database CRUD functions (language, users, chats, bans, settings) |
| `clonedb.py` | Utility for cloning/migrating database collections |

## Collections Used

| Collection | Purpose |
|-----------|---------|
| `language` | Per-chat language preference |
| `tgusersdb` | Served (seen) users |
| `chats` | Served (active) chats |
| `blockedusers` | Banned users |
| `gban` | Globally banned users |
| `sudoers` | Sudo user list |
| `blacklistChat` | Blacklisted chats |
| `cleanmode` | Per-chat clean mode setting |
| `welcomemode` | Per-chat welcome message toggle |
| `byemode` | Per-chat goodbye message toggle |
| `onoffper` | Generic on/off toggles (maintenance, logging) |
| `queries` | Query counter |

## Usage Examples

### Language

```python
from StarterBot.utils.database import get_lang, set_lang

lang = await get_lang(chat_id)       # Returns "en" by default
await set_lang(chat_id, "es")        # Set to Spanish
```

### User Tracking

```python
from StarterBot.utils.database import add_served_user, get_served_users

await add_served_user(user_id)
users = await get_served_users()     # List of all tracked users
```

### Ban Management

```python
from StarterBot.utils.database import add_gban_user, is_gbanned_user

await add_gban_user(user_id)
is_banned = await is_gbanned_user(user_id)  # True/False
```

### Settings

```python
from StarterBot.utils.database import is_cleanmode_on, cleanmode_off

if await is_cleanmode_on(chat_id):
    ...  # Bot will auto-delete command messages
```

## Caching Strategy

Several functions use in-memory caches (`langm`, `cleanmode`, `welcomeoff`, etc.) to reduce database queries. Cache is populated on first read and invalidated on writes.

## Adding a New Collection

```python
# In database.py
from StarterBot.core.mongo import mongodb

my_collection = mongodb.my_new_collection

async def get_my_data(key: str):
    doc = await my_collection.find_one({"key": key})
    return doc.get("value") if doc else None

async def set_my_data(key: str, value):
    await my_collection.update_one(
        {"key": key}, {"$set": {"value": value}}, upsert=True
    )
```
