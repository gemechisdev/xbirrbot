# 09 — State Management

## Overview

XbirrBot handles multi-step conversational flows (onboarding, profile editing,
deposits, withdrawals, currency exchange) entirely in process memory. There is
no external session store, no database table for transient state, and no
framework-level FSM. Instead, three plain dictionaries — one per domain —
accumulate per-user entries while a flow is active and are cleared on
completion, cancellation, or abandonment.

---

## 1. The State-Registry Pattern

All three dicts live in a single module:

```
XbirrBot/plugins/state_registry.py
```

**Why centralise them?**

Before `state_registry.py` existed, each plugin owned its own state dict.
Plugins that needed to clear *another* plugin's state (e.g. `start.py` clearing
wallet state when the user hits *Back to main menu*) had to import from that
plugin, which created circular-import chains at load time.

Centralising the dicts breaks the cycle: every consumer imports from
`state_registry`, never from each other. The module comment describes it as:

> *"Eliminates cross-plugin circular imports. Provides a single source-of-truth
> for future cleanup strategies (e.g. TTL sweepers or persistence)."*

Any future work — Redis-backed sessions, background TTL sweepers, persistence
across restarts — has exactly one place to change.

---

## 2. The Three State Dicts

### 2.1 `ONBOARDING_PAYOUT_STATE`

**Module:** `state_registry.py`  
**Consumer:** `plugins/bot/start.py`

**Purpose:** Tracks which payment method a *first-time* user is configuring
during the post-`/start` onboarding wizard. A user enters this flow when they
click *"Set payout method"* on their first `/start` response.

**Schema:**

```python
ONBOARDING_PAYOUT_STATE: dict[int, dict] = {
    user_id: {
        "method":     "telebirr" | "cbe",
        "updated_at": float   # time.time() timestamp written at state entry
    }
}
```

**Lifecycle:**

| Event | Action |
|---|---|
| User clicks *Telebirr* or *CBE* button | Entry created / overwritten |
| User sends a valid account number | Entry deleted (`pop`) |
| User sends a `/command` | Entry deleted (`pop`) |
| User clicks *Skip* | Entry deleted (`pop`) |
| User clicks *Back to start* | Entry deleted (`pop`) |
| Next onboarding callback or message fires | `cleanup_onboarding_state()` runs; entries older than `ONBOARDING_STATE_TTL_SECONDS` (3 600 s) are deleted |

**TTL constant:**

```python
ONBOARDING_STATE_TTL_SECONDS: int = 3600
```

This is the only state dict that has *any* age-based expiry, and that expiry is
*lazy* — it runs at the top of the next relevant handler invocation, not on a
background timer.

---

### 2.2 `PROFILE_EDIT_STATE`

**Module:** `state_registry.py`  
**Consumer:** `plugins/bot/profile.py`

**Purpose:** Remembers which payment field (`telebirr` or `cbe`) the user is
currently editing inside the `/profile` menu, so the next free-text message is
interpreted as the new value for that field.

**Schema:**

```python
PROFILE_EDIT_STATE: dict[int, str] = {
    user_id: "telebirr" | "cbe"
}
```

The value is a plain string, not a nested dict — there is only one piece of
information to track.

**Lifecycle:**

| Event | Action |
|---|---|
| User clicks *Edit Telebirr* or *Edit CBE account* | Entry created / overwritten |
| User sends a valid value | Entry deleted (`pop`) |
| User sends a `/command` | Entry deleted (`pop`) |
| User navigates back to the profile main screen | Entry deleted (`pop`) |
| User clicks *Back to start* (global back) | Entry deleted (`pop`) |

There is **no TTL** for this dict. An abandoned edit session persists in memory
until the process restarts or the user returns to the profile screen.

---

### 2.3 `WALLET_FLOW_STATE`

**Module:** `state_registry.py`  
**Consumers:** `plugins/wallet/deposit.py`, `plugins/wallet/withdraw.py`,
`plugins/wallet/xcoin.py`, `plugins/wallet/balance.py`, `plugins/bot/start.py`

**Purpose:** Tracks the current step of any active wallet transaction flow
(deposit, withdrawal, or currency exchange). Because the bot handles text
messages from all users on a single listener, this dict is the gating mechanism
that decides whether a given user's message should be consumed by a wallet
handler.

**Schema — varies by active flow:**

```python
WALLET_FLOW_STATE: dict[int, dict] = {
    user_id: {
        "flow": <flow_name>,   # always present; identifies the active sub-flow
        ...                    # flow-specific keys described below
    }
}
```

At any moment a user can only be in **one** sub-flow. Writing a new entry
silently replaces any previous one.

#### Sub-flow payloads

| `flow` value | Additional keys | Set by |
|---|---|---|
| `"deposit_txid"` | `"method": "telebirr" \| "cbe"` | deposit method button callback |
| `"withdraw_amount"` | `"max_balance": float` | withdraw main callback |
| `"withdraw_confirm"` | `"amount": float` | withdraw amount text handler |
| `"exchange_amount"` | `"direction": "xcoin_to_etb" \| "etb_to_xcoin"` | exchange direction button callbacks |

**Lifecycle (common pattern across all sub-flows):**

| Event | Action |
|---|---|
| User initiates a flow | Entry created with `flow` key and payload |
| User sends free text matching the active step | Entry read; flow continues or completes |
| Flow completes successfully | Entry deleted (`pop`) |
| User sends a `/command` mid-flow | Entry deleted (`pop`) |
| User navigates back to the wallet main screen | Entry deleted (`pop`) via `wallet_main` callback |
| User clicks *Back to start* (global back) | Entry deleted (`pop`) via `start_back` callback |
| User initiates `/deposit` or `/convert` command | Entry deleted (`pop`) to reset any stale state before starting fresh |

There is **no TTL** for this dict.

---

## 3. Import Graph and Backward Compatibility

```
state_registry.py
    ├── imported directly by:
    │       plugins/bot/start.py        (all three dicts)
    │       plugins/bot/profile.py      (PROFILE_EDIT_STATE)
    └── re-exported through:
            plugins/wallet/state.py     (WALLET_FLOW_STATE only)
                └── imported by:
                        plugins/wallet/deposit.py
                        plugins/wallet/withdraw.py
                        plugins/wallet/xcoin.py
                        plugins/wallet/balance.py
```

`plugins/wallet/state.py` is a one-line shim:

```python
from XbirrBot.plugins.state_registry import WALLET_FLOW_STATE  # noqa: F401
```

This preserves backward compatibility for wallet modules that were written
before the registry was introduced. Because Python module imports return the
**same object**, both import paths reference the *identical* dict in memory —
mutations made via one import path are immediately visible via the other.

---

## 4. How State Is Set, Read, and Cleared

### Setting state (flow start)

State is set by a button-press handler, immediately before prompting the user
for input:

```python
# deposit.py — user selected the payment method
WALLET_FLOW_STATE[user_id] = {
    "flow": "deposit_txid",
    "method": method,          # "telebirr" or "cbe"
}
```

### Reading state (input step)

A generic text-message handler reads the dict and bails out early if the user
is not in the expected step:

```python
# deposit.py — text message handler (fires for every private message)
state = WALLET_FLOW_STATE.get(user_id)
if not state or state.get("flow") != "deposit_txid":
    return   # not our message — pass to the next handler
```

Additional fields are retrieved from the same entry:

```python
method = state.get("method", "telebirr")
```

### Clearing state (completion or abort)

On successful completion:

```python
WALLET_FLOW_STATE.pop(user_id, None)
await message.reply_text(success_text)
```

On a `/command` interrupt:

```python
if message.text.startswith("/"):
    WALLET_FLOW_STATE.pop(user_id, None)
    return
```

On global navigation back to the main menu (`start_back` callback clears *all*
dicts simultaneously):

```python
ONBOARDING_PAYOUT_STATE.pop(user_id, None)
WALLET_FLOW_STATE.pop(user_id, None)
PROFILE_EDIT_STATE.pop(user_id, None)
```

---

## 5. Multi-Step Flow Example: Deposit

The deposit flow is the clearest illustration of the pattern in action.

### Steps

```
1. User opens the wallet and clicks "Deposit"
        → wallet_deposit_callback fires
        → No state written; just a menu presented

2. User selects a payment method (e.g. "Telebirr")
        → wallet_deposit_method_callback fires
        → WALLET_FLOW_STATE[user_id] = {"flow": "deposit_txid", "method": "telebirr"}
        → Bot sends: "Please enter your transaction ID"

3. User types the transaction ID
        → wallet_deposit_input fires (group=2 listener, handles all private text)
        → Reads WALLET_FLOW_STATE.get(user_id) → {"flow": "deposit_txid", ...}
        → flow == "deposit_txid" → handler takes ownership
        → Calls process_deposit(user_id, method, txid)

4a. Success
        → WALLET_FLOW_STATE.pop(user_id, None)    ← cleared
        → Bot sends deposit confirmation

4b. Failure (bad txid, network error, duplicate)
        → WALLET_FLOW_STATE.pop(user_id, None)    ← cleared
        → Bot sends error message

4c. User types a command instead of a txid
        → wallet_deposit_input detects message.text.startswith("/")
        → WALLET_FLOW_STATE.pop(user_id, None)    ← cleared
        → Returns; normal command handler takes over
```

### State Diagram

```mermaid
stateDiagram-v2
    [*] --> Idle

    Idle --> MethodPending : user opens deposit menu\n(no state written)
    MethodPending --> AwaitingTxid : user selects method\nWALLET_FLOW_STATE[uid] = {flow:"deposit_txid", method:...}

    AwaitingTxid --> Idle : success\nWALLET_FLOW_STATE.pop(uid)
    AwaitingTxid --> Idle : service error\nWALLET_FLOW_STATE.pop(uid)
    AwaitingTxid --> Idle : user sends /command\nWALLET_FLOW_STATE.pop(uid)
    AwaitingTxid --> Idle : user clicks Back/Cancel\nWALLET_FLOW_STATE.pop(uid)
    AwaitingTxid --> AwaitingTxid : txid too long (>64 chars)\n(state preserved, user re-prompted)
```

**ASCII equivalent** for environments that do not render Mermaid:

```
                   [START /deposit or Deposit button]
                              │
                              ▼
                      ┌──────────────┐
                      │MethodPending │  (no dict entry — just a menu)
                      └──────┬───────┘
                             │  user selects Telebirr / CBE
                             ▼
                      ┌──────────────────────────────┐
                      │   AwaitingTxid               │
                      │  {flow:"deposit_txid",        │
                      │   method:"telebirr"|"cbe"}    │◄──── txid > 64 chars
                      └──────┬───────────────────────┘      (re-prompt, keep state)
                             │
           ┌─────────────────┼──────────────────┬─────────────────────┐
           │                 │                  │                      │
     valid txid         service error      /command typed        Back/Cancel button
           │                 │                  │                      │
           ▼                 ▼                  ▼                      ▼
      pop(uid)           pop(uid)           pop(uid)              pop(uid)
      success msg        error msg          (ignored)             wallet_main
           │                 │                  │                      │
           └─────────────────┴──────────────────┴──────────────────────┘
                                       │
                                       ▼
                                    [IDLE]
```

---

## 6. Limitations

### In-memory only

All three dicts are standard Python `dict` objects held in the bot process's
heap. They are **not persisted to any database**. A process restart (intentional
or due to a crash) wipes all active sessions. Users mid-flow will see no error
message; their next interaction will simply not find a matching state entry and
will fall through to normal handling.

### No background TTL mechanism for wallet and profile state

`WALLET_FLOW_STATE` and `PROFILE_EDIT_STATE` have **no expiry**. If a user
starts a deposit flow and then closes Telegram without completing or cancelling
it, their entry remains in memory indefinitely (until restart or until they
trigger the `wallet_main` or `start_back` callback).

`ONBOARDING_PAYOUT_STATE` has a defined TTL constant (3 600 s) and a
`cleanup_onboarding_state()` helper that compares `updated_at` against
`time.time()`. However, this cleanup is invoked **lazily** — only when the next
onboarding-related callback or text message fires. There is no background
scheduler that runs it periodically.

### Single active flow per user

Writing to `WALLET_FLOW_STATE[user_id]` silently replaces any previous entry.
A user cannot have a deposit and a withdrawal flow active simultaneously. In
practice this is the correct behaviour, but it means a concurrent UI interaction
(e.g. two browser tabs or two devices) can overwrite the other session's state
without warning.

### No distributed-process support

Because the state lives in a single process, running multiple bot instances
behind a load balancer would result in each instance having an independent,
incomplete view of user state. Scaling beyond a single process requires
externalising the dicts (e.g. Redis hashes keyed by `user_id`).

---

## 7. Replication Guide for Other Frameworks

The pattern is framework-agnostic. The table below maps each concept to
equivalent constructs in two common frameworks.

| XbirrBot concept | aiogram FSM equivalent | FastAPI session-middleware equivalent |
|---|---|---|
| `WALLET_FLOW_STATE[user_id]` dict entry | `State` class + `FSMContext.set_state()` / `update_data()` | `request.session["wallet"]` dict entry |
| `state.get("flow") != "deposit_txid"` guard | `@dp.message(StateFilter(WalletFlow.deposit_txid))` | Check `session.get("flow")` at top of route handler |
| `WALLET_FLOW_STATE.pop(uid)` | `await state.clear()` | `session.pop("wallet")` or `session.clear()` |
| Lazy TTL sweep in `cleanup_onboarding_state()` | Background task with `asyncio.create_task` + `asyncio.sleep` loop | APScheduler / FastAPI `BackgroundTasks` periodic job |
| `state_registry.py` central module | Single `states.py` module defining all `StatesGroup` classes | Single `session_keys.py` defining key constants |
| `wallet/state.py` re-export shim | Aliased import in a `__init__.py` | Same pattern; import and re-export the constant |

### Minimal replication (pseudocode)

```python
# Central registry
WALLET_FLOW_STATE: dict[int, dict] = {}

# Flow entry point
def on_deposit_method_selected(user_id: int, method: str) -> None:
    WALLET_FLOW_STATE[user_id] = {"flow": "deposit_txid", "method": method}

# Input handler (called for every incoming text message)
def on_text_message(user_id: int, text: str) -> None:
    state = WALLET_FLOW_STATE.get(user_id)
    if not state or state["flow"] != "deposit_txid":
        return  # not our turn

    if text.startswith("/"):
        WALLET_FLOW_STATE.pop(user_id, None)
        return

    txid = text.strip()
    result = process_deposit(user_id, state["method"], txid)
    WALLET_FLOW_STATE.pop(user_id, None)   # clear regardless of outcome
    send_reply(user_id, result)
```

The key invariant: **state is always cleared before the final reply is sent**,
so a retry does not find stale data.
