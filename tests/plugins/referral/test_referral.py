"""Tests for XbirrBot/plugins/referral/referral.py service functions."""
import asyncio
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

REFERRAL_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "referral"
    / "referral.py"
)


def _load_referral_module():
    """Load the referral module with all heavy dependencies stubbed out."""

    async def _noop(*args, **kwargs):
        return {}

    async def _record_referral_stub(referred, referrer):
        return {"status": "recorded"}

    async def _get_referral_stats_stub(user_id):
        return {"total": 3, "successful": 2, "pending": 1}

    async def _get_top_referrers_stub(limit=10):
        return [{"user_id": 999, "successful_count": 5}]

    async def _update_streak_stub(user_id):
        return {"streak_days": 1}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.complete_referral = _noop
    fake_db.get_referral_info = _noop
    fake_db.get_referral_stats = _get_referral_stats_stub
    fake_db.get_top_referrers = _get_top_referrers_stub
    fake_db.record_referral = _record_referral_stub
    fake_db.update_streak_activity = _update_streak_stub

    # Stub out XbirrBot package
    fake_xbirrbot = ModuleType("XbirrBot")
    fake_xbirrbot.app = None

    sys.modules.setdefault("XbirrBot", fake_xbirrbot)
    sys.modules["XbirrBot.utils.database"] = fake_db
    sys.modules.setdefault("XbirrBot.utils.database.database", ModuleType("XbirrBot.utils.database.database"))

    spec = spec_from_file_location("referral_test_module", REFERRAL_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── Tests ────────────────────────────────────────────────────────────


def test_get_referral_home_text_contains_stats():
    mod = _load_referral_module()

    async def stats_fn(user_id):
        return {"total": 5, "successful": 3, "pending": 2}

    async def top_fn(limit=1):
        return []

    text = asyncio.run(
        mod.get_referral_home_text(
            user_id=12345,
            get_referral_stats_fn=stats_fn,
            get_top_referrers_fn=top_fn,
        )
    )

    assert "https://t.me/xbirrbot?start=ref_12345" in text
    assert "Total referred:    5" in text
    assert "Successful (paid): 3" in text
    assert "Pending:           2" in text
    assert "+15 🪙 earned" in text  # 3 * 5


def test_get_referral_home_text_includes_top_referrer():
    mod = _load_referral_module()

    async def stats_fn(user_id):
        return {"total": 0, "successful": 0, "pending": 0}

    async def top_fn(limit=1):
        return [{"user_id": 777, "display_name": "Alice", "successful_count": 9}]

    text = asyncio.run(
        mod.get_referral_home_text(
            user_id=42,
            get_referral_stats_fn=stats_fn,
            get_top_referrers_fn=top_fn,
        )
    )

    assert "Alice" in text
    assert "9 successful" in text
    assert "+50 🪙 bonus!" in text


def test_get_referral_list_text_empty():
    mod = _load_referral_module()

    async def empty_fn(user_id):
        return []

    text = asyncio.run(mod.get_referral_list_text(user_id=1, referrals_fn=empty_fn))
    assert "No referrals yet" in text


def test_get_referral_list_text_with_entries():
    mod = _load_referral_module()

    async def referrals_fn(user_id):
        return [
            {
                "referred_user_id": 101,
                "display_name": "Bob",
                "created_at": "2026-03-16T14:00:00",
                "status": "completed",
            },
            {
                "referred_user_id": 102,
                "display_name": None,
                "created_at": "2026-03-15T11:30:00",
                "status": "pending",
            },
        ]

    text = asyncio.run(mod.get_referral_list_text(user_id=1, referrals_fn=referrals_fn))

    assert "Bob" in text
    assert "✅ Paid" in text
    assert "⏳ Pending first play" in text
    assert "User 102" in text
    assert "1." in text
    assert "2." in text


def test_get_referral_list_text_pending_footer():
    mod = _load_referral_module()

    async def referrals_fn(user_id):
        return [
            {"referred_user_id": 200, "display_name": "Carol", "created_at": "2026-03-17T10:00:00", "status": "pending"},
        ]

    text = asyncio.run(mod.get_referral_list_text(user_id=1, referrals_fn=referrals_fn))
    assert "≥5 ETB payment" in text


def test_handle_referral_start_invalid_id():
    """Non-integer referrer IDs must be silently ignored."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    class FakeUser:
        id = 500

    class FakeMessage:
        from_user = FakeUser()

    # patch record_referral
    mod.record_referral = record_fn
    asyncio.run(mod.handle_referral_start(None, FakeMessage(), "not_a_number"))
    assert calls == []


def test_handle_referral_start_valid_id():
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    class FakeUser:
        id = 500

    class FakeMessage:
        from_user = FakeUser()

    mod.record_referral = record_fn
    asyncio.run(mod.handle_referral_start(None, FakeMessage(), "123"))
    assert calls == [(500, 123)]


def test_referral_reward_constant():
    mod = _load_referral_module()
    assert mod.XCOIN_REFERRAL_REWARD == 5


def test_build_referral_home_keyboard_copy_text_button():
    """Copy link (CopyTextButton) and Share link must be on the same row, side by side."""
    from pyrogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

    mod = _load_referral_module()
    kb = mod.build_referral_home_keyboard(99999)

    assert isinstance(kb, InlineKeyboardMarkup)

    # Find the row that contains the Copy link button
    copy_row = next(
        (row for row in kb.inline_keyboard if any("Copy link" in b.text for b in row)),
        None,
    )
    assert copy_row is not None, "'Copy link' button not found in any keyboard row"

    copy_btn = next(b for b in copy_row if "Copy link" in b.text)
    share_btn = next((b for b in copy_row if "Share link" in b.text), None)

    # Both buttons must be in the same row
    assert share_btn is not None, "'Share link' button must be on the same row as 'Copy link'"

    # Copy link must use CopyTextButton with the full https:// referral link
    assert copy_btn.copy_text is not None, "Copy link button must use CopyTextButton"
    assert isinstance(copy_btn.copy_text, CopyTextButton)
    assert copy_btn.copy_text.text == "https://t.me/xbirrbot?start=ref_99999"

    # Share link must be a URL button containing the user_id
    assert share_btn.url is not None
    assert "99999" in share_btn.url


def test_build_referral_home_keyboard_share_url_is_encoded():
    """Share link URL must have no raw spaces or unencoded special characters."""
    from pyrogram.types import InlineKeyboardMarkup

    mod = _load_referral_module()
    kb = mod.build_referral_home_keyboard(42)

    share_row = next(
        (row for row in kb.inline_keyboard if any("Share link" in b.text for b in row)),
        None,
    )
    assert share_row is not None, "'Share link' button not found"
    share_btn = next(b for b in share_row if "Share link" in b.text)

    url = share_btn.url
    assert url is not None
    # No raw spaces allowed in the URL
    assert " " not in url, f"Share URL contains unencoded space: {url!r}"
    # The text parameter must appear and be encoded (no em dash literal)
    assert "—" not in url, f"Share URL contains unencoded em dash: {url!r}"
    # Must still contain the user id encoded somewhere
    assert "42" in url


def test_build_referral_home_keyboard_link_uses_https():
    """Referral link in text must use https:// prefix for auto-linking in Telegram."""
    mod = _load_referral_module()

    async def stats_fn(user_id):
        return {"total": 0, "successful": 0, "pending": 0}

    async def top_fn(limit=1):
        return []

    text = asyncio.run(
        mod.get_referral_home_text(
            user_id=777,
            get_referral_stats_fn=stats_fn,
            get_top_referrers_fn=top_fn,
        )
    )

    assert "https://t.me/xbirrbot?start=ref_777" in text
