# 05 — Leaderboard & Streaks

> **Audience**: developers implementing the same feature set in any async bot framework
> (e.g. aiogram + FastAPI).  All framework-specific APIs have been abstracted away.

---

## Table of Contents

1. [Leaderboard Hub Navigation](#1-leaderboard-hub-navigation)
2. [Weekly Leaderboard](#2-weekly-leaderboard)
3. [Monthly Leaderboard](#3-monthly-leaderboard)
4. [Streak System](#4-streak-system)
5. [Streak Bonus Claim](#5-streak-bonus-claim)
6. [`@leaderboard` Decorator](#6-leaderboard-decorator)
7. [Display Helpers](#7-display-helpers)
8. [Admin Reset Operations](#8-admin-reset-operations)
9. [Database Schema Reference](#9-database-schema-reference)

---

## 1. Leaderboard Hub Navigation

The leaderboard entry point is a **hub screen** that shows a quick summary
(top-10 weekly board + the caller's streak) and acts as a navigation menu.

### Callback routes

| Button label key       | Callback data        | Destination                          |
|------------------------|----------------------|--------------------------------------|
| `lb_btn_weekly`        | `lb_weekly`          | Full weekly leaderboard              |
| `lb_btn_monthly`       | `lb_monthly`         | Full monthly leaderboard             |
| `lb_btn_streak`        | `lb_streak`          | User's streak detail screen          |
| `lb_btn_claim_bonus`   | `lb_claim_bonus`     | Claim daily streak bonus             |
| `lb_btn_main_menu`     | `start_back`         | Bot main menu                        |

The hub callback (`lb_main`) also calls `update_streak_activity(user_id)` so
that simply navigating to the leaderboard counts as a daily active event.

### Hub text layout

```
🏆 xbirr Champions

Weekly Top 10 — ETB Won
━━━━━━━━━━━━━━━━━━━
1. Alice – 420 ETB │ 5W / 1L / 0D 👑
2. Bob   – 310 ETB │ 3W / 2L / 1D
...
Your rank: #4 — 200 ETB won │ 2W / 1L / 0D
━━━━━━━━━━━━━━━━━━━
🔥 Your streak: 3 days
Next milestone: Day 4 → +3 🪙 XCoins
```

**Next-milestone logic** (helper `_next_milestone(streak)`):

| Current streak | Next milestone day | XCoin reward |
|----------------|--------------------|--------------|
| 0–3            | 4                  | +3 🪙        |
| 4–6            | 7                  | +5 🪙        |
| 7+             | Next multiple of 7 | +5 🪙        |

---

## 2. Weekly Leaderboard

### Section 1 — Top 10 by ETB Won

Populated by `get_weekly_leaderboard(limit=10)`.

**Database query** (MongoDB):

```python
usersdb.find(
    {"user_id": {"$gt": 0}},
    {projection: [user_id, first_name, last_name, weekly_etb_won,
                  weekly_games_played, weekly_wins, weekly_losses, weekly_draws]}
).sort([("weekly_etb_won", -1), ("weekly_games_played", -1)]).limit(10)
```

Primary sort: `weekly_etb_won` descending.  Tie-break: `weekly_games_played`
descending.

Each row is rendered as:

```
{rank}. {name} – {etb} ETB │ {wl}
```

The rank-1 entry appends a 👑 crown.

### Section 2 — Most Active Players

Populated by `get_weekly_leaderboard_by_activity(limit=5)`, passed into
`get_weekly_board_text` via the **`get_weekly_active_fn` parameter**.

```python
usersdb.find(
    {"user_id": {"$gt": 0}, "weekly_games_played": {"$gt": 0}},
    {projection: [user_id, first_name, last_name, weekly_games_played,
                  weekly_wins, weekly_losses, weekly_draws]}
).sort("weekly_games_played", -1).limit(5)
```

Each row shows **games played** instead of ETB:

```
{rank}. {name} – {games} games │ {wl}
```

`get_weekly_active_fn` is an injected dependency (defaults to
`get_weekly_leaderboard_by_activity`).  Pass `None` or a stub to disable the
section in tests.

### Full weekly screen layout

```
📅 Weekly Leaderboard

🏅 Top 10 by ETB Won:
━━━━━━━━━━━━━━━━━━━
1. Alice – 420 ETB │ 5W / 1L / 0D 👑
...

━━━━━━━━━━━━━━━━━━━
🎮 Most Active Players:
━━━━━━━━━━━━━━━━━━━
1. Charlie – 12 games │ 4W / 6L / 2D 👑
...
```

Navigation buttons on this screen: **Monthly board** | **Back**.

---

## 3. Monthly Leaderboard

Populated by `get_monthly_leaderboard(limit=10)`.

```python
usersdb.find(
    {"user_id": {"$gt": 0}},
    {projection: [user_id, first_name, last_name,
                  monthly_etb_volume, monthly_wins, monthly_losses]}
).sort("monthly_etb_volume", -1).limit(10)
```

Sorted by **ETB wagered volume** (not ETB won).  Entries display wins-only:

```
{rank}. {name} – {volume} ETB │ {wins}W
```

Month/year label is derived from the current UTC date:
`calendar.month_name[now.month]` + year (e.g. `July 2025`).

End-of-month prize pool (displayed as static text, disbursement handled
separately):

| Rank | XCoin bonus |
|------|-------------|
| 🥇 1st | +50 🪙 |
| 🥈 2nd | +25 🪙 |
| 🥉 3rd | +10 🪙 |

Navigation buttons: **Weekly board** | **Back**.

---

## 4. Streak System

### Concept

A **daily streak** counts consecutive calendar days on which a user was
active.  "Active" means either:

- Opening the leaderboard hub (calls `update_streak_activity`), **or**
- Entering any game via a pay-callback decorated with `@leaderboard` (see
  §6).

The clock resets at **midnight UTC** (displayed to users as midnight EAT,
UTC+3 — the string `lb_streak_warning` says "Midnight EAT resets the day
counter").

### Persistent fields (per user document)

| Field              | Type   | Description                                           |
|--------------------|--------|-------------------------------------------------------|
| `streak_days`      | int    | Current consecutive-day count                        |
| `best_streak`      | int    | Highest `streak_days` ever reached                   |
| `last_active_date` | string | ISO date `YYYY-MM-DD` (UTC) of last streak update    |
| `last_played_date` | string | ISO date of last actual game play (for free tickets) |
| `claimed_today_date` | string | ISO date when the bonus was last claimed           |

### `update_streak_activity(user_id)` — logic

```
today  = UTC date as "YYYY-MM-DD"
yesterday = today - 1 day

if last_active_date == today:
    return current streak_info unchanged   # idempotent

elif last_active_date == yesterday:
    streak_days += 1                       # extend streak

else:
    streak_days = 1                        # missed a day → reset

if streak_days > best_streak:
    best_streak = streak_days

persist: streak_days, best_streak, last_active_date = today
```

### `record_game_played(user_id)` — logic

Called by the `@leaderboard` decorator (see §6) every time a user enters a
game.  Only sets `last_played_date = today`.  This field is the **gate** for
the Day-7 free lottery ticket.

### Streak reward tiers

| Streak day range | XCoin reward per day |
|------------------|----------------------|
| Days 1–3         | +1 🪙                |
| Days 4–6         | +3 🪙                |
| Day 7+           | +5 🪙                |

Constants: `STREAK_TIER_1_REWARD = 1`, `STREAK_TIER_2_REWARD = 3`,
`STREAK_TIER_3_REWARD = 5`.

---

## 5. Streak Bonus Claim

### Overview

A user may **claim their streak bonus once per calendar day** via the
`lb_claim_bonus` callback.  The service function `process_claim_bonus` wraps
`claim_streak_bonus` (the database function) and formats the response text.

### `claim_streak_bonus(user_id)` — logic (database layer)

```
today = UTC date "YYYY-MM-DD"

if claimed_today_date == today:
    return {"status": "already_claimed"}

xcoin_reward = _streak_xcoin_reward(streak_days)

free_ticket = (streak_days >= 7)
           AND (streak_days % 7 == 0)    # every 7th day milestone
           AND (last_played_date == today)   # user played a game today

if free_ticket:
    free_tickets += 1   ($inc)

claimed_today_date = today   ($set)
xcoin_balance += xcoin_reward   (via adjust_user_balances)
add transaction record "Streak Day N bonus"

return {
    "status": "claimed",
    "xcoin_reward": xcoin_reward,
    "streak_days": streak_days,
    "free_ticket": free_ticket,
}
```

### `process_claim_bonus(user_id, _)` — presentation layer

Interprets the result from `claim_streak_bonus` and returns a localised
message string:

| Condition                                   | Response key                    |
|---------------------------------------------|---------------------------------|
| `status == "already_claimed"`               | `lb_claim_already`              |
| `status == "claimed"` + `free_ticket=True`  | `lb_claim_warrior_7day`         |
| `status == "claimed"` + Day-7 but no play   | `lb_claim_warrior_no_play`      |
| `status == "claimed"` (normal day)          | `lb_claim_success`              |
| Any other status / exception                | `lb_claim_error`                |

### Flow diagram — streak bonus claim

```
User taps "🎁 Claim daily bonus"
            │
            ▼
  claim_streak_bonus(user_id)
            │
            ▼
  ┌─────────────────────────┐
  │ claimed_today == today? │──YES──► return "already_claimed"
  └────────────┬────────────┘             │
               │ NO                       ▼
               ▼              "✅ Already claimed today!
  xcoin_reward = tier(streak_days)  Come back tomorrow for Day N+1."
               │
               ▼
  ┌──────────────────────────────────┐
  │ streak_days ≥ 7                  │
  │ AND streak_days % 7 == 0         │──NO──► free_ticket = False
  │ (7-day milestone)?               │
  └──────────────┬───────────────────┘
                 │ YES
                 ▼
  ┌──────────────────────────────────┐
  │ last_played_date == today?       │──NO──► free_ticket = False
  │ (did user play a game today?)    │
  └──────────────┬───────────────────┘
                 │ YES
                 ▼
         free_ticket = True
         free_tickets += 1
               │
         (both paths rejoin here)
               │
               ▼
  persist claimed_today_date = today
  xcoin_balance += xcoin_reward
  add transaction record
               │
               ▼
  ┌──────────────────────────────┐
  │ free_ticket == True?         │──YES──► "🎉 7-DAY WARRIOR!"
  │                              │         + ticket confirmation
  └──────────────┬───────────────┘
                 │ NO
                 ▼
  ┌──────────────────────────────┐
  │ 7-day milestone              │──YES──► "🔥 Day N streak bonus claimed!
  │ but no game played?          │          ⚠️ Play a game today for ticket"
  └──────────────┬───────────────┘
                 │ NO
                 ▼
       "🔥 Streak bonus claimed!
        Day N → +X 🪙 XCoins
        Come back tomorrow — Day N+1 gives Y 🪙!"
```

---

## 6. `@leaderboard` Decorator

### Purpose

Transparently records **streak activity** and **game play** whenever a user
triggers any game entry callback, without duplicating that logic inside every
handler.

### Implementation (framework-agnostic)

```python
from functools import wraps

def leaderboard(handler):
    @wraps(handler)
    async def wrapper(client, msg_or_callback, *args, **kwargs):
        try:
            user_id = msg_or_callback.from_user.id
            await update_streak_activity(user_id)  # extend/reset streak
            await record_game_played(user_id)       # gate for Day-7 ticket
        except Exception as exc:
            log_warning(f"streak update failed for {handler.__name__}: {exc}")
        return await handler(client, msg_or_callback, *args, **kwargs)
    return wrapper
```

Both `update_streak_activity` and `record_game_played` are called on **every**
game entry.  Failures are swallowed so a database hiccup never blocks gameplay.

### Where it is applied

`@leaderboard` must be placed on **game entry pay-callbacks** — the callbacks
that fire when a user confirms they want to join/start a game.  Example pattern
(aiogram equivalent in comments):

```python
# Pyrogram style (current codebase):
@app.on_callback_query(filters.regex("^rps_random:(etb|xcoin)$"))
@leaderboard          # ← outermost: runs before the handler body
@languageCB           # ← innermost: injects localisation dict as _
async def rps_pay_callback(client, cb, _):
    ...

# aiogram equivalent:
@router.callback_query(F.data.regexp(r"^rps_random:(etb|xcoin)$"))
@leaderboard
@language_cb          # your i18n middleware/decorator
async def rps_pay_callback(callback: CallbackQuery, _: dict):
    ...
```

### ⚠️ Ordering requirement

`@leaderboard` **must be the outermost decorator** (closest to the
`@app.on_callback_query` / `@router.callback_query` line).  If it is placed
below `@languageCB` the wrapper will receive the localisation dict as the
second positional argument instead of the message/callback object and
`msg_or_callback.from_user.id` will raise `AttributeError`.

Decorator execution order (outermost first):

```
request arrives
    │
    ▼
@leaderboard wrapper   → updates streak + records game play
    │
    ▼
@languageCB wrapper    → injects localisation dict
    │
    ▼
handler body           → game logic
```

---

## 7. Display Helpers

### `_wl_str(entry, prefix="weekly") → str`

Builds the compact wins/losses/draws string used throughout leaderboard
displays.

```python
def _wl_str(entry: dict, prefix: str = "weekly") -> str:
    w = int(entry.get(f"{prefix}_wins",   0))
    l = int(entry.get(f"{prefix}_losses", 0))
    d = int(entry.get(f"{prefix}_draws",  0))
    return f"{w}W / {l}L / {d}D"
```

**Examples:**

| `entry` values                          | `prefix`    | Result          |
|-----------------------------------------|-------------|-----------------|
| `weekly_wins=5, losses=1, draws=0`      | `"weekly"`  | `5W / 1L / 0D`  |
| `weekly_wins=0, losses=0, draws=0`      | `"weekly"`  | `0W / 0L / 0D`  |

The monthly leaderboard **does not use** `_wl_str`; it displays wins only
(`{wins}W`) because the monthly document does not carry a `monthly_draws`
field.

### `_ordinal(n) → str`

Converts an integer rank to ordinal string (`1 → "1st"`, `2 → "2nd"`, etc.)
with correct handling of 11th/12th/13th.

### `_xcoin_reward(streak_days) → int`

Mirrors the database-layer `_streak_xcoin_reward` for use in UI strings
(e.g. "already_claimed" message shows tomorrow's reward):

```python
def _xcoin_reward(streak_days: int) -> int:
    if streak_days <= 3: return 1
    if streak_days <= 6: return 3
    return 5
```

---

## 8. Admin Reset Operations

Two admin-only callbacks exist to reset leaderboard stats:

| Callback data              | Function              | Fields reset                                              |
|----------------------------|-----------------------|-----------------------------------------------------------|
| `lb_admin_reset_weekly`    | `reset_weekly_stats`  | `weekly_etb_won`, `weekly_games_played`, `weekly_wins`, `weekly_losses`, `weekly_draws` |
| `lb_admin_reset_monthly`   | `reset_monthly_stats` | `monthly_etb_volume`, `monthly_wins`, `monthly_losses`   |

Both use `update_many({}, {$set: ...})` (all users) and are gated to
`OWNER_ID`.  They do **not** reset streak data (`streak_days`,
`last_active_date`, etc.).

---

## 9. Database Schema Reference

All fields live on the shared **user profile document** in `usersdb`.

### Weekly fields (reset each week)

| Field                 | Type  | Updated by                          |
|-----------------------|-------|-------------------------------------|
| `weekly_etb_won`      | float | `add_weekly_activity(etb_won=...)`  |
| `weekly_games_played` | int   | `add_weekly_activity(games_played=1)` |
| `weekly_wins`         | int   | `add_weekly_activity(wins=1)`       |
| `weekly_losses`       | int   | `add_weekly_activity(losses=1)`     |
| `weekly_draws`        | int   | `add_weekly_activity(draws=1)`      |

### Monthly fields (reset each month)

| Field                 | Type  | Updated by                               |
|-----------------------|-------|------------------------------------------|
| `monthly_etb_volume`  | float | `add_weekly_activity(etb_volume=...)`    |
| `monthly_wins`        | int   | `add_weekly_activity(wins=1)`            |
| `monthly_losses`      | int   | `add_weekly_activity(losses=1)`          |

### Streak / bonus fields (never auto-reset)

| Field                 | Type   | Updated by                            |
|-----------------------|--------|---------------------------------------|
| `streak_days`         | int    | `update_streak_activity`              |
| `best_streak`         | int    | `update_streak_activity`              |
| `last_active_date`    | string | `update_streak_activity`              |
| `last_played_date`    | string | `record_game_played` (via `@leaderboard`) |
| `claimed_today_date`  | string | `claim_streak_bonus`                  |
| `free_tickets`        | int    | `claim_streak_bonus` (Day-7 only)     |

> `add_weekly_activity` also increments the lifetime counters `wins`,
> `losses`, `draws`, `games_played`, `total_etb_won`, and `total_etb_spent`
> in the same single `$inc` operation, keeping writes atomic.
