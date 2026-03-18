import time

from pyrogram import filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from XbirrBot import app
from XbirrBot.plugins.bot.start_helpers import (
    build_start_text,
    is_valid_cbe_account_number,
    is_valid_telebirr_number,
)
from XbirrBot.utils.database import add_served_user, is_served_user
from XbirrBot.utils.decorators.language import LanguageStart
from config import START_IMG_URL, SUPPORT_CHAT


ONBOARDING_PAYOUT_STATE = {}
ONBOARDING_PAYOUT_DATA = {}
ONBOARDING_STATE_TTL_SECONDS = 3600


def cleanup_onboarding_state():
    now = time.time()
    expired_users = [
        user_id
        for user_id, state in ONBOARDING_PAYOUT_STATE.items()
        if now - state.get("updated_at", now) > ONBOARDING_STATE_TTL_SECONDS
    ]
    for user_id in expired_users:
        ONBOARDING_PAYOUT_STATE.pop(user_id, None)


def build_main_keyboard(bot_username: str, is_new_user: bool = False):
    buttons = [
        [
            InlineKeyboardButton(
                "➕ Add to Group",
                url=f"https://t.me/{bot_username}?startgroup=true",
            )
        ],
        [
            InlineKeyboardButton("🎲 Games", callback_data="games_main"),
            InlineKeyboardButton("🎟 Lottery", callback_data="lottery_main"),
        ],
        [
            InlineKeyboardButton("📚 Help", callback_data="help_menu"),
            InlineKeyboardButton("👤 Profile", callback_data="profile_main"),
            InlineKeyboardButton("💰 Wallet", callback_data="wallet_main"),
        ],
        [
            InlineKeyboardButton("🏆 Leaderboard", callback_data="lb_main"),
            InlineKeyboardButton("👥 Invite Friends", callback_data="referral_main"),
        ],
    ]

    if SUPPORT_CHAT:
        buttons.append(
            [InlineKeyboardButton("💬 Support", url=SUPPORT_CHAT)]
        )

    if is_new_user:
        buttons.insert(
            0,
            [
                InlineKeyboardButton(
                    "💳 Set payout method",
                    callback_data="onboard_payout",
                )
            ],
        )
        buttons.insert(
            1,
            [
                InlineKeyboardButton(
                    "⏭ Skip for now",
                    callback_data="onboard_skip",
                )
            ],
        )

    return InlineKeyboardMarkup(buttons)


def build_payout_method_keyboard():
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "💳 Telebirr number",
                    callback_data="onboard_telebirr",
                )
            ],
            [
                InlineKeyboardButton(
                    "🏦 CBE bank account",
                    callback_data="onboard_cbe",
                )
            ],
            [
                InlineKeyboardButton(
                    "⏭ Skip for now",
                    callback_data="onboard_skip",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔙 Back",
                    callback_data="start_back",
                )
            ],
        ]
    )


@app.on_message(filters.command("start") & filters.private)
@LanguageStart
async def start_private(client, message: Message, _):
    if len(message.command) > 1:
        param = message.command[1]
        if param == "help":
            from XbirrBot.plugins.bot.help import help_private

            return await help_private(client, message)
        if param.startswith("xo_"):
            from XbirrBot.plugins.games.xo import handle_xo_invite_start

            return await handle_xo_invite_start(client, message, param)
        if param.startswith("rps_"):
            from XbirrBot.plugins.games.rps import handle_rps_invite_start

            return await handle_rps_invite_start(client, message, param)
        if param.startswith("ng_"):
            from XbirrBot.plugins.games.number_guess import handle_ng_invite_start

            return await handle_ng_invite_start(client, message, param)
        if param.startswith("ref_"):
            from XbirrBot.plugins.referral.referral import handle_referral_start

            await handle_referral_start(client, message, param[4:])

    bot_username = (await client.get_me()).username
    user_id = message.from_user.id
    is_new_user = not await is_served_user(user_id)

    if is_new_user:
        await add_served_user(user_id)

    keyboard = build_main_keyboard(bot_username, is_new_user=is_new_user)
    text = build_start_text(
        is_new_user=is_new_user,
        user_name=message.from_user.first_name,
        bot_mention=app.mention,
    )

    if START_IMG_URL:
        await message.reply_photo(
            photo=START_IMG_URL,
            caption=text,
            reply_markup=keyboard,
        )
    else:
        await message.reply_text(text, reply_markup=keyboard)


@app.on_message(filters.command("start") & filters.group)
@LanguageStart
async def start_group(client, message: Message, _):
    await message.reply_text(
        _["start_2"].format(message.chat.title)
    )


@app.on_callback_query(filters.regex("^onboard_"))
async def onboarding_callback(client, callback_query):
    cleanup_onboarding_state()
    data = callback_query.data
    user_id = callback_query.from_user.id

    if data == "onboard_payout":
        await callback_query.edit_message_text(
            "📲 <b>Set up your payout method</b>\n\n"
            "Choose your preferred method below.\n"
            "You can add or change both later in 👤 Profile.",
            reply_markup=build_payout_method_keyboard(),
        )
        return

    if data == "onboard_telebirr":
        ONBOARDING_PAYOUT_STATE[user_id] = {
            "method": "telebirr",
            "updated_at": time.time(),
        }
        await callback_query.edit_message_text(
            "💳 <b>Enter your Telebirr number</b>\n"
            "Format: 09XXXXXXXX or +2519XXXXXXXX\n\n"
            "Send the number as a message now, or tap Skip.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "⏭ Skip for now",
                            callback_data="onboard_skip",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            "❌ Cancel",
                            callback_data="start_back",
                        )
                    ],
                ]
            ),
        )
        return

    if data == "onboard_cbe":
        ONBOARDING_PAYOUT_STATE[user_id] = {
            "method": "cbe",
            "updated_at": time.time(),
        }
        await callback_query.edit_message_text(
            "🏦 <b>Enter your CBE account number</b>\n"
            "Format: 13-digit account number\n\n"
            "Send the account number as a message now, or tap Skip.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "⏭ Skip for now",
                            callback_data="onboard_skip",
                        )
                    ],
                    [
                        InlineKeyboardButton(
                            "❌ Cancel",
                            callback_data="start_back",
                        )
                    ],
                ]
            ),
        )
        return

    if data == "onboard_skip":
        ONBOARDING_PAYOUT_STATE.pop(user_id, None)
        await callback_query.answer("Setup skipped")
        await callback_query.edit_message_text(
            "✅ <b>You're all set!</b>\n\n"
            "You can link your Telebirr/CBE payout method anytime from 👤 Profile.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back to start", callback_data="start_back")]]
            ),
        )


@app.on_message(filters.private & filters.text, group=1)
async def onboarding_payout_input(client, message: Message):
    cleanup_onboarding_state()
    user_id = message.from_user.id
    selected_state = ONBOARDING_PAYOUT_STATE.get(user_id)
    selected_method = selected_state.get("method") if selected_state else None

    if not selected_method:
        return

    if message.text and message.text.startswith("/"):
        ONBOARDING_PAYOUT_STATE.pop(user_id, None)
        return

    value = message.text.strip()

    if selected_method == "telebirr":
        if not is_valid_telebirr_number(value):
            return await message.reply_text(
                "⚠️ Invalid format. Enter a valid Ethiopian number (09XXXXXXXX or +2519XXXXXXXX)."
            )
        ONBOARDING_PAYOUT_DATA[user_id] = {"telebirr": value.replace(" ", "")}
        ONBOARDING_PAYOUT_STATE.pop(user_id, None)
        return await message.reply_text(
            f"✅ Telebirr linked: <code>{value.replace(' ', '')}</code>\n"
            "You can change this anytime in 👤 Profile."
        )

    if selected_method == "cbe":
        if not is_valid_cbe_account_number(value):
            return await message.reply_text(
                "⚠️ CBE account numbers are 13 digits. Please check and try again."
            )
        ONBOARDING_PAYOUT_DATA[user_id] = {"cbe": value.replace(" ", "")}
        ONBOARDING_PAYOUT_STATE.pop(user_id, None)
        return await message.reply_text(
            f"✅ CBE account linked: <code>{value.replace(' ', '')}</code>\n"
            "You can change this anytime in 👤 Profile."
        )


@app.on_callback_query(filters.regex("start_back"))
async def start_back_callback(client, callback_query):
    user_id = callback_query.from_user.id
    ONBOARDING_PAYOUT_STATE.pop(user_id, None)

    from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE
    WALLET_FLOW_STATE.pop(user_id, None)

    from XbirrBot.plugins.bot.profile import PROFILE_EDIT_STATE
    PROFILE_EDIT_STATE.pop(user_id, None)

    bot_username = (await client.get_me()).username
    keyboard = build_main_keyboard(bot_username)

    await callback_query.edit_message_text(
        text=(
            "👋 <b>Welcome to xbirr!</b>\n\n"
            "Win real birr in games and lottery, right inside Telegram. 🇪🇹"
        ),
        reply_markup=keyboard,
    )


@app.on_callback_query(filters.regex("close"))
async def close_callback(client, callback_query):
    try:
        await callback_query.message.delete()
    except Exception:
        pass


@app.on_callback_query(filters.regex("settingsback_helper"))
async def settingsback_helper_callback(client, callback_query):
    from XbirrBot.plugins.bot.settings import show_settings_panel

    await show_settings_panel(client, callback_query)
