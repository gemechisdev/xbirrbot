# 📂 StarterBot/utils/

## Purpose

Shared utilities, helpers, and infrastructure used across the entire bot. This is the **toolbox** that plugins and core modules depend on.

## Structure

```
utils/
├── __init__.py               # Re-exports key database functions
├── admin_check.py            # Telegram admin permission verification
├── database/                 # MongoDB abstraction layer
│   ├── database.py           # All DB read/write functions
│   └── clonedb.py            # Database cloning utility
├── decorators/               # Handler decorators
│   ├── admins.py             # Admin-only command decorators
│   └── language.py           # Multi-language decorator
├── errors.py                 # Global error capture decorator
├── exceptions.py             # Custom exception classes
├── flood_handler.py          # FloodWait retry logic
├── formatters.py             # Time/bytes formatting helpers
├── logger.py                 # Activity logging to Telegram
├── mongo.py                  # Low-level Motor client setup
├── rate_limiter.py           # In-memory rate limiting
└── telegram_rate_limiter.py  # Telegram API-aware rate limiter
```

## Key Modules

### `admin_check.py`
Verifies Telegram admin permissions before allowing actions. Supports SUDOERS bypass.

```python
from StarterBot.utils.admin_check import admin_check, admin_permission_check
```

### `errors.py`
Provides `@capture_err` decorator that catches exceptions and sends formatted error messages.

```python
from StarterBot.utils.errors import capture_err

@capture_err
async def my_handler(client, message):
    ...  # exceptions are caught and reported
```

### `formatters.py`
Converts raw values into human-readable formats.

```python
from StarterBot.utils.formatters import get_readable_time, convert_bytes
```

### `flood_handler.py`
Wraps Telegram API calls with automatic FloodWait retry.

```python
from StarterBot.utils.flood_handler import safe_send_message
await safe_send_message(client, chat_id, "Hello!")
```

### `rate_limiter.py`
In-memory rate limiting for commands.

```python
from StarterBot.utils.rate_limiter import rate_limit_by_chat
```

## Import Convention

Most database functions are re-exported from `utils/__init__.py`:

```python
from StarterBot.utils.database import get_lang, set_lang, is_maintenance
```
