# Utilities

This document covers every module inside `XbirrBot/utils/` except the `database/` and `decorators/` sub-packages (documented separately).  All descriptions are framework-agnostic so the same patterns can be replicated with aiogram + FastAPI or any other async Python stack.

---

## 1. `formatters.py` — Display Formatters

Two pure-function helpers for converting raw numeric values into human-readable strings.

### `get_readable_time(seconds: int) -> str`

Converts a raw second count into a compact, human-readable duration string.

| Input (s) | Output |
|---|---|
| 90 | `"1m:30s"` |
| 3661 | `"1h:1m:1s"` |
| 90061 | `"1 days, 1h:1m:1s"` |

**Algorithm:**

1. Repeatedly `divmod` the remainder by 60 (for seconds → minutes, minutes → hours) then by 24 (for hours → days), collecting each unit.
2. Append the matching suffix from `["s", "m", "h", "days"]`.
3. If a days component exists it is prepended as `"N days, "`, then the remaining units are joined with `:`.

**Usage context:** Bot uptime displays, ban/mute duration labels, countdown timers.

---

### `convert_bytes(size: float) -> str`

Converts a raw byte count into a two-decimal IEC binary unit string.

| Input | Output |
|---|---|
| 0 / falsy | `""` |
| 1 048 576 | `"1.00 MiB"` |
| 1 073 741 824 | `"1.00 GiB"` |

**Algorithm:** Repeatedly divides by 1 024, incrementing a unit index, until the value fits below 1 024.  Supported units: `B`, `KiB`, `MiB`, `GiB`, `TiB`.

**Usage context:** File-size labels in media or log-upload confirmations.

---

### Time Display Convention

> **All timestamps shown to users are formatted in 12-hour AM/PM EAT (East Africa Time, UTC+3).**

Wherever the bot displays a wall-clock time — activity logs, scheduled event notifications, transaction timestamps — the value must be converted to EAT and rendered as `"H:MM AM/PM EAT"` (e.g. `"6:00 PM EAT"`).  `formatters.py` does **not** contain a dedicated wall-clock helper; callers are responsible for this conversion before building a message string.

```python
# Reference pattern for any module that needs to show a wall-clock time
from datetime import datetime, timezone, timedelta

EAT = timezone(timedelta(hours=3))

def format_eat_time(dt: datetime) -> str:
    """Return dt in 12-hour AM/PM EAT, e.g. '6:00 PM EAT'."""
    eat_dt = dt.astimezone(EAT)
    return eat_dt.strftime("%-I:%M %p EAT")  # Linux; use %#I on Windows
```

---

## 2. `extraction.py` — Command Argument Helpers

Helpers for pulling a target user and an optional free-text reason out of a command message.  The helpers abstract away the three ways a user can be referenced: by reply, by `@mention` entity, or by numeric/username argument.

### `extract_reason(message, skip_args: int = 0) -> str`

Extracts the free-text reason that follows the user token in an admin command.

| Scenario | `skip_args` | Example input | Return |
|---|---|---|---|
| No command args | any | `/ban` | `""` |
| Reply + reason | 0 | `/ban spamming` | `"spamming"` |
| Reply + time + reason | 1 | `/tban 1h flooding` | `"flooding"` |
| Username + reason | 0 | `/ban @user spamming` | `"spamming"` |

**Logic:**

- If no command tokens exist, returns `""`.
- When the message is a reply the user token is implicit, so reason starts at index `1 + skip_args`.
- When the user is named as the first argument, reason starts at index `2 + skip_args`.
- All remaining tokens are joined with a single space.

---

### `extract_user(message) -> User` *(async)*

Resolves a Telegram `User` object from whichever targeting method the sender used:

1. **Reply** — returns the author of the replied-to message directly.
2. **Text-mention entity** — fetches the user by the numeric ID embedded in the mention entity (handles users without a visible `@username`).
3. **Username or numeric ID argument** — calls the messaging platform's user-lookup API.  If a bare `@` prefix is present it is stripped before the lookup.

Raises `ValueError("No user specified")` if none of the three methods yields a target.

---

## 3. `errors.py` — Error Handling Decorator

### `split_limits(text: str) -> list[str]`

Splits a long string into chunks of at most 2 048 characters, breaking only on newlines to preserve log readability.  Returns a list with a single element if the text is already short enough.

**Usage:** Ensures oversized error reports (full tracebacks with context) can be sent as multiple messages without exceeding platform limits.

---

### `capture_err` — Handler Decorator

A decorator applied to command handler functions that provides three layers of protection:

| Condition | Behaviour |
|---|---|
| Bot is forbidden from writing in the chat | The bot leaves the chat silently. |
| `OSError` / `ConnectionError` | Logs the error and replies with a localised `"connection_error"` string; does **not** re-raise. |
| Any other unhandled exception | Formats a full traceback with the triggering user ID, chat ID, and message text; splits it with `split_limits`; sends each chunk to the configured logger channel; **re-raises** the original exception so it propagates normally. |

```python
# Usage pattern
@capture_err
async def my_command_handler(client, message):
    ...
```

The error report format sent to the logger channel:

```
**ERROR** | `<user_id>` | `<chat_id>`

```<message_text>```

```<full_traceback>```
```

---

## 4. `exceptions.py` — Custom Exception Types

### `AssistantErr(Exception)`

A single domain-specific exception for **known, expected** bot failure conditions (missing configuration, unsupported operation, guard-clause failures).

```python
raise AssistantErr("TOKEN is not set in config.")
```

**Convention:**  Raise `AssistantErr` for anticipated error states; allow all other exceptions to propagate unmodified.  Callers that want to handle bot-level errors specifically catch `AssistantErr`; genuine programming errors remain uncaught and surface through `capture_err`.

---

## 5. `file_operations.py` — Resilient File Transfers

Async wrappers around media download and photo send operations that add retry logic and connection-error recovery.

### `safe_download_media(client, file_id, file_name=None, max_retries=3) -> str | None`

Downloads a file by its platform file ID.

| Error type | Behaviour |
|---|---|
| `TypeError` (bad `file_id`) | Returns `None` immediately; no retry. |
| `OSError` with socket/connection message | Retries with exponential back-off (`2 × 2^attempt` seconds). |
| Other `OSError` | Returns `None` immediately. |
| Rate-limit response | Waits the mandated number of seconds then retries. |
| Any other exception | Retries with exponential back-off up to `max_retries`. |

Returns the local file path on success, `None` after all retries are exhausted.

---

### `safe_send_photo(client, chat_id, photo, **kwargs) -> Message | None`

Sends a photo to a chat with the same retry / rate-limit handling as `safe_download_media`.  Returns the sent message object on success, `None` after all retries.

---

**Back-off formula used by both helpers:**

```
wait = retry_delay_base × 2^attempt   # retry_delay_base = 2 s
```

---

## 6. `pastebin.py` — Log / Data Upload

### `HottyBin(content: str) -> str` *(async)*

Uploads a plain-text string to the Pastebin public API and returns the resulting paste URL.

**Flow:**

1. POSTs `content` to `https://pastebin.com/api/api_post.php` with a fixed API key and `api_option=paste`.
2. Uses an `httpx.AsyncClient` for a non-blocking HTTP call.
3. Returns the raw response text (the paste URL on success, an error string on failure).

**Usage context:** Sending large outputs — such as full error tracebacks or data exports that exceed the bot message size limit — to users as a link rather than inline text.

> **Note:** The API key embedded in `pastebin.py` is a shared/public key.  For production deployments, replace it with a key stored in the environment/config file.

There is also a private `_netcat` helper (synchronous raw-socket POST to a custom host/port) that is not used in the active call path.

---

## 7. `logger.py` — Activity Logging

### `activity_log(message, action: str)` *(async)*

Sends a structured activity event to the bot's configured logger channel (`LOGGER_ID` from config).

**Gate:** The function first checks feature flag `2` in the database (`is_on_off(2)`).  If the flag is off, no message is sent.

**Log message format (HTML):**

```
<b><BotName> Activity Log</b>

<b>Chat ID:</b> <code>{chat_id}</code>
<b>Chat Name:</b> {chat_title}
<b>Chat Username:</b> @{chat_username}

<b>User ID:</b> <code>{user_id}</code>
<b>Name:</b> {user_mention}
<b>Username:</b> @{user_username}

<b>Action:</b> {action}
```

**Behaviour:**
- Only fires when the originating chat is not the logger channel itself (prevents log loops).
- Silently swallows any exception during the send (e.g. if the bot is not in the logger channel).

**Usage:** Called from command handlers after completing a significant action (e.g. ban, deposit, withdrawal) so admins have a full audit trail in one channel.

---

## 8. `simple_concurrent_wrapper.py` — Concurrency Manager

### `SimpleConcurrentManager`

A lightweight manager that wraps every command handler in an `asyncio.Task`, allowing all commands to run concurrently without a global serialisation lock.

#### Internal state

| Attribute | Type | Description |
|---|---|---|
| `active_tasks` | `dict[str, Task]` | Currently running tasks, keyed by a unique `"{name}_{id}_{timestamp}"` string. |
| `command_stats` | `dict[str, int]` | Invocation count per handler name. |
| `total_commands` | `int` | Cumulative invocations since startup. |
| `max_concurrent` | `int` | Peak simultaneous task count observed. |

#### `execute_concurrent(handler, *args, **kwargs)`

1. Generates a unique `task_id`.
2. Yields to the event loop for `0.2 s` (allows other tasks to start).
3. Updates stats.
4. Creates and awaits an `asyncio.Task` wrapping the original handler.
5. Cleans up `active_tasks` in a `finally` block.
6. Returns the handler's result, or `None` on exception.

#### `wrap_handler(handler) -> Callable`

Wraps a handler with `execute_concurrent` while preserving the original function's name and docstring (`functools.wraps`).  This is the method used when registering handlers.

```python
# Usage pattern
from XbirrBot.utils.simple_concurrent_wrapper import simple_concurrent_manager

async def my_handler(client, message):
    ...

concurrent_handler = simple_concurrent_manager.wrap_handler(my_handler)
```

#### `get_stats() -> dict`

Returns a snapshot of the four internal counters, suitable for a `/botstats` or health-check endpoint.

#### Module-level singleton

```python
simple_concurrent_manager = SimpleConcurrentManager()
```

A single shared instance is created at import time.  All modules should import and use this instance rather than creating their own.

---

## 9. `external/` — External Service Integrations

### 9.1 `external/ai_api_client.py` — AI Language Model Client

Synchronous HTTP client that wraps an external AI inference endpoint (Cloudflare Workers AI by default) with retry logic and structured error classification.

#### Configuration — `AI_APIConfig` (dataclass)

| Field | Default | Source |
|---|---|---|
| `base_url` | `AI_API_BASE_URL` | `config.py` / env |
| `token` | `AI_API_TOKEN` | `config.py` / env |
| `model` | `@cf/meta/llama-4-scout-17b-16e-instruct` | Hard-coded default |
| `timeout` | `30` s | Hard-coded default |
| `max_retries` | `3` | Hard-coded default |
| `retry_delay` | `1.0` s | Hard-coded default |
| `fallback_message` | `"Sorry, I couldn't process your request right now."` | Hard-coded default |

#### Error taxonomy — `AI_APIErrorType` (enum)

| Value | Condition |
|---|---|
| `NETWORK_ERROR` | `ConnectError` or generic `RequestError` |
| `TIMEOUT_ERROR` | `TimeoutException` |
| `AUTH_ERROR` | HTTP 401 |
| `RATE_LIMIT_ERROR` | HTTP 429 |
| `SERVER_ERROR` | HTTP 5xx |
| `INVALID_RESPONSE` | Non-JSON body or missing `result.response` key |
| `UNKNOWN_ERROR` | Everything else |

Only `NETWORK_ERROR`, `TIMEOUT_ERROR`, and `SERVER_ERROR` trigger a retry; all other errors return immediately.

#### Response — `AI_APIResponse` (dataclass)

```python
@dataclass
class AI_APIResponse:
    success: bool
    content: str
    error_type: Optional[AI_APIErrorType]
    status_code: Optional[int]
    response_time: Optional[float]
```

#### Request payload shape

```json
{
  "messages": [
    { "role": "system", "content": "<system prompt from strings/instruction.py>" },
    { "role": "user",   "content": "<user message>" }
  ]
}
```

The endpoint URL is composed as `base_url + model`.

#### Public API

| Symbol | Description |
|---|---|
| `AIAPIClient.get_response(user_message) -> str` | Main entry point. Returns the model's text reply, or `fallback_message` on any failure. |
| `get_ai_api_client() -> AIAPIClient` | Module-level singleton factory.  Returns the shared instance, creating it on first call. |

#### Back-off formula

```
delay = retry_delay × 2^attempt   # e.g. 1 s, 2 s, 4 s
```

---

### 9.2 `external/verifier.py` — Transaction / Payment Verifier

Validates a payment transaction ID and extracts the confirmed amount.

#### `verify_transaction(txid: str) -> dict`

| Return key | Type | Present when |
|---|---|---|
| `"status"` | `"success"` \| `"failed"` | Always |
| `"amount"` | `int` \| `float` | `status == "success"` |
| `"reason"` | `str` | `status == "failed"` |

**Validation rules (current implementation — simulation mode):**

1. Strip and upper-case the raw `txid`.
2. Return `failed` if blank or shorter than 6 characters.
3. Return `failed` if the string contains the literal `"FAIL"` (test-rejection hook).
4. Otherwise extract the first run of 1–6 digits from the TxID with a regex; use `100` if no digits are found; clamp to a minimum of `5`.
5. Return `success` with the extracted amount.

**Production replacement:** Step 4 is a simulation stub.  In production, replace that block with a real payment-gateway API call; wrap the raw API response with `_validate_result` before returning it.

#### `_validate_result(result: dict) -> dict`

Internal guard that ensures the result dict always has a `"status"` key and, on success, a valid numeric `"amount"`.  Returns a normalised failure dict if the shape is wrong, logging an error.  All code paths in `verify_transaction` pass through this guard.

---

## 10. `inline/` — Inline Keyboard Builders

Helpers that construct reusable inline keyboard markup objects.  Each function accepts a localisation strings dict `_` (keyed by string constant names) so button labels are automatically translated.

### 10.1 `inline/stats.py`

#### `stats_buttons(_, status: bool) -> InlineKeyboardMarkup`

Builds the keyboard for the `/stats` command response.

| `status` | Row 1 buttons | Row 2 buttons |
|---|---|---|
| `False` (normal user) | "Top Overall" (`TopOverall`) | Close |
| `True` (sudo/admin) | "Bot Stats" (`bot_stats_sudo`) + "Top Overall" (`TopOverall`) | Close |

Callback data values:
- `"TopOverall"` — triggers the overall leaderboard view.
- `"bot_stats_sudo"` — triggers the detailed bot statistics view (sudo only).
- `"close"` — universal close/delete handler.

---

#### `back_stats_buttons(_) -> InlineKeyboardMarkup`

Builds a two-button navigation row for sub-screens within the stats flow:

| Button | Callback |
|---|---|
| Back | `"stats_back"` |
| Close | `"close"` |

---

### 10.2 `inline/__init__.py` — `close_markup`

#### `close_markup(_) -> InlineKeyboardMarkup`

The simplest possible keyboard: a single "Close" button with callback data `"close"`.  Used wherever a message needs only a dismiss control and no other actions.

---

## 11. Utility Interaction Map

```
Command handler
│
├── @capture_err              ← errors.py: wraps handler, catches/logs exceptions
│   └── extract_user()        ← extraction.py: resolve target User
│       extract_reason()      ← extraction.py: parse free-text reason
│
├── safe_download_media()     ← file_operations.py: download with retry
│   safe_send_photo()         ← file_operations.py: send photo with retry
│
├── activity_log()            ← logger.py: post audit event to logger channel
│
├── get_ai_api_client()       ← external/ai_api_client.py: AI text response
│   verify_transaction()      ← external/verifier.py: validate payment TxID
│
├── HottyBin()                ← pastebin.py: upload oversized output
│
├── get_readable_time()       ← formatters.py: duration label
│   convert_bytes()           ← formatters.py: file-size label
│
├── stats_buttons()           ← inline/stats.py: keyboard for stats screen
│   back_stats_buttons()      ← inline/stats.py: back/close navigation
│   close_markup()            ← inline/__init__.py: single-close keyboard
│
└── simple_concurrent_manager.wrap_handler()
                              ← simple_concurrent_wrapper.py: concurrency
```

---

## 12. Replication Notes for aiogram + FastAPI

| Concern | Pattern |
|---|---|
| `capture_err` decorator | Implement as a middleware or a `try/except` wrapper around each router handler.  Send tracebacks to an admin chat via the bot's `send_message` method. |
| `extract_user` | aiogram exposes `message.reply_to_message.from_user`, `message.entities`, and `bot.get_chat(username_or_id)` — same three-path logic applies. |
| `safe_download_media` | Use `bot.download(file_id, destination=...)` wrapped in a retry loop with `asyncio.sleep` back-off. |
| `AIAPIClient` | Replace `httpx.Client` with `httpx.AsyncClient` for a fully async flow; keep the same `AI_APIResponse` / `AI_APIErrorType` structure. |
| Inline keyboards | aiogram uses `InlineKeyboardBuilder` or `InlineKeyboardMarkup(inline_keyboard=[[...]])` with `InlineKeyboardButton(text=..., callback_data=...)` — direct equivalent. |
| `SimpleConcurrentManager` | In aiogram, handlers are already concurrent by default.  The `wrap_handler` pattern can be simplified to a plain `asyncio.create_task` call if per-handler stats tracking is not needed. |
| `HottyBin` | Identical — `httpx.AsyncClient` POST to the Pastebin API.  Move the API key to an environment variable. |
| `activity_log` | Build an equivalent `async def activity_log(event, action)` that sends HTML to the configured `LOGGER_CHAT_ID` using `bot.send_message`. |
| EAT time formatting | Apply `datetime.astimezone(timezone(timedelta(hours=3)))` then `strftime("%-I:%M %p EAT")` before inserting any wall-clock time into a user-facing string. |
