# 11 — Bot, Misc, Sudo & Tools Plugins

This document describes every handler in the `bot/`, `misc/`, `sudo/`, and
`tools/` plugin directories.  It is written in framework-agnostic terms so
that a developer using **aiogram + FastAPI** (or any other bot framework) can
understand the design and replicate it.

---

## Table of Contents

1. [Admin Permission Model](#1-admin-permission-model)
2. [bot/ — Core User-Facing Handlers](#2-bot--core-user-facing-handlers)
   - 2.1 [/start — Private](#21-start--private)
   - 2.2 [/start — Group](#22-start--group)
   - 2.3 [Onboarding Flow (Payout Method Setup)](#23-onboarding-flow-payout-method-setup)
   - 2.4 [start_back — Navigation Reset](#24-start_back--navigation-reset)
   - 2.5 [close — Delete Message](#25-close--delete-message)
   - 2.6 [/help — Private](#26-help--private)
   - 2.7 [/help — Group](#27-help--group)
   - 2.8 [Help Category Navigation](#28-help-category-navigation)
   - 2.9 [/profile — View & Edit](#29-profile--view--edit)
   - 2.10 [Profile Edit State Machine (PROFILE_EDIT_STATE)](#210-profile-edit-state-machine-profile_edit_state)
   - 2.11 [/settings — Settings Panel](#211-settings--settings-panel)
   - 2.12 [Inline Query Handler](#212-inline-query-handler)
   - 2.13 [Start Helper Utilities](#213-start-helper-utilities)
   - 2.14 [Profile Helper Utilities](#214-profile-helper-utilities)
3. [misc/ — Miscellaneous Handlers](#3-misc--miscellaneous-handlers)
   - 3.1 [/broadcast — Mass Message](#31-broadcast--mass-message)
   - 3.2 [/info — User Information Lookup](#32-info--user-information-lookup)
4. [sudo/ — Admin / Sudo Commands](#4-sudo--admin--sudo-commands)
   - 4.1 [/maintenance — Maintenance Mode Toggle](#41-maintenance--maintenance-mode-toggle)
   - 4.2 [/addsudo / /delsudo — Manage Sudo Users](#42-addsudo--delsudo--manage-sudo-users)
   - 4.3 [/sudolist — List Sudo Users](#43-sudolist--list-sudo-users)
   - 4.4 [/block / /unblock — User Block Management](#44-block--unblock--user-block-management)
   - 4.5 [/blocked — List Blocked Users](#45-blocked--list-blocked-users)
   - 4.6 [/blchat / /whitelistchat — Chat Blacklist](#46-blchat--whitelistchat--chat-blacklist)
   - 4.7 [/blchats — List Blacklisted Chats](#47-blchats--list-blacklisted-chats)
   - 4.8 [/logger — Toggle Logging](#48-logger--toggle-logging)
   - 4.9 [/restart — Restart Bot Process](#49-restart--restart-bot-process)
   - 4.10 [/getlog — Retrieve Log File](#410-getlog--retrieve-log-file)
   - 4.11 [/send — Send Message to a Chat](#411-send--send-message-to-a-chat)
   - 4.12 [/react — React to a Message](#412-react--react-to-a-message)
5. [tools/ — Utility Commands](#5-tools--utility-commands)
   - 5.1 [/alive — Uptime Check](#51-alive--uptime-check)
   - 5.2 [/ask — AI Question Answering](#52-ask--ai-question-answering)
   - 5.3 [/concurrent — Concurrent Task Stats](#53-concurrent--concurrent-task-stats)
   - 5.4 [/id — Chat & User ID Lookup](#54-id--chat--user-id-lookup)
   - 5.5 [/lang — Language Selection](#55-lang--language-selection)
   - 5.6 [/ping — Latency Check](#56-ping--latency-check)
   - 5.7 [/stats — Bot Statistics](#57-stats--bot-statistics)

---

## 1. Admin Permission Model

### Privilege Tiers

The bot uses **three privilege tiers**, checked in descending order:

| Tier | Identifier | Source | Scope |
|---|---|---|---|
| **Owner** | `OWNER_ID` (int, `config.py`) | Environment variable | Highest; exclusive commands (maintenance, addsudo/delsudo) |
| **Sudo users** | `SUDOERS` (in-memory set, `XbirrBot/misc.py`) | MongoDB `sudoers` collection + OWNER_ID | Elevated; most admin commands |
| **Regular users** | Anyone not in `BANNED_USERS` | — | Public commands |

### How `SUDOERS` Is Built at Startup

1. `OWNER_ID` is read from the environment.
2. On bot startup, `misc.sudo()` is awaited:
   - It fetches the `{ sudo: "sudo" }` document from the `sudoers` MongoDB collection.
   - It ensures `OWNER_ID` is always present in the stored list.
   - Every user ID in the list is added to the in-memory `SUDOERS` filter object.
3. `SUDOERS` acts as a **filter** used to gate handler registration — any
   message from a user whose ID is in the set passes the filter.

### How `BANNED_USERS` Works

`BANNED_USERS` is a Pyrogram `filters.user()` object (an in-memory ID set)
loaded from the database at startup and updated live by `/block` / `/unblock`.
Public handlers attach `& ~BANNED_USERS` so banned users are silently ignored.

### Runtime Sudo Management

- `/addsudo` → calls `add_sudo(user_id)` (DB write) then `SUDOERS.add(user_id)`.
- `/delsudo` → calls `remove_sudo(user_id)` (DB write) then `SUDOERS.remove(user_id)`.
- Changes are **immediately effective** — no restart needed.

### Replication Guidance (aiogram)

Store the sudo user-ID set in Redis or a DB table. Create a middleware that
attaches `is_sudo: bool` and `is_owner: bool` to the handler context, checking
the set and the hard-coded owner ID. Gate handlers with those flags.

---

## 2. bot/ — Core User-Facing Handlers

### 2.1 `/start` — Private

**File:** `bot/start.py` | **Trigger:** `/start` command in a private chat

#### Flow

```
/start (private)
 │
 ├─ Deep-link param present?
 │   ├─ param == "help"        → delegate to /help handler
 │   ├─ param starts with "xo_"  → XO game invite handler
 │   ├─ param starts with "rps_" → RPS game invite handler
 │   ├─ param starts with "ng_"  → Number Guess invite handler
 │   └─ param starts with "ref_" → Referral handler (strips "ref_" prefix)
 │
 ├─ Resolve bot username (1-hour in-memory cache)
 ├─ Check if user exists in `served_users` DB collection
 │   └─ New user → add to `served_users`
 │
 ├─ Build main keyboard
 │   ├─ New user: prepend "💳 Set payout method" + "⏭ Skip for now" rows
 │   └─ All users: Games, Lottery, Help, Profile, Wallet, Leaderboard, Invite, [Support]
 │
 ├─ Build welcome text
 │   ├─ New user  → i18n key `start_new`
 │   └─ Returning → i18n key `start_return` (formatted with first_name, bot mention)
 │
 └─ Reply
     ├─ START_IMG_URL set → `reply_photo` with caption
     └─ No image          → `reply_text`
```

#### Validations / Notes

- Deep-link routing happens **before** DB interaction; if a recognised param is
  found the entire remainder of the start flow is short-circuited.
- `is_new_user` is determined by whether the user already appears in the
  `served_users` collection — **not** by Telegram's new-member event.
- The `SUPPORT_CHAT` config value controls whether a Support button is appended.

---

### 2.2 `/start` — Group

**File:** `bot/start.py` | **Trigger:** `/start` command in a group/supergroup

Responds with i18n key `start_2` formatted with the group title. No DB writes.

---

### 2.3 Onboarding Flow (Payout Method Setup)

**File:** `bot/start.py` | **State store:** `ONBOARDING_PAYOUT_STATE` (dict)

The onboarding flow lets a new user link a payout method (Telebirr mobile
number or CBE bank account) immediately after first `/start`.

#### State Lifecycle

```
ONBOARDING_PAYOUT_STATE[user_id] = {
    "method": "telebirr" | "cbe",
    "updated_at": float   # UNIX timestamp
}
```

State entries older than `ONBOARDING_STATE_TTL_SECONDS` (from
`state_registry.py`) are pruned via `cleanup_onboarding_state()`, which is
called at the start of every callback handler in this module.

#### Callback Handlers (`^onboard_.*`)

| `callback_data` | Action |
|---|---|
| `onboard_payout` | Show payout method selection keyboard (Telebirr / CBE / Skip / Back) |
| `onboard_telebirr` | Store `method="telebirr"` in state; prompt for number |
| `onboard_cbe` | Store `method="cbe"` in state; prompt for 13-digit account number |
| `onboard_skip` | Clear state; show "You're all set" message (`onboard_4`) |

#### Text Input Handler (`filters.private & filters.text`, group 1)

Intercepts **any private text message** when `ONBOARDING_PAYOUT_STATE` has an
entry for the sender.

| Condition | Response |
|---|---|
| Message is a command (starts with `/`) | Clear state; pass through |
| `method == "telebirr"`, invalid number | Reply `onboard_6` (format hint) |
| `method == "telebirr"`, valid | Save to DB via `update_user_payment_method`; reply `onboard_7` |
| `method == "cbe"`, invalid account | Reply `onboard_8` (13-digit hint) |
| `method == "cbe"`, valid | Save to DB via `update_user_payment_method`; reply `onboard_9` |

**Telebirr validation:** regex `^(?:09\d{8}|\+2519\d{8})$` (after stripping spaces).  
**CBE validation:** regex `^\d{13}$` (after stripping spaces).

---

### 2.4 `start_back` — Navigation Reset

**File:** `bot/start.py` | **Trigger:** `callback_data == "start_back"`

Clears **all three** in-memory user states simultaneously:
- `ONBOARDING_PAYOUT_STATE[user_id]`
- `WALLET_FLOW_STATE[user_id]`
- `PROFILE_EDIT_STATE[user_id]`

Then re-renders the main menu (without new-user onboarding rows) via edit.

---

### 2.5 `close` — Delete Message

**File:** `bot/start.py` | **Trigger:** `callback_data == "close"`

Attempts to delete the message containing the button. Silently ignores errors
(e.g. the message was already deleted).

---

### 2.6 `/help` — Private

**File:** `bot/help.py` | **Trigger:** `/help` in a private chat

Renders a category menu with six sections:

| Slug | Button label | i18n key |
|---|---|---|
| `general` | 📌 General | `help_1` |
| `sudo` | 🔐 Sudo | `help_2` |
| `settings` | ⚙️ Settings | `help_3` |
| `about` | ℹ️ About | `help_4` |
| `wallet` | 💰 Wallet | `help_5` |
| `games` | 🎲 Games | `help_6` |

Header text: `help_menu_title` formatted with bot mention.  
A **Back** button returns to `start_back`.

---

### 2.7 `/help` — Group

**File:** `bot/help.py` | **Trigger:** `/help` in a group

Replies with `help_group_msg` and an inline button that opens the bot in PM
with `?start=help` (deep-link into the private help flow).

---

### 2.8 Help Category Navigation

**File:** `bot/help.py`

| Callback pattern | Action |
|---|---|
| `help_menu` | Re-render category menu (used as back-navigation from category pages) |
| `^help_cat_<slug>` | Edit message to the text stored at `HELP_CATEGORIES[slug]["key"]` in i18n; show "Back to Help" button |

If the slug is not found in `HELP_CATEGORIES`, an alert popup is shown.

---

### 2.9 `/profile` — View & Edit

**File:** `bot/profile.py`

#### `/profile` command (private only)

1. Calls `update_user_identity(user_id, first_name, last_name)` to keep the
   stored name in sync with the current Telegram profile.
2. Fetches the profile document via `get_user_profile(user_id)`.
3. Renders `format_profile_text(profile)` and the dynamic profile keyboard.

#### Profile Keyboard

Buttons shown depend on what the user has linked:

- **Always shown:** Edit Telebirr, Edit CBE account, Full history, My badges, Main menu (→ `start_back`)
- **Shown only when value exists:** Remove Telebirr, Remove CBE account

#### Callback handlers

| `callback_data` | Action |
|---|---|
| `profile_main` | Clear `PROFILE_EDIT_STATE`; re-fetch and re-render profile |
| `profile_badges` | Fetch profile; render `format_badges_text(profile)` |
| `profile_history` | Fetch last 10 transactions; render `format_history_text(transactions)` |
| `^profile_edit_(telebirr\|cbe)` | Store method in `PROFILE_EDIT_STATE`; show current value and input prompt |
| `^profile_remove_(telebirr\|cbe)` | Clear field in DB; confirm with answer popup; re-render profile |

---

### 2.10 Profile Edit State Machine (`PROFILE_EDIT_STATE`)

**File:** `bot/profile.py` | **State store:** `PROFILE_EDIT_STATE` (dict, `str`)

```
PROFILE_EDIT_STATE[user_id] = "telebirr" | "cbe"
```

A **private text message handler** (same `group=1` priority as the onboarding
handler) intercepts messages when an entry exists for the sender.

| Condition | Response |
|---|---|
| Starts with `/` | Clear state; pass through |
| `method == "telebirr"`, invalid | Reply with Telebirr format hint |
| `method == "telebirr"`, valid | `update_user_payment_method`; clear state; confirm reply |
| `method == "cbe"`, invalid | Reply with CBE format hint |
| `method == "cbe"`, valid | `update_user_payment_method`; clear state; confirm reply |

Validation uses the same regex patterns as the onboarding flow (see §2.3).

---

### 2.11 `/settings` — Settings Panel

**File:** `bot/settings.py` | **Trigger:** `/settings` or `/setting` (both private and group); also `callback_data == "settings_panel"`

Renders: `settings_1` formatted with the chat name, plus a keyboard containing
a **🌐 Language** button (→ `LG` callback, see §5.5) and a **Close** button.

Banned users are excluded via `~BANNED_USERS`.

`show_settings_panel(client, callback_query)` is a helper also called from the
`settingsback_helper` callback (navigating back from the language picker).

---

### 2.12 Inline Query Handler

**File:** `bot/inline.py` | **Trigger:** Any inline query (`@botusername ...`)

| Query content | Result article returned |
|---|---|
| Non-empty text | "No results" card (inline search not configured) |
| Empty | Bot info card with mention and description |

Results are cached for 300 seconds on Telegram's side.

---

### 2.13 Start Helper Utilities

**File:** `bot/start_helpers.py`

| Function | Purpose |
|---|---|
| `get_cached_bot_username(client)` | Returns the bot's username from a 1-hour in-memory cache; fetches from the API if stale |
| `is_valid_telebirr_number(number)` | Validates against `^(?:09\d{8}\|\+2519\d{8})$` after stripping spaces |
| `is_valid_cbe_account_number(account_number)` | Validates against `^\d{13}$` after stripping spaces |
| `build_start_text(_, *, is_new_user, user_name, bot_mention)` | Returns the correct i18n welcome string for new vs. returning users |

---

### 2.14 Profile Helper Utilities

**File:** `bot/profile_helpers.py`

| Function | Purpose |
|---|---|
| `get_profile_display_name(profile)` | Joins first/last name; falls back to "Unknown" |
| `format_profile_text(profile)` | Full profile card: name, ID, payment methods, game stats, ETB/XCoin balances, lottery stats, streak, badges summary, 5 recent transactions |
| `format_badges_text(profile)` | Renders earned badges list or a "none yet" message |
| `format_history_text(transactions)` | Renders up to N transactions as a timestamped list |
| `validate_payment_value(method, value)` | Delegates to Telebirr or CBE regex depending on `method` |
| `apply_profile_updates(profile, **updates)` | Returns a shallow-updated profile dict; only allows known keys |

---

## 3. misc/ — Miscellaneous Handlers

### 3.1 `/broadcast` — Mass Message

**File:** `misc/broadcast.py` | **Access:** SUDOERS only

Sends a message to all chats and/or users that the bot has ever served.

#### Usage

```
/broadcast <text>                  # text message to all chats
/broadcast <flags> <text>          # with flags
<reply to message> /broadcast      # forward the replied message
```

#### Flags (can be combined)

| Flag | Effect |
|---|---|
| `-pin` | Pin the sent message silently |
| `-pinloud` | Pin the sent message with notification |
| `-nobot` | Skip chats; only send to users (requires `-user`) |
| `-user` | Also send to individual users tracked in `served_users` |

#### Flow

1. If replying to a message, use forward; otherwise strip flags from text and
   send as plain text.
2. `-nobot` + no `-user` → reject (nothing to broadcast to).
3. Set global `IS_BROADCASTING = True`.
4. Iterate `get_served_chats()` (unless `-nobot`):
   - Forward or send the message.
   - If `-pin` / `-pinloud`, attempt to pin; count successes.
   - `asyncio.sleep(0.2)` between each chat.
   - On `FloodWait > 200 s`, skip that chat; otherwise sleep and continue.
5. If `-user`, repeat for `get_served_users()`.
6. Set `IS_BROADCASTING = False`; reply with counts.

#### Responses

| Situation | i18n key |
|---|---|
| No text and no reply | `broad_2` |
| Flags leave nothing to send | `broad_8` |
| Broadcast started | `broad_1` |
| Chats done | `broad_3` (chats sent, pins made) |
| Users done | `broad_4` (users sent) |

---

### 3.2 `/info` — User Information Lookup

**File:** `misc/info.py` | **Access:** Any non-banned user

Resolves the target user from (in priority order):
1. Reply-to message's sender.
2. Username / user ID passed as a command argument (`/info @username` or `/info 12345`).
3. The sender of the command itself.

Builds an HTML response with available fields (first name, last name, user ID,
username, profile link, is-bot flag, premium flag) using i18n keys `info_1`
through `info_8`.  Errors: `info_9` (user not found), `info_10` (no target
could be resolved in a channel context).

---

## 4. sudo/ — Admin / Sudo Commands

All handlers in this section require the sender to be in `SUDOERS` unless
noted otherwise.  The `SUDOERS` filter is applied at the handler registration
level — messages from non-sudo users simply do not reach these handlers.

---

### 4.1 `/maintenance` — Maintenance Mode Toggle

**File:** `sudo/maintenance.py` | **Access:** OWNER only (not all sudoers)

```
/maintenance enable   # turn on
/maintenance disable  # turn off
```

#### Flow

1. Resolve language for the current chat.
2. Validate argument count (exactly 1 after the command).
3. `enable`:
   - Check `is_maintenance()` → if already on, reply `maint_4`.
   - Otherwise call `maintenance_on()`; reply `maint_2`.
4. `disable`:
   - Check `is_maintenance()` → if already off, reply `maint_5`.
   - Otherwise call `maintenance_off()`; reply `maint_3`.
5. Invalid argument → show usage (`maint_1`).

Maintenance state is stored in the DB; other handlers (not in this file) are
expected to check `is_maintenance()` and block regular users when it is active.

---

### 4.2 `/addsudo` / `/delsudo` — Manage Sudo Users

**File:** `sudo/sudoers.py` | **Access:** OWNER only

Both commands accept either a reply-to message or a username/ID argument.

#### `/addsudo`

1. Resolve user via `extract_user(message)`.
2. Reject if already in `SUDOERS` (`sudo_1`).
3. Call `add_sudo(user_id)` (DB write); add to `SUDOERS` in-memory set.
4. Confirm with `sudo_2` or error with `sudo_8`.

#### `/delsudo` / `/rmsudo`

1. Resolve user via `extract_user(message)`.
2. Reject if not in `SUDOERS` (`sudo_3`).
3. Call `remove_sudo(user_id)` (DB write); remove from `SUDOERS`.
4. Confirm with `sudo_4` or error with `sudo_8`.

---

### 4.3 `/sudolist` — List Sudo Users

**File:** `sudo/sudoers.py` | **Access:** Any non-banned user

1. Always shows the owner first (fetched by `OWNER_ID`).
2. Iterates `SUDOERS` and appends every user other than the owner.
3. Replies with a formatted list with a close button.
4. Errors fetching a specific user are logged and skipped.

---

### 4.4 `/block` / `/unblock` — User Block Management

**File:** `sudo/block.py` | **Access:** SUDOERS

Both commands resolve the target user via `extract_user(message)`.

#### `/block`

1. Reject if already in `BANNED_USERS` (`block_1`).
2. Call `add_banned_user(user_id)` + `BANNED_USERS.add(user_id)`.
3. Reply `block_2`.

#### `/unblock`

1. Reject if not in `BANNED_USERS` (`block_3`).
2. Call `remove_banned_user(user_id)` + `BANNED_USERS.remove(user_id)`.
3. Reply `block_4`.

Changes are **immediately effective** (in-memory filter updated live).

---

### 4.5 `/blocked` — List Blocked Users

**File:** `sudo/block.py` | **Access:** SUDOERS  
**Aliases:** `/blockedusers`, `/blusers`

Iterates `BANNED_USERS`; resolves each ID to a user mention via the API.
Shows `block_5` if the list is empty, otherwise renders `block_7` as a
numbered list.

---

### 4.6 `/blchat` / `/whitelistchat` — Chat Blacklist

**File:** `sudo/blchat.py` | **Access:** SUDOERS

#### `/blchat` / `/blacklistchat`

```
/blchat <chat_id>
```

1. Validate exactly one numeric argument.
2. Reject if already blacklisted (`black_2`).
3. Call `blacklist_chat(chat_id)` (DB write).
4. Reply `black_3` (success) or `black_9` (DB error).
5. Attempt `app.leave_chat(chat_id)` to have the bot leave the blacklisted chat.

#### `/whitelistchat` / `/unblchat` / `/unblacklistchat`

1. Validate one argument.
2. Reject if not currently blacklisted (`black_5`).
3. Call `whitelist_chat(chat_id)` (DB write).
4. Reply `black_6` (success) or `black_9` (DB error).

---

### 4.7 `/blchats` — List Blacklisted Chats

**File:** `sudo/blchat.py` | **Access:** Any non-banned user  
**Aliases:** `/blacklistedchats`, `/blacklistedchat`

Iterates the result of `blacklisted_chats()`; resolves each ID to a chat title
via `app.get_chat()`. Falls back to "Private chat" on error. Replies `black_8`
(empty) or a numbered list.

---

### 4.8 `/logger` — Toggle Logging

**File:** `sudo/logger.py` | **Access:** SUDOERS

```
/logger enable    # activate logging (add_on(2))
/logger disable   # deactivate logging (add_off(2))
```

Persistence is handled by `add_on` / `add_off` (DB helpers that toggle a
numbered feature flag). Replies `log_2` / `log_3`. Invalid subcommand shows
usage text `log_1`.

---

### 4.9 `/restart` — Restart Bot Process

**File:** `sudo/restart.py` | **Access:** SUDOERS

1. Replies with `server_8` (restart notice).
2. Deletes `downloads/` and `cache/` directories via `shutil.rmtree`.
3. Calls `os._exit(0)` — bypasses the asyncio event loop so no further
   updates are processed.
4. The supervising process (e.g. `main.py` or a process manager) detects
   the clean exit and spawns a new bot instance.

---

### 4.10 `/getlog` — Retrieve Log File

**File:** `sudo/restart.py` | **Access:** SUDOERS  
**Aliases:** `/logs`, `/getlogs`  
**Accepted prefixes:** `/`, `!`, `%`, `,`, `.`, `@`, `#`

Sends `log.txt` as a document. On failure, replies `server_1`.

---

### 4.11 `/send` — Send Message to a Chat

**File:** `sudo/send.py` | **Access:** SUDOERS  
**Aliases:** `/gsend`

```
/send <chat_id|@username> <message text>      # send text
/send <chat_id|@username>                     # forward replied message
/send <chat_id|@username> <reply_msg_id>      # copy reply with threading
```

Optional flags: `-pin` (silent pin), `-pinloud` (notified pin).

#### Flow — Reply Mode

1. Forward (or copy with `reply_to_message_id`) the replied-to message.
2. If a pin flag was given, pin the sent message.
3. Reply to the operator with a status message (`send_3`, `send_6`, or `send_7`).

#### Flow — Text Mode

1. Parse: if the third token is a numeric `reply_to_id` **and** a fourth token
   exists, treat the fourth token onwards as the message body and thread the
   reply.
2. Strip flags from the body text.
3. Send to the target chat; pin if requested.
4. Reply to the operator with status.

`FloodWait` is caught and slept; other exceptions are logged and reported back
(`send_4`).

---

### 4.12 `/react` — React to a Message

**File:** `sudo/react.py` | **Access:** SUDOERS

```
/react <chat_id|@username> <message_id> <emoji>
```

1. Parse chat ID (int or username), message ID (int), emoji (remainder of text).
2. Retrieve the target message via `get_messages`.
3. Apply the emoji reaction.
4. Confirm with `react_2` (success) or `react_3` (failure).

`FloodWait` is caught and slept before returning an error reply.

---

## 5. tools/ — Utility Commands

### 5.1 `/alive` — Uptime Check

**File:** `tools/alive.py` | **Access:** Any non-banned user

Calculates uptime as `now - _boot_` (where `_boot_` is the UNIX timestamp
captured when the bot module was first imported). Formats it with
`get_readable_time()` and replies with `alive_1` (bot mention + uptime string).

---

### 5.2 `/ask` — AI Question Answering

**File:** `tools/ask.py` | **Access:** Any non-banned user

```
/ask <question text>
```

| Condition | Response |
|---|---|
| `AI_API_TOKEN` not configured | `ask_1` (feature disabled) |
| No question text | `ask_2` (usage hint) |
| Success | Edit "Thinking…" placeholder to AI response |
| Exception | Edit placeholder to `ask_4` with error string |

The AI client (`get_ai_api_client()`) is called in a thread-pool executor to
avoid blocking the event loop. The "Thinking…" message (`ask_3`) is sent first
and then edited with the result.

---

### 5.3 `/concurrent` — Concurrent Task Stats

**File:** `tools/concurrent_stats.py` | **Access:** SUDOERS

Queries `simple_concurrent_manager.get_stats()` and renders:
- Active tasks currently running.
- Total commands processed since boot.
- Maximum concurrent tasks observed.
- Top-10 commands by invocation count (if any data exists).

i18n keys: `concurrent_stats_1`, `concurrent_stats_2`, `concurrent_stats_3`.

---

### 5.4 `/id` — Chat & User ID Lookup

**File:** `tools/id.py` | **Access:** Any user (no ban check)

| Scenario | Response (i18n key) |
|---|---|
| Reply to another user | `id_1` — target user's name + ID |
| Sent by a regular user (no reply) | `id_2` — sender's user ID + current chat ID |
| Sent in a channel (no `from_user`) | `id_3` — chat ID only |

---

### 5.5 `/lang` — Language Selection

**File:** `tools/language.py` | **Access:** Any non-banned user  
**Aliases:** `/setlang`, `/language`

Presents an inline keyboard of all available language codes (sourced from
`languages_present` in the `strings` module, displayed 2 columns per row).

#### Callback: `LG`

Re-renders the language picker keyboard (used from Settings panel).

#### Callback: `languages:<lang_code>`

Guarded by `ActualAdminCB` (requires the user to be a group admin, or any user
in private).

1. Look up the current language for the chat.
2. If already selected, reply with alert `lang_4`.
3. Validate the language code via `get_string(lang_code)`.
4. On success: persist via `set_lang(chat_id, lang_code)`; confirm alert `lang_2`.
5. On failure: stay on previous language; alert `lang_3`.

---

### 5.6 `/ping` — Latency Check

**File:** `tools/ping.py` | **Access:** Any user (private only)

Measures round-trip latency:
1. Record `start = datetime.now()`.
2. Send a "Pinging…" message (`ping_2`).
3. Compute `latency_ms = (datetime.now() - start).microseconds / 1000`.
4. Edit the message to `ping_1` formatted with the millisecond value
   (2 decimal places).

---

### 5.7 `/stats` — Bot Statistics

**File:** `tools/stats.py` | **Access:** Any non-banned user  
**Aliases:** `/gstats`

Renders a two-tier stats panel via inline buttons.

#### Initial response

Replies with `gstats_2` and a keyboard with two buttons:
- **Top Overall** (public)
- **Bot Stats** (sudo only — button is hidden from non-sudoers)

#### Callback: `TopOverall`

Fetches live counts from the database and renders `gstats_3`:
- Served chats, served users, total queries, loaded modules, sudo count,
  blocked user count.

#### Callback: `bot_stats_sudo`

**Sudo-gated** (non-sudoers get alert `gstats_4`).

Collects system and database metrics and renders `gstats_5`:
- Module count, OS platform, RAM, CPU cores + frequency.
- Python version, library version.
- Disk usage (total / used / free GiB).
- Served chats, served users, blocked users, sudo count.
- MongoDB: data size, storage size, collection count, object count.

Both stat callbacks include a **Back** button that returns to the initial
`stats_back` view.

---

## Cross-Cutting Notes

### In-Memory State Registry

Three dictionaries are shared across the `bot/` plugins via `state_registry.py`:

| Name | Type | Used by |
|---|---|---|
| `ONBOARDING_PAYOUT_STATE` | `dict[int, dict]` | `start.py` — onboarding flow |
| `PROFILE_EDIT_STATE` | `dict[int, str]` | `profile.py` — edit flow |
| `WALLET_FLOW_STATE` | `dict[int, ...]` | `wallet/` plugins |

All three are cleared on `start_back` to guarantee a clean navigation state
regardless of which sub-flow the user was in.

### Handler Priority (`group=1`)

Both `onboarding_payout_input` (in `start.py`) and `profile_edit_input` (in
`profile.py`) register on the same private-text filter with `group=1`.  They
gate themselves with a state-existence check so only one fires per message.

### i18n / String Resolution

All user-facing text is sourced from the language YAML files via
`get_string(lang_code)` → returns a `dict`-like object accessed with `_["key"]`.
The language for each chat is stored in MongoDB and cached. The `@language`,
`@LanguageStart`, and `@languageCB` decorators resolve the language and inject
the `_` object into the handler as the last argument.

### Flood Protection in Broadcast / Send

`FloodWait` exceptions from the Telegram API are handled inline:
- If the wait exceeds 200 seconds, the individual chat is skipped.
- Otherwise the coroutine sleeps for the required number of seconds and
  continues.  A 200 ms sleep between sends further reduces the risk of hitting
  rate limits.
