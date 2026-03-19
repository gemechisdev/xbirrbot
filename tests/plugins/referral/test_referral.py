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

_PAGE_SIZE = 10  # must match REFERRAL_LIST_PER_PAGE in referral.py


# ── Fake pyrogram types ───────────────────────────────────────────────

class _FakeCopyTextButton:
    def __init__(self, text=""):
        self.text = text


class _FakeInlineKeyboardButton:
    def __init__(self, text="", callback_data=None, url=None, copy_text=None, **kwargs):
        self.text = text
        self.callback_data = callback_data
        self.url = url
        self.copy_text = copy_text


class _FakeInlineKeyboardMarkup:
    def __init__(self, inline_keyboard):
        self.inline_keyboard = inline_keyboard


def _make_fake_pyrogram():
    """Return (fake_pyrogram, fake_pyrogram_types) modules for sys.modules injection."""
    fake_types = ModuleType("pyrogram.types")
    fake_types.InlineKeyboardButton = _FakeInlineKeyboardButton
    fake_types.InlineKeyboardMarkup = _FakeInlineKeyboardMarkup
    fake_types.CopyTextButton = _FakeCopyTextButton

    class _FakeFilters:
        @staticmethod
        def command(*a, **kw):
            return None

        @staticmethod
        def regex(*a, **kw):
            return None

        private = None

    fake_pyrogram = ModuleType("pyrogram")
    fake_pyrogram.filters = _FakeFilters()
    fake_pyrogram.types = fake_types

    return fake_pyrogram, fake_types


def _load_referral_module():
    """Load the referral module with all heavy dependencies stubbed out."""

    async def _noop(*args, **kwargs):
        return {}

    async def _record_referral_stub(referred, referrer, display_name=None, is_served_fn=None):
        return {"status": "recorded"}

    async def _get_referral_stats_stub(user_id):
        return {"total": 3, "successful": 2, "pending": 1}

    async def _get_top_referrers_stub(limit=10):
        return [{"user_id": 999, "successful_count": 5}]

    async def _update_streak_stub(user_id):
        return {"streak_days": 1}

    async def _is_served_stub(user_id):
        return False

    async def _get_referral_list_page_stub(user_id, page=0, per_page=_PAGE_SIZE):
        return {"referrals": [], "total": 0, "page": 0, "total_pages": 1, "per_page": per_page}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.complete_referral = _noop
    fake_db.get_referral_info = _noop
    fake_db.get_referral_list_page = _get_referral_list_page_stub
    fake_db.get_referral_stats = _get_referral_stats_stub
    fake_db.get_top_referrers = _get_top_referrers_stub
    fake_db.is_served_user = _is_served_stub
    fake_db.record_referral = _record_referral_stub
    fake_db.update_streak_activity = _update_streak_stub

    # Stub out XbirrBot package
    fake_xbirrbot = ModuleType("XbirrBot")
    fake_xbirrbot.app = None

    # Stub language decorators (pass-through)
    def _identity_decorator(fn):
        return fn

    fake_decorators = ModuleType("XbirrBot.utils.decorators.language")
    fake_decorators.language = _identity_decorator
    fake_decorators.languageCB = _identity_decorator

    fake_utils = ModuleType("XbirrBot.utils")
    fake_utils_decorators = ModuleType("XbirrBot.utils.decorators")

    # Stub XbirrBot.logging
    import logging
    fake_logging = ModuleType("XbirrBot.logging")
    fake_logging.LOGGER = logging.getLogger

    # Set up pyrogram stubs so keyboard builders can use InlineKeyboardButton etc.
    fake_pyrogram, fake_pyrogram_types = _make_fake_pyrogram()

    sys.modules["XbirrBot"] = fake_xbirrbot
    sys.modules["XbirrBot.utils.database"] = fake_db
    sys.modules.setdefault("XbirrBot.utils.database.database", ModuleType("XbirrBot.utils.database.database"))
    sys.modules["XbirrBot.logging"] = fake_logging
    sys.modules["XbirrBot.utils"] = fake_utils
    sys.modules["XbirrBot.utils.decorators"] = fake_utils_decorators
    sys.modules["XbirrBot.utils.decorators.language"] = fake_decorators
    sys.modules["pyrogram"] = fake_pyrogram
    sys.modules["pyrogram.types"] = fake_pyrogram_types

    spec = spec_from_file_location("referral_test_module", REFERRAL_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_page_fn(referrals: list):
    """Return a get_page_fn stub that paginates a fixed list of referral dicts."""
    per_page = _PAGE_SIZE

    async def _fn(user_id, page, per_page_arg):
        total = len(referrals)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(0, min(page, total_pages - 1))
        start = page * per_page
        return {
            "referrals": referrals[start: start + per_page],
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "per_page": per_page,
        }

    return _fn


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

    text, page, total_pages = asyncio.run(
        mod.get_referral_list_text(user_id=1, get_page_fn=_make_page_fn([]))
    )
    assert "No referrals yet" in text
    assert page == 0
    assert total_pages == 1


def test_get_referral_list_text_with_entries():
    mod = _load_referral_module()

    referrals = [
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

    text, page, total_pages = asyncio.run(
        mod.get_referral_list_text(user_id=1, get_page_fn=_make_page_fn(referrals))
    )

    assert "Bob" in text
    assert "✅ Paid" in text
    assert "⏳ Pending first play" in text
    assert "User 102" in text
    assert "1." in text
    assert "2." in text


def test_get_referral_list_text_pending_footer():
    mod = _load_referral_module()

    referrals = [
        {"referred_user_id": 200, "display_name": "Carol", "created_at": "2026-03-17T10:00:00", "status": "pending"},
    ]

    text, _, _ = asyncio.run(
        mod.get_referral_list_text(user_id=1, get_page_fn=_make_page_fn(referrals))
    )
    assert "≥5 ETB payment" in text


def test_handle_referral_start_invalid_id():
    """Non-integer referrer IDs must be silently ignored."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    async def not_served(user_id):
        return False

    class FakeUser:
        id = 500
        first_name = "Test"
        last_name = None

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "not_a_number",
            is_served_fn=not_served, record_referral_fn=record_fn,
        )
    )
    assert calls == []


def test_handle_referral_start_valid_id():
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append((referred, referrer, display_name))
        return {"status": "recorded"}

    async def served_status(user_id):
        # Referred user (500) is new; referrer (123) exists in the system.
        return user_id == 123

    class FakeUser:
        id = 500
        first_name = "Alice"
        last_name = None

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "123",
            is_served_fn=served_status, record_referral_fn=record_fn,
        )
    )
    assert calls == [(500, 123, "Alice")]


def test_handle_referral_start_existing_user_skipped():
    """If the clicking user already has an account, referral must be ignored."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    async def already_served(user_id):
        return True  # user is already in the system

    class FakeUser:
        id = 700
        first_name = "Old"
        last_name = "User"

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "200",
            is_served_fn=already_served, record_referral_fn=record_fn,
        )
    )
    # record_referral must NOT have been called
    assert calls == []


def test_handle_referral_start_self_referral_skipped():
    """A user clicking their own referral link must be ignored before any DB call."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    async def not_served(user_id):
        return False

    class FakeUser:
        id = 300
        first_name = "Self"
        last_name = None

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "300",  # same as user_id
            is_served_fn=not_served, record_referral_fn=record_fn,
        )
    )
    assert calls == []


def test_handle_referral_start_display_name_last_name():
    """Full name (first + last) must be stored when last_name is available."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append(display_name)
        return {"status": "recorded"}

    async def served_status(user_id):
        # Referred user (600) is new; referrer (999) exists in the system.
        return user_id == 999

    class FakeUser:
        id = 600
        first_name = "John"
        last_name = "Doe"

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "999",
            is_served_fn=served_status, record_referral_fn=record_fn,
        )
    )
    assert calls == ["John Doe"]


def test_referral_reward_constant():
    mod = _load_referral_module()
    assert mod.XCOIN_REFERRAL_REWARD == 5


def test_handle_referral_start_nonexistent_referrer_skipped():
    """A valid integer referral code for a user not in the system must be rejected."""
    mod = _load_referral_module()
    calls = []

    async def record_fn(referred, referrer, display_name=None, is_served_fn=None):
        calls.append((referred, referrer))
        return {"status": "recorded"}

    async def not_served(user_id):
        # Both users are unknown – referrer does not exist.
        return False

    class FakeUser:
        id = 800
        first_name = "New"
        last_name = None

    class FakeMessage:
        from_user = FakeUser()

    asyncio.run(
        mod.handle_referral_start(
            None, FakeMessage(), "9999",
            is_served_fn=not_served, record_referral_fn=record_fn,
        )
    )
    # Referrer does not exist → referral must NOT be recorded.
    assert calls == []


def test_build_referral_home_keyboard_copy_text_button():
    """Copy link (CopyTextButton) and Share link must be on the same row, side by side."""
    mod = _load_referral_module()
    from pyrogram.types import CopyTextButton, InlineKeyboardButton, InlineKeyboardMarkup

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
    mod = _load_referral_module()
    from pyrogram.types import InlineKeyboardMarkup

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


# ── Pagination tests ─────────────────────────────────────────────────


def test_get_referral_list_text_pagination_second_page():
    """Second page must show items 11-20 with the correct page indicator."""
    mod = _load_referral_module()

    referrals = [
        {
            "referred_user_id": i,
            "display_name": f"User{i}",
            "created_at": "2026-03-16T10:00:00",
            "status": "pending",
        }
        for i in range(1, 22)  # 21 referrals → 3 pages
    ]

    text, page, total_pages = asyncio.run(
        mod.get_referral_list_text(user_id=1, page=1, get_page_fn=_make_page_fn(referrals))
    )

    assert page == 1
    assert total_pages == 3
    assert "Page 2/3" in text
    # Items 11-20 (page 1, start_idx=11) must appear as numbered lines
    assert "11. User11" in text
    assert "20. User20" in text
    # Page 0 numbered entries (1. … 10.) must not appear as standalone line entries.
    # Use the " │ " separator as an anchor to distinguish exact lines from substrings.
    assert "1. User1  │" not in text
    assert "10. User10  │" not in text


def test_get_referral_list_text_single_page_no_nav():
    """Single-page list must return total_pages=1."""
    mod = _load_referral_module()

    referrals = [
        {"referred_user_id": 1, "display_name": "Only", "created_at": "2026-03-17T10:00:00", "status": "completed"},
    ]

    text, page, total_pages = asyncio.run(
        mod.get_referral_list_text(user_id=1, get_page_fn=_make_page_fn(referrals))
    )

    assert total_pages == 1
    assert "Page 1/1" in text


def test_build_referral_list_keyboard_no_nav_on_single_page():
    """No prev/next navigation when there is only one page."""
    mod = _load_referral_module()
    from pyrogram.types import InlineKeyboardMarkup

    kb = mod.build_referral_list_keyboard(page=0, total_pages=1)

    assert isinstance(kb, InlineKeyboardMarkup)
    all_texts = [b.text for row in kb.inline_keyboard for b in row]
    assert "◀ Prev" not in all_texts
    assert "Next ▶" not in all_texts
    assert any("Refresh" in t for t in all_texts)


def test_build_referral_list_keyboard_shows_next_on_first_page():
    """First page of multi-page list shows Next but no Prev."""
    mod = _load_referral_module()
    from pyrogram.types import InlineKeyboardMarkup

    kb = mod.build_referral_list_keyboard(page=0, total_pages=3)

    all_texts = [b.text for row in kb.inline_keyboard for b in row]
    assert "◀ Prev" not in all_texts
    assert "Next ▶" in all_texts


def test_build_referral_list_keyboard_shows_prev_on_last_page():
    """Last page of multi-page list shows Prev but no Next."""
    mod = _load_referral_module()
    from pyrogram.types import InlineKeyboardMarkup

    kb = mod.build_referral_list_keyboard(page=2, total_pages=3)

    all_texts = [b.text for row in kb.inline_keyboard for b in row]
    assert "◀ Prev" in all_texts
    assert "Next ▶" not in all_texts


def test_build_referral_list_keyboard_shows_both_nav_on_middle_page():
    """Middle page shows both Prev and Next buttons."""
    mod = _load_referral_module()
    from pyrogram.types import InlineKeyboardMarkup

    kb = mod.build_referral_list_keyboard(page=1, total_pages=3)

    all_texts = [b.text for row in kb.inline_keyboard for b in row]
    assert "◀ Prev" in all_texts
    assert "Next ▶" in all_texts


def test_build_referral_list_keyboard_callback_data_includes_page():
    """Pagination buttons must encode the target page in callback data."""
    mod = _load_referral_module()
    kb = mod.build_referral_list_keyboard(page=1, total_pages=3)

    all_buttons = [b for row in kb.inline_keyboard for b in row]
    prev_btn = next(b for b in all_buttons if "Prev" in b.text)
    next_btn = next(b for b in all_buttons if "Next" in b.text)

    assert prev_btn.callback_data == "referral_list_0"
    assert next_btn.callback_data == "referral_list_2"


def test_referral_list_per_page_constant():
    mod = _load_referral_module()
    assert mod.REFERRAL_LIST_PER_PAGE == 10
