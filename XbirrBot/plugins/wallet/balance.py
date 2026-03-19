from pyrogram import filters
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.wallet.helpers import format_wallet_text
from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
from XbirrBot.utils.database import get_user_profile, get_user_transactions


def wallet_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("➕ Deposit", callback_data="wallet_deposit")],
            [InlineKeyboardButton("📤 Withdraw", callback_data="wallet_withdraw")],
            [InlineKeyboardButton("💱 Exchange", callback_data="exchange_main")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


def balance_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👜 Full Wallet", callback_data="wallet_main")],
            [InlineKeyboardButton("➕ Deposit", callback_data="wallet_deposit")],
            [InlineKeyboardButton("🔙 Main menu", callback_data="start_back")],
        ]
    )


async def _wallet_text_for_user(user_id: int) -> str:
    profile = await get_user_profile(user_id)
    transactions = await get_user_transactions(user_id, limit=20)
    return format_wallet_text(profile, transactions)


async def _balance_text_for_user(user_id: int) -> str:
    profile = await get_user_profile(user_id) or {}
    etb = float(profile.get("etb_balance", 0))
    xcoin = float(profile.get("xcoin_balance", 0))
    return (
        "💰 <b>Your Balance</b>\n\n"
        f"ETB:    <b>{etb:.2f} ETB</b>\n"
        f"XCoin:  <b>{xcoin:.2f} 🪙</b>\n\n"
        "<i>Use /wallet for full wallet details &amp; history.</i>"
    )


@app.on_message(filters.command("wallet") & filters.private)
async def wallet_private(client, message: Message):
    text = await _wallet_text_for_user(message.from_user.id)
    await message.reply_text(text, reply_markup=wallet_keyboard())


@app.on_message(filters.command(["balance", "bal"]) & filters.private)
async def balance_private(client, message: Message):
    text = await _balance_text_for_user(message.from_user.id)
    await message.reply_text(text, reply_markup=balance_keyboard())


@app.on_callback_query(filters.regex("^wallet_main$"))
async def wallet_main_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    WALLET_FLOW_STATE.pop(callback_query.from_user.id, None)
    text = await _wallet_text_for_user(callback_query.from_user.id)
    await callback_query.edit_message_text(text, reply_markup=wallet_keyboard())
