"""Central registry for all in-memory flow-state dicts.

Keeping every short-lived state in one place:
- Eliminates cross-plugin circular imports (start.py no longer needs to reach
  into profile.py or wallet/state.py at runtime).
- Provides a single source-of-truth for future cleanup strategies (e.g. TTL
  sweepers or persistence).

Each consumer simply does:
    from XbirrBot.plugins.state_registry import SOME_FLOW_STATE

and mutates the shared dict directly (same dict object, no copy).
"""

# ── Onboarding (start.py) ───────────────────────────────────────────────────
# Tracks the step a user is on during the first-run payout-setup wizard.
# Schema: {user_id: {"method": "telebirr"|"cbe", "updated_at": float}}
ONBOARDING_PAYOUT_STATE: dict = {}

# How long (seconds) before an abandoned onboarding session is swept.
ONBOARDING_STATE_TTL_SECONDS: int = 3600

# ── Profile editing (profile.py) ───────────────────────────────────────────
# Tracks which payment method a user is currently editing in /profile.
# Schema: {user_id: "telebirr"|"cbe"}
PROFILE_EDIT_STATE: dict = {}

# ── Wallet flows (wallet/*.py) ─────────────────────────────────────────────
# Tracks active deposit / withdrawal / exchange input steps.
# Schema varies by flow; consumers write and read their own sub-keys.
WALLET_FLOW_STATE: dict = {}
