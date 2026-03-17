import logging

from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.wallet.helpers import validate_withdraw_amount
from XbirrBot.plugins.wallet.service import request_withdrawal
from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
from XbirrBot.utils.database import get_user_profile

_log = logging.getLogger(__name__)


def _withdraw_confirm_keyboard(profile: dict) -> InlineKeyboardMarkup:
    rows = []
    if (profile.get("telebirr") or "").strip():
        rows.append(
            [InlineKeyboardButton("💳 Send to Telebirr", callback_data="wallet_withdraw_to_telebirr")]
        )
    if (profile.get("cbe") or "").strip():
        rows.append([InlineKeyboardButton("🏦 Send to CBE", callback_data="wallet_withdraw_to_cbe")])
    rows.append([InlineKeyboardButton("❌ Cancel", callback_data="wallet_main")])
    return InlineKeyboardMarkup(rows)


@app.on_callback_query(filters.regex("^wallet_withdraw$"))
async def wallet_withdraw_callback(client, callback_query: CallbackQuery):
    profile = await get_user_profile(callback_query.from_user.id)
    balance = float(profile.get("etb_balance", 0))
    has_telebirr = bool((profile.get("telebirr") or "").strip())
    has_cbe = bool((profile.get("cbe") or "").strip())

    if balance < 10:
        await callback_query.answer(
            f"⚠️ Minimum withdrawal is 10 ETB. Your balance: {balance:.2f} ETB.",
            show_alert=True,
        )
        return
    if not has_telebirr and not has_cbe:
        await callback_query.answer(
            "⚠️ Please link Telebirr or CBE in your profile first.",
            show_alert=True,
        )
        return

    WALLET_FLOW_STATE[callback_query.from_user.id] = {
        "flow": "withdraw_amount",
        "max_balance": balance,
    }
    await callback_query.answer()
    await callback_query.edit_message_text(
        "📤 <b>Withdraw Funds</b>\n\n"
        f"Available balance: {balance:.2f} ETB\n"
        "Minimum withdrawal: 10 ETB\n\n"
        "Enter amount to withdraw:",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Cancel", callback_data="wallet_main")]]
        ),
    )


@app.on_message(filters.private & filters.text, group=1)
async def wallet_withdraw_amount_input(client, message: Message):
    state = WALLET_FLOW_STATE.get(message.from_user.id)
    if not state or state.get("flow") != "withdraw_amount":
        return

    if message.text and message.text.startswith("/"):
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return

    valid, amount, error = validate_withdraw_amount(
        message.text, float(state.get("max_balance", 0))
    )
    if not valid:
        return await message.reply_text(error)

    try:
        profile = await get_user_profile(message.from_user.id)
    except Exception as exc:
        _log.exception("Profile load error for user %s: %s", message.from_user.id, exc)
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return await message.reply_text(
            "❌ Could not load your profile. Please try again later."
        )

    WALLET_FLOW_STATE[message.from_user.id] = {
        "flow": "withdraw_confirm",
        "amount": amount,
    }
    await message.reply_text(
        "📤 <b>Confirm Withdrawal</b>\n\n"
        f"Amount: {amount:.2f} ETB\n"
        "Processing: within 24 hours\n"
        "Once submitted, this cannot be cancelled.",
        reply_markup=_withdraw_confirm_keyboard(profile),
    )


@app.on_callback_query(filters.regex("^wallet_withdraw_to_"))
async def wallet_withdraw_confirm_callback(client, callback_query: CallbackQuery):
    method = callback_query.data.replace("wallet_withdraw_to_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer("Unsupported method", show_alert=True)
        return

    state = WALLET_FLOW_STATE.get(callback_query.from_user.id)
    if not state or state.get("flow") != "withdraw_confirm":
        await callback_query.answer("Withdrawal session expired. Try again.", show_alert=True)
        return

    amount = float(state.get("amount", 0))
    try:
        result = await request_withdrawal(callback_query.from_user.id, amount, method)
    except Exception as exc:
        _log.exception("Withdrawal processing error for user %s: %s", callback_query.from_user.id, exc)
        WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
        await callback_query.answer("Internal error. Please try again.", show_alert=True)
        await callback_query.message.reply_text(
            "❌ Withdrawal failed due to an internal error. Please try again later."
        )
        return

    if result.get("status") != "success":
        await callback_query.answer(result.get("reason", "Withdrawal failed"), show_alert=True)
        return

    WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
    await callback_query.answer("Withdrawal requested")
    await callback_query.edit_message_text(
        "✅ Withdrawal request submitted!\n\n"
        f"Amount: {result['amount']:.2f} ETB\n"
        f"Method: {result['method']} {result['account']}\n"
        f"Reference: {result['reference']}\n\n"
        "Admin will process within 24 hours.\n"
        f"Remaining balance: {result['remaining_balance']:.2f} ETB",
    )
