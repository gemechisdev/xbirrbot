from datetime import datetime, timezone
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


# ── Queries (generic counter) ────────────────────────────────────────

async def get_queries() -> int:
    chat_id = 98324
    mode = await queriesdb.find_one({"chat_id": chat_id})
    if not mode:
        return 0
    return mode["mode"]


async def set_queries(mode: int):
    chat_id = 98324
    queries = await queriesdb.find_one({"chat_id": chat_id})
    if queries:
        mode = queries["mode"] + mode
    return await queriesdb.update_one(
        {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
    )


# ── Language ──────────────────────────────────────────────────────────

async def get_lang(chat_id: int) -> str:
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
    langm[chat_id] = lang
    await langdb.update_one({"chat_id": chat_id}, {"$set": {"lang": lang}}, upsert=True)


# ── On / Off toggle ──────────────────────────────────────────────────

async def is_on_off(on_off: int) -> bool:
    onoff = await onoffdb.find_one({"on_off": on_off})
    if not onoff:
        return False
    return True


async def add_on(on_off: int):
    is_on = await is_on_off(on_off)
    if is_on:
        return
    return await onoffdb.insert_one({"on_off": on_off})


async def add_off(on_off: int):
    is_off = await is_on_off(on_off)
    if not is_off:
        return
    return await onoffdb.delete_one({"on_off": on_off})


# ── Maintenance ───────────────────────────────────────────────────────

async def is_maintenance():
    if not maintenance:
        get = await onoffdb.find_one({"on_off": 1})
        if not get:
            maintenance.clear()
            maintenance.append(2)
            return True
        else:
            maintenance.clear()
            maintenance.append(1)
            return False
    else:
        if 1 in maintenance:
            return False
        else:
            return True


async def maintenance_off():
    maintenance.clear()
    maintenance.append(2)
    is_off = await is_on_off(1)
    if not is_off:
        return
    return await onoffdb.delete_one({"on_off": 1})


async def maintenance_on():
    maintenance.clear()
    maintenance.append(1)
    is_on = await is_on_off(1)
    if is_on:
        return
    return await onoffdb.insert_one({"on_off": 1})


# ── Served Users ──────────────────────────────────────────────────────

async def is_served_user(user_id: int) -> bool:
    user = await usersdb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def get_served_users() -> list:
    users_list = []
    async for user in usersdb.find({"user_id": {"$gt": 0}}):
        users_list.append(user)
    return users_list


async def add_served_user(user_id: int):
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
    profile = await _ensure_user_profile(user_id)
    merged = _default_profile(user_id)
    merged.update(profile)
    if not isinstance(merged.get("badges"), list):
        merged["badges"] = []
    if not isinstance(merged.get("transactions"), list):
        merged["transactions"] = []
    return merged


async def update_user_identity(user_id: int, first_name: str, last_name: str = ""):
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {"first_name": first_name or "", "last_name": last_name or ""}},
        upsert=True,
    )


async def update_user_payment_method(user_id: int, method: str, value: str):
    if method not in {"telebirr", "cbe"}:
        raise ValueError("Unsupported payment method")
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {method: value.strip()}},
        upsert=True,
    )


async def get_user_transactions(user_id: int, limit: int = 10) -> list:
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
    doc = await deposited_txidsdb.find_one({"txid": txid.strip().upper()})
    return doc is not None


async def mark_txid_used(txid: str, user_id: int):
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
    profile = await get_user_profile(user_id)
    new_etb_balance = round(float(profile.get("etb_balance", 0)) + float(etb_delta), 2)
    new_xcoin_balance = round(
        float(profile.get("xcoin_balance", 0)) + float(xcoin_delta), 2
    )
    if new_etb_balance < 0:
        raise ValueError("Insufficient ETB balance")
    if new_xcoin_balance < 0:
        raise ValueError("Insufficient XCoin balance")
    await usersdb.update_one(
        {"user_id": user_id},
        {"$set": {"etb_balance": new_etb_balance, "xcoin_balance": new_xcoin_balance}},
        upsert=True,
    )
    profile["etb_balance"] = new_etb_balance
    profile["xcoin_balance"] = new_xcoin_balance
    return profile


async def add_withdraw_request(
    user_id: int,
    amount: float,
    method: str,
    account_value: str,
) -> dict:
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
    chats_list = []
    async for chat in chatsdb.find({"chat_id": {"$lt": 0}}):
        chats_list.append(chat)
    return chats_list


async def is_served_chat(chat_id: int) -> bool:
    chat = await chatsdb.find_one({"chat_id": chat_id})
    if not chat:
        return False
    return True


async def add_served_chat(chat_id: int):
    is_served = await is_served_chat(chat_id)
    if is_served:
        return
    return await chatsdb.insert_one({"chat_id": chat_id})


async def delete_served_chat(chat_id: int):
    await chatsdb.delete_one({"chat_id": chat_id})


# ── Blacklist ─────────────────────────────────────────────────────────

async def blacklisted_chats() -> list:
    chats_list = []
    async for chat in blacklist_chatdb.find({"chat_id": {"$lt": 0}}):
        chats_list.append(chat["chat_id"])
    return chats_list


async def blacklist_chat(chat_id: int) -> bool:
    if not await blacklist_chatdb.find_one({"chat_id": chat_id}):
        await blacklist_chatdb.insert_one({"chat_id": chat_id})
        return True
    return False


async def whitelist_chat(chat_id: int) -> bool:
    if await blacklist_chatdb.find_one({"chat_id": chat_id}):
        await blacklist_chatdb.delete_one({"chat_id": chat_id})
        return True
    return False


# ── GBan ──────────────────────────────────────────────────────────────

async def get_gbanned() -> list:
    results = []
    async for user in gbansdb.find({"user_id": {"$gt": 0}}):
        user_id = user["user_id"]
        results.append(user_id)
    return results


async def is_gbanned_user(user_id: int) -> bool:
    user = await gbansdb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def add_gban_user(user_id: int):
    is_gbanned = await is_gbanned_user(user_id)
    if is_gbanned:
        return
    return await gbansdb.insert_one({"user_id": user_id})


async def remove_gban_user(user_id: int):
    is_gbanned = await is_gbanned_user(user_id)
    if not is_gbanned:
        return
    return await gbansdb.delete_one({"user_id": user_id})


# ── Sudo ──────────────────────────────────────────────────────────────

async def get_sudoers() -> list:
    sudoers = await sudoersdb.find_one({"sudo": "sudo"})
    if not sudoers:
        return []
    return sudoers["sudoers"]


async def add_sudo(user_id: int) -> bool:
    sudoers = await get_sudoers()
    sudoers.append(user_id)
    await sudoersdb.update_one(
        {"sudo": "sudo"}, {"$set": {"sudoers": sudoers}}, upsert=True
    )
    return True


async def remove_sudo(user_id: int) -> bool:
    sudoers = await get_sudoers()
    sudoers.remove(user_id)
    await sudoersdb.update_one(
        {"sudo": "sudo"}, {"$set": {"sudoers": sudoers}}, upsert=True
    )
    return True


# ── Banned Users ──────────────────────────────────────────────────────

async def get_banned_users() -> list:
    results = []
    async for user in blockeddb.find({"user_id": {"$gt": 0}}):
        user_id = user["user_id"]
        results.append(user_id)
    return results


async def is_banned_user(user_id: int) -> bool:
    user = await blockeddb.find_one({"user_id": user_id})
    if not user:
        return False
    return True


async def add_banned_user(user_id: int):
    is_gbanned = await is_banned_user(user_id)
    if is_gbanned:
        return
    return await blockeddb.insert_one({"user_id": user_id})


async def remove_banned_user(user_id: int):
    is_gbanned = await is_banned_user(user_id)
    if not is_gbanned:
        return
    return await blockeddb.delete_one({"user_id": user_id})
