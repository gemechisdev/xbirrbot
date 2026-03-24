# 08 — Decorators & Middleware

> **Audience:** Developers implementing XbirrBot's handler layer in any async
> framework (aiogram, FastAPI, plain asyncio, etc.).  All descriptions are
> framework-agnostic; Pyrogram-specific types are mentioned only where they
> are essential to understanding the contract.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Language-injection Decorators](#2-language-injection-decorators)
   - 2.1 [`@language`](#21-language--message-handlers)
   - 2.2 [`@languageCB`](#22-languagecb--callback-query-handlers)
   - 2.3 [`@LanguageStart`](#23-languagestart--starthelp-commands)
3. [Leaderboard Decorator](#3-leaderboard-decorator)
4. [Admin / Auth Decorators](#4-admin--auth-decorators)
   - 4.1 [`AdminRightsCheck`](#41-adminrightscheck)
   - 4.2 [`AdminActual`](#42-adminactual)
   - 4.3 [`ActualAdminCB`](#43-actualadmincb)
   - 4.4 [`admin_check` helper](#44-admin_check-helper)
   - 4.5 [`admin_permission_check` helper](#45-admin_permission_check-helper)
5. [Flood & Rate-Limiting Middleware](#5-flood--rate-limiting-middleware)
   - 5.1 [`FloodWaitHandler`](#51-floodwaithandler)
   - 5.2 [`RateLimiter` — per-chat & per-user](#52-ratelimiter--per-chat--per-user)
   - 5.3 [`TelegramAPIRateLimiter`](#53-telegramapiratelimiter)
6. [Decorator Stacking Order](#6-decorator-stacking-order)
7. [Replication Guide (aiogram / FastAPI)](#7-replication-guide-aiogram--fastapi)

---

## 1. Overview

XbirrBot uses a thin decorator stack applied directly to handler functions.
There is no global middleware pipeline; instead each handler opts in to the
behaviours it needs by stacking decorators in a prescribed order.

Three concerns are separated:

| Layer | Decorators / helpers | What it provides |
|---|---|---|
| **Localisation** | `@language`, `@languageCB`, `@LanguageStart` | Injects a `_` strings dict as the last positional argument |
| **Leaderboard** | `@leaderboard` | Records a game play and updates the daily streak before the handler runs |
| **Auth / gate-keeping** | `AdminRightsCheck`, `AdminActual`, `ActualAdminCB`, `admin_check`, `admin_permission_check` | Validates maintenance mode, anonymous-admin blocks, and chat permissions |
| **Throttling** | `FloodWaitHandler`, `RateLimiter`, `TelegramAPIRateLimiter` | Protects against API flood errors and abusive request rates |

---

## 2. Language-injection Decorators

**Source:** `XbirrBot/utils/decorators/language.py`

All three decorators share the same underlying pattern:

1. Look up the chat's persisted language code from the database
   (`get_lang(chat_id)`).
2. Load the corresponding strings dictionary with `get_string(lang_code)`.
3. Fall back to `"en"` (English) if either step raises an exception.
4. Pass the resulting `dict` as the **last positional argument** to the
   wrapped handler.

The strings dict is keyed by short identifiers such as `general_3`,
`maintenance_1`, `rps_1`, etc., matching the keys defined in
`strings/langs/en.yml` (and equivalent locale files).

---

### 2.1 `@language` — message handlers

```python
@language
async def my_command_handler(client, message, _: dict):
    await message.reply(_["some_key"])
```

**Purpose:** Inject the localised strings dict `_` into any handler that
processes an incoming *message* (i.e. a text command or forwarded message).

**Maintenance-mode gate:** Before resolving the language, the decorator checks
`is_maintenance()`.  If maintenance is active and the sender is **not** a sudo
user, a localised maintenance notice is sent back and the handler is
short-circuited (returns without calling the original function).

**Handler signature contract:**

```python
async def handler(client, message, _: dict, **kwargs) -> None
```

`_` is the full strings dictionary for the chat's language.  Handlers **must
not** omit it — it is passed positionally by the decorator.

**Failure behaviour:** Any database error during language resolution is logged
at ERROR level; the handler still runs with English strings.  The handler
itself is never suppressed due to a language error.

**Rule:** This decorator **must** be applied to all user-facing message
handlers that display localised text.

---

### 2.2 `@languageCB` — callback query handlers

```python
@languageCB
async def my_button_handler(client, callback_query, _: dict):
    await callback_query.answer(_["some_key"])
```

**Purpose:** Same as `@language` but for *callback queries* (button taps).

**Maintenance-mode gate:** Identical logic; uses `callback_query.from_user.id`
for the sudo check and calls `callback_query.answer(…, show_alert=True)` to
surface the maintenance notice as a pop-up instead of a chat message.

**Handler signature contract:**

```python
async def handler(client, callback_query, _: dict, **kwargs) -> None
```

**Failure behaviour:** Same as `@language`.

---

### 2.3 `@LanguageStart` — `/start` and `/help` commands

```python
@LanguageStart
async def start_handler(client, message, _: dict):
    await message.reply(_["start_1"].format(user.first_name, bot.name))
```

**Purpose:** Identical language-injection logic, but **omits the
maintenance-mode gate**.  This is intentional: `/start` and `/help` must
always respond, even during maintenance, so that users can read the maintenance
message and understand the bot's state.

**Handler signature contract:** Same as `@language`.

**Failure behaviour:** Same as `@language`.

---

## 3. Leaderboard Decorator

**Source:** `XbirrBot/utils/decorators/leaderboard.py`

```python
@app.on_callback_query(filters.regex("^rps_random:(etb|xcoin)$"))
@leaderboard
async def rps_random_pay_callback(client, callback_query, *args, **kwargs):
    ...

# Combined with @languageCB — leaderboard must be outermost (closer to the
# framework registration decorator):
@app.on_callback_query(filters.regex("^some_game$"))
@leaderboard
@languageCB
async def some_game_handler(client, callback_query, _):
    ...
```

**Purpose:** Transparently records that a user participated in a game activity
*before* the wrapped handler executes.  Two async database calls are made:

- `update_streak_activity(user_id)` — refreshes the user's daily-streak
  timestamp.
- `record_game_played(user_id)` — increments the user's all-time games-played
  counter.

**User-ID extraction:** The decorator inspects the second positional argument
(the `message` or `CallbackQuery` object) for a `.from_user.id` attribute.
It therefore works transparently for both message handlers and callback
handlers without requiring any additional configuration.

**Parameters:** None — `@leaderboard` is applied bare (no factory call).

**Wrapping position:** Must be applied **above** `@languageCB` / `@language`
(i.e. outermost among the application-level decorators, directly below the
framework registration decorator).  This means the streak update fires on
every matching event, regardless of any downstream short-circuit.

**Failure behaviour:** Any exception raised by either database call is caught,
logged at WARNING level with the handler name and error, and **silently
discarded**.  The wrapped handler is always called — a streak update failure
never prevents the game from running.

---

## 4. Admin / Auth Decorators

**Sources:**
- `XbirrBot/utils/decorators/admins.py` — decorator wrappers
- `XbirrBot/utils/admin_check.py` — standalone async helpers

All admin decorators share a common two-phase guard:

1. **Maintenance check** — same as the language decorators; only sudo users
   bypass it.
2. **Permission check** — varies per decorator (see below).

When a check fails the decorator returns early (no call to the inner handler).
Errors from the platform API during the permission check are caught, logged,
and treated as a silent deny or an appropriate user-facing reply.

---

### 4.1 `AdminRightsCheck`

**Checks:** The caller must hold the `can_restrict_members` privilege in the
current chat **or** be a sudo user.  Anonymous admins (messages sent on
behalf of the chat rather than a real user account) are rejected with an
explanatory inline button.

**Injects:** `_` (localised strings dict) as the third positional argument.

**Use case:** Commands that restrict/unrestrict members (mute, kick, ban).

---

### 4.2 `AdminActual`

**Checks:** Identical to `AdminRightsCheck`.  The two decorators exist as
separate symbols for semantic clarity (`AdminRightsCheck` signals "checking
rights", `AdminActual` signals "this is for actual admin action").

**Injects:** `_` as the third positional argument.

---

### 4.3 `ActualAdminCB`

**Checks:** Callback-query variant.  In private chats, the check is bypassed
(all private interactions are allowed).  In group/channel chats, the caller
must hold `can_restrict_members` or be a sudo user.

**Failure surface:** Errors and denials are surfaced via
`callback_query.answer(…, show_alert=True)` rather than a chat message.

**Injects:** `_` as the third positional argument.

---

### 4.4 `admin_check` helper

```python
async def admin_check(message) -> bool
```

**Purpose:** Standalone async predicate — not a decorator.  Returns `True` if
the message sender is an `OWNER` or `ADMINISTRATOR` in the current supergroup
or channel.

**Special case:** User ID `777000` (Telegram's own service-notification
account) is unconditionally allowed.

**Returns `False` when:**
- No `from_user` is attached (anonymous/channel post).
- The chat is not a supergroup or channel.
- A platform API error occurs during the membership lookup.

---

### 4.5 `admin_permission_check` helper

```python
async def admin_permission_check(message, permission: str) -> bool
```

**Purpose:** Fine-grained permission gate.  Accepts one of:
`"can_restrict_members"`, `"can_promote_members"`, `"can_pin_messages"`,
`"can_delete_messages"`.

**Bypass rules:**
- Sudo users always return `True`.
- Chat owners always return `True`.
- Administrators must hold the named privilege; the check uses `getattr` on
  the privileges object so it is resilient to API changes.

**Returns `False`** if `from_user` is absent or if the platform API raises.

---

## 5. Flood & Rate-Limiting Middleware

These are **not** applied as decorators on individual handlers.  They are
either used programmatically when making outgoing API calls or wrapped around
specific high-volume helpers.

---

### 5.1 `FloodWaitHandler`

**Source:** `XbirrBot/utils/flood_handler.py`

```python
result = await safe_send_message(client, chat_id, text)
# or
result = await flood_handler.execute_with_flood_protection(some_api_call, …)
```

**Purpose:** Wraps any coroutine with retry logic that specifically handles
the messaging platform's flood-wait error.

**Configuration (from `config` module, all overridable):**

| Parameter | Default | Description |
|---|---|---|
| `MAX_RETRIES_ON_FLOODWAIT` | `3` | Maximum retry attempts |
| `FLOODWAIT_BASE_DELAY` | `1.0 s` | Base delay for exponential backoff on non-flood errors |
| `MIN_INTERVAL_BETWEEN_REQUESTS` | `0.1 s` | Minimum pause injected before every attempt |

**Retry algorithm:**

1. Sleep `min_interval` unconditionally.
2. Execute the wrapped function.
3. On a **flood-wait error**: extract the required wait duration from the
   error object.
   - If wait > 300 s: log ERROR, re-raise immediately (treat as fatal).
   - Otherwise: sleep the required duration, then retry.
4. On **any other error**: apply exponential back-off
   (`base_delay × 2^attempt`) and retry.  After all retries exhausted, log
   ERROR and re-raise.

**Pre-built convenience helpers (all use the global `flood_handler` instance):**

| Helper | Wraps |
|---|---|
| `safe_execute(func, *args, **kwargs)` | Any coroutine |
| `safe_send_message(client, chat_id, text, **kw)` | `client.send_message` |
| `safe_send_photo(client, chat_id, photo, **kw)` | `client.send_photo` |
| `safe_edit_message_text(client, chat_id, msg_id, text, **kw)` | `client.edit_message_text` |

---

### 5.2 `RateLimiter` — per-chat & per-user

**Source:** `XbirrBot/utils/rate_limiter.py`

**Algorithm:** Sliding-window counter.  For each unique key (chat ID or user
ID as a string) a list of call timestamps is maintained.  Before each call,
timestamps older than the window are pruned.  A call is allowed only if the
remaining count is below `max_calls`.

**Global instances and defaults:**

| Instance | `max_calls` | `time_window` | Key |
|---|---|---|---|
| `chat_rate_limiter` | 5 | 10 s | chat ID |
| `user_rate_limiter` | 3 | 5 s | user ID |

**Decorator API:**

```python
@rate_limit_by_chat(max_calls=5, time_window=10.0)
async def my_handler(*args, **kwargs): …

@rate_limit_by_user(max_calls=3, time_window=5.0)
async def my_handler(*args, **kwargs): …

@smart_rate_limit(max_calls=5, time_window=10.0)
async def my_handler(*args, **kwargs): …  # applies both chat + user limits
```

**Key extraction:** Decorators inspect positional arguments for `.chat_id`
(chat) and `.from_user.id` (user) attributes.  If neither is found the check
is skipped silently.

**When rate-limited:** The decorator does **not** drop the call.  It calls
`asyncio.sleep(wait_time)` — where `wait_time` is the seconds until the oldest
in-window timestamp expires — and then proceeds.  This means requests are
*delayed*, not rejected.  A WARNING is logged with the chat/user ID and wait
duration.

---

### 5.3 `TelegramAPIRateLimiter`

**Source:** `XbirrBot/utils/telegram_rate_limiter.py`

**Purpose:** Global token-bucket style limiter for *outgoing* API calls only
(not incoming command execution).  A single `asyncio.Lock` serialises
concurrent callers so the inter-request interval is always respected.

**Default:** 10 requests/second → `min_interval = 0.1 s`.

**`rate_limit_telegram_api` decorator:**

```python
@rate_limit_telegram_api
async def send_result(client, chat_id, text): …
```

Calling the decorated function will:

1. Acquire the lock, measure elapsed time since last call.  If
   `elapsed < min_interval`, sleep the difference.
2. Release the lock and attempt the underlying call.
3. On a flood/rate-limit error: parse the wait seconds from the error string,
   call `handle_flood_wait(seconds)` (sleeps + adds 1 s buffer), then retry.
4. On any other error: re-raise immediately.
5. After 3 failed attempts: log ERROR, re-raise.

**Statistics:** The instance tracks `total_requests`, `delayed_requests`, and
`flood_waits` in a dict accessible via `.get_stats()`.

---

## 6. Decorator Stacking Order

Python evaluates decorator stacks from **bottom to top** at definition time,
but they execute from **top to bottom** at call time.  The framework
registration decorator (e.g. `@app.on_callback_query(…)`) must always be
outermost (topmost line).

### Rule of thumb

```python
@framework_registration          # 1st called — outermost
@leaderboard                     # 2nd — fires before language injection
@languageCB   (or @language)     # 3rd — injects _ dict
async def handler(client, event, _): …
```

### Full precedence table

| Position (top → bottom) | Decorator | Reason |
|---|---|---|
| 1 (outermost) | Framework registration (`@app.on_*`) | Must receive the raw event first |
| 2 | `@leaderboard` | Must fire on every matching event regardless of downstream short-circuits; sees raw positional args |
| 3 | `@languageCB` / `@language` / `@LanguageStart` | Injects `_`; may short-circuit on maintenance or permission failure |
| 4 | Admin gate (`AdminRightsCheck`, etc.) if needed | Reads `_` already injected; short-circuits on auth failure |
| — (innermost) | Handler function | Receives `(client, event, _)` |

> **Why `@leaderboard` above `@languageCB`?**  
> `@languageCB` may return early (maintenance mode, permission denied).  If
> `@leaderboard` were placed below it, no streak activity would be recorded
> whenever the gate short-circuits.  Placing it above guarantees the streak
> update always runs when the event pattern matches, regardless of access
> control decisions.

### Concrete examples

```python
# ── Callback handler with streak tracking ────────────────────────────────
@app.on_callback_query(filters.regex("^rps_random:(etb|xcoin)$"))
@leaderboard          # outermost app-level decorator
async def rps_random_pay_callback(client, callback_query):
    ...

# ── Callback handler with streak tracking + localisation ─────────────────
@app.on_callback_query(filters.regex("^some_game$"))
@leaderboard
@languageCB
async def some_game_handler(client, callback_query, _):
    await callback_query.answer(_["game_starting"])

# ── Plain message handler (no streak tracking needed) ────────────────────
@app.on_message(filters.command("wallet"))
@language
async def wallet_command(client, message, _):
    await message.reply(_["wallet_1"])

# ── Start / help (no maintenance gate) ───────────────────────────────────
@app.on_message(filters.command(["start", "help"]))
@LanguageStart
async def start_handler(client, message, _):
    await message.reply(_["start_1"].format(message.from_user.first_name, "xbirr"))

# ── Admin-gated command ───────────────────────────────────────────────────
@app.on_message(filters.command("ban"))
@AdminRightsCheck
async def ban_handler(client, message, _):   # _ injected by AdminRightsCheck
    await message.reply(_["ban_done"])
```

---

## 7. Replication Guide (aiogram / FastAPI)

The decorators above are thin async wrappers following a consistent contract.
To replicate them in another framework:

### 7.1 Language-injection middleware (aiogram)

```python
# aiogram middleware equivalent of @language
from aiogram import BaseMiddleware
from typing import Callable, Awaitable
from aiogram.types import Message

class LanguageMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Message, dict], Awaitable],
        event: Message,
        data: dict,
    ):
        if await is_maintenance():
            if event.from_user.id not in SUDOERS:
                lang = await get_lang(event.chat.id)
                strings = get_string(lang)
                await event.answer(strings["maintenance_1"].format(...))
                return  # short-circuit
        try:
            lang = await get_lang(event.chat.id)
            data["_"] = get_string(lang)
        except Exception:
            data["_"] = get_string("en")
        return await handler(event, data)
```

Handlers then receive `_` via `data["_"]` or as a keyword argument if the
router injects it.

### 7.2 Language-injection as a decorator (framework-agnostic)

```python
import functools

def language(handler):
    @functools.wraps(handler)
    async def wrapper(client, event, **kwargs):
        if await is_maintenance():
            if event.from_user.id not in SUDOERS:
                strings = get_string(await get_lang_safe(event.chat.id))
                await reply(event, strings["maintenance_1"])
                return
        strings = get_string(await get_lang_safe(event.chat.id))
        return await handler(client, event, strings)
    return wrapper
```

### 7.3 Leaderboard side-effect decorator

```python
def leaderboard(handler):
    @functools.wraps(handler)
    async def wrapper(client, event, *args, **kwargs):
        try:
            await update_streak_activity(event.from_user.id)
            await record_game_played(event.from_user.id)
        except Exception as exc:
            logger.warning("streak update failed: %s", exc)
        return await handler(client, event, *args, **kwargs)
    return wrapper
```

The key property: exceptions are swallowed; the handler always proceeds.

### 7.4 Sliding-window rate limiter (drop-in)

```python
import time, asyncio, collections

class SlidingWindowRateLimiter:
    def __init__(self, max_calls: int, window: float):
        self.max_calls = max_calls
        self.window = window
        self._history: dict[str, list[float]] = collections.defaultdict(list)

    def is_allowed(self, key: str) -> tuple[bool, float]:
        now = time.monotonic()
        ts = [t for t in self._history[key] if now - t < self.window]
        self._history[key] = ts
        if len(ts) >= self.max_calls:
            wait = self.window - (now - ts[0])
            return False, max(0.0, wait)
        self._history[key].append(now)
        return True, 0.0
```

Apply it by calling `is_allowed(key)` at the start of a handler; sleep the
returned wait time if the call is not allowed (or return a "slow down" reply
for a more user-friendly experience).

### 7.5 Flood-wait retry wrapper (FastAPI / httpx equivalent)

The `FloodWaitHandler.execute_with_flood_protection` pattern maps directly to
any HTTP client that throws rate-limit errors:

```python
async def with_retry(coro_factory, max_retries=3, base_delay=1.0):
    for attempt in range(max_retries):
        try:
            return await coro_factory()
        except RateLimitError as e:
            wait = e.retry_after
            if wait > 300:
                raise
            await asyncio.sleep(wait)
        except Exception:
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(base_delay * (2 ** attempt))
    raise RuntimeError(f"Failed after {max_retries} attempts")
```

---

*Document generated from source analysis of `XbirrBot/utils/decorators/`,
`XbirrBot/utils/admin_check.py`, `XbirrBot/utils/flood_handler.py`,
`XbirrBot/utils/rate_limiter.py`, and `XbirrBot/utils/telegram_rate_limiter.py`.*
