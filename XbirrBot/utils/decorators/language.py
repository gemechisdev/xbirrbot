from functools import wraps

from strings import get_string
from XbirrBot import app
from XbirrBot.misc import SUDOERS
from XbirrBot.utils.database import get_lang, is_maintenance
from XbirrBot.logging import LOGGER


def language(mystic):
    @wraps(mystic)
    async def wrapper(_, message, **kwargs):
        if await is_maintenance():
            from_user = message.from_user
            if from_user is None or from_user.id not in SUDOERS:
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
            language = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            language = get_string("en")
        return await mystic(_, message, language)

    return wrapper


def languageCB(mystic):
    @wraps(mystic)
    async def wrapper(_, CallbackQuery, **kwargs):
        if await is_maintenance():
            if CallbackQuery.from_user.id not in SUDOERS:
                try:
                    lang = await get_lang(CallbackQuery.message.chat.id)
                    strings = get_string(lang)
                except Exception:
                    strings = get_string("en")
                return await CallbackQuery.answer(
                    strings.get(
                        "maintenance_1",
                        "{0} is under maintenance, try again after few moments.\nBot ID = {1}",
                    ).format(app.name, app.id),
                    show_alert=True,
                )
        try:
            language = await get_lang(CallbackQuery.message.chat.id)
            language = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            language = get_string("en")
        return await mystic(_, CallbackQuery, language)

    return wrapper


def LanguageStart(mystic):
    @wraps(mystic)
    async def wrapper(_, message, **kwargs):
        try:
            language = await get_lang(message.chat.id)
            language = get_string(language)
        except Exception as e:
            LOGGER(__name__).error(f"Error: {e}")
            language = get_string("en")
        return await mystic(_, message, language)

    return wrapper
