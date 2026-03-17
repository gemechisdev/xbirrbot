import re

TOTAL_BADGES = 10
TELEBIRR_PATTERN = re.compile(r"^(?:09\d{8}|\+2519\d{8})$")
CBE_PATTERN = re.compile(r"^\d{13}$")


def get_profile_display_name(profile: dict) -> str:
    first_name = (profile.get("first_name") or "").strip()
    last_name = (profile.get("last_name") or "").strip()
    full_name = f"{first_name} {last_name}".strip()
    return full_name or "Unknown"


def _payment_display(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return "❌ Not linked"
    return f"{cleaned} ✅"


def format_profile_text(profile: dict) -> str:
    badges = profile.get("badges", [])
    badges_total = profile.get("badges_total", TOTAL_BADGES)
    unlocked = len(badges)
    to_unlock = max(0, badges_total - unlocked)
    recent_transactions = profile.get("transactions", [])[:5]
    # Keep fallback to legacy "balance" key for older profile documents.
    etb_balance = profile.get("etb_balance", profile.get("balance", 0))

    history = (
        "\n".join(
            [
                (
                    f"• {item.get('action', 'Activity')} — "
                    f"{item.get('amount', 0)} {item.get('currency', 'ETB')} "
                    f"({item.get('status', 'completed')})"
                )
                for item in recent_transactions
            ]
        )
        if recent_transactions
        else "• No recent activity yet."
    )

    return (
        "👤 <b>Profile</b>\n\n"
        f"Name: {get_profile_display_name(profile)}\n"
        f"ID: #{profile.get('user_id')}\n"
        f"Telebirr: {_payment_display(profile.get('telebirr'))}\n"
        f"CBE: {_payment_display(profile.get('cbe'))}\n\n"
        "━━━━━━━━━━━━━\n"
        "📊 <b>Stats</b>\n"
        f"Games played: {profile.get('games_played', 0)}\n"
        f"Wins / Losses / Draws: {profile.get('wins', 0)} / {profile.get('losses', 0)} / {profile.get('draws', 0)}\n"
        f"Current ETB balance: {etb_balance} ETB\n"
        f"Total ETB won: {profile.get('total_etb_won', 0)} ETB\n"
        f"Total ETB spent: {profile.get('total_etb_spent', 0)} ETB\n"
        f"Lottery tickets: {profile.get('lottery_tickets_bought', 0)} bought | {profile.get('lottery_wins', 0)} won\n"
        f"XCoin balance: {profile.get('xcoin_balance', 0)} 🪙\n"
        f"XCoins earned: {profile.get('xcoins_earned', 0)} 🪙\n\n"
        f"🏅 Badges: {unlocked} | 🔒 {to_unlock} to unlock | 🔥 Streak: {profile.get('streak_days', 0)} days\n\n"
        "🧾 <b>Recent activity</b>\n"
        f"{history}"
    )


def format_badges_text(profile: dict) -> str:
    badges = profile.get("badges", [])
    if not badges:
        return (
            "🏅 <b>Your Badges</b>\n\n"
            "You have not unlocked a badge yet.\n"
            "Play games and join lottery to unlock badges."
        )
    lines = [
        f"{badge.get('name', '🏅 Badge')} — {badge.get('description', '')}".strip()
        for badge in badges
    ]
    return "🏅 <b>Your Badges</b>\n\n" + "\n".join(lines)


def format_history_text(transactions: list) -> str:
    if not transactions:
        return "📊 <b>History</b>\n\nNo transactions found yet."
    lines = []
    for item in transactions:
        created_at = item.get("created_at", "Unknown time")
        action = item.get("action", "Activity")
        amount = item.get("amount", 0)
        currency = item.get("currency", "ETB")
        status = item.get("status", "completed")
        lines.append(f"{created_at} — {action} → {amount} {currency} ({status})")
    return "📊 <b>History</b>\n\n" + "\n".join(lines)


def validate_payment_value(method: str, value: str) -> bool:
    cleaned = value.replace(" ", "")
    if method == "telebirr":
        return bool(TELEBIRR_PATTERN.fullmatch(cleaned))
    if method == "cbe":
        return bool(CBE_PATTERN.fullmatch(cleaned))
    return False


def apply_profile_updates(profile: dict, **updates) -> dict:
    updated = dict(profile)
    for key, value in updates.items():
        if key in {"telebirr", "cbe", "etb_balance", "xcoin_balance", "badges", "transactions"}:
            updated[key] = value
    return updated
