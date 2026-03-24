# 03 — Games: Lottery

> **Audience:** Developers reimplementing xbirrbot with a different framework  
> (e.g. aiogram + FastAPI). All framework-specific code has been stripped; only  
> logic, data flows, and validation rules are described here.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Constants & Configuration](#2-constants--configuration)
3. [In-Memory State Structure](#3-in-memory-state-structure)
4. [Database Fields](#4-database-fields)
5. [Ticket Purchase Flow](#5-ticket-purchase-flow)
   - [5a. ETB payment path](#5a-etb-payment-path)
   - [5b. XCoin payment path](#5b-xcoin-payment-path)
   - [5c. Validation rules](#5c-validation-rules)
   - [5d. Sequence diagram](#5d-sequence-diagram)
6. [Free Ticket via Day-7 Streak Bonus](#6-free-ticket-via-day-7-streak-bonus)
   - [6a. Gate conditions](#6a-gate-conditions)
   - [6b. record_game_played requirement](#6b-record_game_played-requirement)
   - [6c. Free-ticket flow diagram](#6c-free-ticket-flow-diagram)
7. [Draw Mechanics](#7-draw-mechanics)
   - [7a. Minimum players check](#7a-minimum-players-check)
   - [7b. Winner selection algorithm](#7b-winner-selection-algorithm)
   - [7c. Prize pool calculation](#7c-prize-pool-calculation)
   - [7d. Pending result object](#7d-pending-result-object)
8. [Payout Flow after Draw](#8-payout-flow-after-draw)
   - [8a. Happy path (winner selected)](#8a-happy-path-winner-selected)
   - [8b. Cancelled draw (refund path)](#8b-cancelled-draw-refund-path)
   - [8c. Admin rejection path](#8c-admin-rejection-path)
   - [8d. Payout sequence diagram](#8d-payout-sequence-diagram)
9. [Scheduled Draw Trigger](#9-scheduled-draw-trigger)
10. [Time Display: EAT / 12-hour AM/PM](#10-time-display-eat--12-hour-ampm)
11. [Pre-draw Notification](#11-pre-draw-notification)
12. [Result Broadcast](#12-result-broadcast)
13. [User-facing Screens](#13-user-facing-screens)
14. [Service Layer API Reference](#14-service-layer-api-reference)
15. [Full Flow Diagram](#15-full-flow-diagram)

---

## 1. Overview

The lottery is a **pool-based, fixed-schedule draw** where users buy numbered tickets  
in one of three price tiers. At the scheduled draw time an admin (or automated  
scheduler) triggers `prepare_draw_result`, which deterministically selects a winner  
using a seeded PRNG. An admin then calls `approve_draw_result` to commit the payout.

There is no on-chain randomness; transparency is achieved by exposing the **seed**  
used for the draw so the result can be independently reproduced.

---

## 2. Constants & Configuration

| Constant | Value | Purpose |
|---|---|---|
| `XCOIN_PER_ETB` | `2` | XCoin-to-ETB conversion rate for ticket pricing |
| `MAX_TICKETS_PER_USER` | `3` | Per-pool, per-draw ticket cap per user |
| `MIN_PLAYERS_FOR_DRAW` | `3` | Minimum **distinct** users needed to run a draw |
| `PRIZE_PAYOUT_RATE` | `0.9` | Fraction of pot paid to winner (90%) |

### Pools

| Pool ID | Entry fee (ETB) | XCoin equivalent | Draw time (EAT, 12h) |
|---|---|---|---|
| `pool_5` | 5.00 ETB | 10 XCoin | **6:00 PM EAT** |
| `pool_10` | 10.00 ETB | 20 XCoin | **9:20 PM EAT** |
| `pool_25` | 25.00 ETB | 50 XCoin | **10:55 PM EAT** |

XCoin cost = `entry_fee_etb × XCOIN_PER_ETB`.

---

## 3. In-Memory State Structure

All active lottery state is held in a single in-memory dict (`LOTTERY_STATE`).  
It is **not persisted to the database** between bot restarts — only lifetime stats  
(`lottery_tickets_bought`, `lottery_wins`) and the free-ticket counter  
(`free_tickets`) are written to MongoDB.

```
LOTTERY_STATE
└── pools
    ├── pool_5
    │   ├── config          # entry_fee_etb, draw_time, xcoin_per_etb
    │   ├── tickets         # list of ticket dicts for current draw cycle
    │   ├── history         # list of approved/cancelled result dicts
    │   └── pending_result  # None, or the result dict awaiting admin approval
    ├── pool_10
    │   └── … (same structure)
    └── pool_25
        └── … (same structure)
```

### Ticket dict (appended to `pool.tickets`)

```json
{
  "ticket_number": 1,
  "user_id": 123456789,
  "paid_currency": "ETB",
  "paid_amount": 10.0,
  "entry_fee_etb": 10.0,
  "created_at": "2025-01-15T18:30:00+00:00"
}
```

`ticket_number` is sequential within the current draw cycle: `len(tickets) + 1`  
before appending the new ticket.

---

## 4. Database Fields

The following fields on the `users` MongoDB document are written by the lottery:

| Field | Type | Written by | Description |
|---|---|---|---|
| `lottery_tickets_bought` | int | `record_lottery_ticket_purchase` | Lifetime ticket count |
| `total_etb_spent` | float | `record_lottery_ticket_purchase` | Lifetime ETB spent on tickets (ETB purchases only) |
| `lottery_wins` | int | `record_lottery_win` | Lifetime win count |
| `free_tickets` | int | `claim_streak_bonus` | Available free ticket credits |
| `last_played_date` | str (`YYYY-MM-DD`) | `record_game_played` | Date user last played any game (UTC) |
| `claimed_today_date` | str (`YYYY-MM-DD`) | `claim_streak_bonus` | Date streak bonus was last claimed (UTC) |
| `streak_days` | int | `update_streak_activity` | Current login streak in days |

---

## 5. Ticket Purchase Flow

Entry point: user selects a pool and a payment method.

### 5a. ETB payment path

1. Look up the user's `etb_balance` from DB (`get_user_profile`).
2. Check `etb_balance >= entry_fee_etb` — fail with `"Insufficient ETB balance."` if not.
3. Deduct fee: `adjust_user_balances(user_id, etb_delta=-entry_fee_etb)`.
4. Write a transaction record:  
   `add_user_transaction(user_id, "Lottery ticket (pool_id)", entry_fee_etb, "ETB", "completed")`.
5. Call `record_lottery_ticket_purchase(user_id, etb_spent=entry_fee_etb)` —  
   increments `lottery_tickets_bought` and `total_etb_spent`.
6. Build ticket dict and append to `pool["tickets"]`.
7. Return `{ "status": "success", "ticket_number": N, "pool_id": ..., "draw_time": ... }`.

### 5b. XCoin payment path

1. Compute `xcoin_cost = entry_fee_etb × XCOIN_PER_ETB` (rounded to 2 dp).
2. Check `xcoin_balance >= xcoin_cost` — fail with `"Insufficient XCoin balance."` if not.
3. Deduct fee: `adjust_user_balances(user_id, xcoin_delta=-xcoin_cost)`.
4. Write transaction: `add_user_transaction(user_id, ..., xcoin_cost, "XCOIN", "completed")`.
5. Call `record_lottery_ticket_purchase(user_id, etb_spent=0.0)` —  
   `total_etb_spent` is **not** incremented for XCoin purchases.
6. Build ticket dict (`paid_currency="XCOIN"`, `paid_amount=xcoin_cost`,  
   `entry_fee_etb=entry_fee_etb`) and append.
7. Return success result.

> **Note:** `entry_fee_etb` is always stored in the ticket regardless of payment  
> method so pot calculations are always in ETB.

### 5c. Validation rules

| Rule | Failure message |
|---|---|
| `pool_id` must be one of `pool_5 / pool_10 / pool_25` | `"Unsupported pool"` |
| User's existing tickets in this pool < `MAX_TICKETS_PER_USER` (3) | `"You already have N ticket(s)… Maximum is 3 per draw."` |
| Sufficient balance for the chosen currency | `"Insufficient ETB balance."` / `"Insufficient XCoin balance."` |

### 5d. Sequence diagram

```
User                       Bot Logic                   Database
 |                             |                            |
 |-- tap "Pay with ETB" -----> |                            |
 |                             |-- get_user_profile(uid) -> |
 |                             | <-- { etb_balance }  ----- |
 |                             |                            |
 |                             | [balance check]            |
 |                             |-- adjust_user_balances --> |
 |                             |-- add_user_transaction --> |
 |                             |-- record_ticket_purchase ->|
 |                             |                            |
 |                             | [build ticket, append]     |
 | <-- "Ticket #N confirmed" - |                            |
```

---

## 6. Free Ticket via Day-7 Streak Bonus

### 6a. Gate conditions

A free lottery ticket credit (`free_tickets += 1`) is granted **only** when ALL  
of the following are true at the time `claim_streak_bonus` is called:

| Condition | Check |
|---|---|
| `streak_days >= 7` | User has maintained a streak of at least 7 days |
| `streak_days % 7 == 0` | Current streak is an exact multiple of 7 (day 7, 14, 21 …) |
| `last_played_date == today` | User played at least one game **today** (UTC date) |
| Bonus not already claimed today | `claimed_today_date != today` |

If `streak_days % 7 == 0` but `last_played_date != today`, the XCoin reward is  
still granted but `free_tickets` is **not** incremented. The user receives a  
warning message (key `lb_claim_warrior_no_play`) prompting them to play a game.

### 6b. record_game_played requirement

Every game (XO, RPS, Number Guess) must call `record_game_played(user_id)` upon  
completion of a paid round. This function writes:

```
usersdb.update_one(
    { "user_id": user_id },
    { "$set": { "last_played_date": "YYYY-MM-DD" } }   # UTC date
)
```

The lottery plugin itself does **not** call `record_game_played`. It is expected  
that the mini-games call it. The free ticket check at streak claim time reads  
`last_played_date` from the profile to determine eligibility.

### 6c. Free-ticket flow diagram

```
claim_streak_bonus(user_id)
       |
       v
claimed_today_date == today?
  YES → return { status: "already_claimed" }
  NO  ↓
       |
streak_days >= 7 AND streak_days % 7 == 0?
  NO  → free_ticket = False
  YES ↓
       |
last_played_date == today (UTC)?
  NO  → free_ticket = False  (XCoin reward still given; warning shown)
  YES → free_ticket = True
       |
       v
free_ticket == True?
  YES → $inc { free_tickets: 1 }, $set { claimed_today_date }
  NO  → $set { claimed_today_date }
       |
       v
adjust_user_balances(xcoin_delta=xcoin_reward)
add_user_transaction("Streak Day N bonus", xcoin_reward, "XCoin")
return { status: "claimed", xcoin_reward, streak_days, free_ticket }
```

> The `free_tickets` field is a **credit counter** — the lottery purchase flow is  
> responsible for consuming it (decrement `free_tickets` and skip the balance  
> deduction step) when a user redeems a free ticket. This redemption logic is  
> outside the current code scope but the DB field is defined.

---

## 7. Draw Mechanics

### 7a. Minimum players check

`prepare_draw_result(pool_id, seed)` first counts the number of **distinct**  
`user_id` values across all tickets in the pool.

```
participants = { ticket["user_id"] for ticket in tickets }
if len(participants) < MIN_PLAYERS_FOR_DRAW (3):
    → draw_status = "cancelled", requires_refund = True
```

A cancelled result is still placed in `pool["pending_result"]` so an admin can  
explicitly approve it (triggering refunds) or reject it.

### 7b. Winner selection algorithm

When there are enough participants:

1. Derive a seed: if no explicit `seed` is provided, use  
   `int(datetime.now(UTC).timestamp())`.
2. Create a seeded PRNG: `rng = random.Random(seed)`.
3. Select winner index: `winner_index = rng.randrange(len(tickets))`.
4. The winning ticket is `tickets[winner_index]`.

The seed is stored in the result object, making the draw **fully reproducible**  
by anyone who knows the ticket list order and the seed value.

### 7c. Prize pool calculation

```
pot_etb   = sum(ticket["entry_fee_etb"] for ticket in tickets)   # rounded to 2dp
prize_etb = round(pot_etb × PRIZE_PAYOUT_RATE, 2)                # 90% of pot
```

The remaining 10% (`pot_etb - prize_etb`) is retained as platform fee — no  
separate payout is made for it in the current implementation.

### 7d. Pending result object

`prepare_draw_result` stores a dict in `pool["pending_result"]` and returns it:

```json
{
  "status": "pending",
  "pool_id": "pool_10",
  "draw_status": "winner_selected",
  "winner_user_id": 123456789,
  "winner_ticket_number": 3,
  "ticket_count": 5,
  "seed": 1736956200,
  "winner_index": 2,
  "pot_etb": 50.0,
  "prize_etb": 45.0,
  "participant_ids": [101, 102, 103, 104, 105],
  "created_at": "2025-01-15T19:20:00+00:00"
}
```

For a cancelled draw (`draw_status = "cancelled"`):

```json
{
  "status": "pending",
  "pool_id": "pool_10",
  "draw_status": "cancelled",
  "reason": "Not enough players",
  "requires_refund": true,
  "participant_ids": [101, 102],
  "ticket_count": 2,
  "seed": null,
  "created_at": "2025-01-15T19:20:00+00:00"
}
```

---

## 8. Payout Flow after Draw

### 8a. Happy path (winner selected)

`approve_draw_result(pool_id, admin_id, approved=True)`:

1. Confirm `pool["pending_result"]` exists and `draw_status == "winner_selected"`.
2. Credit prize: `adjust_user_balances(winner_user_id, etb_delta=prize_etb)`.
3. Write transaction: `add_user_transaction(winner_user_id, "Lottery prize (pool_id)", prize_etb, "ETB", "completed")`.
4. Call `record_lottery_win(winner_user_id)` — increments `lottery_wins`.
5. Notify every ticket holder:
   - **Winner:** `"🎉 You won pool_id! Ticket #N won X.XX ETB."`
   - **Others:** `"🎲 Result — pool_id\nWinner ticket: #N."`
6. Mark result approved: set `status = "approved"`, record `approved_by`,  
   `approved_at`.
7. Archive: append result to `pool["history"]`; clear `pool["pending_result"]`  
   and **`pool["tickets"]`** (pool resets for the next draw cycle).

### 8b. Cancelled draw (refund path)

When `approve_draw_result` is called with an approved cancelled result  
(`draw_status == "cancelled"`):

1. Iterate over every ticket in `pool["tickets"]`.
2. For each ticket refund the exact amount paid in the original currency:
   - `paid_currency == "XCOIN"` → `adjust_user_balances(uid, xcoin_delta=paid_amount)`
   - Otherwise → `adjust_user_balances(uid, etb_delta=paid_amount)`
3. Write refund transaction for each user.
4. Notify each user: `"⚠️ Draw cancelled — pool_id. Your ticket was refunded."`
5. Archive and clear tickets (same as happy path).

### 8c. Admin rejection path

When `approve_draw_result(approved=False)` is called:

- The `pending_result` status is set to `"rejected"`, `approved_by` and  
  `approved_at` are recorded.
- **No balance changes occur.**  
- The pending result remains accessible; the draw must be re-run or tickets  
  manually managed.

### 8d. Payout sequence diagram

```
Admin / Scheduler          Bot Logic                      Database
       |                       |                               |
       |-- approve_draw ------> |                              |
       |                       | pending result exists?        |
       |                       | draw_status == winner_selected|
       |                       |-- adjust_balances(winner) --> |
       |                       |-- add_transaction(winner) --> |
       |                       |-- record_lottery_win -------> |
       |                       |                               |
       |                       |-- notify winner               |
       |                       |-- notify all others           |
       |                       |                               |
       |                       | pool.history.append(result)   |
       |                       | pool.pending_result = None    |
       |                       | pool.tickets.clear()          |
       | <-- approved result - |                               |
```

---

## 9. Scheduled Draw Trigger

Draws are triggered at the scheduled draw time for each pool (see §2).  
All times are in **East Africa Time (EAT, UTC+3)**.

| Pool | Scheduled draw time (EAT) |
|---|---|
| `pool_5` | 6:00 PM |
| `pool_10` | 9:20 PM |
| `pool_25` | 10:55 PM |

**Implementation pattern (scheduler):**

The scheduler (e.g. APScheduler, Celery Beat, or a FastAPI background task)  
should:

1. At ~10 minutes before draw time: call `notify_upcoming_draw(pool_id, notify_fn)`  
   to send a "10 minutes remaining" alert to all ticket holders.
2. At draw time: call `prepare_draw_result(pool_id)` to compute and stage the result.
3. Either:
   - **Auto-approve mode:** immediately call `approve_draw_result(pool_id, admin_id=<bot_user_id>, approved=True)`  
     (use the bot's own Telegram user ID as the `admin_id`; retrieve it at startup via the messaging platform API).
   - **Admin-review mode:** send the pending result to an admin channel; wait for  
     an admin callback before calling `approve_draw_result`.

There is no built-in scheduler in the current codebase — the draw pipeline  
functions are designed to be called by an external scheduler or an admin command.

---

## 10. Time Display: EAT / 12-hour AM/PM

All lottery-facing time strings are stored and displayed in  
**12-hour AM/PM EAT format** (e.g. `"6:00 PM EAT"`, `"9:20 PM EAT"`).

- The `draw_time` value in each pool's config is a **pre-formatted string** —  
  no runtime timezone conversion is done.
- The string is displayed verbatim in lobby rows, join headers, ticket  
  confirmation messages, and pre-draw notifications.
- When implementing a scheduler, convert the draw time string to an aware  
  `datetime` by parsing it as `UTC+3` (EAT has no DST).

---

## 11. Pre-draw Notification

`notify_upcoming_draw(pool_id, notify_user_fn)`:

1. Compute current pot: `sum(ticket["entry_fee_etb"] for ticket in pool["tickets"])`.
2. Collect the set of distinct `user_id` values from active tickets.
3. Send each user:  
   `"⏰ pool_id closes in 10 minutes.\nCurrent pot: X.XX ETB."`
4. Returns the number of users notified.

---

## 12. Result Broadcast

`broadcast_latest_result(pool_id, send_message_fn, get_recipients_fn)`:

1. Take the last entry in `pool["history"]`.
2. Build a message:
   - `draw_status == "cancelled"` → `"⚠️ pool_id draw was cancelled (<3 players). All entries refunded."`
   - `draw_status == "winner_selected"` → `"🏆 pool_id winner ticket #N.\nPrize: X.XX ETB."`
3. Fetch all served users via `get_recipients_fn` (returns list of `{user_id}` dicts  
   or plain int-convertible values).
4. Send the message to each recipient; return total sent count.

---

## 13. User-facing Screens

| Screen | Trigger | Key data shown |
|---|---|---|
| **Lottery lobby** | `/lottery` command or back-navigation | Pool list: entry fee, player count, current pot, draw time |
| **Pool join screen** | Tap pool join button | Current pot, projected pot after user joins, draw time, min players, max tickets |
| **Payment screen** | Seen on pool join screen | Two buttons: "Pay with ETB" / "Pay with XCoin" |
| **Ticket confirmed** | After successful payment | Ticket number, pool label, updated pot, player count, draw time |
| **My Tickets** | "My Tickets" button | List of active ticket numbers per pool for the requesting user |
| **Past Results** | "Past Results" button | Most recent result per pool (winner ticket + prize, or cancelled) |
| **Rules** | "Rules" button | Static rules text (max tickets, min players, payout rate, draw mechanism) |

---

## 14. Service Layer API Reference

### `enter_lottery(user_id, pool_id, pay_with, state, ...)`

Async. Validates and purchases a ticket.

| Parameter | Type | Default |
|---|---|---|
| `user_id` | int | required |
| `pool_id` | str | required |
| `pay_with` | `"ETB"` \| `"XCOIN"` | `"ETB"` |
| `state` | dict | `LOTTERY_STATE` |
| `get_profile_fn` | async callable | `get_user_profile` |
| `adjust_balance_fn` | async callable | `adjust_user_balances` |
| `add_transaction_fn` | async callable | `add_user_transaction` |
| `notify_user_fn` | async callable \| None | `None` |
| `record_ticket_fn` | async callable \| None | `record_lottery_ticket_purchase` |

Returns `{ "status": "success", "ticket_number": int, "pool_id": str, "draw_time": str }`  
or `{ "status": "failed", "reason": str }`.

---

### `prepare_draw_result(pool_id, seed, state)`

Sync. Selects winner (or marks as cancelled) and stages result in  
`pool["pending_result"]`.

| Parameter | Type | Default |
|---|---|---|
| `pool_id` | str | required |
| `seed` | int \| None | `None` → `int(now_utc.timestamp())` |
| `state` | dict | `LOTTERY_STATE` |

Returns the pending result dict.

---

### `approve_draw_result(pool_id, admin_id, approved, state, ...)`

Async. Commits or rejects the pending draw result.

| Parameter | Type | Default |
|---|---|---|
| `pool_id` | str | required |
| `admin_id` | int | required |
| `approved` | bool | `True` |
| `state` | dict | `LOTTERY_STATE` |
| `adjust_balance_fn` | async callable | `adjust_user_balances` |
| `add_transaction_fn` | async callable | `add_user_transaction` |
| `notify_user_fn` | async callable \| None | `None` |
| `record_win_fn` | async callable \| None | `record_lottery_win` |

Returns the updated result dict.

---

### `notify_upcoming_draw(pool_id, notify_user_fn, state)`

Async. Sends 10-minute warning to all ticket holders. Returns notified count.

---

### `broadcast_latest_result(pool_id, send_message_fn, get_recipients_fn, state)`

Async. Broadcasts latest result to all served users. Returns sent count.

---

### DB helpers (in `database.py`)

| Function | Signature | Effect |
|---|---|---|
| `record_lottery_ticket_purchase` | `(user_id, etb_spent=0.0)` | `$inc lottery_tickets_bought: 1`; `$inc total_etb_spent` if ETB |
| `record_lottery_win` | `(user_id)` | `$inc lottery_wins: 1` |
| `record_game_played` | `(user_id)` | `$set last_played_date: today (UTC)` |
| `claim_streak_bonus` | `(user_id, adjust_balance_fn, add_transaction_fn)` | Awards XCoin; conditionally `$inc free_tickets: 1` |

---

## 15. Full Flow Diagram

```mermaid
flowchart TD
    A([User opens /lottery]) --> B[Show lottery lobby\npool list with fee / pot / draw time]
    B --> C{User picks a pool}
    C --> D[Show pool join screen\ncurrent pot · min players · max tickets]
    D --> E{Choose payment}

    E -->|ETB| F1[Check etb_balance >= fee]
    E -->|XCoin| F2[Check xcoin_balance >= fee×2]

    F1 -->|Fail| ERR1([Show alert: Insufficient ETB])
    F2 -->|Fail| ERR2([Show alert: Insufficient XCoin])

    F1 -->|Pass| G1[Check tickets for user in pool < 3]
    F2 -->|Pass| G1

    G1 -->|Fail| ERR3([Show alert: Max tickets reached])
    G1 -->|Pass| H[Deduct balance · write transaction]
    H --> I[record_lottery_ticket_purchase]
    I --> J[Append ticket to pool.tickets]
    J --> K([Show ticket confirmation #N])

    %% Streak free ticket
    subgraph Streak Free Ticket
        S1([User claims daily streak bonus]) --> S2{streak_days >= 7\nAND % 7 == 0?}
        S2 -->|No| S3[Award XCoin only]
        S2 -->|Yes| S4{last_played_date == today?}
        S4 -->|No| S5[Award XCoin + warning\nno free ticket]
        S4 -->|Yes| S6[Award XCoin + free_tickets += 1]
    end

    %% Draw time
    T1([Scheduler: draw time reached]) --> T2[notify_upcoming_draw\n10 min before]
    T2 --> T3[prepare_draw_result pool_id seed]
    T3 --> T4{distinct users >= 3?}

    T4 -->|No| T5[draw_status = cancelled\nrequires_refund = True]
    T4 -->|Yes| T6[Seed PRNG\nwinner_index = rng.randrange len tickets\nprize_etb = pot × 0.9]
    T5 --> T7[Store pending_result]
    T6 --> T7

    T7 --> T8([Admin reviews pending result])
    T8 --> T9{approved?}

    T9 -->|No| REJ([Mark rejected · no balance change])

    T9 -->|Yes, cancelled| T10[Loop tickets\nrefund each in original currency]
    T10 --> T11[Notify each user: refunded]
    T11 --> T12[Archive · clear tickets]

    T9 -->|Yes, winner| T13[adjust_balances winner +prize_etb\nadd_transaction winner\nrecord_lottery_win]
    T13 --> T14[Notify winner 🎉\nNotify others 🎲]
    T14 --> T12

    T12 --> T15([Pool reset for next draw cycle])
```

> **ASCII fallback** (for renderers without Mermaid support):
>
> ```
> /lottery
>   └─► Lobby (fee | pot | draw time per pool)
>         └─► Join pool → payment choice (ETB | XCoin)
>               ├─ [FAIL] insufficient balance → alert
>               ├─ [FAIL] ≥ 3 tickets already → alert
>               └─ [OK]   deduct → record → append ticket → confirm
>
> Scheduler
>   ├─ T-10 min → notify_upcoming_draw (all ticket holders)
>   └─ T-0     → prepare_draw_result(seed)
>                   ├─ < 3 distinct users → cancelled result
>                   └─ ≥ 3 users → seed PRNG → winner index → prize = pot×0.9
>                         └─► Admin approves
>                               ├─ winner   → credit prize → record win → notify all
>                               ├─ cancelled→ refund each ticket → notify all
>                               └─ rejected → no-op
>                               └─► pool.tickets.clear() — ready for next cycle
>
> Streak Day-7
>   └─ claim_streak_bonus()
>         ├─ streak_days % 7 == 0 AND last_played_date == today
>         │     └─► free_tickets += 1
>         └─ otherwise → XCoin only (no ticket)
> ```
