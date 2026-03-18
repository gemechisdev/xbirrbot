from __future__ import annotations

import logging

from XbirrBot.utils.database import (
    add_user_transaction,
    adjust_user_balances,
    get_user_profile,
)

_log = logging.getLogger(__name__)

try:
    from pyrogram import filters
    from pyrogram.types import Message

    from XbirrBot import app
except (ImportError, ModuleNotFoundError):
    app = None
    _log.warning("Pyrogram not available; XCoin handlers are not registered.")

# ---------------------------------------------------------------------------
# Exchange configuration
# ---------------------------------------------------------------------------

XCOIN_PER_ETB = 3      # 1 ETB = 3 XCoins; divide XCoins by 3 to get ETB
XCOIN_MIN_CONVERT = 10  # Conversion only allowed for amounts strictly greater than this

# ---------------------------------------------------------------------------
# Service function (dependency-injected for testability)
# ---------------------------------------------------------------------------


async def convert_xcoin_to_etb(
    user_id: int,
    xcoin_amount: float,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    """Convert XCoins to ETB at the defined exchange rate.

    Conversion is only allowed for amounts strictly greater than
    XCOIN_MIN_CONVERT (i.e. at least XCOIN_MIN_CONVERT + 1 XCoins).
    XCoin can be used freely within the bot with no limits for in-bot
    transactions; only the ETB conversion has a minimum threshold.
    """
    if xcoin_amount <= XCOIN_MIN_CONVERT:
        return {
            "status": "failed",
            "reason": f"Minimum conversion is more than {XCOIN_MIN_CONVERT} XCoins.",
        }

    profile = await get_profile_fn(user_id)
    xcoin_balance = float(profile.get("xcoin_balance", 0))
    if xcoin_balance < xcoin_amount:
        return {"status": "failed", "reason": "Insufficient XCoin balance."}

    etb_received = round(xcoin_amount / XCOIN_PER_ETB, 2)
    updated = await adjust_balance_fn(
        user_id, etb_delta=etb_received, xcoin_delta=-xcoin_amount
    )
    await add_transaction_fn(
        user_id,
        f"XCoin conversion ({xcoin_amount:.0f} XCoins → {etb_received:.2f} ETB)",
        etb_received,
        "ETB",
        "completed",
    )
    return {
        "status": "success",
        "xcoin_spent": xcoin_amount,
        "etb_received": etb_received,
        "new_xcoin_balance": float(updated.get("xcoin_balance", 0)),
        "new_etb_balance": float(updated.get("etb_balance", 0)),
    }


# ---------------------------------------------------------------------------
# Pyrogram handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_message(filters.command("convert") & filters.private)
    async def convert_command(client, message: Message):
        args = message.text.split()[1:]
        if not args:
            await message.reply_text(
                "🪙 <b>Convert XCoin to ETB</b>\n\n"
                f"Rate: {XCOIN_PER_ETB} XCoins = 1 ETB\n"
                f"Minimum: more than {XCOIN_MIN_CONVERT} XCoins\n\n"
                "Usage: <code>/convert &lt;amount&gt;</code>\n"
                "Example: <code>/convert 30</code>"
            )
            return

        try:
            xcoin_amount = float(args[0])
        except ValueError:
            await message.reply_text(
                "⚠️ Please enter a valid number.\n"
                "Example: <code>/convert 30</code>"
            )
            return

        result = await convert_xcoin_to_etb(message.from_user.id, xcoin_amount)
        if result["status"] == "failed":
            await message.reply_text(f"❌ {result['reason']}")
            return

        await message.reply_text(
            "✅ <b>Conversion successful!</b>\n\n"
            f"Spent: {result['xcoin_spent']:.0f} XCoins 🪙\n"
            f"Received: {result['etb_received']:.2f} ETB\n\n"
            f"New XCoin balance: {result['new_xcoin_balance']:.0f} 🪙\n"
            f"New ETB balance: {result['new_etb_balance']:.2f} ETB"
        )
