from __future__ import annotations

from XbirrBot.logging import LOGGER
from XbirrBot.utils.database import (
    add_user_transaction,
    adjust_user_balances,
    get_user_profile,
)

try:
    from pyrogram import filters
    from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

    from XbirrBot import app
    from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
    from XbirrBot.utils.decorators.language import language, languageCB
except (ImportError, ModuleNotFoundError):
    app = None
    WALLET_FLOW_STATE = None
    LOGGER(__name__).warning("Pyrogram not available; XCoin handlers are not registered.")

# ---------------------------------------------------------------------------
# Exchange configuration
# ---------------------------------------------------------------------------

XCOIN_PER_ETB = 3      # 1 ETB = 3 XCoins; divide XCoins by 3 to get ETB
XCOIN_MIN_CONVERT = 10  # Minimum XCoins to convert to ETB (amount must be > this)
ETB_MIN_CONVERT = 5     # Minimum ETB to convert to XCoins (amount must be > this)

# ---------------------------------------------------------------------------
# Service functions (dependency-injected for testability)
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


async def convert_etb_to_xcoin(
    user_id: int,
    etb_amount: float,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
) -> dict:
    """Convert ETB to XCoins at the defined exchange rate.

    Conversion is only allowed for amounts strictly greater than ETB_MIN_CONVERT.
    """
    if etb_amount <= ETB_MIN_CONVERT:
        return {
            "status": "failed",
            "reason": f"Minimum conversion is more than {ETB_MIN_CONVERT} ETB.",
        }

    profile = await get_profile_fn(user_id)
    etb_balance = float(profile.get("etb_balance", 0))
    if etb_balance < etb_amount:
        return {"status": "failed", "reason": "Insufficient ETB balance."}

    xcoin_received = round(etb_amount * XCOIN_PER_ETB, 2)
    updated = await adjust_balance_fn(
        user_id, etb_delta=-etb_amount, xcoin_delta=xcoin_received
    )
    await add_transaction_fn(
        user_id,
        f"ETB conversion ({etb_amount:.2f} ETB → {xcoin_received:.0f} XCoins)",
        xcoin_received,
        "XCoin",
        "completed",
    )
    return {
        "status": "success",
        "etb_spent": etb_amount,
        "xcoin_received": xcoin_received,
        "new_etb_balance": float(updated.get("etb_balance", 0)),
        "new_xcoin_balance": float(updated.get("xcoin_balance", 0)),
    }


# ---------------------------------------------------------------------------
# Inline keyboard helpers
# ---------------------------------------------------------------------------


def _exchange_direction_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(_["wallet_btn_xcoin_to_etb"], callback_data="exchange_xcoin_to_etb"),
                InlineKeyboardButton(_["wallet_btn_etb_to_xcoin"], callback_data="exchange_etb_to_xcoin"),
            ],
            [InlineKeyboardButton(_["wallet_btn_main"], callback_data="wallet_main")],
        ]
    )


def _exchange_cancel_keyboard(_: dict) -> "InlineKeyboardMarkup":
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(_["wallet_btn_back"], callback_data="exchange_main")]]
    )


def _exchange_main_text(_: dict) -> str:
    return _["wallet_exchange_1"].format(XCOIN_PER_ETB)


# ---------------------------------------------------------------------------
# Pyrogram handlers
# ---------------------------------------------------------------------------

if app is not None:

    @app.on_message(filters.command(["convert", "exchange"]) & filters.private)
    @language
    async def exchange_command(client, message: Message, _):
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        await message.reply_text(
            _exchange_main_text(_),
            reply_markup=_exchange_direction_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^exchange_main$"))
    @languageCB
    async def exchange_main_callback(client, callback_query: CallbackQuery, _):
        await callback_query.answer()
        WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
        await callback_query.edit_message_text(
            _exchange_main_text(_),
            reply_markup=_exchange_direction_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^exchange_xcoin_to_etb$"))
    @languageCB
    async def exchange_xcoin_to_etb_callback(client, callback_query: CallbackQuery, _):
        await callback_query.answer()
        profile = await get_user_profile(callback_query.from_user.id)
        xcoin_balance = float(profile.get("xcoin_balance", 0))
        WALLET_FLOW_STATE[callback_query.from_user.id] = {
            "flow": "exchange_amount",
            "direction": "xcoin_to_etb",
        }
        await callback_query.edit_message_text(
            _["wallet_exchange_2"].format(XCOIN_PER_ETB, XCOIN_MIN_CONVERT, f"{xcoin_balance:.0f}"),
            reply_markup=_exchange_cancel_keyboard(_),
        )

    @app.on_callback_query(filters.regex("^exchange_etb_to_xcoin$"))
    @languageCB
    async def exchange_etb_to_xcoin_callback(client, callback_query: CallbackQuery, _):
        await callback_query.answer()
        profile = await get_user_profile(callback_query.from_user.id)
        etb_balance = float(profile.get("etb_balance", 0))
        WALLET_FLOW_STATE[callback_query.from_user.id] = {
            "flow": "exchange_amount",
            "direction": "etb_to_xcoin",
        }
        await callback_query.edit_message_text(
            _["wallet_exchange_3"].format(XCOIN_PER_ETB, ETB_MIN_CONVERT, f"{etb_balance:.2f}"),
            reply_markup=_exchange_cancel_keyboard(_),
        )

    @app.on_message(filters.private & filters.text, group=5)
    @language
    async def exchange_amount_input(client, message: Message, _):
        state = WALLET_FLOW_STATE.get(message.from_user.id)
        if not state or state.get("flow") != "exchange_amount":
            return

        if message.text and message.text.startswith("/"):
            WALLET_FLOW_STATE.pop(message.from_user.id, None)
            return

        try:
            amount = float(message.text.strip().replace(",", "."))
        except ValueError:
            return await message.reply_text(
                _["wallet_exchange_4"],
                reply_markup=_exchange_cancel_keyboard(_),
            )

        direction = state.get("direction")
        if direction == "xcoin_to_etb":
            result = await convert_xcoin_to_etb(message.from_user.id, amount)
            if result["status"] == "failed":
                return await message.reply_text(
                    f"❌ {result['reason']}",
                    reply_markup=_exchange_cancel_keyboard(_),
                )
            WALLET_FLOW_STATE.pop(message.from_user.id, None)
            await message.reply_text(
                _["wallet_exchange_5"].format(
                    f"{result['xcoin_spent']:.0f}",
                    f"{result['etb_received']:.2f}",
                    f"{result['new_xcoin_balance']:.0f}",
                    f"{result['new_etb_balance']:.2f}",
                ),
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton(_["wallet_btn_main"], callback_data="wallet_main")]]
                ),
            )
        else:
            result = await convert_etb_to_xcoin(message.from_user.id, amount)
            if result["status"] == "failed":
                return await message.reply_text(
                    f"❌ {result['reason']}",
                    reply_markup=_exchange_cancel_keyboard(_),
                )
            WALLET_FLOW_STATE.pop(message.from_user.id, None)
            await message.reply_text(
                _["wallet_exchange_6"].format(
                    f"{result['etb_spent']:.2f}",
                    f"{result['xcoin_received']:.0f}",
                    f"{result['new_etb_balance']:.2f}",
                    f"{result['new_xcoin_balance']:.0f}",
                ),
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton(_["wallet_btn_main"], callback_data="wallet_main")]]
                ),
            )
