# 02 — Financial Management

> **Audience:** Developers reimplementing xbirrbot with a different framework  
> (e.g. aiogram + FastAPI).  All Pyrogram-specific code has been stripped; only
> logic, data flows, and validation rules are described here.

---

## Table of Contents

1. [Data Model](#1-data-model)
2. [In-Memory State Machines](#2-in-memory-state-machines)
3. [Bank Account Linking](#3-bank-account-linking)
   - [3a. Onboarding (first-run) wizard](#3a-onboarding-first-run-wizard)
   - [3b. Profile editing (post-onboarding)](#3b-profile-editing-post-onboarding)
   - [3c. Account removal (unlink)](#3c-account-removal-unlink)
   - [3d. Validation rules](#3d-validation-rules)
4. [Deposit Flow](#4-deposit-flow)
   - [4a. Step-by-step flow](#4a-step-by-step-flow)
   - [4b. Sequence diagram](#4b-sequence-diagram)
   - [4c. Referral completion trigger](#4c-referral-completion-trigger)
   - [4d. Validation rules & edge cases](#4d-validation-rules--edge-cases)
5. [Withdrawal Flow](#5-withdrawal-flow)
   - [5a. Step-by-step flow](#5a-step-by-step-flow)
   - [5b. Sequence diagram](#5b-sequence-diagram)
   - [5c. Admin approval/rejection](#5c-admin-approvalrejection)
   - [5d. Validation rules & edge cases](#5d-validation-rules--edge-cases)
6. [Balance Queries and Transaction History](#6-balance-queries-and-transaction-history)
7. [XCoin ↔ ETB Exchange](#7-xcoin--etb-exchange)
8. [Admin Payout / Onboarding Flows](#8-admin-payout--onboarding-flows)
9. [Service Layer API Reference](#9-service-layer-api-reference)
10. [Database Collections Reference](#10-database-collections-reference)

---

## 1. Data Model

### User Profile document (`users` collection)

```json
{
  "user_id": 123456789,
  "first_name": "Abebe",
  "last_name": "Kebede",
  "telebirr": "0912345678",
  "cbe": "1234567890123",
  "etb_balance": 0.00,
  "xcoin_balance": 0.00,
  "xcoins_earned": 0.00,
  "games_played": 0,
  "wins": 0,
  "losses": 0,
  "draws": 0,
  "total_etb_won": 0.00,
  "total_etb_spent": 0.00,
  "lottery_tickets_bought": 0,
  "lottery_wins": 0,
  "streak_days": 0,
  "badges": [],
  "badges_total": 10,
  "transactions": []
}
```

**Key financial fields:**

| Field | Type | Notes |
|---|---|---|
| `telebirr` | string | Linked Telebirr phone number; empty string = not linked |
| `cbe` | string | Linked CBE account number; empty string = not linked |
| `etb_balance` | float | Current Ethiopian Birr balance (2 decimal places) |
| `xcoin_balance` | float | Current XCoin balance (virtual currency) |
| `xcoins_earned` | float | Lifetime cumulative XCoins earned (never decremented) |
| `transactions` | array | Prepend-only list of transaction entries, newest first |

### Transaction entry (embedded in `users.transactions`)

```json
{
  "action": "Deposit (Telebirr)",
  "amount": 150.00,
  "currency": "ETB",
  "status": "verified",
  "created_at": "2024-01-15T10:30:00+00:00"
}
```

**Known `action` strings:**

| Action pattern | Trigger |
|---|---|
| `Deposit (Telebirr)` / `Deposit (CBE)` | Successful deposit |
| `Withdrawal request (Telebirr)` / `Withdrawal request (CBE)` | Withdrawal initiated |
| `XCoin conversion (N XCoins → X.XX ETB)` | XCoin-to-ETB conversion |
| `ETB conversion (X.XX ETB → N XCoins)` | ETB-to-XCoin conversion |
| `Referral reward` | Referrer receives XCoins |
| `Referral welcome bonus` | Referred user receives XCoins |
| `Streak Day N bonus` | Daily streak reward |

### Withdrawal request document (`withdrawals` collection)

```json
{
  "reference": "WD-20240115-103045-123456789",
  "user_id": 123456789,
  "amount": 50.00,
  "method": "telebirr",
  "account_value": "0912345678",
  "status": "pending",
  "created_at": "2024-01-15T10:30:45+00:00",
  "processed_at": null,
  "processed_by": null
}
```

**Possible `status` values:** `pending` → `approved` | `rejected`

**Reference format:** `WD-{YYYYMMDD}-{HHmmss}-{user_id}`

### TxID deduplication document (`deposited_txids` collection)

```json
{
  "txid": "TX123456",
  "user_id": 123456789,
  "created_at": "2024-01-15T10:30:00+00:00"
}
```

TxIDs are stored in **upper-case** and checked case-insensitively on every
deposit attempt.

---

## 2. In-Memory State Machines

All multi-step conversational flows use **three shared in-memory dicts** (one
per concern).  These dicts are module-level singletons defined in a central
state registry so every plugin shares the same object without circular imports.

### `ONBOARDING_PAYOUT_STATE`

Tracks the first-run payout-setup wizard (triggered from the start menu).

```
Schema: { user_id: int → { "method": "telebirr" | "cbe", "updated_at": float } }
```

- Entries are cleaned up **on every use** by a TTL sweeper that removes entries
  older than **3 600 seconds (1 hour)** before any new entry is written.
- An entry is also popped immediately once the user submits a valid account
  number, skips, cancels, or sends a command (text starting with `/`).

### `WALLET_FLOW_STATE`

Tracks active deposit, withdrawal, and exchange input steps.  The `flow` key
determines which handler owns the entry.

```
Schema: { user_id: int → { "flow": string, ...flow-specific keys } }
```

| `flow` value | Active step | Extra keys |
|---|---|---|
| `"deposit_txid"` | Waiting for TxID input | `"method": "telebirr"\|"cbe"` |
| `"withdraw_amount"` | Waiting for ETB amount | `"max_balance": float` |
| `"withdraw_confirm"` | Waiting for method selection | `"amount": float` |
| `"exchange_amount"` | Waiting for exchange amount | `"direction": "xcoin_to_etb"\|"etb_to_xcoin"` |

- An entry is popped when the step completes successfully, the user cancels, or
  the user sends a command.
- Any cancel button navigation routes back to `wallet_main`, which always pops
  the entry for the current user.

### `PROFILE_EDIT_STATE`

Tracks which payment method a user is editing via `/profile`.

```
Schema: { user_id: int → "telebirr" | "cbe" }
```

---

## 3. Bank Account Linking

Users can link up to one Telebirr number and one CBE account number to their
profile.  These are used as payout destinations for withdrawals.

### 3a. Onboarding (first-run) wizard

Triggered the first time a new user interacts with the bot (or when they tap
"Set up payout method" from the main menu).

```
[User taps "Set up payout method"]
        ↓
[Bot shows: Choose Telebirr or CBE]
        ↓
[User taps "Telebirr" or "CBE"]
        ↓  ONBOARDING_PAYOUT_STATE[user_id] = { method, updated_at }
[Bot prompts: Enter your phone / account number]
        ↓
[User types number]
        ↓
[Validate format]
  ├─ Invalid → reply error, keep state, user retries
  └─ Valid   → save to DB (update_user_payment_method)
               pop ONBOARDING_PAYOUT_STATE
               confirm with linked value
```

Users may tap **"Skip for now"** at the method-selection prompt, which pops
the state and shows a confirmation that they can add details later in Profile.

### 3b. Profile editing (post-onboarding)

Accessible via `/profile` → "Edit Telebirr" or "Edit CBE account".

```
[User opens /profile]
        ↓
[Bot shows current linked values + Edit/Remove buttons]
        ↓
[User taps "Edit Telebirr" or "Edit CBE account"]
        ↓  PROFILE_EDIT_STATE[user_id] = "telebirr" | "cbe"
[Bot shows current value (if any) + input prompt]
        ↓
[User types new value]
        ↓
[Validate format (same rules as onboarding)]
  ├─ Invalid → reply error, keep state, user retries
  └─ Valid   → save to DB (update_user_payment_method)
               pop PROFILE_EDIT_STATE
               confirm with new value
```

The profile screen shows separate buttons for editing (always visible) and
removing (only visible when a value is currently set).

### 3c. Account removal (unlink)

Triggered by "🗑 Remove Telebirr" or "🗑 Remove CBE account" buttons in the
profile screen.  No separate state entry is needed — the operation is a single
synchronous callback:

1. Receive callback action `profile_remove_telebirr` or `profile_remove_cbe`.
2. Validate method is one of `{"telebirr", "cbe"}`.
3. Call `update_user_payment_method(user_id, method, "")` — saves empty string.
4. Reload profile and redisplay with updated buttons.

### 3d. Validation rules

| Method | Pattern | Notes |
|---|---|---|
| Telebirr | `^(?:09\d{8}` &#124; `\+2519\d{8})$` | 10-digit local format **or** +251 international; spaces stripped before matching |
| CBE | `^\d{13}$` | Exactly 13 digits; spaces stripped before matching |

Both validators strip all spaces before applying the regex.  Formatted values
(e.g. `"091 234 5678"`) are accepted as long as the stripped version matches.

---

## 4. Deposit Flow

All deposits are in **ETB (Ethiopian Birr) only**.  The user proves payment by
submitting a Transaction ID (TxID) from their Telebirr or CBE app.

### 4a. Step-by-step flow

```
Step 1 — Choose method
  Trigger: /deposit command  OR  tap "➕ Deposit" in wallet menu
  Action:  Pop any existing WALLET_FLOW_STATE for user
           Show method-selection buttons (Telebirr | CBE | Cancel)

Step 2 — Confirm method, request TxID
  Trigger: User taps "💳 Telebirr" or "🏦 CBE"
  Validation: method must be "telebirr" or "cbe"
  Action:  WALLET_FLOW_STATE[user_id] = { flow: "deposit_txid", method }
           Prompt user to send their TxID

Step 3 — TxID input
  Trigger: User sends a text message while flow == "deposit_txid"
  Guard:   Text starting with "/" cancels the flow (pops state, no reply)
  Action:  Call process_deposit(user_id, method, txid)

Step 4 — Result
  On success: pop state, show confirmation with amount / method / new balance
              check and trigger referral completion (see §4c)
  On failure: show reason, keep user at wallet main (state is popped)
  On exception: log error, pop state, show generic error
```

### 4b. Sequence diagram

```mermaid
sequenceDiagram
    actor User
    participant Bot
    participant DepositService
    participant Verifier
    participant DB

    User->>Bot: /deposit  (or tap Deposit button)
    Bot->>User: Choose method: Telebirr | CBE
    User->>Bot: Tap Telebirr
    Bot->>User: Send your TxID
    Note over Bot: WALLET_FLOW_STATE[uid] = {flow:"deposit_txid", method:"telebirr"}

    User->>Bot: "TX1234567"
    Bot->>DepositService: process_deposit(uid, "telebirr", "TX1234567")

    DepositService->>DepositService: len(txid) ≤ 64?
    DepositService->>DB: is_txid_used("TX1234567")
    DB-->>DepositService: false (not used)
    DepositService->>Verifier: verify_transaction("TX1234567")
    Verifier-->>DepositService: {status:"success", amount:150.0}
    DepositService->>DepositService: amount > 0?
    DepositService->>DB: adjust_user_balances(uid, etb_delta=+150.0)
    DB-->>DepositService: updated profile
    DepositService->>DB: add_user_transaction(uid, "Deposit (Telebirr)", 150.0, "ETB", "verified")
    DepositService->>DB: mark_txid_used("TX1234567", uid)
    DepositService->>DB: get_referral_info(uid)
    DB-->>DepositService: {status:"pending", referrer_user_id: 987}
    DepositService->>DB: complete_referral(uid)
    DB-->>DepositService: {status:"success", referrer_id:987, referred_id:uid}
    DepositService-->>Bot: {status:"success", amount:150.0, new_balance:150.0, referral_completed:{...}}

    Bot->>User: ✅ Deposit verified! 150.00 ETB added. New balance: 150.00 ETB
    Bot->>User: 🎉 Referral bonus: +5 XCoins
    Bot->>ReferrerUser: 🎉 Your referral paid off! +5 XCoins
```

### 4c. Referral completion trigger

A deposit is the **only** event that can complete a referral.  After a
successful deposit, the service layer:

1. Calls `get_referral_info(user_id)` to find any referral document where this
   user is the `referred_user_id`.
2. If a document exists with `status == "pending"`, calls `complete_referral(user_id)`.
3. `complete_referral` credits **5 XCoins** (`XCOIN_REFERRAL_REWARD`) to **both**
   the referrer and the referred user and marks the document `"completed"`.
4. The service returns a `referral_completed` dict in the result; the handler
   then sends separate notification messages to both parties.

Referral completion fires **on every successful deposit while the referral is
still pending** — in practice the first deposit will always complete it since
it is immediately marked `"completed"`.

### 4d. Validation rules & edge cases

| Check | Rule | Failure response |
|---|---|---|
| TxID length | ≤ 64 characters | Error; user re-prompted |
| TxID uniqueness | Not in `deposited_txids` (case-insensitive, uppercased) | "Already used" error |
| Verifier result | `status == "success"` AND numeric `amount` field present | "Verification failed: {reason}" |
| Amount positivity | `amount > 0` | "Invalid verified amount" |
| Method validity | Must be `"telebirr"` or `"cbe"` | "Unsupported method" alert (no state change) |
| Command cancellation | TxID input starting with `/` | State popped silently, command proceeds normally |

**Simulation mode verifier rules** (production gateway must replace this):

- TxID must be ≥ 6 characters (after stripping and uppercasing).
- TxID must **not** contain the substring `"FAIL"`.
- Amount is extracted from the first run of digits in the TxID (minimum 5 ETB).

---

## 5. Withdrawal Flow

Withdrawals transfer ETB from the user's balance to their linked Telebirr or
CBE account.  The ETB is **deducted immediately** and held pending admin review.

### 5a. Step-by-step flow

```
Step 1 — Entry gate
  Trigger: User taps "📤 Withdraw" in wallet menu
  Pre-checks:
    a) balance < 10 ETB  → alert "Minimum withdrawal is 10 ETB. Your balance: X ETB."
    b) no Telebirr AND no CBE linked  → alert "Please link Telebirr or CBE first."
  Action (if checks pass):
    WALLET_FLOW_STATE[user_id] = { flow: "withdraw_amount", max_balance: <balance> }
    Show prompt: "Available: X ETB. Enter amount:"

Step 2 — Amount input
  Trigger: User sends text while flow == "withdraw_amount"
  Guard:   Text starting with "/" → pop state, cancel
  Validation (validate_withdraw_amount):
    - Must parse as float
    - Must be ≥ 10 ETB
    - Must be ≤ max_balance (captured at step 1)
  On valid:
    Load fresh profile to get current linked accounts
    WALLET_FLOW_STATE[user_id] = { flow: "withdraw_confirm", amount: <rounded amount> }
    Show confirmation: "Amount: X ETB. Choose destination:"
    Buttons: only show methods that have a linked account in the profile

Step 3 — Method confirmation
  Trigger: User taps "💳 Send to Telebirr" or "🏦 Send to CBE"
  Checks:
    - method must be "telebirr" or "cbe"
    - WALLET_FLOW_STATE[user_id].flow must be "withdraw_confirm"
      (session-expired guard — if missing, show alert and return)
  Action:  Call request_withdrawal(user_id, amount, method)

Step 4 — Result
  On success: pop state, show reference number / method / account / remaining balance
  On failure: show reason as alert, keep state (user can retry method selection)
  On exception: log error, pop state, show generic error
```

### 5b. Sequence diagram

```mermaid
sequenceDiagram
    actor User
    participant Bot
    participant WithdrawService
    participant DB

    User->>Bot: Tap "📤 Withdraw"
    Bot->>DB: get_user_profile(uid)
    DB-->>Bot: {etb_balance:120.0, telebirr:"0912345678", cbe:""}
    Bot->>User: Available: 120.00 ETB. Enter amount:
    Note over Bot: WALLET_FLOW_STATE[uid] = {flow:"withdraw_amount", max_balance:120.0}

    User->>Bot: "50"
    Bot->>Bot: validate_withdraw_amount("50", 120.0) → (True, 50.0, "")
    Bot->>DB: get_user_profile(uid)
    DB-->>Bot: profile (telebirr linked, cbe empty)
    Bot->>User: Confirm: 50.00 ETB [Send to Telebirr]
    Note over Bot: WALLET_FLOW_STATE[uid] = {flow:"withdraw_confirm", amount:50.0}

    User->>Bot: Tap "💳 Send to Telebirr"
    Bot->>WithdrawService: request_withdrawal(uid, 50.0, "telebirr")

    WithdrawService->>DB: get_user_profile(uid)
    DB-->>WithdrawService: {etb_balance:120.0, telebirr:"0912345678"}
    WithdrawService->>WithdrawService: validate: linked_account != "", amount>=10, amount<=balance
    WithdrawService->>DB: adjust_user_balances(uid, etb_delta=-50.0)
    DB-->>WithdrawService: {etb_balance:70.0}
    WithdrawService->>DB: add_withdraw_request(uid, 50.0, "telebirr", "0912345678")
    DB-->>WithdrawService: {reference:"WD-20240115-103045-uid", status:"pending"}
    WithdrawService->>DB: add_user_transaction(uid, "Withdrawal request (Telebirr)", 50.0, "ETB", "pending_manual_review")
    WithdrawService-->>Bot: {status:"success", reference:"WD-...", remaining_balance:70.0}

    Bot->>User: ✅ Request submitted! Ref: WD-... Admin processes within 24h. Remaining: 70.00 ETB
```

### 5c. Admin approval/rejection

Withdrawals require **manual admin action** to be finalised.  The service
exposes `manual_verify_withdrawal(reference, admin_id, approved=True)` which
calls `approve_withdraw_request` in the database layer.

**`approve_withdraw_request` logic:**

1. Finds the document in `withdrawals` where `reference == ref AND status == "pending"`.
2. If found: sets `status` to `"approved"` or `"rejected"`, writes `processed_by`
   (admin user ID) and `processed_at` (ISO-8601 UTC timestamp).
3. Returns the updated document, or `None` if no matching pending document exists.

> **Note:** The ETB is deducted from the user's balance at request time (step 3
> of the withdrawal flow).  If a request is rejected, the admin is responsible
> for manually crediting the amount back via a separate adjustment mechanism (no
> automatic refund is implemented in this version).

### 5d. Validation rules & edge cases

| Check | Layer | Rule | Failure |
|---|---|---|---|
| Minimum balance | Handler (pre-check) | `balance >= 10` | Alert shown; state not set |
| Account linked | Handler (pre-check) | At least one of telebirr/cbe non-empty | Alert shown; state not set |
| Amount parseable | `validate_withdraw_amount` | Valid float | "Please enter a number (e.g. 25)." |
| Amount minimum | `validate_withdraw_amount` | `amount >= 10` | "Minimum withdrawal is 10 ETB." |
| Amount within balance | `validate_withdraw_amount` | `amount <= max_balance` (snapshotted at step 1) | "You only have X ETB." |
| Account still linked | Service | Profile re-read; linked account non-empty | "No linked payout account for this method." |
| Balance still sufficient | Service | Live profile re-read; `amount <= live_balance` | "Insufficient balance." |
| Method valid | Service | Must be `"telebirr"` or `"cbe"` | "Unsupported method" alert |
| Session freshness | Handler | `WALLET_FLOW_STATE[uid].flow == "withdraw_confirm"` | "Withdrawal session expired. Try again." |

The double-balance check (once in `validate_withdraw_amount` with the snapshotted
value, once in the service with the live DB value) prevents a race condition where
a user could deplete their balance via another operation between steps 1 and 3.

---

## 6. Balance Queries and Transaction History

### Commands

| Command | Aliases | Description |
|---|---|---|
| `/wallet` | — | Full wallet view: ETB + XCoin balances, last 5 deposit entries, action buttons |
| `/balance` | `/bal` | Quick balance: ETB + XCoin amounts only, smaller keyboard |

Both commands are private-only (ignored in group chats by the command filters).

### Wallet screen

The wallet screen is also reachable via the `wallet_main` callback action (the
cancel / back buttons in deposit and withdraw flows route here).  Navigating to
`wallet_main` always pops any active `WALLET_FLOW_STATE` entry for that user.

**Data fetched:**
1. `get_user_profile(user_id)` → ETB balance, XCoin balance.
2. `get_user_transactions(user_id, limit=20)` → up to 20 most recent entries.
3. `format_wallet_text` filters to **deposit-only** entries and shows the
   **5 most recent**, each formatted as:
   `• {created_at} — {amount} ETB ({status})`

### Transaction history via Profile

The `/profile` → "📊 Full history" button fetches `get_user_transactions(user_id, limit=10)`
and displays all transaction types (not just deposits), formatted by `format_history_text`.

### `get_user_transactions` implementation

```
1. Load full profile document.
2. Return profile["transactions"][:limit]  (already in insertion order, newest first)
```

Transactions are stored prepended to the array (`$push` with `$position: 0`) so
index 0 is always the newest.

---

## 7. XCoin ↔ ETB Exchange

XCoins are a virtual currency earned from referrals, streaks, and game bonuses.
They can be converted to/from ETB at a fixed rate.

### Exchange constants

| Constant | Value | Meaning |
|---|---|---|
| `XCOIN_PER_ETB` | 3 | 1 ETB = 3 XCoins |
| `XCOIN_MIN_CONVERT` | 10 | Conversion amount must be **> 10** XCoins (i.e., at least 11 whole XCoins) |
| `ETB_MIN_CONVERT` | 5 | Conversion amount must be **> 5** ETB (fractional amounts above 5.0 are allowed) |

### XCoin → ETB conversion (`convert_xcoin_to_etb`)

1. Check `xcoin_amount > XCOIN_MIN_CONVERT` (strictly greater than 10).
2. Check `xcoin_balance >= xcoin_amount`.
3. `etb_received = round(xcoin_amount / XCOIN_PER_ETB, 2)`.
4. `adjust_user_balances(user_id, etb_delta=+etb_received, xcoin_delta=-xcoin_amount)`.
5. Record transaction: `"XCoin conversion (N XCoins → X.XX ETB)"`.

### ETB → XCoin conversion (`convert_etb_to_xcoin`)

1. Check `etb_amount > ETB_MIN_CONVERT` (strictly greater than 5).
2. Check `etb_balance >= etb_amount`.
3. `xcoin_received = round(etb_amount * XCOIN_PER_ETB, 2)`.
4. `adjust_user_balances(user_id, etb_delta=-etb_amount, xcoin_delta=+xcoin_received)`.
5. Record transaction: `"ETB conversion (X.XX ETB → N XCoins)"`.

### Exchange flow (state machine)

```
[User triggers /convert or /exchange, or taps "💱 Exchange" in wallet]
        ↓  pop WALLET_FLOW_STATE
[Bot shows: Rate: 3 XCoins = 1 ETB. Choose direction:]
[Buttons: XCoin→ETB | ETB→XCoin | Back]
        ↓
[User taps direction]
        ↓  WALLET_FLOW_STATE[uid] = { flow: "exchange_amount", direction }
[Bot shows current balance for chosen currency + minimum + prompt]
        ↓
[User types amount]
        ↓
[Parse float (commas replaced with dots)]
  ├─ Parse error → error message, keep state
  └─ Call convert_xcoin_to_etb or convert_etb_to_xcoin
       ├─ Failed  → show reason, keep state (user can retry)
       └─ Success → pop state, show result with new balances
```

---

## 8. Admin Payout / Onboarding Flows

### Admin role

Admins ("sudo users") are stored in the `sudoers` MongoDB collection as a list
of user IDs.  Only sudo users can call `manual_verify_withdrawal`.  There is no
separate role hierarchy — any sudo user has equal authority.

### Withdrawal approval workflow (admin side)

The bot does not currently expose a UI for admin withdrawal review; the service
function is available for integration:

```
manual_verify_withdrawal(reference, admin_id, approved=True|False)
  → calls approve_withdraw_request(reference, admin_id, approved)
  → returns updated withdrawal document, or None if reference not found / not pending
```

A production implementation would provide the admin with:
- A list of pending withdrawals (query `withdrawals` where `status == "pending"`).
- Approve/reject buttons that call `manual_verify_withdrawal` with the reference.
- Confirmation that the physical transfer has been made before marking `approved`.

### Onboarding — new user first-run wizard

See §3a for the full flow.  From an admin/operations perspective:

- The wizard is **optional** — users can skip it.
- It is triggered once on first `/start` if the user is new; it can also be
  re-triggered from the main menu at any time.
- Successful completion calls `update_user_payment_method(user_id, method, value)`
  which is the same DB call used by the profile editing flow.

---

## 9. Service Layer API Reference

All service functions are in `XbirrBot/plugins/wallet/service.py` and
`XbirrBot/plugins/wallet/xcoin.py`.  They accept dependency-injected DB helpers
for testability; default values wire up the real MongoDB functions.

### `process_deposit(user_id, method, txid, **kwargs) → dict`

| Return key | Type | Present when |
|---|---|---|
| `status` | `"success"` \| `"failed"` | Always |
| `reason` | string | `status == "failed"` |
| `amount` | float | `status == "success"` |
| `method` | string | `status == "success"` (label, e.g. `"Telebirr"`) |
| `txid` | string | `status == "success"` |
| `new_balance` | float | `status == "success"` |
| `referral_completed` | dict | `status == "success"` AND a pending referral was completed |

`referral_completed` shape: `{ "referrer_id": int, "referred_id": int, "xcoin_reward": int }`

### `request_withdrawal(user_id, amount, method, **kwargs) → dict`

| Return key | Type | Present when |
|---|---|---|
| `status` | `"success"` \| `"failed"` | Always |
| `reason` | string | `status == "failed"` |
| `reference` | string | `status == "success"` |
| `amount` | float | `status == "success"` |
| `method` | string | `status == "success"` (label) |
| `account` | string | `status == "success"` |
| `remaining_balance` | float | `status == "success"` |

### `manual_verify_withdrawal(reference, admin_id, approved=True, **kwargs) → dict | None`

Returns the updated withdrawal document (or `None` if not found / not pending).

### `convert_xcoin_to_etb(user_id, xcoin_amount, **kwargs) → dict`
### `convert_etb_to_xcoin(user_id, etb_amount, **kwargs) → dict`

Both return `{ "status": ..., "reason": ... }` on failure, or a success dict
with `xcoin_spent` / `etb_received` / `new_xcoin_balance` / `new_etb_balance`
(or `etb_spent` / `xcoin_received` for the reverse direction).

### `validate_withdraw_amount(raw_amount, balance) → (valid: bool, amount: float, error: str)`

Pure synchronous helper; no DB access.

---

## 10. Database Collections Reference

| Collection | Purpose | Key indexes |
|---|---|---|
| `users` | User profiles, balances, transaction history | `user_id` (unique) |
| `deposited_txids` | TxID deduplication (prevents double-deposit) | `txid` (unique, upper-case) |
| `withdrawals` | Pending/processed withdrawal requests | `reference` (unique), `status` |
| `referrals` | Referral tracking | `referred_user_id` (unique), `referrer_user_id` |
| `sudoers` | Admin user list | Single document `{ sudo: "sudo", sudoers: [...] }` |

### `adjust_user_balances` — atomicity note

The function reads the profile, computes new balances in Python, rejects if
either would go negative (raises `ValueError`), then performs a `$set` update.
This is **not a true atomic operation** — concurrent requests for the same user
could produce a race condition.  A production deployment should use MongoDB's
`$inc` with a check-and-retry pattern, or enforce single-threaded updates per
user via an async lock.

### `add_user_transaction` — write pattern

```
$push: { transactions: { $each: [entry], $position: 0 } }
```

Entries are prepended so that index 0 is always the newest.  There is no
maximum length enforced; old entries are never pruned automatically.

---

*Last updated: auto-generated from source analysis of `XbirrBot/plugins/wallet/` and
`XbirrBot/utils/database/database.py`.*
