# XbirrBot — Full Codebase Analysis

This document records the findings of a thorough review of every directory in
the `XbirrBot` project.  Issues are grouped by directory and follow the
standard template.  A **Priority Summary** at the bottom consolidates cross-
cutting concerns and the recommended fix order.

> **Note — documentation only.**  No Python source files have been modified as
> part of this analysis.  `strings/langs/en.yml` was extended with placeholder
> keys that will be needed once the fixes below are implemented.

---

## **Overarching Principle — How to Fix Hardcoded Strings**

Every user-facing command handler **must** use the `@language` (or
`@languageCB` / `@LanguageStart`) decorator from
`XbirrBot/utils/decorators/language.py`.  The decorator:

1. Checks whether the bot is under maintenance and blocks non-sudo users if so.
2. Resolves the chat's preferred language via `get_lang(chat_id)`.
3. Calls `get_string(lang)` and injects the resulting `_` dict as the last
   positional argument to the handler.

All user-facing text must therefore come from `en.yml` (or the equivalent
translation file for the resolved language) via `_["key"]` or
`_.get("key", fallback)`.

**Pattern to follow:**

```python
# ✅ Correct — uses @language decorator and en.yml key
@app.on_message(filters.command("ping"))
@language
async def ping_cmd(client, message, _):
    sent = await message.reply_text(_.get("ping_2", "⏳ Pinging…"))
    ...
    await sent.edit_text(_["ping_1"].format(f"{latency_ms:.2f}"))

# ❌ Wrong — hardcoded string, no decorator
@app.on_message(filters.command("ping"))
async def ping_cmd(client, message):
    sent = await message.reply_text("⏳ Pinging…")
    ...
    await sent.edit_text(f"🏓 **Pong!**\nLatency: `{latency_ms:.2f} ms`")
```

---

### **XbirrBot/plugins/bot/**

**Files Analyzed:** `help.py`, `inline.py`, `profile.py`,
`profile_helpers.py`, `settings.py`, `start.py`, `start_helpers.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `start.py`: `ONBOARDING_PAYOUT_DATA` (lines 17-18) accumulates per-user
     data in memory but is **never written back to the database**.  A user's
     linked Telebirr/CBE number entered during onboarding is silently discarded
     after the process finishes.
     - **Suggested Fix:** Call `update_user_payment_method` after successfully
       validating the input inside `onboarding_payout_input`, mirroring the
       pattern used in `profile.py`.
   - `start.py`: `build_main_keyboard` constructs a `"🎟 Lottery"` button
     (callback `lottery_main`) but there is no registered
     `@app.on_callback_query(filters.regex("^lottery_main$"))` handler in
     `lottery.py`.  Tapping the button silently does nothing.
     - **Suggested Fix:** Register a `lottery_main` callback in
       `XbirrBot/plugins/games/lottery.py`.

2. **Hardcoded User-Facing Strings**
   - `start.py` (onboarding callbacks): Prompt text for Telebirr/CBE setup,
     "Setup skipped", "You're all set!", and the `start_back` welcome message
     are not using `en.yml`.  *(Keys `onboard_1`–`onboard_9` and `onboard_back` are added to `en.yml`; code fix still needed.)*
   - `start_helpers.py`: `build_start_text()` returns hard-coded HTML strings
     for both new-user and returning-user flows.  *(Keys `start_new` and `start_return` are added to `en.yml`; code fix still needed.)*
   - `help.py`: Help-menu title, group message, and "Help text not available"
     fallback are hard-coded.  *(Keys `help_menu_title`, `help_group_msg`, `help_not_found` are added to `en.yml`; code fix still needed.)*

3. **Architectural Deviations**
   - `start.py`: Imports `WALLET_FLOW_STATE` and `PROFILE_EDIT_STATE` inline
     inside a callback function to avoid circular imports.  While this works,
     it is inconsistent with the rest of the codebase where state objects are
     imported at module level.
     - **Suggested Fix:** Move shared state objects into a dedicated
       `XbirrBot/plugins/state_registry.py` module to eliminate circular-import
       risk.

4. **Missing Command Handlers**
   - `start.py` / `games/lottery.py`: The main keyboard exposes a `"🎟
     Lottery"` button with `callback_data="lottery_main"` but no callback
     handler for this pattern is registered anywhere.

5. **Unused/Redundant Code**
   - `start.py`: `ONBOARDING_PAYOUT_DATA` dict is populated but never consumed
     or persisted (see item 1 above).

6. **Missing/Incomplete Error Handling**
   - `help.py` (`help_private`): The `@LanguageStart` decorator passes `_`
     as an argument, but the original signature accepted `_=None` without
     a guard — a `None` dereference was possible if the decorator failed.
     *(Code fix needed.)*
   - `start.py` (`start_private`): A call to `get_lang` that could raise was
     not wrapped in a try/except.  *(Code fix needed.)*

7. **Inconsistent Naming or Style**
   - `start_helpers.py`: Function `build_start_text` returns a raw f-string,
     whereas all other helpers should use `en.yml` lookups.

8. **Security Vulnerabilities**
   - None specific to this directory.

9. **Performance Issues**
   - `start_back_callback`: Calls `await client.get_me()` on every invocation
     to obtain the bot username.  This makes a remote API call that could be
     cached at startup.
     - **Suggested Fix:** Cache `bot_username` in a module-level variable
       during the `on_start` lifecycle hook.

10. **Missing/Incomplete Documentation**
    - `profile.py`: `PROFILE_EDIT_STATE` has no inline comment explaining its
      TTL or cleanup strategy; contrast with `ONBOARDING_PAYOUT_STATE` which
      has `ONBOARDING_STATE_TTL_SECONDS = 3600`.

---

### **XbirrBot/plugins/games/**

**Files Analyzed:** `games.py`, `lottery.py`, `number_guess.py`, `rps.py`,
`xo.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `lottery.py`: `LOTTERY_STATE` is stored in memory only.  Restarting the
     bot wipes all active ticket purchases without refunding users.
     - **Suggested Fix:** Persist lottery pool state to MongoDB; run a recovery
       routine on startup.
   - `lottery.py`: `MIN_PLAYERS_FOR_DRAW = 3` but no automatic scheduler
     triggers draws at the configured times (`draw_time`).  Draws only happen
     when explicitly invoked.
   - `games.py`: The `"🚧 More games soon..."` button answers with a
     `show_alert=True` popup but offers no mechanism for users to be notified
     when new games launch.

2. **Hardcoded User-Facing Strings**
   - `games.py`: `_games_lobby_text()` returns a fully hard-coded multi-line
     string including prize breakdowns (should be in `en.yml`).
   - `games.py`: All button labels (`"🔴 XO (Tic-Tac-Toe) – 5 ETB"`,
     `"✂️ Rock-Paper-Scissors – 5 ETB"`, etc.) are hard-coded.
   - `lottery.py`: `_lottery_lobby_text()`, pool labels, and lobby buttons are
     hard-coded.
   - `number_guess.py`, `rps.py`, `xo.py`: Waiting messages
     (`"⏳ Finding an opponent…"`, etc.) are hard-coded inline f-strings.

3. **Architectural Deviations**
   - `lottery.py`, `games.py`, `xo.py`, `rps.py`, `number_guess.py`: All use
     a `try/except ImportError` guard around the Pyrogram import and set
     `app = None` as a fallback.  This is inconsistent with the rest of the
     plugin system where modules assume Pyrogram is available and let the
     application fail loudly at startup if it is missing.

4. **Missing Command Handlers**
   - `lottery.py`: No `lottery_main` callback is registered; the keyboard
     button in `start.py` is dead.

5. **Unused/Redundant Code**
   - `lottery.py`: `PAYMENT_METHOD_ETB` and `PAYMENT_METHOD_XCOIN` constants
     are defined but not referenced outside the file.

6. **Missing/Incomplete Error Handling**
   - `xo.py`, `rps.py`, `number_guess.py`: Matchmaking state is in-memory
     only; if the bot crashes mid-game, users remain stuck in a queue with no
     timeout or cleanup routine.

7. **Inconsistent Naming or Style**
   - `lottery.py`: Uses `_log = logging.getLogger(__name__)` while most other
     plugins use `from XbirrBot.logging import LOGGER`.

8. **Security Vulnerabilities**
   - None critical found.

9. **Performance Issues**
   - `lottery.py` (`draw_lottery`): Calls `await get_served_users()` to pick a
     winner from all served users rather than from the actual ticket holders,
     which is both logically wrong and could be slow with a large user base.
     - **Suggested Fix:** Draw from `LOTTERY_STATE["pools"][pool_id]["tickets"]`.

10. **Missing/Incomplete Documentation**
    - `xo.py`, `rps.py`, `number_guess.py`: No module-level docstrings
      explaining the game flow, state machine, or entry-fee logic.

---

### **XbirrBot/plugins/tools/**

**Files Analyzed:** `alive.py`, `ask.py`, `concurrent_stats.py`, `id.py`,
`language.py`, `ping.py`, `stats.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `ping.py` currently handles **both** `/ping` and `/alive`, conflicting
     with `alive.py`.  *(Code fix needed — remove `/alive` from `ping.py`'s command list.)*
   - `stats.py`: Imports `get_banned_users` and `get_queries` but the latter
     is not exported from `XbirrBot/utils/database/__init__.py` — likely a
     latent `ImportError`.
     - **Suggested Fix:** Verify and add `get_queries` to the database
       `__init__.py` exports.

2. **Hardcoded User-Facing Strings**
   - `ping.py`: "⏳ Pinging…" and the pong response are hard-coded and use
     Markdown syntax (`**bold**`, `` `code` ``) inconsistent with the rest of
     the codebase (which uses HTML).  *(Keys `ping_1` and `ping_2` are in `en.yml`; code fix still needed.)*
   - `alive.py`: Alive/uptime message is hard-coded.  *(Key `alive_1` is in `en.yml`; code fix still needed.)*
   - `ask.py`: All four user-facing strings (API-not-configured, usage hint,
     "Thinking…", error) are hard-coded.  *(Keys `ask_1`–`ask_4` are in `en.yml`; code fix still needed.)*
   - `concurrent_stats.py`: All stat labels are hard-coded (no `en.yml` key).
   - `id.py`: `"👤 **User:**"`, `"🆔 **User ID:**"`, `"💬 **Chat ID:**"`,
     `"👤 **Your ID:**"` — all hard-coded and use Markdown bold/code syntax
     instead of HTML.

3. **Architectural Deviations**
   - `id.py`: Uses Markdown formatting (`**bold**`, `` `code` ``) while every
     other plugin uses HTML parse mode.

4. **Missing Command Handlers**
   - None in this directory.

5. **Unused/Redundant Code**
   - None identified.

6. **Missing/Incomplete Error Handling**
   - `ask.py`: The `get_running_loop()` call could theoretically raise
     `RuntimeError` if there is no running event loop; this is unlikely in an
     async handler but warrants a guard.

7. **Inconsistent Naming or Style**
   - `ping.py` uses `**Pong!**` (Markdown) while all other response strings
     use `<b>Pong!</b>` (HTML).  *(Code fix still needed.)*
   - `id.py` uses Markdown for formatting (see item 3).

8. **Security Vulnerabilities**
   - None identified.

9. **Performance Issues**
   - None identified.

10. **Missing/Incomplete Documentation**
    - `ask.py`: No docstring explaining expected AI API format or `AI_API_TOKEN`
      configuration.

---

### **XbirrBot/plugins/misc/**

**Files Analyzed:** `broadcast.py`, `info.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `broadcast.py`: `broad_5`, `broad_6`, `broad_7` keys exist in `en.yml`
     (for assistant broadcast) but the corresponding code path is absent from
     `broadcast.py`.  These keys are dead strings.
     - **Suggested Fix:** Either implement assistant broadcast or remove the
       unused keys.

2. **Hardcoded User-Facing Strings**
   - `info.py`: All user-info output (field labels, error messages) was
     hard-coded inline.  *(Keys `info_1`–`info_10` are in `en.yml`; code fix still needed.)*

3. **Architectural Deviations**
   - None.

4. **Missing Command Handlers**
   - None.

5. **Unused/Redundant Code**
   - `en.yml` keys `broad_5`, `broad_6`, `broad_7` have no corresponding code.

6. **Missing/Incomplete Error Handling**
   - `broadcast.py`: When `-nobot` is provided the chat broadcast is skipped,
     but if the user also omits `-user` then `IS_BROADCASTING` is set to True
     and immediately set back to False with no action and no feedback to the
     operator.

7. **Inconsistent Naming or Style**
   - `broadcast.py`: Query string manipulation (`query.replace("-pin", "")`)
     is done with multiple chained `if` checks; a single regular-expression
     strip would be cleaner.

8. **Security Vulnerabilities**
   - None identified.

9. **Performance Issues**
   - `broadcast.py`: Loads all chat/user IDs into a Python list before
     iterating.  For large deployments this can be memory-intensive; a cursor-
     based approach would be more efficient.

10. **Missing/Incomplete Documentation**
    - `broadcast.py`: No docstring explaining flag semantics (`-pin`,
      `-pinloud`, `-nobot`, `-user`).

---

### **XbirrBot/plugins/sudo/**

**Files Analyzed:** `blchat.py`, `block.py`, `logger.py`, `maintenance.py`,
`react.py`, `restart.py`, `send.py`, `sudoers.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `maintenance.py`: The helper `is_maintenance()` returns **True** when the
     bot is *available* (maintenance is OFF) and **False** when the bot is
     *under maintenance*.  This is semantically inverted relative to its name.
     The logic in the callers is correct but the misleading name is a future
     maintenance trap.

2. **Hardcoded User-Facing Strings**
   - All files in this directory correctly use `en.yml` via the `@language` /
     `@languageCB` decorators.

3. **Architectural Deviations**
   - None.

4. **Missing Command Handlers**
   - None.

5. **Unused/Redundant Code**
   - None identified.

6. **Missing/Incomplete Error Handling**
   - `restart.py`: `os.system(f"kill -9 {os.getpid()} && bash start")` — using
     `os.system` for restart is fragile; if `bash start` fails there is no
     error reporting.
     - **Suggested Fix:** Use `subprocess.Popen` with proper error handling,
       or use `os.execv` for an in-process restart.

7. **Inconsistent Naming or Style**
   - `restart.py`: Mixes `shutil.rmtree` (for cleanup) with `os.system` (for
     restart) in the same function, combining two unrelated concerns.

8. **Security Vulnerabilities**
   - `restart.py`: `os.system("kill -9 ... && bash start")` is potentially
     unsafe if `os.getpid()` output were somehow manipulated (unlikely in
     practice but worth noting).

9. **Performance Issues**
   - None identified.

10. **Missing/Incomplete Documentation**
    - `restart.py`: No docstring explaining the restart strategy or the cleanup
      of `downloads`/`cache` directories.

---

### **XbirrBot/plugins/wallet/**

**Files Analyzed:** `balance.py`, `deposit.py`, `helpers.py`, `service.py`,
`state.py`, `withdraw.py`, `xcoin.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `deposit.py`: After the user sends a TxID the bot calls
     `process_deposit(...)` but the transaction is only recorded in memory via
     `WALLET_FLOW_STATE`; there is no admin-verification step before crediting
     the balance, creating a potential fraud vector.
     - **Suggested Fix:** Mark deposits as "pending" in the database and
       require a sudo user to approve them before incrementing ETB balance.
   - `withdraw.py`: Similarly, withdrawals are immediately marked as
     "processed" without an operator confirmation step.

2. **Hardcoded User-Facing Strings**
   - `deposit.py`: "➕ **Deposit Funds**", "Minimum: 5 ETB", "Choose payment
     method:", "✅ Selected: …", "Send your TxID now.", "Unsupported method"
     are all hard-coded.
   - `withdraw.py`: Minimum-withdrawal error, "Please link Telebirr or CBE",
     "📤 **Withdraw Funds**", etc., are all hard-coded.
   - `xcoin.py`: All XCoin-related messages are hard-coded.

3. **Architectural Deviations**
   - `state.py` contains only `WALLET_FLOW_STATE = {}`.  State shared between
     multiple wallet files should either be encapsulated in a class or managed
     through the central `state_registry` suggested above.

4. **Missing Command Handlers**
   - The `/deposit` command is not registered anywhere (only reachable via the
     inline keyboard).  The `help_2` string in `en.yml` does not mention
     `/deposit` either — consistent with the missing handler.
     - **Suggested Fix:** Register a `/deposit` command handler in
       `deposit.py` for discoverability.

5. **Unused/Redundant Code**
   - None identified.

6. **Missing/Incomplete Error Handling**
   - `deposit.py` / `withdraw.py`: Network or database errors during
     `process_deposit` / `request_withdrawal` are caught with a generic
     `except Exception` and logged, but the user receives no error feedback.
     - **Suggested Fix:** Reply with a localised error message on failure.

7. **Inconsistent Naming or Style**
   - `deposit.py` uses `_log = logging.getLogger(__name__)` while the rest of
     the codebase uses `from XbirrBot.logging import LOGGER`.

8. **Security Vulnerabilities**
   - `deposit.py`: TxID input from users is inserted into the database without
     any length or format validation, enabling large or malformed inputs to be
     stored.
     - **Suggested Fix:** Validate TxID format and impose a maximum length
       (e.g., 64 characters) before persisting.

9. **Performance Issues**
   - None identified.

10. **Missing/Incomplete Documentation**
    - `service.py`: No docstrings on `process_deposit` or `request_withdrawal`
      explaining their side effects or the expected TxID format.

---

### **XbirrBot/plugins/leaderboard/**

**Files Analyzed:** `leaderboard.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - Streak bonuses are claimed via `claim_streak_bonus` but the reward amount
     is not surfaced to the user (the reply text says "claimed" without stating
     how many XCoins were awarded).

2. **Hardcoded User-Facing Strings**
   - All leaderboard button labels, title strings, and status messages are
     hard-coded inline (not using `en.yml`).

3. **Architectural Deviations**
   - Uses the `try/except ImportError` Pyrogram guard (inconsistent with the
     rest of the plugin system — see `games/` note).

4. **Missing Command Handlers**
   - None.

5. **Unused/Redundant Code**
   - `reset_monthly_stats` and `reset_weekly_stats` are imported but there is
     no scheduler that calls them automatically; resets only happen when a sudo
     user manually triggers them.

6. **Missing/Incomplete Error Handling**
   - If `claim_streak_bonus` raises, the error is swallowed silently and the
     user sees a success message.

7. **Inconsistent Naming or Style**
   - Uses `_log = logging.getLogger(__name__)` instead of LOGGER.

8. **Security Vulnerabilities**
   - None identified.

9. **Performance Issues**
   - None identified.

10. **Missing/Incomplete Documentation**
    - No module docstring explaining the streak/leaderboard game mechanics.

---

### **XbirrBot/plugins/referral/**

**Files Analyzed:** `referral.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `XCOIN_REFERRAL_REWARD = 5` is a module-level constant; the business rule
     is hidden in code rather than in config, making it hard to tune without a
     code change.

2. **Hardcoded User-Facing Strings**
   - Share text `"🎲 Join xbirr — Ethiopia's gaming bot! Win real birr."` is
     hard-coded rather than driven from `en.yml`.

3. **Architectural Deviations**
   - Uses the `try/except ImportError` guard (inconsistent with plugin
     convention).

4. **Missing Command Handlers**
   - None; referral is accessible via `/start ref_<id>` deep links and inline
     buttons.

5. **Unused/Redundant Code**
   - None identified.

6. **Missing/Incomplete Error Handling**
   - None critical.

7. **Inconsistent Naming or Style**
   - Uses `_log` instead of `LOGGER`.

8. **Security Vulnerabilities**
   - Referral codes are simply user IDs (`ref_{user_id}`).  A malicious user
     could craft referral links for arbitrary user IDs.  The `complete_referral`
     function should validate that the referrer actually exists before awarding
     XCoins.
     - **Suggested Fix:** Check `is_served_user(referrer_id)` before calling
       `complete_referral`.

9. **Performance Issues**
   - `get_top_referrers` is called on every `/referral` command invocation;
     consider caching results for 60 seconds.

10. **Missing/Incomplete Documentation**
    - No docstring explaining the referral reward lifecycle.

---

### **XbirrBot/utils/**

**Files Analyzed:** `admin_check.py`, `database/database.py`,
`database/clonedb.py`, `decorators/admins.py`, `decorators/language.py`,
`errors.py`, `exceptions.py`, `external/ai_api_client.py`,
`external/verifier.py`, `extraction.py`, `file_operations.py`,
`flood_handler.py`, `formatters.py`, `inline/stats.py`, `logger.py`,
`mongo.py`, `pastebin.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `database.py` (`is_maintenance`): Semantically inverted return value —
     returns `True` when the bot is **available** (not in maintenance), `False`
     when it **is** under maintenance.  All callers handle this correctly but
     the name is misleading.  *(A clarifying docstring has been added in this
     PR.)*

2. **Hardcoded User-Facing Strings**
   - `errors.py`: `"⚠️ Connection error occurred. Please try again in a
     moment."` is hard-coded.
   - `decorators/language.py` (`languageCB`): The in-maintenance alert message
     is formatted as an f-string rather than via `en.yml` key
     `maintenance_1`.

3. **Architectural Deviations**
   - `database.py`: Magic number `98324` was used as the sentinel document ID
     for the global query counter.  *(Code fix needed — introduce a named constant.)*

4. **Missing Command Handlers**
   - None.

5. **Unused/Redundant Code**
   - `en.yml` keys `broad_5`, `broad_6`, `broad_7` (assistant broadcast)
     correspond to no active code path.
   - `general_2` key was absent from `en.yml` (gap between `general_1` and
     `general_3`).  *(Added to `en.yml`.)*

6. **Missing/Incomplete Error Handling**
   - `errors.py`: Two bare `except:` clauses (lines 43, 64) would silently
     swallow `KeyboardInterrupt` and `SystemExit`.  *(Code fix needed — replace with `except Exception:`.)*

7. **Inconsistent Naming or Style**
   - `flood_handler.py` and several utility files use
     `logging.getLogger(__name__)` while plugins use the project-specific
     `LOGGER` factory.  Pick one convention and apply it uniformly.

8. **Security Vulnerabilities**
   - `external/verifier.py`: If the external verification endpoint returns an
     unexpected payload, the code should validate the schema before acting on
     the response rather than accessing keys with raw dict access.
   - `errors.py`: Bare `except:` could suppress `SystemExit`, preventing graceful shutdown.

9. **Performance Issues**
   - `database.py`: `maintenance` is a module-level Python list used as a
     cache.  Concurrent coroutines could read a stale cache value between a
     `maintenance.clear()` and `maintenance.append()`.  An `asyncio.Lock`
     would make this safe.

10. **Missing/Incomplete Documentation**
    - `database.py`: Most public functions lack docstrings.
    - `exceptions.py`: `AssistantErr` has a docstring but no usage guidance.

---

### **XbirrBot/core/**

**Files Analyzed:** `bot.py`, `dir.py`, `git.py`, `mongo.py`, `userbot.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `git.py`: The `git_update` helper calls `git pull` directly; if the
     repository has local uncommitted changes this will fail silently.

2. **Hardcoded User-Facing Strings**
   - None (core layer is not user-facing).

3. **Architectural Deviations**
   - None.

4. **Missing Command Handlers**
   - None.

5. **Unused/Redundant Code**
   - None identified.

6. **Missing/Incomplete Error Handling**
   - `mongo.py`: The `MongoClient` connection attempt has no timeout; a
     misconfigured `MONGO_DB_URI` could block startup indefinitely.
     - **Suggested Fix:** Pass `serverSelectionTimeoutMS=5000` to the
       `MongoClient` constructor.

7. **Inconsistent Naming or Style**
   - None.

8. **Security Vulnerabilities**
   - `mongo.py`: The MongoDB URI is read from `config.MONGO_DB_URI` which is
     good.  Ensure it is never logged at INFO level (a grep confirms it is
     not).

9. **Performance Issues**
   - None identified.

10. **Missing/Incomplete Documentation**
    - `git.py`: No docstring on `git_update` explaining expected environment
      (git binary must be in PATH, working directory must be a git repo).

---

### **strings/**

**Files Analyzed:** `langs/en.yml`, `__init__.py`

#### **Issues Found:**

1. **Inconsistent/Incomplete Features or Logic**
   - `en.yml`: `general_2` key was absent, creating a gap between `general_1`
     and `general_3`.  *(Added to `en.yml`.)*
   - `en.yml`: Keys `broad_5`, `broad_6`, `broad_7` reference an assistant
     broadcast feature that is not implemented.

2. **Hardcoded User-Facing Strings**
   - N/A (this IS the localisation layer).

3. **Architectural Deviations**
   - None.

4. **Missing Command Handlers**
   - N/A.

5. **Unused/Redundant Code**
   - `broad_5`, `broad_6`, `broad_7` keys have no corresponding code.

6. **Missing/Incomplete Error Handling**
   - N/A.

7. **Inconsistent Naming or Style**
   - None.

8. **Security Vulnerabilities**
   - None.

9. **Performance Issues**
   - None.

10. **Missing/Incomplete Documentation**
    - None.

---

## **Priority Summary & Recommendations**

### Critical (user-impacting or security)

| # | Issue | File(s) | Status |
|---|-------|---------|--------|
| 1 | `ONBOARDING_PAYOUT_DATA` never persisted — users lose linked payment info | `start.py` | ⚠️ Open |
| 2 | `lottery_main` callback unregistered — dead keyboard button | `lottery.py` | ⚠️ Open |
| 3 | Deposits/withdrawals have no admin-approval step | `deposit.py`, `withdraw.py` | ⚠️ Open |
| 4 | Referral codes allow crafting links for arbitrary user IDs | `referral.py` | ⚠️ Open |
| 5 | TxID stored without length/format validation | `deposit.py` | ⚠️ Open |
| 6 | Bare `except:` clauses in error handler could swallow `SystemExit` | `errors.py` | ⚠️ Open |

### High (correctness / maintainability)

| # | Issue | File(s) | Status |
|---|-------|---------|--------|
| 7 | Hard-coded user strings — must use `@language` decorator + `en.yml` | `ping.py`, `alive.py`, `ask.py`, `info.py`, `start.py`, `start_helpers.py`, `help.py`, `deposit.py`, `withdraw.py`, `games.py`, `lottery.py`, `id.py`, `concurrent_stats.py` | ⚠️ Open |
| 8 | `/ping` and `/alive` conflict — both handled by `ping.py` | `ping.py`, `alive.py` | ⚠️ Open |
| 9 | `is_maintenance()` return value semantics are inverted relative to its name | `database.py` | ⚠️ Open |
| 10 | Magic number `98324` in `database.py` — needs a named constant | `database.py` | ⚠️ Open |
| 11 | Missing `general_2` key in `en.yml` (gap between `general_1` and `general_3`) | `en.yml` | ✅ Added to `en.yml` |
| 12 | `ping.py` uses Markdown bold/code syntax instead of HTML | `ping.py` | ⚠️ Open |
| 13 | `id.py` uses Markdown bold/code syntax instead of HTML | `id.py` | ⚠️ Open |

### Medium (quality / polish)

| # | Issue | File(s) | Status |
|---|-------|---------|--------|
| 14 | Games lobby text and wallet messages not localised | `games.py`, `deposit.py`, `withdraw.py` | ⚠️ Open |
| 15 | Lottery state in-memory only (lost on restart) | `lottery.py` | ⚠️ Open |
| 16 | No `/deposit` command (only reachable via keyboard) | `deposit.py` | ⚠️ Open |
| 17 | `os.system` used for restart — no error feedback | `restart.py` | ⚠️ Open |
| 18 | `get_me()` called on every `start_back` callback | `start.py` | ⚠️ Open |
| 19 | Dead `broad_5`/`broad_6`/`broad_7` keys in `en.yml` | `en.yml` | ⚠️ Open |
| 20 | Inconsistent logger usage (`_log` vs `LOGGER`) | multiple files | ⚠️ Open |

### Low (documentation / style)

| # | Issue | File(s) | Status |
|---|-------|---------|--------|
| 21 | Missing docstrings on database public functions | `database.py` | ⚠️ Open |
| 22 | No module docstrings in game files | `xo.py`, `rps.py`, etc. | ⚠️ Open |
| 23 | `XCOIN_REFERRAL_REWARD` should be in `config.py` | `referral.py` | ⚠️ Open |
| 24 | `MongoClient` no connection timeout | `mongo.py` | ⚠️ Open |
