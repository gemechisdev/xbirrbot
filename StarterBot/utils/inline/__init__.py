from .stats import *


def close_markup(_):
    from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=_["CLOSE_BUTTON"], callback_data="close"
                )
            ]
        ]
    )
