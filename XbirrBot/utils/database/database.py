import asyncio
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Union

from XbirrBot.core.mongo import mongodb

blacklist_chatdb = mongodb.blacklistChat
blockeddb = mongodb.blockedusers
chatsdb = mongodb.chats
deposited_txidsdb = mongodb.deposited_txids
gbansdb = mongodb.gban
langdb = mongodb.language
onoffdb = mongodb.onoffper
queriesdb = mongodb.queries
sudoersdb = mongodb.sudoers
usersdb = mongodb.tgusersdb
withdrawalsdb = mongodb.withdrawals

# In-memory caches
langm = {}
maintenance = []

# Lock protecting the maintenance in-memory cache from concurrent mutations.
_maintenance_lock = asyncio.Lock()

# Sentinel document _id used by the global query counter collection.
QUERY_COUNTER_ID = 98324


# ── Queries (generic counter) ────────────────────────────────────────

async def get_queries() -> int:
    """Return the current value of the global query counter."""
    chat_id = QUERY_COUNTER_ID
    mode = await queriesdb.find_one({"chat_id": chat_id})
    if not mode:
        return 0
    return mode["mode"]


async def set_queries(mode: int):
    """Increment the global query counter by *mode*."""
    chat_id = QUERY_COUNTER_ID
    queries = await queriesdb.find_one({"chat_id": chat_id})
    if queries:
        mode = queries["mode"] + mode
    return await queriesdb.update_one(
        {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
    )


# ── Language ──────────────────────────────────────────────────────────

async def get_lang(chat_id: int) -> str:
    """Return the language code for *chat_id*, defaulting to ``"en"``."""
    mode = langm.get(chat_id)
    if not mode:
        lang = await langdb.find_one({"chat_id": chat_id})
        if not lang:
            langm[chat_id] = "en"
            return "en"
        langm[chat_id] = lang["lang"]
        return lang["lang"]
    return mode


async def set_lang(chat_id: int, lang: str):
    """Persist *lang* as the active language for *chat_id*."""
    langm[chat_id] = lang
    await langdb.update_one({"chat_id": chat_id}, {"$set": {"lang": lang}}, upsert=True)


# ── On / Off toggle ──────────────────────────────────────────────────

async def is_on_off(on_off: int) -> bool:
    """Return True if the flag document for *on_off* exists in the DB."""
    onoff = await onoffdb.find_one({"on_off": on_off})
    if not onoff:
        return False
    return True


async def add_on(on_off: int):
    """Insert the *on_off* flag document if it doesn't exist yet."""
    is_on = await is_on_off(on_off)
    if is_on:
        return
    return await onoffdb.insert_one({"on_off": on_off})


async def add_off(on_off: int):
    """Delete the *on_off* flag document if it exists."""
    is_off = await is_on_off(on_off)
    if not is_off:
        return
    return await onoffdb.delete_one({"on_off": on_off})


# ── Maintenance ───────────────────────────────────────────────────────

async def is_maintenance():
    """Return True when maintenance mode is ON (bot unavailable), False when OFF.

    Uses an in-memory cache (``maintenance`` list) to avoid a DB round-trip on
    every request.  The cache is protected by ``_maintenance_lock`` so that
    concurrent coroutines cannot observe a partially-updated list.
    """
    async with _maintenance_lock:
        if not maintenance:
            get = await onoffdb.find_one({"on_off": 1})
            if not get:
                maintenance.clear()
                maintenance.append(2)
            else:
                maintenance.clear()
                maintenance.append(1)
        return 1 in maintenance


async def maintenance_off():
    """Disable maintenance mode: update the cache then remove the DB flag."""
    async with _maintenance_lock:
        maintenance.clear()
        maintenance.append(2)
    is_off = await is_on_off(1)
    if not is_off:
        return
    return await onoffdb.delete_one({"on_off": 1})


async def maintenance_on():
    """Enable maintenance mode: update the cache then insert the DB flag."""
    async with _maintenance_lock:
        maintenance.clear()
        maintenance.append(1)
    is_on = await is_on_off(1)
    if is_on:
        return
    return await onoffdb.insert_one({"on_off": 1})


# ── Served Users ──────────────────────────────────────────────────────

async def is_served_user(user_id: int) -> bool:
    """Return True if *user_id* has previously used the bot."""
    user = await usersdb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def get_served_users() -> list:
    """Return all user documents that have used the bot."""
    users_list = []
    async for user in usersdb.find({"user_id": {"$gt": 0}}):
        users_list.append(user)
    return users_list


async def add_served_user(user_id: int):
    """Insert *user_id* into the served-users collection (no-op if already present)."""
    is_served = await is_served_user(user_id)
    if is_served:
        return
    return await usersdb.insert_one({"user_id": user_id})


# ── Profile ────────────────────────────────────────────────────────────

DEFAULT_BADGES = [
    {"name": "🥇 First Win", "description": "Won your first game"},
    {"name": "🎟 Lottery Rookie", "description": "First lottery ticket"},
    {"name": "🔥 7-Day Warrior", "description": "7-day streak"},
]


def _default_profile(user_id: int) -> dict:
    return {
        "user_id": user_id,
        "first_name": "",
        "last_name": "",
        "telebirr": "",
        "cbe": "",
        "etb_balance": 0,
        "xcoin_balance": 0,
        "games_played": 0,
        "wins": 0,
        "losses": 0,
        "draws": 0,
        "total_etb_won": 0,
        "total_etb_spent": 0,
        "lottery_tickets_bought": 0,
        "lottery_wins": 0,
        "xcoins_earned": 0,
        "streak_days": 0,
        "badges_total": 10,
        "badges": [],
        "transactions": [],
    }


async def _ensure_user_profile(user_id: int) -> dict:
    profile = await usersdb.find_one({"user_id": user_id})
    if profile:
        return profile
    default_profile = _default_profile(user_id)
    await usersdb.insert_one(default_profile)
    return default_profile


async def get_user_profile(user_id: int) -> dict:
    """Return a fully-populated profile dict for *user_id*, creating defaults as needed."""
    profile = await _ensure_user_profile(user_id)
    merged = _default_profile(user_id)
    merged.update(profile)
    if not isinstance(merged.get("badges"), list):
        merged["badges"] = []
    if not isinstance(merged.get("transactions"), list):
        merged["transactions"] = []
    return merged


async def update_user_identity(user_id: int, first_name: str, last_name: str = ""):
    """Persist the Telegram display name for *user_id*."""
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {"first_name": first_name or "", "last_name": last_name or ""}},
        upsert=True,
    )


async def update_user_payment_method(user_id: int, method: str, value: str):
    """Save a payment method (``'telebirr'`` or ``'cbe'``) for *user_id*."""
    if method not in {"telebirr", "cbe"}:
        raise ValueError("Unsupported payment method")
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {method: value.strip()}},
        upsert=True,
    )


async def get_user_transactions(user_id: int, limit: int = 10) -> list:
    """Return the most recent *limit* transaction entries for *user_id*."""
    profile = await get_user_profile(user_id)
    transactions = profile.get("transactions", [])
    return transactions[: max(0, limit)]


async def add_user_transaction(
    user_id: int,
    action: str,
    amount: float,
    currency: str = "ETB",
    status: str = "completed",
):
    """Prepend a transaction entry to *user_id*'s transaction history."""
    entry = {
        "action": action,
        "amount": amount,
        "currency": currency,
        "status": status,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    await usersdb.update_one(
        {"user_id": user_id},
        {"$push": {"transactions": {"$each": [entry], "$position": 0}}},
        upsert=True,
    )
    return entry


# ── Deposit TxID deduplication ────────────────────────────────────────

async def is_txid_used(txid: str) -> bool:
    """Return True if *txid* has already been used for a deposit (deduplication)."""
    doc = await deposited_txidsdb.find_one({"txid": txid.strip().upper()})
    return doc is not None


async def mark_txid_used(txid: str, user_id: int):
    """Record *txid* as used by *user_id* to prevent replay deposits."""
    await deposited_txidsdb.update_one(
        {"txid": txid.strip().upper()},
        {
            "$setOnInsert": {
                "txid": txid.strip().upper(),
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        },
        upsert=True,
    )


async def adjust_user_balances(
    user_id: int, etb_delta: float = 0, xcoin_delta: float = 0
) -> dict:
    """Atomically adjust ETB and/or XCoin balances for *user_id*.

    Raises ``ValueError`` if either balance would go negative.
    Returns the updated profile dict.
    """
    profile = await get_user_profile(user_id)
    new_etb_balance = round(float(profile.get("etb_balance", 0)) + float(etb_delta), 2)
    new_xcoin_balance = round(
        float(profile.get("xcoin_balance", 0)) + float(xcoin_delta), 2
    )
    if new_etb_balance < 0:
        raise ValueError("Insufficient ETB balance")
    if new_xcoin_balance < 0:
        raise ValueError("Insufficient XCoin balance")
    update_ops: dict = {"$set": {"etb_balance": new_etb_balance, "xcoin_balance": new_xcoin_balance}}
    if xcoin_delta > 0:
        update_ops["$inc"] = {"xcoins_earned": float(xcoin_delta)}
    await usersdb.update_one({"user_id": user_id}, update_ops, upsert=True)
    profile["etb_balance"] = new_etb_balance
    profile["xcoin_balance"] = new_xcoin_balance
    return profile


async def add_withdraw_request(
    user_id: int,
    amount: float,
    method: str,
    account_value: str,
) -> dict:
    """Create a pending withdrawal request and return the request document."""
    reference = f"WD-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{user_id}"
    request = {
        "reference": reference,
        "user_id": user_id,
        "amount": float(amount),
        "method": method,
        "account_value": (account_value or "").strip(),
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "processed_at": None,
        "processed_by": None,
    }
    await withdrawalsdb.insert_one(request)
    return request


async def approve_withdraw_request(
    reference: str, admin_id: int, approved: bool = True
) -> Union[Dict, None]:
    """Approve or reject a pending withdrawal by *reference*.

    Returns the updated request document, or ``None`` if not found.
    """
    status = "approved" if approved else "rejected"
    processed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result = await withdrawalsdb.update_one(
        {"reference": reference, "status": "pending"},
        {
            "$set": {
                "status": status,
                "processed_by": admin_id,
                "processed_at": processed_at,
            }
        },
    )
    if not getattr(result, "matched_count", 0):
        return None
    return await withdrawalsdb.find_one({"reference": reference})


# ── Served Chats ──────────────────────────────────────────────────────

async def get_served_chats() -> list:
    """Return all group/channel chat documents that have used the bot."""
    chats_list = []
    async for chat in chatsdb.find({"chat_id": {"$lt": 0}}):
        chats_list.append(chat)
    return chats_list


async def is_served_chat(chat_id: int) -> bool:
    """Return True if *chat_id* has previously used the bot."""
    chat = await chatsdb.find_one({"chat_id": chat_id})
    if not chat:
        return False
    return True


async def add_served_chat(chat_id: int):
    """Add *chat_id* to the served-chats collection (no-op if already present)."""
    is_served = await is_served_chat(chat_id)
    if is_served:
        return
    return await chatsdb.insert_one({"chat_id": chat_id})


async def delete_served_chat(chat_id: int):
    """Remove *chat_id* from the served-chats collection."""
    await chatsdb.delete_one({"chat_id": chat_id})


# ── Blacklist ─────────────────────────────────────────────────────────

async def blacklisted_chats() -> list:
    """Return a list of all blacklisted chat IDs."""
    chats_list = []
    async for chat in blacklist_chatdb.find({"chat_id": {"$lt": 0}}):
        chats_list.append(chat["chat_id"])
    return chats_list


async def blacklist_chat(chat_id: int) -> bool:
    """Blacklist *chat_id*.  Returns True if newly added, False if already present."""
    if not await blacklist_chatdb.find_one({"chat_id": chat_id}):
        await blacklist_chatdb.insert_one({"chat_id": chat_id})
        return True
    return False


async def whitelist_chat(chat_id: int) -> bool:
    """Remove *chat_id* from the blacklist.  Returns True if removed, False if not found."""
    if await blacklist_chatdb.find_one({"chat_id": chat_id}):
        await blacklist_chatdb.delete_one({"chat_id": chat_id})
        return True
    return False


# ── GBan ──────────────────────────────────────────────────────────────

async def get_gbanned() -> list:
    """Return a list of all globally banned user IDs."""
    results = []
    async for user in gbansdb.find({"user_id": {"$gt": 0}}):
        user_id = user["user_id"]
        results.append(user_id)
    return results


async def is_gbanned_user(user_id: int) -> bool:
    """Return True if *user_id* is globally banned."""
    user = await gbansdb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def add_gban_user(user_id: int):
    """Globally ban *user_id* (no-op if already banned)."""
    is_gbanned = await is_gbanned_user(user_id)
    if is_gbanned:
        return
    return await gbansdb.insert_one({"user_id": user_id})


async def remove_gban_user(user_id: int):
    """Remove the global ban on *user_id* (no-op if not banned)."""
    is_gbanned = await is_gbanned_user(user_id)
    if not is_gbanned:
        return
    return await gbansdb.delete_one({"user_id": user_id})


# ── Sudo ──────────────────────────────────────────────────────────────

async def get_sudoers() -> list:
    """Return the list of sudo user IDs."""
    sudoers = await sudoersdb.find_one({"sudo": "sudo"})
    if not sudoers:
        return []
    return sudoers["sudoers"]


async def add_sudo(user_id: int) -> bool:
    """Add *user_id* to the sudo list.  Returns True on success."""
    sudoers = await get_sudoers()
    sudoers.append(user_id)
    await sudoersdb.update_one(
        {"sudo": "sudo"}, {"$set": {"sudoers": sudoers}}, upsert=True
    )
    return True


async def remove_sudo(user_id: int) -> bool:
    """Remove *user_id* from the sudo list.  Returns True on success."""
    sudoers = await get_sudoers()
    sudoers.remove(user_id)
    await sudoersdb.update_one(
        {"sudo": "sudo"}, {"$set": {"sudoers": sudoers}}, upsert=True
    )
    return True


# ── Banned Users ──────────────────────────────────────────────────────

async def get_banned_users() -> list:
    """Return a list of all locally banned user IDs."""
    results = []
    async for user in blockeddb.find({"user_id": {"$gt": 0}}):
        user_id = user["user_id"]
        results.append(user_id)
    return results


async def is_banned_user(user_id: int) -> bool:
    """Return True if *user_id* is locally banned from using the bot."""
    user = await blockeddb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def add_banned_user(user_id: int):
    """Locally ban *user_id* (no-op if already banned)."""
    is_gbanned = await is_banned_user(user_id)
    if is_gbanned:
        return
    return await blockeddb.insert_one({"user_id": user_id})


async def remove_banned_user(user_id: int):
    is_gbanned = await is_banned_user(user_id)
    if not is_gbanned:
        return
    return await blockeddb.delete_one({"user_id": user_id})


# ── Referrals ─────────────────────────────────────────────────────────

referralsdb = mongodb.referrals
XCOIN_REFERRAL_REWARD = 5


REFERRAL_LIST_PER_PAGE = 10


async def record_referral(
    referred_user_id: int,
    referrer_user_id: int,
    display_name: str = None,
    is_served_fn=None,
) -> dict:
    """Record a pending referral.

    Args:
        referred_user_id:  Telegram user ID of the person who clicked the referral link.
        referrer_user_id:  Telegram user ID of the person who shared the link.
        display_name:      Optional Telegram display name of the referred user
                           (first_name + last_name). Stored for the referral list UI.
                           May be None when the name is not available.
        is_served_fn:      Optional callable ``async (user_id) -> bool`` used to check
                           whether a user already has an account.  Defaults to
                           ``is_served_user`` (injected for testing).

    Returns status:
      'recorded'       – referral successfully recorded (new user, first referral).
      'self_referral'  – referred and referrer are the same user.
      'existing_user'  – user was already using the bot; referral not eligible.
      'duplicate'      – user was already referred by someone; cannot be referred again.
    """
    if is_served_fn is None:
        is_served_fn = is_served_user

    if referred_user_id == referrer_user_id:
        return {"status": "self_referral"}

    # Only brand-new users are eligible for referral reward
    if await is_served_fn(referred_user_id):
        return {"status": "existing_user"}

    # Prevent a user from being referred more than once
    existing = await referralsdb.find_one({"referred_user_id": referred_user_id})
    if existing:
        return {"status": "duplicate"}

    await referralsdb.insert_one({
        "referred_user_id": referred_user_id,
        "referrer_user_id": referrer_user_id,
        "display_name": display_name,
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "completed_at": None,
    })
    return {"status": "recorded"}


async def get_referral_info(referred_user_id: int) -> Union[Dict, None]:
    """Return the referral document for a referred user, or None."""
    return await referralsdb.find_one({"referred_user_id": referred_user_id})


async def complete_referral(
    referred_user_id: int,
    adjust_balance_fn=None,
    add_transaction_fn=None,
) -> dict:
    """Complete a referral: credit +5 XCoins to both sides."""
    if adjust_balance_fn is None:
        adjust_balance_fn = adjust_user_balances
    if add_transaction_fn is None:
        add_transaction_fn = add_user_transaction

    doc = await referralsdb.find_one({"referred_user_id": referred_user_id})
    if not doc:
        return {"status": "not_found"}
    if doc.get("status") == "completed":
        return {"status": "already_completed"}

    referrer_id = doc["referrer_user_id"]
    await referralsdb.update_one(
        {"referred_user_id": referred_user_id},
        {"$set": {"status": "completed", "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}},
    )
    await adjust_balance_fn(referrer_id, xcoin_delta=XCOIN_REFERRAL_REWARD)
    await adjust_balance_fn(referred_user_id, xcoin_delta=XCOIN_REFERRAL_REWARD)
    await add_transaction_fn(referrer_id, "Referral reward", XCOIN_REFERRAL_REWARD, "XCoin", "completed")
    await add_transaction_fn(referred_user_id, "Referral welcome bonus", XCOIN_REFERRAL_REWARD, "XCoin", "completed")
    return {"status": "success", "referrer_id": referrer_id, "referred_id": referred_user_id}


async def get_referral_stats(user_id: int) -> dict:
    """Return referral stats for a referrer: total, successful, pending counts."""
    total = await referralsdb.count_documents({"referrer_user_id": user_id})
    successful = await referralsdb.count_documents({"referrer_user_id": user_id, "status": "completed"})
    pending = total - successful
    return {"total": total, "successful": successful, "pending": pending}


async def get_top_referrers(limit: int = 10) -> List[dict]:
    """Return top referrers by successful referral count."""
    pipeline = [
        {"$match": {"status": "completed"}},
        {"$group": {"_id": "$referrer_user_id", "successful_count": {"$sum": 1}}},
        {"$sort": {"successful_count": -1}},
        {"$limit": limit},
    ]
    results = []
    async for doc in referralsdb.aggregate(pipeline):
        results.append({"user_id": doc["_id"], "successful_count": doc["successful_count"]})
    return results


async def get_referral_list_page(
    user_id: int,
    page: int = 0,
    per_page: int = REFERRAL_LIST_PER_PAGE,
) -> dict:
    """Return a paginated page of referrals for a referrer.

    Returns a dict with keys:
      referrals   – list of referral documents for the requested page.
      total       – total number of referrals for this referrer.
      page        – normalised (clamped) page index actually used.
      total_pages – total number of pages (always ≥ 1).
      per_page    – page size used.
    """
    total = await referralsdb.count_documents({"referrer_user_id": user_id})
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    skip = page * per_page
    results = []
    async for doc in (
        referralsdb.find({"referrer_user_id": user_id})
        .sort("created_at", -1)
        .skip(skip)
        .limit(per_page)
    ):
        results.append(doc)
    return {
        "referrals": results,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
    }


# ── Streaks ───────────────────────────────────────────────────────────

STREAK_TIER_1_REWARD = 1   # days 1-3
STREAK_TIER_2_REWARD = 3   # days 4-6
STREAK_TIER_3_REWARD = 5   # day 7+


def _streak_xcoin_reward(streak_days: int) -> int:
    if streak_days >= 7:
        return STREAK_TIER_3_REWARD
    if streak_days >= 4:
        return STREAK_TIER_2_REWARD
    return STREAK_TIER_1_REWARD


async def get_streak_info(user_id: int) -> dict:
    """Return streak info for a user."""
    profile = await usersdb.find_one({"user_id": user_id}) or {}
    streak_days = int(profile.get("streak_days", 0))
    best_streak = int(profile.get("best_streak", streak_days))
    last_active_date = profile.get("last_active_date")
    claimed_today_date = profile.get("claimed_today_date")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    claimed_today = claimed_today_date == today
    return {
        "streak_days": streak_days,
        "best_streak": best_streak,
        "last_active_date": last_active_date,
        "claimed_today": claimed_today,
    }


async def update_streak_activity(user_id: int) -> dict:
    """Record user activity and update streak. Returns updated streak_info."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    profile = await usersdb.find_one({"user_id": user_id}) or {}
    last_active_date = profile.get("last_active_date")
    streak_days = int(profile.get("streak_days", 0))
    best_streak = int(profile.get("best_streak", 0))

    if last_active_date == today:
        return await get_streak_info(user_id)

    yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).strftime("%Y-%m-%d")
    if last_active_date == yesterday:
        streak_days += 1
    else:
        streak_days = 1

    if streak_days > best_streak:
        best_streak = streak_days

    await usersdb.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "streak_days": streak_days,
                "best_streak": best_streak,
                "last_active_date": today,
            }
        },
        upsert=True,
    )
    claimed_today_date = profile.get("claimed_today_date")
    claimed_today = claimed_today_date == today
    return {
        "streak_days": streak_days,
        "best_streak": best_streak,
        "last_active_date": today,
        "claimed_today": claimed_today,
    }


async def claim_streak_bonus(
    user_id: int,
    adjust_balance_fn=None,
    add_transaction_fn=None,
) -> dict:
    """Claim the daily streak bonus. Returns status 'claimed' or 'already_claimed'."""
    if adjust_balance_fn is None:
        adjust_balance_fn = adjust_user_balances
    if add_transaction_fn is None:
        add_transaction_fn = add_user_transaction

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    profile = await usersdb.find_one({"user_id": user_id}) or {}
    streak_days = int(profile.get("streak_days", 0))
    claimed_today_date = profile.get("claimed_today_date")

    if claimed_today_date == today:
        return {"status": "already_claimed"}

    xcoin_reward = _streak_xcoin_reward(streak_days)
    # Free ticket only when user actually played a game today (not just opened the bot)
    if streak_days >= 7 and streak_days % 7 == 0:
        last_played_date = profile.get("last_played_date")
        free_ticket = last_played_date == today
    else:
        free_ticket = False

    update_fields: dict = {"claimed_today_date": today}
    if free_ticket:
        await usersdb.update_one(
            {"user_id": user_id},
            {"$inc": {"free_tickets": 1}, "$set": update_fields},
            upsert=True,
        )
    else:
        await usersdb.update_one(
            {"user_id": user_id},
            {"$set": update_fields},
            upsert=True,
        )

    await adjust_balance_fn(user_id, xcoin_delta=xcoin_reward)
    await add_transaction_fn(user_id, f"Streak Day {streak_days} bonus", xcoin_reward, "XCoin", "completed")
    return {
        "status": "claimed",
        "xcoin_reward": xcoin_reward,
        "streak_days": streak_days,
        "free_ticket": free_ticket,
    }


# ── Leaderboard ───────────────────────────────────────────────────────

async def get_weekly_leaderboard(limit: int = 10) -> List[dict]:
    """Return top users by weekly ETB won + games played, including W/L/D."""
    results = []
    cursor = usersdb.find(
        {"user_id": {"$gt": 0}},
        {"user_id": 1, "first_name": 1, "last_name": 1, "weekly_etb_won": 1,
         "weekly_games_played": 1, "weekly_wins": 1, "weekly_losses": 1, "weekly_draws": 1},
    ).sort([("weekly_etb_won", -1), ("weekly_games_played", -1)]).limit(limit)
    async for doc in cursor:
        first = doc.get("first_name") or ""
        last = doc.get("last_name") or ""
        display_name = (first + " " + last).strip() or f"User {doc['user_id']}"
        results.append({
            "user_id": doc["user_id"],
            "display_name": display_name,
            "weekly_etb_won": float(doc.get("weekly_etb_won", 0)),
            "weekly_games_played": int(doc.get("weekly_games_played", 0)),
            "weekly_wins": int(doc.get("weekly_wins", 0)),
            "weekly_losses": int(doc.get("weekly_losses", 0)),
            "weekly_draws": int(doc.get("weekly_draws", 0)),
        })
    return results


async def get_weekly_leaderboard_by_activity(limit: int = 5) -> List[dict]:
    """Return top users sorted by weekly games played (Most Active section)."""
    results = []
    cursor = usersdb.find(
        {"user_id": {"$gt": 0}, "weekly_games_played": {"$gt": 0}},
        {"user_id": 1, "first_name": 1, "last_name": 1, "weekly_games_played": 1,
         "weekly_wins": 1, "weekly_losses": 1, "weekly_draws": 1},
    ).sort("weekly_games_played", -1).limit(limit)
    async for doc in cursor:
        first = doc.get("first_name") or ""
        last = doc.get("last_name") or ""
        display_name = (first + " " + last).strip() or f"User {doc['user_id']}"
        results.append({
            "user_id": doc["user_id"],
            "display_name": display_name,
            "weekly_games_played": int(doc.get("weekly_games_played", 0)),
            "weekly_wins": int(doc.get("weekly_wins", 0)),
            "weekly_losses": int(doc.get("weekly_losses", 0)),
            "weekly_draws": int(doc.get("weekly_draws", 0)),
        })
    return results


async def get_monthly_leaderboard(limit: int = 10) -> List[dict]:
    """Return top users by monthly ETB wagered volume, including W/L."""
    results = []
    cursor = usersdb.find(
        {"user_id": {"$gt": 0}},
        {"user_id": 1, "first_name": 1, "last_name": 1, "monthly_etb_volume": 1,
         "monthly_wins": 1, "monthly_losses": 1},
    ).sort("monthly_etb_volume", -1).limit(limit)
    async for doc in cursor:
        first = doc.get("first_name") or ""
        last = doc.get("last_name") or ""
        display_name = (first + " " + last).strip() or f"User {doc['user_id']}"
        results.append({
            "user_id": doc["user_id"],
            "display_name": display_name,
            "monthly_etb_volume": float(doc.get("monthly_etb_volume", 0)),
            "monthly_wins": int(doc.get("monthly_wins", 0)),
            "monthly_losses": int(doc.get("monthly_losses", 0)),
        })
    return results


async def reset_weekly_stats() -> int:
    """Reset weekly ETB won, games played, and W/L/D for all users. Returns modified count."""
    result = await usersdb.update_many(
        {},
        {"$set": {"weekly_etb_won": 0, "weekly_games_played": 0,
                  "weekly_wins": 0, "weekly_losses": 0, "weekly_draws": 0}},
    )
    return getattr(result, "modified_count", 0)


async def reset_monthly_stats() -> int:
    """Reset monthly ETB volume and W/L for all users. Returns modified count."""
    result = await usersdb.update_many(
        {},
        {"$set": {"monthly_etb_volume": 0, "monthly_wins": 0, "monthly_losses": 0}},
    )
    return getattr(result, "modified_count", 0)


async def add_weekly_activity(
    user_id: int,
    etb_won: float = 0,
    games_played: int = 0,
    etb_volume: float = None,
    wins: int = 0,
    losses: int = 0,
    draws: int = 0,
    etb_spent: float = 0.0,
):
    """Increment weekly, monthly, and lifetime activity stats for a user.

    etb_won: ETB won this game (prize for win; 0 for loss/draw).
    etb_volume: ETB wagered (monthly ranking). Defaults to etb_won when omitted.
    wins/losses/draws: outcome counter (pass exactly 1 per call).
    etb_spent: ETB entry fee paid (0 when XCoin was used).
    """
    if etb_volume is None:
        etb_volume = etb_won

    inc: dict = {
        "weekly_etb_won": float(etb_won),
        "weekly_games_played": int(games_played),
        "monthly_etb_volume": float(etb_volume),
        # lifetime
        "games_played": int(games_played),
    }
    if etb_won > 0:
        inc["total_etb_won"] = float(etb_won)
    if etb_spent > 0:
        inc["total_etb_spent"] = float(etb_spent)
    if wins > 0:
        inc["wins"] = wins
        inc["weekly_wins"] = wins
        inc["monthly_wins"] = wins
    if losses > 0:
        inc["losses"] = losses
        inc["weekly_losses"] = losses
        inc["monthly_losses"] = losses
    if draws > 0:
        inc["draws"] = draws
        inc["weekly_draws"] = draws

    await usersdb.update_one({"user_id": user_id}, {"$inc": inc}, upsert=True)


async def record_game_played(user_id: int) -> None:
    """Record that the user actually played a game today (required for Day-7 free ticket)."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {"last_played_date": today}},
        upsert=True,
    )


async def record_lottery_ticket_purchase(user_id: int, etb_spent: float = 0.0) -> None:
    """Increment lottery_tickets_bought and total_etb_spent for a user."""
    inc: dict = {"lottery_tickets_bought": 1}
    if etb_spent > 0:
        inc["total_etb_spent"] = float(etb_spent)
    await usersdb.update_one({"user_id": user_id}, {"$inc": inc}, upsert=True)


async def record_lottery_win(user_id: int) -> None:
    """Increment lottery_wins for a user."""
    await usersdb.update_one(
        {"user_id": user_id},
        {"$inc": {"lottery_wins": 1}},
        upsert=True,
    )


async def get_user_rank_weekly(user_id: int) -> int:
    """Return the 1-based weekly rank of a user.

    Mirrors the leaderboard sort: weekly_etb_won desc, then weekly_games_played desc.
    """
    profile = await usersdb.find_one({"user_id": user_id}) or {}
    user_etb_won = float(profile.get("weekly_etb_won", 0))
    user_games = int(profile.get("weekly_games_played", 0))
    rank = await usersdb.count_documents({
        "$or": [
            {"weekly_etb_won": {"$gt": user_etb_won}},
            {
                "weekly_etb_won": user_etb_won,
                "weekly_games_played": {"$gt": user_games},
            },
        ]
    })
    return rank + 1
