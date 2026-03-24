# 04 — Games: RPS, XO, and Number Guess

> **Audience:** Developers reimplementing xbirrbot with a different framework  
> (e.g. aiogram + FastAPI). All framework-specific code has been stripped; only  
> logic, data flows, and validation rules are described here.

> **Note on Coinflip & Dice:** These two games are listed in the task specification  
> but are **not yet implemented**. The games lobby shows a "More games soon…"  
> placeholder. This document covers the three games that are fully implemented:  
> **Rock-Paper-Scissors (RPS)**, **XO (Tic-Tac-Toe)**, and **Number Guess**.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Shared Game Patterns](#2-shared-game-patterns)
   - [2a. Constants & prize table](#2a-constants--prize-table)
   - [2b. Entry fee validation & balance check](#2b-entry-fee-validation--balance-check)
   - [2c. In-memory state structure](#2c-in-memory-state-structure)
   - [2d. Matchmaking modes](#2d-matchmaking-modes)
   - [2e. Payout pattern](#2e-payout-pattern)
   - [2f. Timeout & forfeit pattern](#2f-timeout--forfeit-pattern)
   - [2g. @leaderboard decorator](#2g-leaderboard-decorator)
   - [2h. add_weekly_activity call](#2h-add_weekly_activity-call)
3. [Game: Rock-Paper-Scissors (RPS)](#3-game-rock-paper-scissors-rps)
   - [3a. Objective & rules](#3a-objective--rules)
   - [3b. Entry flow](#3b-entry-flow)
   - [3c. In-memory game record](#3c-in-memory-game-record)
   - [3d. Move submission & win determination](#3d-move-submission--win-determination)
   - [3e. Payout calculation](#3e-payout-calculation)
   - [3f. Timeout handling](#3f-timeout-handling)
   - [3g. Full flow diagram](#3g-full-flow-diagram)
4. [Game: XO / Tic-Tac-Toe](#4-game-xo--tic-tac-toe)
   - [4a. Objective & rules](#4a-objective--rules)
   - [4b. Entry flow](#4b-entry-flow)
   - [4c. In-memory game record](#4c-in-memory-game-record)
   - [4d. Move submission & win determination](#4d-move-submission--win-determination)
   - [4e. Payout calculation](#4e-payout-calculation)
   - [4f. Timeout handling](#4f-timeout-handling)
   - [4g. Full flow diagram](#4g-full-flow-diagram)
5. [Game: Number Guess](#5-game-number-guess)
   - [5a. Objective & rules](#5a-objective--rules)
   - [5b. Entry flow](#5b-entry-flow)
   - [5c. In-memory game record](#5c-in-memory-game-record)
   - [5d. Guess submission & win determination](#5d-guess-submission--win-determination)
   - [5e. Payout calculation](#5e-payout-calculation)
   - [5f. Timeout handling](#5f-timeout-handling)
   - [5g. Full flow diagram](#5g-full-flow-diagram)
6. [Service Layer API Reference](#6-service-layer-api-reference)

---

## 1. Overview

All three games are **two-player (PvP), fixed-entry-fee** mini-games with identical
economic mechanics and matchmaking infrastructure. They differ only in their core
gameplay mechanic:

| Game | Mechanic | Turns | Input method |
|---|---|---|---|
| RPS | Simultaneous blind pick | 1 round | Button (3 choices) |
| XO | Alternating board moves | Up to 9 turns | Button (grid cell) |
| Number Guess | Simultaneous blind guess | 1 round | Free-text message |

Each game supports:
- **Random queue** — FIFO matchmaking; matched with the next available player.
- **Friend invite** — inviter generates a deep-link token; friend accepts within 30 min.

The entry fee is deducted **at join time** (queue or invite creation). If neither
player is matched or the invite is cancelled, a full refund is issued immediately.

The prize paid out and the cashback on a loss are denominated in the same currency
the player used for the entry fee (ETB or XCoin). The two players in a game can
each pay with a **different** currency; payouts are calculated independently per player.

---

## 2. Shared Game Patterns

### 2a. Constants & prize table

All three games share the **same economic constants**:

| Constant | ETB value | XCoin value | Notes |
|---|---|---|---|
| Entry fee | `5.00 ETB` | `15 XCoin` | 15 = 5 × 3 XCoins/ETB |
| Win prize — random match | `8.00 ETB` | `10 XCoin` | Paid to winner |
| Win prize — friend invite | `9.00 ETB` | `10 XCoin` | Slightly higher for friend games |
| Draw payout | `4.50 ETB` | `5 XCoin` | Paid to **each** player |
| Loss cashback | `0.50 ETB` | `1.5 XCoin` | Paid to loser |

> **Note on XCoin prize values:** XCoin prizes are **not** derived by multiplying the
> ETB prize by the 3 XCoins/ETB conversion rate. The entry fee follows the rate
> (5 ETB × 3 = 15 XCoin), but the win/draw/cashback amounts are independently
> calibrated constants. For example, winning pays 10 XCoin vs 8 ETB — a ratio of
> 1.25 XCoin per ETB equivalent, not 3:1. Implementers should treat all six XCoin
> constants as fixed values in their own right, not as derived quantities.

> **Payout currency mirrors entry currency.** If a player paid in XCoin, their
> prize/cashback/refund is always in XCoin. The two players in one game can use
> different currencies; balances are adjusted independently.

### 2b. Entry fee validation & balance check

Before adding a player to a queue or creating an invite, the service layer:

1. Fetches the user's profile via `get_user_profile(user_id)`.
2. Checks the relevant balance field:
   - `etb_balance >= 5.00` for ETB entry
   - `xcoin_balance >= 15.00` for XCoin entry
3. If insufficient: returns `{"status": "failed", "reason": "Insufficient … balance."}`.
4. If sufficient: calls `adjust_user_balances(user_id, etb_delta=-5.0)` (or `xcoin_delta=-15.0`),
   then records the transaction via `add_user_transaction(...)`.
5. Adds the player to the queue / creates the invite record.

`adjust_user_balances` raises `ValueError` if the balance would go negative, so
step 2 is an optimistic pre-check; the atomic write in step 4 is the authoritative guard.

### 2c. In-memory state structure

Each game module maintains a single module-level dict:

```python
STATE: dict = {
    "queue":   [],      # list of queue-entry objects
    "games":   {},      # game_id -> game object
    "invites": {},      # token -> invite object
}
```

**Queue entry object:**

```python
{
    "user_id":    int,
    "name":       str,       # display name
    "timestamp":  float,     # time.time() at join
    "use_xcoin":  bool,
}
```

**Invite object:**

```python
{
    "token":        str,     # e.g. "rps_a3f2c1b4"
    "inviter_id":   int,
    "inviter_name": str,
    "timestamp":    float,
    "status":       str,     # "pending" | "accepted" | "cancelled" | "expired"
    "use_xcoin":    bool,
}
```

**Game object (common fields):**

```python
{
    "game_id":        str,     # e.g. "rps_a3f2c1b4"
    "status":         str,     # "active" | "won" | "draw" | "forfeit" | "cancelled"
    "mode":           str,     # "random" | "friend"
    "winner_user_id": int | None,
    "loser_user_id":  int | None,
    "messages":       dict,    # user_id -> message_id (for push-update)
    # game-specific fields described per game below
}
```

Token and game ID format: `{prefix}_{secrets.token_hex(4)}` — 8 random hex characters
prefixed with the game name (e.g. `rps_`, `xo_`, `ng_`).

**State is not persisted to the database.** A bot restart clears all active games,
queues, and pending invites. Only the financial records (`add_user_transaction`) and
aggregate stats (`add_weekly_activity`) are written to MongoDB.

### 2d. Matchmaking modes

#### Random queue (FIFO)

```
Player A pays → appended to queue
  if len(queue) >= 2:
      pop two entries → create game record → return {"status": "matched", "game": ...}
  else:
      return {"status": "queued", "position": N}
```

Players can leave the queue while waiting; the entry fee is refunded in full.

#### Friend invite (deep-link token)

```
Inviter pays → invite record stored with token → invite link generated:
    https://t.me/{bot_username}?start={token}

Friend clicks link → /start {token} received:
    validate token status ("pending", not expired, not own invite)
    friend pays entry fee
    game record created → both players notified
```

Invite expiry is **checked at acceptance time** (`timestamp + 1800 < now`); there is
no background cleanup task for pending invites. The inviter can cancel at any time
before acceptance to get a full refund.

### 2e. Payout pattern

After a game resolves (all moves submitted, or a forfeit triggered), a `payout_*_result`
function is called. It reads the game record from state and:

**Win outcome:**

```
winner (ETB path):
    adjust_user_balances(winner_id, etb_delta=WIN_PRIZE_RANDOM or WIN_PRIZE_FRIEND)
    add_user_transaction(winner_id, "… win prize", amount, "ETB", "completed")

winner (XCoin path):
    adjust_user_balances(winner_id, xcoin_delta=WIN_PRIZE_XCOIN)
    add_user_transaction(winner_id, "… win prize", amount, "XCOIN", "completed")

loser (ETB path):
    adjust_user_balances(loser_id, etb_delta=LOSS_CASHBACK)

loser (XCoin path):
    adjust_user_balances(loser_id, xcoin_delta=LOSS_CASHBACK_XCOIN)

add_weekly_activity(winner_id, etb_won=prize, games_played=1, wins=1, etb_spent=entry_fee_if_etb)
add_weekly_activity(loser_id,  etb_won=0,     games_played=1, losses=1, etb_spent=entry_fee_if_etb)
```

**Draw outcome:**

```
for each player:
    adjust_user_balances(pid, etb_delta=DRAW_PRIZE_ETB)   # or xcoin_delta
    add_weekly_activity(pid, etb_won=0, games_played=1, draws=1, etb_spent=entry_fee_if_etb)
```

> `etb_spent` is set to `0.0` for XCoin players; only ETB entries count toward
> `total_etb_spent` in the leaderboard.

### 2f. Timeout & forfeit pattern

Every game module provides two timeout functions:

**`forfeit_*_game(game_id, timed_out_user_id, ...)`**

One player failed to act in time. The waiting player wins automatically. Payouts
follow the normal win/loss pattern (same prize amounts). Both players are notified.

**`double_forfeit_*_game(game_id, ...)`**

Both players timed out. The game is cancelled and each player receives a **full
refund** of their entry fee in their payment currency.

For RPS and XO, the timeout logic is **not** implemented in the existing codebase as
a background task within the service layer — the timeout constants are defined but
the asyncio timer is expected to be wired up by the handler layer. Number Guess is
the exception: it explicitly creates `asyncio.create_task(_ng_timeout_task(...))` and
stores it in `game["timeout_task"]` so it can be cancelled when both players guess
before the deadline.

### 2g. @leaderboard decorator

The `@leaderboard` decorator is applied to the **entry-point interaction handlers**
(the callbacks that fire when a player confirms their currency choice and pays the
entry fee). It runs **before** the handler body:

```python
user_id = interaction.from_user.id
await update_streak_activity(user_id)   # increment streak_days if not already today
await record_game_played(user_id)       # write last_played_date = today (UTC)
# then call the actual handler
```

`update_streak_activity` increments `streak_days` if the previous `last_active_date`
was yesterday, resets to 1 for a gap, or is a no-op if already active today. It also
updates `best_streak` when the current streak exceeds it.

`record_game_played` writes `last_played_date = today` which is required by the
Day-7 streak bonus (free lottery ticket) gate.

Any exception from these calls is caught and logged at WARNING level; it never
aborts the game handler.

**Handlers decorated with @leaderboard (all three games):**

| Game | Handler trigger |
|---|---|
| RPS | "Pay entry fee — random match" |
| RPS | "Pay entry fee — friend invite" |
| XO | "Pay entry fee — random match" |
| XO | "Pay entry fee — friend invite" |
| Number Guess | "Pay entry fee — random match" |
| Number Guess | "Pay entry fee — friend invite" |

### 2h. add_weekly_activity call

`add_weekly_activity` is called from inside `payout_*_result` (and `forfeit_*_game`),
never from the decorator. The decorator only updates streaks; aggregate game stats
(wins, losses, ETB won) are written at payout time.

```python
async def add_weekly_activity(
    user_id: int,
    etb_won: float = 0,
    games_played: int = 0,
    wins: int = 0,
    losses: int = 0,
    draws: int = 0,
    etb_spent: float = 0.0,
) -> None:
    # Increments in MongoDB (upsert):
    #   weekly_etb_won, weekly_games_played
    #   weekly_wins / weekly_losses / weekly_draws
    #   monthly_etb_volume, monthly_wins / monthly_losses
    #   games_played (lifetime), total_etb_won, total_etb_spent, wins, losses, draws
```

---

## 3. Game: Rock-Paper-Scissors (RPS)

### 3a. Objective & rules

Two players each pick one of **Rock**, **Paper**, or **Scissors** simultaneously
(neither can see the other's choice until both have submitted). Standard RPS rules
determine the winner:

| Winner's move | Loses to |
|---|---|
| Rock | crushes Scissors |
| Scissors | cuts Paper |
| Paper | covers Rock |

If both players pick the same move the round is a draw.

### 3b. Entry flow

1. User opens the RPS game menu and selects **Random opponent** or **Invite a friend**.
2. User selects their payment currency (ETB or XCoin).
3. Entry fee is deducted and the player either:
   - **Random:** added to `RPS_STATE["queue"]`. If a second player is already waiting,
     both are immediately matched and a game record is created.
   - **Friend:** an invite record is stored and a deep-link token returned. The user
     shares the link. When the friend opens it, `accept_rps_invite` fires, deducts
     the friend's entry fee, and creates the game.
4. Both players receive a message showing the three move buttons and a 30-second
   countdown note.

### 3c. In-memory game record

```python
{
    "game_id":        "rps_a3f2c1b4",
    "player_a":       {"user_id": int, "name": str, "use_xcoin": bool},
    "player_b":       {"user_id": int, "name": str, "use_xcoin": bool},
    "move_a":         None,          # "rock" | "paper" | "scissors" once submitted
    "move_b":         None,
    "status":         "active",      # → "won" | "draw" | "forfeit" | "cancelled"
    "mode":           "random",      # or "friend"
    "winner_user_id": None,
    "loser_user_id":  None,
    "messages":       {},            # {user_id: message_id} for result push
}
```

In a random match, `player_a` is the first person who joined the queue and
`player_b` is the second. In a friend invite, `player_a` is always the inviter.

### 3d. Move submission & win determination

`make_rps_move(game_id, user_id, move)`:

1. Validate: game exists and `status == "active"`.
2. Validate: `move in ("rock", "paper", "scissors")`.
3. Identify the player slot (`player_a` → `move_a`, `player_b` → `move_b`).
4. Reject if that slot is already filled.
5. Store the move.
6. If **only one move** is in: return `{"outcome": "waiting"}` — the player is shown
   a "locked in, waiting…" message with no move buttons.
7. If **both moves** are in: call `_resolve_rps_game(game)`.

`_resolve_rps_game(game)`:

```python
MOVE_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}

def _determine_winner(move_a, move_b):
    if move_a == move_b:   return "draw"
    if MOVE_BEATS[move_a] == move_b:  return "a"
    return "b"
```

Sets `game["status"]` to `"won"` or `"draw"` and populates `winner_user_id` /
`loser_user_id` accordingly.

Flavor text (e.g. "Rock crushes Scissors") is generated from a lookup table and
included in the result message.

### 3e. Payout calculation

`payout_rps_result(game_id)`:

**Win:**

| Player | ETB path | XCoin path |
|---|---|---|
| Winner | `+8.00 ETB` (random) or `+9.00 ETB` (friend) | `+10 XCoin` |
| Loser | `+0.50 ETB` cashback | `+1.5 XCoin` cashback |

**Draw:**

| Player | ETB path | XCoin path |
|---|---|---|
| Both | `+4.50 ETB` each | `+5 XCoin` each |

`add_weekly_activity` is called for each player at this point (see §2h).

### 3f. Timeout handling

Timeout constant: `RPS_MOVE_TIMEOUT = 30` seconds.

The timeout is expected to be enforced by an asyncio background task started by
the handler layer (the constant is defined but no task is created within the
service functions themselves). When the timer fires:

- If **one** player has not picked: `forfeit_rps_game(game_id, timed_out_user_id)` —
  the waiting player wins; payouts use the standard win/loss amounts.
- If **neither** player has picked: `double_forfeit_rps_game(game_id)` —
  both receive a full refund; game status set to `"cancelled"`.

### 3g. Full flow diagram

```
User taps "Random match"
    ↓
Selects currency (ETB / XCoin)     ← @leaderboard fires: update_streak_activity
    ↓                                                       record_game_played
join_rps_queue(user_id, name, use_xcoin)
    ├─ balance check → fail → alert, abort
    ├─ adjust_user_balances(−entry_fee)
    ├─ add_user_transaction("RPS entry fee (random)")
    ├─ append to queue
    │
    ├─ queue length < 2 → "Queued at position N"
    │       ↓ (wait)
    │   another player joins → _match_from_queue() → game created
    │
    └─ queue length >= 2 → _match_from_queue() → game created
            ↓
        Both players receive move buttons (30 s)
            ↓
        make_rps_move(game_id, user_id, move)
            ├─ first move → "waiting for opponent"
            └─ second move → _resolve_rps_game()
                    ├─ outcome "won"  → payout_rps_result() → balances updated
                    └─ outcome "draw" → payout_rps_result() → balances updated

        [parallel] 30 s timer fires
            ├─ one player timed out  → forfeit_rps_game()
            └─ both timed out        → double_forfeit_rps_game()
```

---

## 4. Game: XO / Tic-Tac-Toe

### 4a. Objective & rules

Classic 3×3 Tic-Tac-Toe. One player is assigned **X**, the other **O** (randomly
at match creation). X always moves first. Players alternate placing their mark on an
empty cell. First to complete any of the 8 winning lines wins. If all 9 cells are
filled with no winner, the game is a draw.

**Winning lines** (cell indices 0–8, row-major):

```
Rows:       (0,1,2)  (3,4,5)  (6,7,8)
Columns:    (0,3,6)  (1,4,7)  (2,5,8)
Diagonals:  (0,4,8)  (2,4,6)
```

### 4b. Entry flow

Identical to RPS (§3b) with XO-specific tokens and state. When a match is created:

- Board initialized to `[None] * 9`.
- `current_turn` set to `"X"`.
- The board is rendered as a 3×3 grid of buttons (empty cells as ⚫️, X as ❌, O as ⭕).
- Both players receive the board; the X player's buttons are active, O player's are
  inactive (wrong-turn rejection enforced server-side).

For friend invites, the X/O assignment is **randomized** between inviter and friend
(unlike RPS where player_a is always inviter).

### 4c. In-memory game record

```python
{
    "game_id":        "xo_a3f2c1b4",
    "player_x":       {"user_id": int, "name": str, "use_xcoin": bool},
    "player_o":       {"user_id": int, "name": str, "use_xcoin": bool},
    "board":          [None, None, None, None, None, None, None, None, None],
    "current_turn":   "X",           # toggles "X" ↔ "O" after each move
    "status":         "active",
    "mode":           "random",      # or "friend"
    "winner_user_id": None,
    "loser_user_id":  None,
    "messages":       {},            # {user_id: message_id} for board push-update
}
```

### 4d. Move submission & win determination

`make_xo_move(game_id, user_id, position)`:

1. Validate: game exists and `status == "active"`.
2. Identify mark: `player_x.user_id == user_id` → `"X"`, else `"O"`.
3. Reject if `current_turn != mark` (wrong turn).
4. Validate position: `0 <= position <= 8` and `board[position] is None`.
5. Place the mark: `board[position] = mark`.
6. Check win: `_check_win(board, mark)`:
   ```python
   any(board[a] == mark and board[b] == mark and board[c] == mark
       for a, b, c in WIN_LINES)
   ```
   If win: `status = "won"`, set `winner_user_id` / `loser_user_id`.
7. Check draw: `all(cell is not None for cell in board)` → `status = "draw"`.
8. Otherwise: toggle `current_turn` (`"X"` ↔ `"O"`), return `outcome = "ongoing"`.

After each move the updated board is pushed to **both** players. Message IDs are
tracked in `game["messages"]` so existing messages can be edited in-place rather
than sending new ones.

### 4e. Payout calculation

`payout_xo_result(game_id)` — identical prize structure to RPS (see §3e).

| Outcome | Winner | Loser |
|---|---|---|
| Win (ETB, random) | +8.00 ETB | +0.50 ETB cashback |
| Win (ETB, friend) | +9.00 ETB | +0.50 ETB cashback |
| Win (XCoin) | +10 XCoin | +1.5 XCoin cashback |
| Draw (ETB) | +4.50 ETB each | — |
| Draw (XCoin) | +5 XCoin each | — |

Winner is identified from `game["winner_user_id"]`; the corresponding player object
(`player_x` or `player_o`) determines the payout currency.

### 4f. Timeout handling

Timeout constants:

- `XO_MOVE_TIMEOUT = 60` seconds per turn.
- `XO_QUEUE_TIMEOUT = 300` seconds (5 min) for stale queue entries.

As with RPS, the asyncio task is expected to be managed by the handler layer.
`forfeit_xo_game` is provided for the handler to call when the active player's
turn timer expires.

**Important:** there is **no `double_forfeit_xo_game` function** in the XO module.
If both players simultaneously abandon the game (e.g. both fail to move within the
turn timer from the very first move), the implementation must handle this case
manually — either by calling `forfeit_xo_game` for whichever player was on turn,
or by applying the same cancel + full-refund logic used by `double_forfeit_rps_game`:
set `game["status"] = "cancelled"` and issue a full entry-fee refund to each player
in their respective payment currency.

### 4g. Full flow diagram

```
User selects "Random match" / "Invite a friend"
    ↓
Selects currency     ← @leaderboard fires
    ↓
join_xo_queue() / create_xo_invite()
    ├─ balance check, deduct fee, record transaction
    └─ match created → both players receive 3×3 board
            ↓
        make_xo_move(game_id, user_id, position)
            ├─ wrong turn   → reject (silent alert)
            ├─ cell taken   → reject
            ├─ ongoing      → update board, push to both players
            ├─ won          → payout_xo_result() → notify both
            └─ draw         → payout_xo_result() → notify both

        [parallel] 60 s turn timer
            └─ active player timed out → forfeit_xo_game()
```

---

## 5. Game: Number Guess

### 5a. Objective & rules

Both players simultaneously and blindly guess an integer between **1 and 100**.
After both guesses are submitted a **secret number** is generated randomly. The
player whose guess is **closest** to the secret wins. Equal distances result in a draw.

Key design decision: the secret is generated **after** both guesses are locked in.
This ensures neither player can gain an advantage from knowing the secret before
guessing.

### 5b. Entry flow

Identical to RPS (§3b) with Number Guess tokens and state. When a match is created:

- Both players are prompted to type a number in chat (free text).
- A 60-second background timer is started (`asyncio.create_task`) and stored in
  `game["timeout_task"]`.
- Input is received via a **message handler** that scans all private text messages
  for users with an active pending guess.

### 5c. In-memory game record

```python
{
    "game_id":        "ng_a3f2c1b4",
    "player_a":       {"user_id": int, "name": str, "use_xcoin": bool},
    "player_b":       {"user_id": int, "name": str, "use_xcoin": bool},
    "guess_a":        None,    # int once submitted
    "guess_b":        None,    # int once submitted
    "secret":         None,    # int; generated only when both guesses are in
    "status":         "active",
    "mode":           "random",
    "winner_user_id": None,
    "loser_user_id":  None,
    "messages":       {},      # {user_id: message_id}
    "timeout_task":   <Task>,  # asyncio.Task; cancelled on early resolution
}
```

In a random match, `player_a` is the first in queue; `player_b` is the second. In a
friend invite, `player_a` is always the inviter.

### 5d. Guess submission & win determination

**Guess input validation** (`_validate_guess(text)`):

1. Attempt `int(text.strip())`.
2. Reject non-integer input with an error message.
3. Reject values outside `[1, 100]`.

**Routing incoming messages** (`_find_game_for_user(user_id, state)`):

Scans `state["games"]` for a game where:
- `status == "active"`, and
- the user is `player_a` with `guess_a is None`, or `player_b` with `guess_b is None`.

Returns the first matching `(game_id, game)` pair.

**`submit_ng_guess(game_id, user_id, guess)`:**

1. Store guess in `guess_a` or `guess_b`.
2. If only one guess is in: return `{"outcome": "waiting"}`.
3. If both guesses are in: call `_resolve_ng_game(game)`.

**`_resolve_ng_game(game)`:**

```python
secret = random.randint(1, 100)   # generated NOW, after both guesses locked
game["secret"] = secret

dist_a = abs(secret - guess_a)
dist_b = abs(secret - guess_b)

if dist_a < dist_b:   winner = "a"
elif dist_b < dist_a: winner = "b"
else:                 status = "draw"
```

The result message shows all three numbers (secret, both guesses) with differences
and a "← Closer!" marker so both players can verify the outcome.

When the game resolves early (both guesses in before timeout), the timeout task is
cancelled:

```python
timeout_task = game.pop("timeout_task", None)
if timeout_task is not None:
    timeout_task.cancel()
```

### 5e. Payout calculation

`payout_ng_result(game_id)` — identical prize structure to RPS and XO:

| Outcome | Winner | Loser |
|---|---|---|
| Win (ETB, random) | +8.00 ETB | +0.50 ETB cashback |
| Win (ETB, friend) | +9.00 ETB | +0.50 ETB cashback |
| Win (XCoin) | +10 XCoin | +1.5 XCoin cashback |
| Draw (ETB) | +4.50 ETB each | — |
| Draw (XCoin) | +5 XCoin each | — |

### 5f. Timeout handling

Timeout constant: `NG_GUESS_TIMEOUT = 60` seconds.

Unlike RPS and XO, the timeout task is **explicitly managed** in the Number Guess
module. `_ng_timeout_task(client, game_id)` is an async coroutine that:

1. `await asyncio.sleep(NG_GUESS_TIMEOUT)`.
2. Re-fetches the game; returns immediately if `status != "active"` (already resolved).
3. Checks which guesses are missing:
   - Both missing → `double_forfeit_ng_game(game_id)` — full refund to each player.
   - Only `guess_a` missing → `forfeit_ng_game(game_id, timed_out_user_id=player_a.user_id)`.
   - Only `guess_b` missing → `forfeit_ng_game(game_id, timed_out_user_id=player_b.user_id)`.

Forfeit payouts are the same as a normal win/loss; the on-time player wins even
though no secret number is generated (the secret remains `None` in the game record
for forfeit/double-forfeit outcomes).

### 5g. Full flow diagram

```
User selects "Random match" / "Invite a friend"
    ↓
Selects currency     ← @leaderboard fires
    ↓
join_ng_queue() / create_ng_invite()
    ├─ balance check, deduct fee, record transaction
    └─ match created → both players prompted to type a number
            │
            ├─ asyncio.create_task(_ng_timeout_task(game_id))  [60 s]
            │
            ↓
        Message handler receives text from a player
            ↓
        _find_game_for_user(user_id) → locate pending game
            ↓
        _validate_guess(text)
            ├─ invalid → reply with error, no state change
            └─ valid   → submit_ng_guess(game_id, user_id, value)
                    ├─ first guess → "locked in, waiting…"
                    └─ second guess → _resolve_ng_game()
                            ↓
                        cancel timeout_task
                            ↓
                        payout_ng_result() → balances updated, both notified

        [parallel] 60 s timer (_ng_timeout_task)
            ├─ both guessed already → no-op (status != "active")
            ├─ one guessed   → forfeit_ng_game(timed_out_user_id)
            └─ neither guessed → double_forfeit_ng_game()
```

---

## 6. Service Layer API Reference

The table below lists every public service function across the three game modules.
All are `async` unless marked *(sync)*. All return a `dict` with at minimum a
`"status"` key (`"success"` | `"failed"` | `"matched"` | `"queued"` | `"refunded"` |
`"paid"`).

### RPS (`rps.py`)

| Function | Parameters | Returns |
|---|---|---|
| `join_rps_queue` | `user_id, name, use_xcoin` | `{"status": "queued"|"matched", ...}` |
| `leave_rps_queue` | `user_id` | `{"status": "refunded"}` |
| `create_rps_invite` | `user_id, name, use_xcoin` | `{"status": "success", "token": str}` |
| `accept_rps_invite` | `token, friend_id, friend_name, use_xcoin` | `{"status": "success", "game": dict}` |
| `cancel_rps_invite` | `token, user_id` | `{"status": "refunded"}` |
| `make_rps_move` *(sync)* | `game_id, user_id, move` | `{"status": "success", "outcome": str, "game": dict}` |
| `payout_rps_result` | `game_id` | `{"status": "paid", "outcome": str}` |
| `forfeit_rps_game` | `game_id, timed_out_user_id` | `{"status": "paid", "outcome": "forfeit"}` |
| `double_forfeit_rps_game` | `game_id` | `{"status": "refunded", "outcome": "cancelled"}` |

### XO (`xo.py`)

| Function | Parameters | Returns |
|---|---|---|
| `join_xo_queue` | `user_id, name, use_xcoin` | `{"status": "queued"|"matched", ...}` |
| `leave_xo_queue` | `user_id` | `{"status": "refunded"}` |
| `create_xo_invite` | `user_id, name, use_xcoin` | `{"status": "success", "token": str}` |
| `accept_xo_invite` | `token, friend_id, friend_name, use_xcoin` | `{"status": "success", "game": dict}` |
| `cancel_xo_invite` | `token, user_id` | `{"status": "refunded"}` |
| `make_xo_move` *(sync)* | `game_id, user_id, position` | `{"status": "success", "outcome": str, "game": dict}` |
| `payout_xo_result` | `game_id` | `{"status": "paid", "outcome": str}` |
| `forfeit_xo_game` | `game_id, timed_out_user_id` | `{"status": "paid", "outcome": "forfeit"}` |

### Number Guess (`number_guess.py`)

| Function | Parameters | Returns |
|---|---|---|
| `join_ng_queue` | `user_id, name, use_xcoin` | `{"status": "queued"|"matched", ...}` |
| `leave_ng_queue` | `user_id` | `{"status": "refunded"}` |
| `create_ng_invite` | `user_id, name, use_xcoin` | `{"status": "success", "token": str}` |
| `accept_ng_invite` | `token, friend_id, friend_name, use_xcoin` | `{"status": "success", "game": dict}` |
| `cancel_ng_invite` | `token, user_id` | `{"status": "refunded"}` |
| `submit_ng_guess` *(sync)* | `game_id, user_id, guess` | `{"status": "success", "outcome": str, "game": dict}` |
| `payout_ng_result` | `game_id` | `{"status": "paid", "outcome": str}` |
| `forfeit_ng_game` | `game_id, timed_out_user_id` | `{"status": "paid", "outcome": "forfeit"}` |
| `double_forfeit_ng_game` | `game_id` | `{"status": "refunded", "outcome": "cancelled"}` |

### Database functions used by all game modules

| Function | Signature | Purpose |
|---|---|---|
| `get_user_profile` | `(user_id) → dict` | Fetch balance and profile fields |
| `adjust_user_balances` | `(user_id, etb_delta=0, xcoin_delta=0) → dict` | Atomic balance update; raises `ValueError` on negative result |
| `add_user_transaction` | `(user_id, action, amount, currency, status)` | Prepend to transaction history |
| `add_weekly_activity` | `(user_id, etb_won, games_played, wins, losses, draws, etb_spent)` | Increment leaderboard counters |
| `update_streak_activity` | `(user_id) → dict` | Update daily streak (called by @leaderboard) |
| `record_game_played` | `(user_id)` | Write `last_played_date = today` (called by @leaderboard) |
