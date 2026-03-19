from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.logging import LOGGER
from XbirrBot.plugins.wallet.helpers import get_method_label
from XbirrBot.plugins.wallet.service import process_deposit
from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
from XbirrBot.utils.decorators.language import language, languageCB


def _deposit_method_keyboard(_: dict) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(_["wallet_btn_telebirr"], callback_data="wallet_deposit_method_telebirr")],
            [InlineKeyboardButton(_["wallet_btn_cbe"], callback_data="wallet_deposit_method_cbe")],
            [InlineKeyboardButton(_["wallet_btn_cancel"], callback_data="wallet_main")],
        ]
    )


@app.on_message(filters.command("deposit") & filters.private)
@language
async def deposit_command(client, message: Message, _):
    """Open the deposit flow directly via the /deposit command."""
    WALLET_FLOW_STATE.pop(message.from_user.id, None)
    await message.reply_text(
        _["wallet_deposit_1"],
        reply_markup=_deposit_method_keyboard(_),
    )


@app.on_callback_query(filters.regex("^wallet_deposit$"))
@languageCB
async def wallet_deposit_callback(client, callback_query: CallbackQuery, _):
    await callback_query.answer()
    await callback_query.edit_message_text(
        _["wallet_deposit_1"],
        reply_markup=_deposit_method_keyboard(_),
    )


@app.on_callback_query(filters.regex("^wallet_deposit_method_"))
@languageCB
async def wallet_deposit_method_callback(client, callback_query: CallbackQuery, _):
    method = callback_query.data.replace("wallet_deposit_method_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer(_["wallet_deposit_3"], show_alert=True)
        return

    WALLET_FLOW_STATE[callback_query.from_user.id] = {
        "flow": "deposit_txid",
        "method": method,
    }
    await callback_query.answer()
    await callback_query.edit_message_text(
        _["wallet_deposit_2"].format(get_method_label(method)),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["wallet_btn_cancel"], callback_data="wallet_main")]]
        ),
    )


@app.on_message(filters.private & filters.text, group=2)
@language
async def wallet_deposit_input(client, message: Message, _):
    state = WALLET_FLOW_STATE.get(message.from_user.id)
    if not state or state.get("flow") != "deposit_txid":
        return

    if message.text and message.text.startswith("/"):
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return

    txid = message.text.strip()
    if len(txid) > 64:
        return await message.reply_text(
            _["wallet_deposit_4"],
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(_["wallet_btn_cancel"], callback_data="wallet_main")]]
            ),
        )

    method = state.get("method", "telebirr")
    try:
        result = await process_deposit(message.from_user.id, method, txid)
    except Exception as exc:
        LOGGER(__name__).exception("Deposit processing error for user %s: %s", message.from_user.id, exc)
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return await message.reply_text(
            _["wallet_deposit_5"],
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(_["wallet_btn_back"], callback_data="wallet_main")]]
            ),
        )

    if result.get("status") != "success":
        return await message.reply_text(
            _["wallet_deposit_6"].format(result.get("reason")),
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton(_["wallet_btn_back"], callback_data="wallet_main")]]
            ),
        )

    WALLET_FLOW_STATE.pop(message.from_user.id, None)
    await message.reply_text(
        _["wallet_deposit_7"].format(
            f"{result['amount']:.2f}",
            result["method"],
            result["txid"],
            f"{result['new_balance']:.2f}",
        ),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton(_["wallet_btn_back"], callback_data="wallet_main")]]
        ),
    )

    # Notify both parties when a referral is activated by this deposit.
    referral = result.get("referral_completed")
    if referral:
        xcoin_reward = referral["xcoin_reward"]
        referrer_id = referral["referrer_id"]
        referred_id = referral["referred_id"]
        referred_name = (
            f"{message.from_user.first_name} {message.from_user.last_name}".strip()
            if message.from_user.last_name
            else message.from_user.first_name or f"User {referred_id}"
        )
        # Notify the referred user (current user)
        try:
            await client.send_message(
                referred_id,
                _["referral_bonus_notif"].format(xcoin_reward),
            )
        except Exception:
            LOGGER(__name__).warning("Could not notify referred user %s of referral bonus", referred_id)
        # Notify the referrer
        try:
            await client.send_message(
                referrer_id,
                _["referral_bonus_notif_referrer"].format(referred_name, xcoin_reward),
            )
        except Exception:
            LOGGER(__name__).warning("Could not notify referrer %s of referral bonus", referrer_id)
