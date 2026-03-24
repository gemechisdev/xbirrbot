# 07 — Database Layer

This document describes the MongoDB database layer used by XbirrBot.  All
descriptions are intentionally framework-agnostic; they focus on data
structure and logic so that a developer targeting any async stack (e.g.
**aiogram + FastAPI + Motor/Beanie**) can understand and replicate the layer
without reference to Telegram-specific libraries.

---

## 1. Connection Setup

### Modules

| Module | Role |
|--------|------|
| `XbirrBot/core/mongo.py` | Creates the Motor (async) and PyMongo (sync) clients. Exposes `motor_db`, `pymongodb`, and the backward-compatible alias `mongodb`. |
| `XbirrBot/utils/database/__init__.py` | Re-exports everything with `from .database import *` and `from .clonedb import *`, so callers only need `from XbirrBot.utils.database import <fn>`. |
| `XbirrBot/utils/database/database.py` | All application-level database functions. |
| `XbirrBot/utils/database/clonedb.py` | Clone-bot management functions (separate concern). |

### Connection settings (Motor / PyMongo)

```python
MONGO_SETTINGS = {
    "serverSelectionTimeoutMS": 5000,
    "connectTimeoutMS": 10000,
    "socketTimeoutMS": 20000,
    "heartbeatFrequencyMS": 10000,
    "retryWrites": True,
    "w": "majority",
    "maxPoolSize": 10,
    "minPoolSize": 1,
    "maxIdleTimeMS": 30000,
    "waitQueueTimeoutMS": 5000,
}
```

The database name is taken from the `BOT_NAME` environment variable (defaults
to `"XbirrBot"`).  When `MONGO_DB_URI` is absent, all three handles are set to
`None` and MongoDB features are silently unavailable.

---

## 2. Collections

| Collection variable | MongoDB collection name | Primary key / filter field |
|--------------------|------------------------|---------------------------|
| `usersdb` | `tgusersdb` | `user_id` (int, positive) |
| `chatsdb` | `chats` | `chat_id` (int, negative for groups) |
| `blacklist_chatdb` | `blacklistChat` | `chat_id` |
| `blockeddb` | `blockedusers` | `user_id` |
| `gbansdb` | `gban` | `user_id` |
| `sudoersdb` | `sudoers` | singleton doc keyed on `{"sudo": "sudo"}` |
| `langdb` | `language` | `chat_id` |
| `onoffdb` | `onoffper` | `on_off` (int flag) |
| `queriesdb` | `queries` | `chat_id` (uses magic sentinel `98324`) |
| `deposited_txidsdb` | `deposited_txids` | `txid` (uppercase string) |
| `withdrawalsdb` | `withdrawals` | `reference` (string) |
| `referralsdb` | `referrals` | `referred_user_id` |
| `cloneownerdb` | `cloneownerdb` | `bot_id` |
| `clonebotnamedb` | `clonebotnamedb` | `bot_id` |
| `clonebotdb` | `clonebotdb` (sync) | `bot_id` |

---

## 3. Document Schemas

### 3.1 `tgusersdb` — User Profile

```jsonc
{
  "user_id": 123456789,           // int, Telegram user ID
  "first_name": "Alice",
  "last_name": "B",
  "telebirr": "0911000000",       // optional payment account
  "cbe": "1000123456789",         // optional payment account
  "etb_balance": 0.0,             // float, Ethiopian Birr wallet
  "xcoin_balance": 0.0,           // float, in-app coin wallet
  "games_played": 0,              // lifetime counter
  "wins": 0,
  "losses": 0,
  "draws": 0,
  "total_etb_won": 0.0,
  "total_etb_spent": 0.0,
  "lottery_tickets_bought": 0,
  "lottery_wins": 0,
  "xcoins_earned": 0.0,           // lifetime XCoin accumulation
  "streak_days": 0,               // current consecutive-day streak
  "best_streak": 0,               // all-time highest streak
  "last_active_date": "2024-01-01",   // ISO date string (UTC)
  "claimed_today_date": "2024-01-01", // ISO date string; streak bonus gate
  "last_played_date": "2024-01-01",   // ISO date string; Day-7 free ticket gate
  "free_tickets": 0,              // accumulated free lottery tickets
  "badges_total": 10,
  "badges": [],                   // list of badge objects
  "transactions": [],             // list of transaction objects (newest first)
  // Weekly rolling stats (reset by reset_weekly_stats())
  "weekly_etb_won": 0.0,
  "weekly_games_played": 0,
  "weekly_wins": 0,
  "weekly_losses": 0,
  "weekly_draws": 0,
  // Monthly rolling stats (reset by reset_monthly_stats())
  "monthly_etb_volume": 0.0,
  "monthly_wins": 0,
  "monthly_losses": 0
}
```

**Transaction sub-document** (embedded array, newest-first):

```jsonc
{
  "action": "Game win",
  "amount": 10.0,
  "currency": "ETB",            // "ETB" or "XCoin"
  "status": "completed",
  "created_at": "2024-01-01T12:00:00+00:00"
}
```

### 3.2 `withdrawals`

```jsonc
{
  "reference": "WD-20240101-120000-123456789",
  "user_id": 123456789,
  "amount": 50.0,
  "method": "telebirr",         // "telebirr" | "cbe"
  "account_value": "0911000000",
  "status": "pending",          // "pending" | "approved" | "rejected"
  "created_at": "2024-01-01T12:00:00+00:00",
  "processed_at": null,
  "processed_by": null          // admin user_id when actioned
}
```

### 3.3 `deposited_txids`

```jsonc
{
  "txid": "ABC123",             // uppercased, unique deposit transaction ID
  "user_id": 123456789,
  "created_at": "2024-01-01T12:00:00+00:00"
}
```

### 3.4 `referrals`

```jsonc
{
  "referred_user_id": 111111111,
  "referrer_user_id": 222222222,
  "display_name": "Alice B",    // snapshot of Telegram display name; may be null
  "status": "pending",          // "pending" | "completed"
  "created_at": "2024-01-01T12:00:00+00:00",
  "completed_at": null
}
```

### 3.5 `queries` — Global Query Counter

```jsonc
{ "chat_id": 98324, "mode": 4712 }
```

`98324` is the **`QUERY_COUNTER_ID` sentinel** — a magic integer chosen so
this document never collides with a real chat or user ID.  `mode` holds the
cumulative bot-interaction count.

### 3.6 `sudoers` — Singleton

```jsonc
{ "sudo": "sudo", "sudoers": [111111111, 222222222] }
```

There is exactly one document in this collection; the entire list is read and
rewritten on every add/remove operation.

### 3.7 `onoffper` — Boolean Flags

```jsonc
{ "on_off": 1 }   // presence = flag is ON; absence = flag is OFF
```

The value `1` is used for the **maintenance** flag.  The document either
exists (maintenance ON) or does not (maintenance OFF).

---

## 4. Functions by Domain

### 4.1 User Management

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_served_user` | `(user_id) → bool` | Check if user has ever used the bot |
| `get_served_users` | `() → list[dict]` | All user documents (`user_id > 0`) |
| `add_served_user` | `(user_id)` | Insert user doc (no-op if exists) |
| `get_user_profile` | `(user_id) → dict` | Full profile, auto-creates default doc |
| `update_user_identity` | `(user_id, first_name, last_name)` | Persist Telegram display name |
| `update_user_payment_method` | `(user_id, method, value)` | Set `telebirr` or `cbe` account |
| `get_user_transactions` | `(user_id, limit=10) → list` | Most recent N transactions |
| `add_user_transaction` | `(user_id, action, amount, currency, status)` | Prepend transaction entry |
| `is_banned_user` | `(user_id) → bool` | Local bot ban check |
| `add_banned_user` | `(user_id)` | Locally ban user |
| `remove_banned_user` | `(user_id)` | Remove local ban |

### 4.2 Wallet / Transactions

| Function | Signature | Description |
|----------|-----------|-------------|
| `adjust_user_balances` | `(user_id, etb_delta=0, xcoin_delta=0) → dict` | Atomic balance adjustment; raises `ValueError` on negative result |
| `is_txid_used` | `(txid) → bool` | Deposit deduplication check |
| `mark_txid_used` | `(txid, user_id)` | Record txid as spent (`$setOnInsert` — idempotent) |
| `add_withdraw_request` | `(user_id, amount, method, account_value) → dict` | Create pending withdrawal |
| `approve_withdraw_request` | `(reference, admin_id, approved=True) → dict\|None` | Approve or reject by reference string |

### 4.3 Games

| Function | Signature | Description |
|----------|-----------|-------------|
| `record_game_played` | `(user_id)` | Stamps `last_played_date = today` (UTC). **Required gate** for the Day-7 free lottery ticket. |
| `add_weekly_activity` | `(user_id, etb_won, games_played, etb_volume, wins, losses, draws, etb_spent)` | Increments weekly, monthly, and lifetime stats in a single `$inc` |
| `get_user_rank_weekly` | `(user_id) → int` | 1-based weekly rank (count of users with strictly higher score) |

### 4.4 Lottery

| Function | Signature | Description |
|----------|-----------|-------------|
| `record_lottery_ticket_purchase` | `(user_id, etb_spent=0.0)` | `$inc lottery_tickets_bought` and optionally `total_etb_spent` |
| `record_lottery_win` | `(user_id)` | `$inc lottery_wins` |

### 4.5 Referral

| Function | Signature | Description |
|----------|-----------|-------------|
| `record_referral` | `(referred_user_id, referrer_user_id, display_name, is_served_fn) → dict` | Record a new referral; returns status string (`recorded`, `self_referral`, `existing_user`, `duplicate`) |
| `get_referral_info` | `(referred_user_id) → dict\|None` | Fetch single referral document |
| `complete_referral` | `(referred_user_id, adjust_balance_fn, add_transaction_fn) → dict` | Flip status to `completed`, award +5 XCoins to both parties |
| `get_referral_stats` | `(user_id) → dict` | `{total, successful, pending}` counts for a referrer |
| `get_top_referrers` | `(limit=10) → list[dict]` | Aggregation pipeline: group by `referrer_user_id`, sort by `successful_count` desc |
| `get_referral_list_page` | `(user_id, page=0, per_page=10) → dict` | Paginated referral list, sorted by `created_at` desc |

### 4.6 Leaderboard / Streak

| Function | Signature | Description |
|----------|-----------|-------------|
| `get_streak_info` | `(user_id) → dict` | Returns `streak_days`, `best_streak`, `last_active_date`, `claimed_today` |
| `update_streak_activity` | `(user_id) → dict` | Extends or resets streak based on `last_active_date` vs today/yesterday |
| `claim_streak_bonus` | `(user_id, adjust_balance_fn, add_transaction_fn) → dict` | Awards XCoin tier reward; grants free ticket on multiples of 7 **only if `last_played_date == today`** |
| `get_weekly_leaderboard` | `(limit=10) → list[dict]` | Sort by `weekly_etb_won` desc, then `weekly_games_played` desc |
| `get_weekly_leaderboard_by_activity` | `(limit=5) → list[dict]` | Sort by `weekly_games_played` desc |
| `get_monthly_leaderboard` | `(limit=10) → list[dict]` | Sort by `monthly_etb_volume` desc |
| `reset_weekly_stats` | `() → int` | Zero out weekly fields for all users; returns modified count |
| `reset_monthly_stats` | `() → int` | Zero out monthly fields for all users; returns modified count |

**Streak XCoin reward tiers:**

| Streak days | XCoin reward |
|-------------|-------------|
| 1–3 | 1 |
| 4–6 | 3 |
| 7+ | 5 |

### 4.7 Admin / Maintenance

| Function | Signature | Description |
|----------|-----------|-------------|
| `is_maintenance` | `() → bool` | **⚠ See note below** |
| `maintenance_on` | `()` | Enable maintenance mode |
| `maintenance_off` | `()` | Disable maintenance mode |
| `is_on_off` | `(on_off: int) → bool` | Generic flag presence check |
| `add_on` | `(on_off: int)` | Set a flag |
| `add_off` | `(on_off: int)` | Clear a flag |
| `get_queries` | `() → int` | Read global query counter |
| `set_queries` | `(mode: int)` | Increment global query counter by `mode` |
| `get_sudoers` | `() → list[int]` | List of sudo user IDs |
| `add_sudo` | `(user_id) → bool` | Grant sudo |
| `remove_sudo` | `(user_id) → bool` | Revoke sudo |
| `is_gbanned_user` | `(user_id) → bool` | Global ban check |
| `add_gban_user` | `(user_id)` | Globally ban user |
| `remove_gban_user` | `(user_id)` | Remove global ban |
| `get_gbanned` | `() → list[int]` | All globally banned user IDs |
| `get_lang` | `(chat_id) → str` | Active language code, default `"en"` |
| `set_lang` | `(chat_id, lang)` | Persist language setting |
| `is_served_chat` | `(chat_id) → bool` | Check if group chat is known |
| `add_served_chat` | `(chat_id)` | Register a group chat |
| `delete_served_chat` | `(chat_id)` | Deregister a group chat |
| `get_served_chats` | `() → list[dict]` | All group chat documents (`chat_id < 0`) |
| `blacklisted_chats` | `() → list[int]` | All blacklisted chat IDs |
| `blacklist_chat` | `(chat_id) → bool` | Add chat to blacklist |
| `whitelist_chat` | `(chat_id) → bool` | Remove chat from blacklist |

### 4.8 Clone-bot (clonedb.py)

| Function | Collection | Description |
|----------|-----------|-------------|
| `save_clonebot_owner(bot_id, user_id)` | `cloneownerdb` | Associate a cloned bot with its owner |
| `get_clonebot_owner(bot_id)` | `cloneownerdb` | Retrieve owner user ID for a bot |
| `save_clonebot_username(bot_id, user_name)` | `clonebotnamedb` | Persist the bot's username |
| `get_clonebot_username(bot_id)` | `clonebotnamedb` | Retrieve the bot's username |

> **Note:** `clonebotdb` uses the **synchronous** PyMongo client (`pymongodb`)
> while the other two clone collections use the async Motor client.

---

## 5. Quirks and Important Notes

### 5.1 `is_maintenance()` — Semantic Inversion

```python
async def is_maintenance() -> bool:
    # Returns True  → maintenance IS ON  (bot unavailable to users)
    # Returns False → maintenance IS OFF (bot operating normally)
```

The naming follows the question "**is** maintenance [mode active]?", which
matches the boolean value.  Callers that want to gate normal operation should
read this as:

```python
if await is_maintenance():
    # block the request — bot is down for maintenance
    return
```

The result is backed by an in-memory list cache (`maintenance = []`) protected
by `asyncio.Lock`.  The cache holds either `1` (ON) or `2` (OFF).  A DB read
only happens on the first call after process start or after a
`maintenance_on()` / `maintenance_off()` write.

### 5.2 `QUERY_COUNTER_ID` Magic Sentinel

```python
QUERY_COUNTER_ID = 98324
```

The global query counter is stored in the `queries` collection using
`chat_id = 98324`.  This value was chosen to avoid collisions with real
Telegram user or chat IDs.  `set_queries(n)` **adds** `n` to the existing
value — it does not overwrite it — so call sites should always pass a positive
increment (typically `1`).

### 5.3 `record_game_played()` and the Day-7 Free Ticket Gate

`record_game_played(user_id)` writes `last_played_date = <today UTC>` to the
user document.

`claim_streak_bonus()` grants a free lottery ticket **only when both of the
following are true:**

1. `streak_days >= 7` and `streak_days % 7 == 0` (i.e. exactly on multiples
   of 7: day 7, 14, 21, …).
2. `last_played_date == today`.

This means a user who simply opens the bot on a streak day but does not play a
game will **not** receive the free ticket.  Call `record_game_played()` after
any successful game completion.

### 5.4 `from .database import *` Export Pattern

`XbirrBot/utils/database/__init__.py` contains:

```python
from .database import *
from .clonedb import *
```

There is no explicit `__all__` list in `database.py`.  Every public name
(anything not prefixed with `_`) is therefore exported.  Private helpers such
as `_default_profile`, `_ensure_user_profile`, `_streak_xcoin_reward`, and
`_maintenance_lock` are intentionally excluded from the star-export by their
leading underscore.

---

## 6. Transaction Patterns

### 6.1 Balance Adjustment

All balance changes flow through `adjust_user_balances`:

```python
# Read current balances
profile = await get_user_profile(user_id)
new_etb   = round(profile["etb_balance"]   + etb_delta,   2)
new_xcoin = round(profile["xcoin_balance"] + xcoin_delta, 2)

# Guard against negative balances
if new_etb < 0:   raise ValueError("Insufficient ETB balance")
if new_xcoin < 0: raise ValueError("Insufficient XCoin balance")

# Write — single update_one call
await usersdb.update_one(
    {"user_id": user_id},
    {"$set":  {"etb_balance": new_etb, "xcoin_balance": new_xcoin},
     "$inc":  {"xcoins_earned": xcoin_delta}},  # only when xcoin_delta > 0
    upsert=True,
)
```

> **Note:** The read-check-write sequence is **not** wrapped in a MongoDB
> session or transaction.  Under heavy concurrent load, a race condition
> between two coroutines adjusting the same user's balance is theoretically
> possible.  A production hardening would replace the read+write with a
> conditional `$inc` guarded by an `$expr` filter, or use a MongoDB
> multi-document transaction.

### 6.2 Deposit Deduplication (`$setOnInsert`)

```python
await deposited_txidsdb.update_one(
    {"txid": txid},
    {"$setOnInsert": {"txid": txid, "user_id": user_id, "created_at": ...}},
    upsert=True,
)
```

`$setOnInsert` makes the write idempotent: if the txid already exists the
operation matches the document but sets nothing, so the stored `user_id` is
never overwritten.

### 6.3 Transaction History (Embedded Array, Prepend)

```python
await usersdb.update_one(
    {"user_id": user_id},
    {"$push": {"transactions": {"$each": [entry], "$position": 0}}},
    upsert=True,
)
```

Using `$position: 0` keeps the array newest-first, so `get_user_transactions`
can simply slice `transactions[:limit]` without sorting.

### 6.4 Withdrawal Lifecycle

```
add_withdraw_request()   → status = "pending"
approve_withdraw_request(approved=True)  → status = "approved"
approve_withdraw_request(approved=False) → status = "rejected"
```

`approve_withdraw_request` filters on `{"reference": ref, "status": "pending"}`
so it silently no-ops if the request has already been actioned.

---

## 7. Query / Aggregation Patterns

### 7.1 Leaderboard (find + sort + limit)

The leaderboard queries project only the fields needed, apply a compound sort,
and limit results — no aggregation pipeline required:

```python
cursor = usersdb.find(
    {"user_id": {"$gt": 0}},
    {"user_id": 1, "first_name": 1, "weekly_etb_won": 1, ...},
).sort([("weekly_etb_won", -1), ("weekly_games_played", -1)]).limit(10)
```

**Recommended index for Motor/Beanie:**

```python
# Compound index matching the leaderboard sort
{"weekly_etb_won": -1, "weekly_games_played": -1}
```

### 7.2 User Rank (count-based)

Rather than materialising the full leaderboard, `get_user_rank_weekly` uses
`count_documents` to count how many users score strictly higher:

```python
rank = await usersdb.count_documents({
    "$or": [
        {"weekly_etb_won": {"$gt": user_etb_won}},
        {"weekly_etb_won": user_etb_won, "weekly_games_played": {"$gt": user_games}},
    ]
})
return rank + 1  # 1-based
```

### 7.3 Top Referrers (aggregation pipeline)

```python
pipeline = [
    {"$match":  {"status": "completed"}},
    {"$group":  {"_id": "$referrer_user_id", "successful_count": {"$sum": 1}}},
    {"$sort":   {"successful_count": -1}},
    {"$limit":  limit},
]
```

### 7.4 Weekly / Monthly Reset (`update_many`)

Periodic stat resets zero out rolling fields across the entire collection:

```python
await usersdb.update_many(
    {},
    {"$set": {"weekly_etb_won": 0, "weekly_games_played": 0, ...}},
)
```

These are intended to be called by a scheduled task (e.g. a cron job or
`APScheduler` job) once per week / month.

---

## 8. In-Memory Caches

| Cache | Type | Scope | Protected by |
|-------|------|-------|--------------|
| `langm` | `dict` | language code per `chat_id` | — (last-write-wins) |
| `maintenance` | `list` | single-element list: `[1]` or `[2]` | `asyncio.Lock` |

Both caches live in the module-level scope of `database.py` and survive for
the lifetime of the process.  They are **not** shared across worker processes
or replicas.  In a multi-process deployment (e.g. gunicorn workers), each
process maintains its own copy and maintenance state changes may not propagate
immediately to sibling processes.

---

## 9. Replication Notes for aiogram + FastAPI (Motor/Beanie)

| Concern | XbirrBot approach | Motor/Beanie equivalent |
|---------|------------------|------------------------|
| Async client | `AsyncIOMotorClient` | Same — Motor is Motor |
| Sync client | `MongoClient` (PyMongo) | Use only for clone-bot or migrate to Motor |
| Model validation | None (raw dicts + `_default_profile`) | Define a `Beanie Document` per collection |
| upsert pattern | `update_one(..., upsert=True)` | `await Model.find_one(...).upsert(...)` or `Save()` |
| Balance guard | Read→validate→write (no session) | Wrap in `async with await client.start_session() as s: async with s.start_transaction():` for safety |
| Scheduled resets | External cron / `APScheduler` | Same — trigger `reset_weekly_stats()` / `reset_monthly_stats()` |
| Recommended indexes | See §7 | Declare via `Settings.indexes` in Beanie `Document` |
