from pyrogram.types import Message
from pyrogram.enums import ChatType, ChatMemberStatus


async def admin_check(message: Message) -> bool:
    if not message.from_user:
        return False

    if message.chat.type not in [ChatType.SUPERGROUP, ChatType.CHANNEL]:
        return False

    if message.from_user.id in [
        777000,  # Telegram Service Notifications
    ]:
        return True

    client = message._client
    chat_id = message.chat.id
    user_id = message.from_user.id

    check_status = await client.get_chat_member(chat_id=chat_id, user_id=user_id)
    if check_status.status not in [
        ChatMemberStatus.OWNER,
        ChatMemberStatus.ADMINISTRATOR
    ]:
        return False
    else:
        return True


async def admin_permission_check(message: Message, permission: str) -> bool:
    """Check if the calling admin has a specific permission.

    Sudo users and chat owners bypass this check.
    Administrators must hold the required privilege.

    Args:
        message: The incoming message.
        permission: One of "can_restrict_members", "can_promote_members",
                    "can_pin_messages", "can_delete_messages".

    Returns:
        True if the user is allowed to perform the action, False otherwise.
    """
    if not message.from_user:
        return False

    from StarterBot.misc import SUDOERS

    user_id = message.from_user.id

    # Sudo users bypass all permission checks
    if user_id in SUDOERS:
        return True

    client = message._client
    chat_id = message.chat.id

    member = await client.get_chat_member(chat_id=chat_id, user_id=user_id)

    # Chat owner has all permissions
    if member.status == ChatMemberStatus.OWNER:
        return True

    # Administrators must have the specific privilege
    if member.status == ChatMemberStatus.ADMINISTRATOR:
        privileges = member.privileges
        if privileges and getattr(privileges, permission, False):
            return True

    return False
