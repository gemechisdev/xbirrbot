from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from XbirrBot.plugins.games.lottery import LOTTERY_STATE


def pool_label(pool_id: str, state: dict | None = None) -> str:
    state = state or LOTTERY_STATE
    entry_fee = state["pools"][pool_id]["config"]["entry_fee_etb"]
    return f"{entry_fee:.0f} ETB Pool"


def pool_stats(pool_id: str, state: dict | None = None) -> tuple[int, float]:
    state = state or LOTTERY_STATE
    tickets = state["pools"][pool_id]["tickets"]
    players = len({ticket["user_id"] for ticket in tickets})
    pot_etb = round(sum(float(ticket["entry_fee_etb"]) for ticket in tickets), 2)
    return players, pot_etb


def lottery_lobby_text(state: dict | None = None) -> str:
    state = state or LOTTERY_STATE
    lines = ["🎟 <b>xbirr Lottery</b>", "", "Active pools:", ""]
    for pool_id in ("pool_5", "pool_10", "pool_25"):
        players, pot_etb = pool_stats(pool_id, state=state)
        draw_time = state["pools"][pool_id]["config"]["draw_time"]
        lines.append(
            f"🟢 {pool_label(pool_id, state=state)} │ {players} players │ Pot: {pot_etb:.2f} ETB │ Closes {draw_time}"
        )
    return "\n".join(lines)


def lottery_lobby_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Join 5 ETB Pool", callback_data="lottery_join:pool_5")],
            [InlineKeyboardButton("Join 10 ETB Pool", callback_data="lottery_join:pool_10")],
            [InlineKeyboardButton("Join 25 ETB Pool", callback_data="lottery_join:pool_25")],
            [
                InlineKeyboardButton("🎫 My Tickets", callback_data="lottery_tickets"),
                InlineKeyboardButton("📜 Past Results", callback_data="lottery_results"),
            ],
            [InlineKeyboardButton("📋 Rules", callback_data="lottery_rules")],
            [
                InlineKeyboardButton("🔙 Games", callback_data="games_main"),
                InlineKeyboardButton("🏠 Main menu", callback_data="start_back"),
            ],
        ]
    )
