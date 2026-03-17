from typing import Tuple


def _fmt_amount(value: float) -> str:
    return f"{float(value):.2f}"


def get_method_label(method: str) -> str:
    return "Telebirr" if method == "telebirr" else "CBE"


def format_wallet_text(profile: dict, transactions: list) -> str:
    etb_balance = float(profile.get("etb_balance", 0))
    xcoin_balance = float(profile.get("xcoin_balance", 0))
    deposit_lines = []
    for item in transactions:
        action = (item.get("action") or "").lower()
        if "deposit" not in action:
            continue
        created_at = item.get("created_at", "Unknown time")
        amount = item.get("amount", 0)
        status = item.get("status", "pending")
        deposit_lines.append(f"• {created_at} — {amount} ETB ({status})")
        if len(deposit_lines) == 5:
            break

    history = "\n".join(deposit_lines) if deposit_lines else "• No deposits yet."
    return (
        "💰 <b>Wallet</b>\n\n"
        f"ETB balance: {_fmt_amount(etb_balance)} ETB\n"
        f"XCoin balance: {_fmt_amount(xcoin_balance)} 🪙\n\n"
        "Last deposits:\n"
        f"{history}"
    )


def validate_withdraw_amount(raw_amount: str, balance: float) -> Tuple[bool, float, str]:
    cleaned = (raw_amount or "").strip()
    try:
        amount = float(cleaned)
    except ValueError:
        return False, 0, "⚠️ Please enter a number (e.g. 25)."

    if amount < 10:
        return False, 0, "⚠️ Minimum withdrawal is 10 ETB."
    if amount > balance:
        return False, 0, f"⚠️ You only have {balance:.2f} ETB. Enter {balance:.2f} or less."
    return True, round(amount, 2), ""
