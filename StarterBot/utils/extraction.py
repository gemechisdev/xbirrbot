from pyrogram.enums import MessageEntityType
from pyrogram.types import Message, User

from StarterBot import app


def extract_reason(message: Message, skip_args: int = 0) -> str:
    """Extract reason text from command arguments.

    Args:
        message: The message containing the command.
        skip_args: Number of extra positional arguments to skip after the
            user token (e.g. 1 for /tban and /tmute where a time value
            follows the user).

    Returns:
        The reason string, or empty string when no reason is provided.
    """
    if not message.command or len(message.command) < 2:
        return ""

    if message.reply_to_message:
        start = 1 + skip_args
    else:
        start = 2 + skip_args

    if len(message.command) > start:
        return " ".join(message.command[start:])
    return ""


async def extract_user(m: Message) -> User:
    if m.reply_to_message:
        return m.reply_to_message.from_user
    if m.entities:
        idx = 1 if (m.text and m.text.startswith("/")) else 0
        if len(m.entities) > idx and m.entities[idx].type == MessageEntityType.TEXT_MENTION:
            return await app.get_users(m.entities[idx].user.id)
    if not m.command or len(m.command) < 2:
        raise ValueError("No user specified")
    argument = m.command[1]
    try:
        if argument.isdecimal():
            return await app.get_users(int(argument))
        return await app.get_users(argument)
    except Exception:
        clean = argument.lstrip("@")
        return await app.get_users(clean)
