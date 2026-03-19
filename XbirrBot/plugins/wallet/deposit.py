import logging

from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.wallet.helpers import get_method_label
from XbirrBot.plugins.wallet.service import process_deposit
from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE

_log = logging.getLogger(__name__)


def _deposit_method_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("💳 Telebirr", callback_data="wallet_deposit_method_telebirr")],
            [InlineKeyboardButton("🏦 CBE", callback_data="wallet_deposit_method_cbe")],
            [InlineKeyboardButton("❌ Cancel", callback_data="wallet_main")],
        ]
    )


@app.on_callback_query(filters.regex("^wallet_deposit$"))
async def wallet_deposit_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    await callback_query.edit_message_text(
        "➕ <b>Deposit Funds</b>\n\nMinimum: 5 ETB\nChoose payment method:",
        reply_markup=_deposit_method_keyboard(),
    )


@app.on_callback_query(filters.regex("^wallet_deposit_method_"))
async def wallet_deposit_method_callback(client, callback_query: CallbackQuery):
    method = callback_query.data.replace("wallet_deposit_method_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer("Unsupported method", show_alert=True)
        return

    WALLET_FLOW_STATE[callback_query.from_user.id] = {
        "flow": "deposit_txid",
        "method": method,
    }
    await callback_query.answer()
    await callback_query.edit_message_text(
        f"✅ Selected: {get_method_label(method)}\n\nSend your TxID now.",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Cancel", callback_data="wallet_main")]]
        ),
    )


@app.on_message(filters.private & filters.text, group=2)
async def wallet_deposit_input(client, message: Message):
    state = WALLET_FLOW_STATE.get(message.from_user.id)
    if not state or state.get("flow") != "deposit_txid":
        return

    if message.text and message.text.startswith("/"):
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return

    txid = message.text.strip()
    if len(txid) > 64:
        return await message.reply_text(
            "❌ TxID is too long. Please enter a TxID with at most 64 characters.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("❌ Cancel", callback_data="wallet_main")]]
            ),
        )

    method = state.get("method", "telebirr")
    try:
        result = await process_deposit(message.from_user.id, method, txid)
    except Exception as exc:
        _log.exception("Deposit processing error for user %s: %s", message.from_user.id, exc)
        WALLET_FLOW_STATE.pop(message.from_user.id, None)
        return await message.reply_text(
            "❌ Deposit failed due to an internal error. Please try again later.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="wallet_main")]]
            ),
        )

    if result.get("status") != "success":
        return await message.reply_text(
            f"❌ Deposit verification failed.\nReason: {result.get('reason')}",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="wallet_main")]]
            ),
        )

    WALLET_FLOW_STATE.pop(message.from_user.id, None)
    await message.reply_text(
        "✅ Deposit verified!\n\n"
        f"Amount: {result['amount']:.2f} ETB\n"
        f"Method: {result['method']}\n"
        f"TxID: {result['txid']}\n"
        f"New balance: {result['new_balance']:.2f} ETB",
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Back", callback_data="wallet_main")]]
        ),
    )
