import re


TELEBIRR_PATTERN = re.compile(r"^(?:09\d{8}|\+2519\d{8})$")
CBE_PATTERN = re.compile(r"^\d{13}$")


def is_valid_telebirr_number(number: str) -> bool:
    cleaned = number.replace(" ", "")
    return bool(TELEBIRR_PATTERN.fullmatch(cleaned))


def is_valid_cbe_account_number(account_number: str) -> bool:
    cleaned = account_number.replace(" ", "")
    return bool(CBE_PATTERN.fullmatch(cleaned))


def build_start_text(*, is_new_user: bool, user_name: str, bot_mention: str) -> str:
    if is_new_user:
        return (
            "🎉 <b>Welcome to xbirr!</b>\n"
            "ወደ xbirr እንኳን ደህና መጡ!\n\n"
            "💸 Pay via Telebirr or CBE\n"
            "🎲 Play games or join lottery\n"
            "🏆 Win real birr or collect XCoins\n\n"
            "💡 Linking your Telebirr/CBE payout method is optional — you can skip now and add it later in Profile."
        )

    return (
        f"👋 <b>Welcome back, {user_name}!</b>\n\n"
        "🎯 Ready for your next xbirr round?\n"
        f"Use /help for commands and tips from {bot_mention}."
    )
