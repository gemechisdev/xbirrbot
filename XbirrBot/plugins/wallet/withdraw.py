from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.logging import LOGGER
from XbirrBot.plugins.wallet.helpers import validate_withdraw_amount
from XbirrBot.plugins.wallet.service import request_withdrawal
from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
from XbirrBot.utils.database import get_user_profile
from XbirrBot.utils.decorators.language import language, languageCB


def _withdraw_confirm_keyboard(profile: dict, _: dict) -> InlineKeyboardMarkup:
    rows = []
    if (profile.get("telebirr") or "").strip():
        rows.append(
            [InlineKeyboardButton(_["wallet_btn_send_telebirr"], callback_data="wallet_withdraw_to_telebirr")]
        )
    if (profile.get("cbe") or "").strip():
        rows.append([InlineKeyboardButton(_["wallet_btn_send_cbe"], callback_data="wallet_withdraw_to_cbe")])
    rows.append([InlineKeyboardButton(_["wallet_btn_cancel"], callback_data="wallet_main")])
    return InlineKeyboardMarkup(rows)


@app.on_callback_query(filters.regex("^wallet_withdraw$"))
@languageCB
async def wallet_withdraw_callback(client, callback_query: CallbackQuery, _):
    profile = await get_user_profile(callback_query.from_user.id)
    balance = float(profile.get("etb_balance", 0))
    has_telebirr = bool((profile.get("telebirr") or "").strip())
    has_cbe = bool((profile.get("cbe") or "").strip())

    if balance < 10:
        await callback_query.answer(
            _["wallet_withdraw_1"].format(f"{balance:.2f}"),
            show_alert=True,
        )
        return
    if not has_telebirr and not has_cbe:
        await callback_query.answer(
            _["wallet_withdraw_2"],
            show_alert=True,
        )
        return

    WALLET_FLOW_STATE[callback_query.from_user.id] = {
        "flow": "withdraw_amount",
        "max_balance": balance,
    }
    await callback_query.answer()
    await callback_query.edit_message_text(
        _["wallet_withdraw_3"].format(f"{balance:.2f}"),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["wallet_btn_cancel"], callback_data="wallet_main")]]
        ),
    )


@app.on_message(filters.private & filters.text, group=3)
@language
async def wallet_withdraw_amount_input(client, message: Message, _):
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
        LOGGER(__name__).exception("Profile load error for user %s: %s", message.from_user.id, exc)
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return await message.reply_text(_["wallet_profile_error"])

    WALLET_FLOW_STATE[message.from_user.id] = {
        "flow": "withdraw_confirm",
        "amount": amount,
    }
    await message.reply_text(
        _["wallet_withdraw_4"].format(f"{amount:.2f}"),
        reply_markup=_withdraw_confirm_keyboard(profile, _),
    )


@app.on_callback_query(filters.regex("^wallet_withdraw_to_"))
@languageCB
async def wallet_withdraw_confirm_callback(client, callback_query: CallbackQuery, _):
    method = callback_query.data.replace("wallet_withdraw_to_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer(_["wallet_withdraw_5"], show_alert=True)
        return

    state = WALLET_FLOW_STATE.get(callback_query.from_user.id)
    if not state or state.get("flow") != "withdraw_confirm":
        await callback_query.answer(_["wallet_withdraw_6"], show_alert=True)
        return

    amount = float(state.get("amount", 0))
    try:
        result = await request_withdrawal(callback_query.from_user.id, amount, method)
    except Exception as exc:
        LOGGER(__name__).exception("Withdrawal processing error for user %s: %s", callback_query.from_user.id, exc)
        WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
        await callback_query.answer(_["wallet_withdraw_7"], show_alert=True)
        await callback_query.message.reply_text(_["wallet_withdraw_8"])
        return

    if result.get("status") != "success":
        await callback_query.answer(result.get("reason", "Withdrawal failed"), show_alert=True)
        return

    WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
    await callback_query.answer(_["wallet_withdraw_10"])
    await callback_query.edit_message_text(
        _["wallet_withdraw_9"].format(
            f"{result['amount']:.2f}",
            result["method"],
            result["account"],
            result["reference"],
            f"{result['remaining_balance']:.2f}",
        ),
    )
