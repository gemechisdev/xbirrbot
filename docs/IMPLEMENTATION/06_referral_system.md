# 06 — Referral System

> **Framework-agnostic.** All logic is described in terms of plain async functions
> and HTTP/bot-event concepts so that a developer using **aiogram + FastAPI** (or
> any other stack) can understand and replicate it without Pyrogram knowledge.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Deep-link Format](#2-deep-link-format)
3. [Entry-point: `handle_referral_start`](#3-entry-point-handle_referral_start)
   - 3.1 [Validation Checks (all 4)](#31-validation-checks-all-4)
   - 3.2 [Security Rationale](#32-security-rationale)
4. [Database Layer: `record_referral`](#4-database-layer-record_referral)
5. [Completion Trigger: `process_deposit`](#5-completion-trigger-process_deposit)
6. [Database Layer: `complete_referral`](#6-database-layer-complete_referral)
7. [Notification Flow](#7-notification-flow)
8. [Sequence Diagram](#8-sequence-diagram)
9. [Constants & Configuration](#9-constants--configuration)
10. [Data Model](#10-data-model)
11. [UI Surfaces](#11-ui-surfaces)
12. [Leaderboard Bonus](#12-leaderboard-bonus)
13. [Replication Guide (aiogram + FastAPI)](#13-replication-guide-aiogram--fastapi)

---

## 1. Overview

The referral system rewards both parties when one user introduces another to the
bot and the new user makes their first qualifying deposit.

| Event | Who gets rewarded | Reward |
|---|---|---|
| Referred user makes first ETB deposit (≥ any verified amount, minimum 5 ETB enforced by UX) | Referred user (welcome bonus) | +5 XCoins |
| Same event | Referrer | +5 XCoins |

Lifecycle of a referral:

```
pending  →  completed
```

A referral is created in the **`pending`** state the moment a new user opens the
bot via a referral deep-link. It transitions to **`completed`** atomically when
the referred user successfully processes their first ETB deposit.

---

## 2. Deep-link Format

```
https://t.me/xbirrbot?start=ref_<referrer_id>
```

- `ref_` is a fixed prefix that distinguishes referral deep-links from other
  `/start` parameters.
- `<referrer_id>` is the integer Telegram user ID of the person who shared the
  link.

**Example:** `https://t.me/xbirrbot?start=ref_123456789`

When a user opens this URL, the Telegram client launches the bot and sends a
`/start ref_123456789` message.  The `/start` handler inspects the parameter,
detects the `ref_` prefix, strips it, and calls `handle_referral_start` with the
raw suffix (`"123456789"`).

---

## 3. Entry-point: `handle_referral_start`

```
async handle_referral_start(
    referrer_id_str: str,        # raw suffix after "ref_", e.g. "123456789"
    new_user_id: int,            # Telegram user ID of the person who clicked
    new_user_display_name: str,  # "First Last" or "First" or "User <id>"
    is_served_fn,                # async (user_id: int) -> bool
    record_referral_fn,          # async (referred, referrer, display_name, is_served_fn) -> dict
) -> None
```

This function is called from the `/start` handler **only when** the start
parameter begins with `ref_`. It applies four sequential validation checks.
If any check fails the function returns silently (no error is shown to the
user). Only if all four checks pass does it call `record_referral`.

### 3.1 Validation Checks (all 4)

| # | Check | Condition to pass |
|---|---|---|
| 1 | **Valid integer** | `int(referrer_id_str)` does not raise `ValueError` / `TypeError` |
| 2 | **Not self-referral** | `new_user_id != referrer_id` |
| 3 | **New user not yet served** | `await is_served_fn(new_user_id)` returns `False` |
| 4 | **Referrer exists** | `await is_served_fn(referrer_id)` returns `True` |

Checks are applied in the order above. Check 2 is evaluated **before any
database call** to short-circuit immediately on the cheapest guard.

```
referrer_id_str
      │
      ▼
[1] int(referrer_id_str) → fails? → return
      │
      ▼
[2] new_user_id == referrer_id? → yes → return
      │
      ▼
[3] is_served(new_user_id) → True? → return   (existing user, not eligible)
      │
      ▼
[4] is_served(referrer_id) → False? → return  (referrer doesn't exist)
      │
      ▼
    record_referral(new_user_id, referrer_id, display_name)
```

### 3.2 Security Rationale

| Check | Why it exists |
|---|---|
| Valid integer | Prevents crashes from malformed or tampered deep-links (e.g. `ref_abc`, `ref_<script>`). |
| Not self-referral | Prevents users from earning XCoins by clicking their own link in a private browser window. |
| New user not yet served | Prevents existing users from repeatedly claiming welcome bonuses by opening old referral links. A referral only makes sense for first-time users. |
| Referrer exists | Prevents abuse via crafted links that embed arbitrary numeric IDs. If the referrer ID is not in the system the link was fabricated and must be rejected. |

---

## 4. Database Layer: `record_referral`

```
async record_referral(
    referred_user_id: int,
    referrer_user_id: int,
    display_name: str | None,   # stored for referral-list UI rendering
    is_served_fn,               # injected for testing
) -> {"status": str}
```

**Return statuses:**

| Status | Meaning |
|---|---|
| `"recorded"` | Document inserted; referral is now pending. |
| `"self_referral"` | `referred_user_id == referrer_user_id`. |
| `"existing_user"` | `is_served_fn(referred_user_id)` returned `True`. |
| `"duplicate"` | A referral document already exists for `referred_user_id`. A user can only be referred once. |

> **Note:** The handler (`handle_referral_start`) already performs checks 1–4
> before calling `record_referral`. The DB function repeats the self-referral and
> existing-user guards as a defence-in-depth measure for direct calls.

**Document inserted into the `referrals` collection:**

```json
{
  "referred_user_id": 987654321,
  "referrer_user_id": 123456789,
  "display_name":     "Jane Doe",
  "status":           "pending",
  "created_at":       "2026-03-17T14:05:00+00:00",
  "completed_at":     null
}
```

Fields:

| Field | Type | Description |
|---|---|---|
| `referred_user_id` | int | The new user who clicked the link. Used as the lookup key. |
| `referrer_user_id` | int | The user who shared the link. |
| `display_name` | str \| null | Telegram display name of the referred user at join time. Used in the referral-list UI. |
| `status` | `"pending"` \| `"completed"` | Lifecycle state. |
| `created_at` | ISO-8601 UTC string | Timestamp of the initial click. |
| `completed_at` | ISO-8601 UTC string \| null | Set when the referral is completed. |

---

## 5. Completion Trigger: `process_deposit`

`process_deposit` is the wallet service function that verifies a payment
transaction and credits ETB to the user's balance. After every **successful**
deposit it runs the following referral-completion logic:

```python
referral_doc = await get_referral_info(user_id)          # look up by referred_user_id
if referral_doc and referral_doc["status"] == "pending":
    result = await complete_referral(user_id)
    if result["status"] == "success":
        # attach referral_completed to the return dict so the caller can notify
        return_dict["referral_completed"] = {
            "referrer_id":  result["referrer_id"],
            "referred_id":  result["referred_id"],
            "xcoin_reward": XCOIN_REFERRAL_REWARD,   # 5
        }
```

Key points:

- The check is **unconditional on deposit amount** at the service layer — the
  minimum-amount gate is enforced by the UX (≥ 5 ETB prompt) and the external
  verifier, not by `process_deposit` itself.
- The referral is completed **atomically** in the same request as the deposit.
  There is no separate cron job or delayed task.
- `process_deposit` **does not** send any Telegram messages. It returns a dict
  with a `referral_completed` key. The caller (deposit input handler) is
  responsible for the notifications.
- If `complete_referral` returns any status other than `"success"` (e.g.
  `"already_completed"`, `"not_found"`), the `referral_completed` key is
  **not** added to the return dict and no notifications are sent.

---

## 6. Database Layer: `complete_referral`

```
async complete_referral(
    referred_user_id: int,
    adjust_balance_fn,     # async (user_id, xcoin_delta) -> profile
    add_transaction_fn,    # async (user_id, label, amount, currency, status) -> None
) -> {"status": str, "referrer_id": int, "referred_id": int}
```

**Return statuses:**

| Status | Meaning |
|---|---|
| `"success"` | Referral completed; both wallets credited. |
| `"not_found"` | No referral document exists for `referred_user_id`. |
| `"already_completed"` | The referral was already completed; idempotency guard. |

**Steps performed on success (in order):**

1. Load the referral document from MongoDB using `referred_user_id` as the key.
2. Guard against double-completion (`status == "completed"` → return early).
3. Update the document:
   - `status` → `"completed"`
   - `completed_at` → current UTC timestamp (ISO-8601)
4. Credit **+5 XCoins** to the **referrer's** XCoin balance.
5. Credit **+5 XCoins** to the **referred user's** XCoin balance.
6. Insert a transaction record for the referrer: label `"Referral reward"`, currency `"XCoin"`, status `"completed"`.
7. Insert a transaction record for the referred user: label `"Referral welcome bonus"`, currency `"XCoin"`, status `"completed"`.
8. Return `{"status": "success", "referrer_id": ..., "referred_id": ...}`.

Steps 3–7 are not wrapped in a MongoDB transaction (the project does not use
multi-document transactions). The `already_completed` guard in step 2 provides
idempotency.

---

## 7. Notification Flow

Notifications are sent by the **deposit input handler** (the layer that calls
`process_deposit`) **after** the deposit success message has already been sent
to the depositing user. Both notifications are best-effort — a send failure is
caught and logged without affecting the deposit result.

### Message to the referred user (the depositor)

```
🎉 Referral bonus unlocked!

Your first deposit was confirmed.
You've been awarded +5 🪙 XCoins as a welcome bonus from your referrer!
```

Template key: `referral_bonus_notif`  
Format argument: `{0}` = `xcoin_reward` (integer, e.g. `5`)

### Message to the referrer

```
🎉 Your referral paid off!

<b>Jane Doe</b> made their first deposit.
You've earned +5 🪙 XCoins as a referral reward!
```

Template key: `referral_bonus_notif_referrer`  
Format arguments: `{0}` = referred user's display name, `{1}` = `xcoin_reward`

### Error handling

Each send is wrapped in a `try/except`. A failure to deliver (e.g. user blocked
the bot) is logged at `WARNING` level and does not raise or affect the deposit
result.

---

## 8. Sequence Diagram

```mermaid
sequenceDiagram
    actor NewUser as New User
    actor Referrer as Referrer
    participant Bot as Bot (handler layer)
    participant ReferralSvc as referral.py
    participant DepositSvc as wallet/service.py
    participant DB as MongoDB (referrals + wallets)

    Note over Referrer,Bot: Phase 1 — Link click
    Referrer->>Bot: Shares https://t.me/xbirrbot?start=ref_<referrer_id>
    NewUser->>Bot: /start ref_<referrer_id>
    Bot->>ReferralSvc: handle_referral_start("referrer_id", new_user_id, ...)
    ReferralSvc->>ReferralSvc: [1] parse int(referrer_id_str)
    ReferralSvc->>ReferralSvc: [2] new_user != referrer?
    ReferralSvc->>DB: is_served_user(new_user_id)  [3]
    DB-->>ReferralSvc: False (brand-new user)
    ReferralSvc->>DB: is_served_user(referrer_id)  [4]
    DB-->>ReferralSvc: True (referrer exists)
    ReferralSvc->>DB: record_referral(new_user_id, referrer_id, display_name)
    DB-->>ReferralSvc: {status: "recorded"}
    ReferralSvc-->>Bot: (returns, referral is now pending)
    Bot-->>NewUser: Normal /start welcome message

    Note over NewUser,Bot: Phase 2 — First deposit
    NewUser->>Bot: Submits TxID via deposit flow
    Bot->>DepositSvc: process_deposit(new_user_id, method, txid)
    DepositSvc->>DB: verify + credit ETB balance
    DB-->>DepositSvc: ETB credited
    DepositSvc->>DB: get_referral_info(new_user_id)
    DB-->>DepositSvc: {status: "pending", referrer_user_id: ...}
    DepositSvc->>DB: complete_referral(new_user_id)
    DB->>DB: set status=completed, completed_at=now()
    DB->>DB: +5 XCoins → referrer wallet
    DB->>DB: +5 XCoins → new_user wallet
    DB->>DB: insert transaction records (both)
    DB-->>DepositSvc: {status: "success", referrer_id, referred_id}
    DepositSvc-->>Bot: result + referral_completed:{referrer_id, referred_id, xcoin_reward:5}

    Note over Bot,Referrer: Phase 3 — Notifications
    Bot-->>NewUser: "Deposit successful" message
    Bot-->>NewUser: referral_bonus_notif ("+5 🪙 welcome bonus")
    Bot-->>Referrer: referral_bonus_notif_referrer ("Jane Doe deposited, +5 🪙")
```

---

## 9. Constants & Configuration

| Constant | Location | Value | Description |
|---|---|---|---|
| `XCOIN_REFERRAL_REWARD` | `database.py` | `5` | XCoins awarded to each party on completion. |
| `REFERRAL_LIST_PER_PAGE` | `database.py` / `referral.py` | `10` | Rows per page in the paginated referral list. |
| `_TOP_REFERRERS_TTL` | `referral.py` | `60` (seconds) | In-memory TTL cache for the top-referrers leaderboard query. |
| Weekly bonus | `referral.py` (UI text) | `50` XCoins | Extra bonus surfaced in the referral home text for the current week's top referrer (display only). |

---

## 10. Data Model

### `referrals` collection (MongoDB)

```
{
  referred_user_id : Int64          -- indexed, lookup key
  referrer_user_id : Int64          -- indexed for stats aggregation
  display_name     : String | null  -- referred user's name at join time
  status           : "pending" | "completed"
  created_at       : String         -- ISO-8601 UTC, e.g. "2026-03-17T14:05:00+00:00"
  completed_at     : String | null  -- set when status → "completed"
}
```

**Recommended indexes:**
- Unique index on `referred_user_id` (one referral per referred user).
- Index on `referrer_user_id` + `status` (for stats and leaderboard aggregations).

### Wallet fields affected

The `adjust_user_balances` helper is called with `xcoin_delta=5` for both
parties. This increments the `xcoin_balance` field on the user document.

---

## 11. UI Surfaces

### `/referral` command (also `/invite`, `/refer`)

Displays the referral home screen:

- User's unique referral link.
- Reward explanation (≥ 5 ETB first payment → +5 🪙 each).
- Stats: total referred, successful (paid), pending.
- Weekly top referrer with bonus indication.
- Buttons: **Copy link** (copy-to-clipboard), **Share link** (pre-filled share
  URL), **My referral list**, **Main menu**.

### Referral list (`referral_list_<page>` callback)

Paginated list of all referrals (10 per page), sorted by `created_at`
descending. Each row shows:

```
N. Display Name  │ Joined Mar 17, 2:05 PM  │ ✅ Paid → +5 🪙
N. Display Name  │ Joined Mar 16, 9:30 AM  │ ⏳ Pending first play
```

Navigation: ◀ Prev / Next ▶ (shown only when applicable), 🔄 Refresh, 🔙 Referrals.

---

## 12. Leaderboard Bonus

`get_top_referrers` runs a MongoDB aggregation pipeline:

```json
[
  { "$match":  { "status": "completed" } },
  { "$group":  { "_id": "$referrer_user_id", "successful_count": { "$sum": 1 } } },
  { "$sort":   { "successful_count": -1 } },
  { "$limit":  <limit> }
]
```

Results are cached in memory for 60 seconds to avoid a database hit on every
`/referral` command invocation. The cache is an in-process dict
`{data: list | None, ts: float}` reset when the TTL expires.

The top referrer's extra 50 XCoin weekly bonus is **surfaced in the UI text
only**; the actual crediting logic is not yet implemented in the current
codebase (the number is computed as `50 if successful_count > 0 else 0` and
displayed as a teaser).

---

## 13. Replication Guide (aiogram + FastAPI)

### `/start` handler

```python
@router.message(CommandStart())
async def start_handler(message: Message):
    args = message.text.split(maxsplit=1)
    param = args[1] if len(args) > 1 else ""
    if param.startswith("ref_"):
        await handle_referral_start(
            referrer_id_str=param[4:],   # strip "ref_"
            new_user_id=message.from_user.id,
            new_user_display_name=build_display_name(message.from_user),
            is_served_fn=db.is_served_user,
            record_referral_fn=db.record_referral,
        )
    # … rest of start logic
```

### `handle_referral_start` (framework-agnostic)

```python
async def handle_referral_start(
    referrer_id_str, new_user_id, new_user_display_name,
    is_served_fn, record_referral_fn
):
    try:
        referrer_id = int(referrer_id_str)          # [1] valid int
    except (ValueError, TypeError):
        return

    if new_user_id == referrer_id:                  # [2] not self
        return

    if await is_served_fn(new_user_id):             # [3] brand-new
        return

    if not await is_served_fn(referrer_id):         # [4] referrer exists
        return

    await record_referral_fn(
        new_user_id, referrer_id, new_user_display_name
    )
```

### Deposit handler (after calling `process_deposit`)

```python
result = await process_deposit(user_id, method, txid)
if result["status"] == "success":
    await message.answer(format_deposit_success(result))

    referral = result.get("referral_completed")
    if referral:
        # Notify referred user
        with suppress(Exception):
            await bot.send_message(
                referral["referred_id"],
                STRINGS["referral_bonus_notif"].format(referral["xcoin_reward"]),
            )
        # Notify referrer
        with suppress(Exception):
            await bot.send_message(
                referral["referrer_id"],
                STRINGS["referral_bonus_notif_referrer"].format(
                    user_display_name, referral["xcoin_reward"]
                ),
            )
```

### `record_referral` (MongoDB, framework-agnostic)

```python
async def record_referral(referred_id, referrer_id, display_name):
    if referred_id == referrer_id:
        return {"status": "self_referral"}
    if await is_served_user(referred_id):
        return {"status": "existing_user"}
    if await referrals_col.find_one({"referred_user_id": referred_id}):
        return {"status": "duplicate"}
    await referrals_col.insert_one({
        "referred_user_id": referred_id,
        "referrer_user_id": referrer_id,
        "display_name":     display_name,
        "status":           "pending",
        "created_at":       utc_now_iso(),
        "completed_at":     None,
    })
    return {"status": "recorded"}
```

### `complete_referral` (MongoDB, framework-agnostic)

```python
async def complete_referral(referred_id):
    doc = await referrals_col.find_one({"referred_user_id": referred_id})
    if not doc:
        return {"status": "not_found"}
    if doc["status"] == "completed":
        return {"status": "already_completed"}

    referrer_id = doc["referrer_user_id"]
    await referrals_col.update_one(
        {"referred_user_id": referred_id},
        {"$set": {"status": "completed", "completed_at": utc_now_iso()}},
    )
    await add_xcoin(referrer_id,  +XCOIN_REFERRAL_REWARD, label="Referral reward")
    await add_xcoin(referred_id,  +XCOIN_REFERRAL_REWARD, label="Referral welcome bonus")
    return {"status": "success", "referrer_id": referrer_id, "referred_id": referred_id}
```
