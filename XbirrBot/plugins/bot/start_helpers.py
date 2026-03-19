import re
import time as _time


TELEBIRR_PATTERN = re.compile(r"^(?:09\d{8}|\+2519\d{8})$")
CBE_PATTERN = re.compile(r"^\d{13}$")

# ── Bot-username cache ───────────────────────────────────────────────────────
# Refreshed at most once per hour so the bot picks up username changes without
# hammering the Telegram API on every start_back navigation.
_BOT_USERNAME_CACHE: dict = {"username": None, "fetched_at": 0.0}
_BOT_USERNAME_TTL_SECS: int = 3600


async def get_cached_bot_username(client) -> str:
    """Return the bot's current username, using a 1-hour in-memory cache."""
    now = _time.time()
    cached = _BOT_USERNAME_CACHE["username"]
    if not cached or now - _BOT_USERNAME_CACHE["fetched_at"] > _BOT_USERNAME_TTL_SECS:
        me = await client.get_me()
        _BOT_USERNAME_CACHE["username"] = me.username
        _BOT_USERNAME_CACHE["fetched_at"] = now
    return _BOT_USERNAME_CACHE["username"]


def is_valid_telebirr_number(number: str) -> bool:
    cleaned = number.replace(" ", "")
    return bool(TELEBIRR_PATTERN.fullmatch(cleaned))


def is_valid_cbe_account_number(account_number: str) -> bool:
    cleaned = account_number.replace(" ", "")
    return bool(CBE_PATTERN.fullmatch(cleaned))


def build_start_text(_, *, is_new_user: bool, user_name: str, bot_mention: str) -> str:
    """Return the welcome message, sourcing all text from the ``_`` i18n dict."""
    if is_new_user:
        return _["start_new"]
    return _["start_return"].format(user_name, bot_mention)

