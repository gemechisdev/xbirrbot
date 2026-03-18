from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.bot.profile_helpers import (
    format_badges_text,
    format_history_text,
    format_profile_text,
    validate_payment_value,
)
from XbirrBot.plugins.state_registry import PROFILE_EDIT_STATE
from XbirrBot.utils.database import (
    get_user_profile,
    get_user_transactions,
    update_user_identity,
    update_user_payment_method,
)


def _profile_keyboard(profile: dict) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("💳 Edit Telebirr", callback_data="profile_edit_telebirr"),
            InlineKeyboardButton("🏦 Edit CBE account", callback_data="profile_edit_cbe"),
        ]
    ]

    remove_row = []
    if (profile.get("telebirr") or "").strip():
        remove_row.append(
            InlineKeyboardButton("🗑 Remove Telebirr", callback_data="profile_remove_telebirr")
        )
    if (profile.get("cbe") or "").strip():
        remove_row.append(
            InlineKeyboardButton("🗑 Remove CBE account", callback_data="profile_remove_cbe")
        )
    if remove_row:
        rows.append(remove_row)

    rows.append(
        [
            InlineKeyboardButton("📊 Full history", callback_data="profile_history"),
            InlineKeyboardButton("🏅 My badges", callback_data="profile_badges"),
        ]
    )
    rows.append([InlineKeyboardButton("🔙 Main menu", callback_data="start_back")])
    return InlineKeyboardMarkup(rows)


def _profile_cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Back profile", callback_data="profile_main")]]
    )


async def _load_profile(user_id: int, message_user) -> dict:
    await update_user_identity(
        user_id,
        getattr(message_user, "first_name", "") or "",
        getattr(message_user, "last_name", "") or "",
    )
    return await get_user_profile(user_id)


@app.on_message(filters.command("profile") & filters.private)
async def profile_private(client, message: Message):
    profile = await _load_profile(message.from_user.id, message.from_user)
    await message.reply_text(
        format_profile_text(profile),
        reply_markup=_profile_keyboard(profile),
    )


@app.on_callback_query(filters.regex("^profile_main$"))
async def profile_main_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    PROFILE_EDIT_STATE.pop(callback_query.from_user.id, None)
    profile = await _load_profile(
        callback_query.from_user.id, callback_query.from_user
    )
    await callback_query.edit_message_text(
        format_profile_text(profile),
        reply_markup=_profile_keyboard(profile),
    )


@app.on_callback_query(filters.regex("^profile_badges$"))
async def profile_badges_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    profile = await get_user_profile(callback_query.from_user.id)
    await callback_query.edit_message_text(
        format_badges_text(profile),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Profile", callback_data="profile_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^profile_history$"))
async def profile_history_callback(client, callback_query: CallbackQuery):
    await callback_query.answer()
    transactions = await get_user_transactions(callback_query.from_user.id, limit=10)
    await callback_query.edit_message_text(
        format_history_text(transactions),
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Profile", callback_data="profile_main")]]
        ),
    )


@app.on_callback_query(filters.regex("^profile_edit_"))
async def profile_edit_callback(client, callback_query: CallbackQuery):
    method = callback_query.data.replace("profile_edit_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer("Unsupported method", show_alert=True)
        return
    PROFILE_EDIT_STATE[callback_query.from_user.id] = method
    await callback_query.answer()
    profile = await get_user_profile(callback_query.from_user.id)
    current_value = (profile.get(method) or "").strip()
    current_value_text = (
        f"Current: <code>{current_value}</code>\n\n"
        if current_value
        else "Current: Not linked yet.\n\n"
    )
    if method == "telebirr":
        prompt = (
            "💳 <b>Edit Telebirr number</b>\n\n"
            f"{current_value_text}"
            "Enter new number in format 09XXXXXXXX or +2519XXXXXXXX."
        )
    else:
        prompt = (
            "🏦 <b>Edit CBE account</b>\n\n"
            f"{current_value_text}"
            "Enter new 13-digit CBE account number."
        )
    await callback_query.edit_message_text(
        prompt,
        parse_mode=ParseMode.HTML,
        reply_markup=_profile_cancel_keyboard(),
    )


@app.on_callback_query(filters.regex("^profile_remove_"))
async def profile_remove_callback(client, callback_query: CallbackQuery):
    method = callback_query.data.replace("profile_remove_", "")
    if method not in {"telebirr", "cbe"}:
        await callback_query.answer("Unsupported method", show_alert=True)
        return

    await update_user_payment_method(callback_query.from_user.id, method, "")
    method_name = "Telebirr" if method == "telebirr" else "CBE account"
    await callback_query.answer(f"{method_name} removed.")
    profile = await _load_profile(callback_query.from_user.id, callback_query.from_user)
    await callback_query.edit_message_text(
        format_profile_text(profile),
        reply_markup=_profile_keyboard(profile),
    )


@app.on_message(filters.private & filters.text, group=1)
async def profile_edit_input(client, message: Message):
    user_id = message.from_user.id
    method = PROFILE_EDIT_STATE.get(user_id)
    if not method:
        return

    if message.text and message.text.startswith("/"):
        PROFILE_EDIT_STATE.pop(user_id, None)
        return

    value = message.text.strip().replace(" ", "")
    if not validate_payment_value(method, value):
        if method == "telebirr":
            return await message.reply_text(
                "⚠️ Invalid Telebirr number. Use 09XXXXXXXX or +2519XXXXXXXX."
            )
        return await message.reply_text(
            "⚠️ Invalid CBE account. Enter a valid 13-digit account number."
        )

    await update_user_payment_method(message.from_user.id, method, value)
    PROFILE_EDIT_STATE.pop(message.from_user.id, None)
    method_name = "Telebirr" if method == "telebirr" else "CBE"
    await message.reply_text(
        f"✅ {method_name} updated: <code>{value}</code>\nUse /profile to review your details."
    )
