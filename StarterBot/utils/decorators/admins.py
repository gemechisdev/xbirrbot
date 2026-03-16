from pyrogram.enums import ChatType
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from StarterBot import app
from StarterBot.misc import SUDOERS
from StarterBot.utils.database import get_lang, is_maintenance
from strings import get_string

from StarterBot.logging import LOGGER


def AdminRightsCheck(mystic):
    async def wrapper(client, message):
        if await is_maintenance() is False:
            if message.from_user.id not in SUDOERS:
                try:
                    lang = await get_lang(message.chat.id)
                    strings = get_string(lang)
                except Exception:
                    strings = get_string("en")
                return await message.reply_text(
                    text=strings.get(
                        "maintenance_1",
                        "{0} is under maintenance, try again after few moments.\nBot ID = {1}",
                    ).format(app.name, app.id),
                )

        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            _ = get_string("en")

        if message.sender_chat:
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="How to fix?",
                            callback_data="AnonymousAdmin",
                        ),
                    ]
                ]
            )
            return await message.reply_text(_["general_3"], reply_markup=upl)

        if message.from_user.id not in SUDOERS:
            try:
                member = (
                    await app.get_chat_member(message.chat.id, message.from_user.id)
                ).privileges
            except Exception as e:
                LOGGER(__name__).error(f"Error: {e}")
                return
            if not member.can_restrict_members:
                return await message.reply(_["general_4"])

        return await mystic(client, message, _)

    return wrapper


def AdminActual(mystic):
    async def wrapper(client, message):
        if await is_maintenance() is False:
            if message.from_user.id not in SUDOERS:
                try:
                    lang = await get_lang(message.chat.id)
                    strings = get_string(lang)
                except Exception:
                    strings = get_string("en")
                return await message.reply_text(
                    text=strings.get(
                        "maintenance_1",
                        "{0} is under maintenance, try again after few moments.\nBot ID = {1}",
                    ).format(app.name, app.id),
                )

        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            _ = get_string("en")

        if message.sender_chat:
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="How to fix?",
                            callback_data="AnonymousAdmin",
                        ),
                    ]
                ]
            )
            return await message.reply_text(_["general_3"], reply_markup=upl)

        if message.from_user.id not in SUDOERS:
            try:
                member = (
                    await app.get_chat_member(message.chat.id, message.from_user.id)
                ).privileges
            except Exception as e:
                LOGGER(__name__).error(f"Error: {e}")
                return
            if not member.can_restrict_members:
                return await message.reply(_["general_4"])

        return await mystic(client, message, _)

    return wrapper


def ActualAdminCB(mystic):
    async def wrapper(client, CallbackQuery):
        if await is_maintenance() is False:
            if CallbackQuery.from_user.id not in SUDOERS:
                return await CallbackQuery.answer(
                    f"{app.name} is under maintenance, try again after few moments.\nBot ID = {app.id}",
                    show_alert=True,
                )

        try:
            language = await get_lang(CallbackQuery.message.chat.id)
            _ = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            _ = get_string("en")

        if CallbackQuery.message.chat.type == ChatType.PRIVATE:
            return await mystic(client, CallbackQuery, _)

        if CallbackQuery.from_user.id not in SUDOERS:
            try:
                a = (
                    await app.get_chat_member(
                        CallbackQuery.message.chat.id,
                        CallbackQuery.from_user.id,
                    )
                ).privileges
            except Exception as e:
                LOGGER(__name__).error(f"Error: {e}")
                return await CallbackQuery.answer(_["general_4"], show_alert=True)
            if not a.can_restrict_members:
                return await CallbackQuery.answer(
                    _["general_4"],
                    show_alert=True,
                )

        return await mystic(client, CallbackQuery, _)

    return wrapper
