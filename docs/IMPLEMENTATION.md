# XbirrBot — Implementation Documentation

This document is the top-level index for the XbirrBot implementation documentation.
All documentation is written in **framework-agnostic terms** — no library-specific APIs are
described. The goal is to fully capture the structure, logic, and flow of every subsystem so
that a developer can replicate the bot using any stack (e.g. **aiogram + FastAPI + Motor**).

---

## Documentation Index

| # | File | What it covers |
|---|------|----------------|
| 1 | [Architecture Overview](IMPLEMENTATION/01_architecture_overview.md) | Project structure, entry point, startup sequence, plugin discovery, bot vs userbot, MongoDB init, logging, event lifecycle |
| 2 | [Financial Management](IMPLEMENTATION/02_financial_management.md) | Bank account linking, deposit flow, withdrawal flow, balance queries, XCoin↔ETB exchange, admin payout, all wallet state machines |
| 3 | [Lottery Game](IMPLEMENTATION/03_games_lottery.md) | Ticket purchase (ETB & XCoin), free Day-7 ticket, draw mechanics, payout, scheduler integration, EAT time display |
| 4 | [Other Games](IMPLEMENTATION/04_games_other.md) | Rock-Paper-Scissors, Tic-Tac-Toe (XO), Number Guess, shared game patterns (matchmaking, bet validation, payout, leaderboard hook) |
| 5 | [Leaderboard & Streaks](IMPLEMENTATION/05_leaderboard_streaks.md) | Hub navigation, weekly/monthly boards, streak tracking, Day-7 bonus claim, `@leaderboard` decorator ordering |
| 6 | [Referral System](IMPLEMENTATION/06_referral_system.md) | Deep-link format, 4-step validation, record/complete lifecycle, deposit completion trigger, notifications to both parties |
| 7 | [Database Layer](IMPLEMENTATION/07_database_layer.md) | MongoDB collections & schemas, all exported functions by domain, transaction patterns, query patterns, known quirks |
| 8 | [Decorators & Middleware](IMPLEMENTATION/08_decorators_middleware.md) | `@language`, `@languageCB`, `@LanguageStart`, `@leaderboard`, admin/auth decorators, flood handler, rate limiters, stacking order |
| 9 | [State Management](IMPLEMENTATION/09_state_management.md) | `state_registry.py` pattern, `WALLET_FLOW_STATE`, `ONBOARDING_PAYOUT_STATE`, `PROFILE_EDIT_STATE`, lifecycle, limitations |
| 10 | [Utilities](IMPLEMENTATION/10_utilities.md) | Formatters, extraction helpers, error handling, file operations, pastebin, logger, concurrency wrapper, external services, inline keyboards |
| 11 | [Bot / Misc / Sudo / Tools](IMPLEMENTATION/11_bot_misc_sudo.md) | `/start`, `/help`, `/profile`, onboarding flow, admin commands (maintenance, broadcast, ban, stats), tools commands |

---

## Global Conventions

The following rules apply across **all** subsystems:

### Language & Strings
- Every user-facing handler uses a language decorator (`@language`, `@languageCB`, or `@LanguageStart`).
- These decorators inject `_` (a `dict` loaded from `strings/langs/en.yml`) as the last argument.
- All user-facing text is read from `_["key"]` or `_.get("key", fallback)`. **Hardcoded strings are never used in handlers.**

### Time Display
- All bot datetime and time values shown to users are formatted as **12-hour AM/PM EAT**
  (e.g. `"6:00 PM EAT"`, `"9:20 PM EAT"`). UTC or 24-hour strings are never shown.

### Decorator Stacking Order
When multiple decorators are applied to a handler, the order (outermost first) is:

```
@leaderboard       ← outermost (runs first on entry, last on exit)
@languageCB        ← injects _
@handler_register  ← framework registration (e.g. router.callback_query)
async def handler(client, event, _): ...
```

### State Management
- All in-memory flow-state dictionaries are centralised in `XbirrBot/plugins/state_registry.py`.
- State is keyed by `user_id`. It is set at flow start, read at each step, and deleted on completion.
- State is lost on process restart (no persistence layer for flow state).

### Database
- All database access goes through `XbirrBot/utils/database/database.py`, which is star-exported (`from .database import *`).
- No plugin imports directly from Motor/PyMongo; all DB calls are through the service-function API.

---

## Directory Quick-Reference

```
xbirrbot/
├── main.py                          # OS-level entry point (subprocess supervisor)
├── config.py                        # Environment/configuration loading
├── XbirrBot/
│   ├── __init__.py / __main__.py    # Package entry: init(), run()
│   ├── core/                        # Low-level: bot client, userbot, MongoDB, dir scan
│   ├── plugins/                     # All feature plugins (auto-discovered)
│   │   ├── bot/                     # /start, /help, /profile, onboarding
│   │   ├── games/                   # All game implementations
│   │   ├── leaderboard/             # Leaderboard hub + streak bonus
│   │   ├── misc/                    # Broadcast, /info
│   │   ├── referral/                # Referral deep-link handler
│   │   ├── sudo/                    # Admin/sudo commands
│   │   ├── tools/                   # Utility commands
│   │   ├── wallet/                  # Financial management (deposit, withdraw, balance)
│   │   └── state_registry.py        # Centralised in-memory flow state
│   └── utils/
│       ├── database/                # All database access functions
│       ├── decorators/              # language, leaderboard, admin decorators
│       ├── external/                # External service clients
│       ├── inline/                  # Inline keyboard builders
│       ├── formatters.py            # Number, time, size formatters
│       ├── extraction.py            # User/reason extraction helpers
│       ├── errors.py                # Error capture decorator
│       ├── flood_handler.py         # FloodWait retry wrapper
│       ├── rate_limiter.py          # Sliding-window per-user/chat limiter
│       └── telegram_rate_limiter.py # Global token-bucket API rate limiter
├── strings/langs/en.yml             # All user-facing strings
└── tests/                           # Pytest test suite
```

---

*Generated by automated codebase analysis. See individual files in `docs/IMPLEMENTATION/` for full detail on each subsystem.*
