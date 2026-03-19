import asyncio
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType


XCOIN_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "wallet"
    / "xcoin.py"
)


def _load_xcoin_module():
    import logging as _stdlib_logging

    async def _noop(*args, **kwargs):
        return {}

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.get_user_profile = _noop
    sys.modules["XbirrBot.utils.database"] = fake_db

    fake_xbirrbot_logging = ModuleType("XbirrBot.logging")
    fake_xbirrbot_logging.LOGGER = lambda name: _stdlib_logging.getLogger(name)
    sys.modules["XbirrBot.logging"] = fake_xbirrbot_logging

    spec = spec_from_file_location("xcoin_module_for_tests", XCOIN_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Constants tests
# ---------------------------------------------------------------------------


def test_exchange_rate_is_three():
    xcoin = _load_xcoin_module()
    assert xcoin.XCOIN_PER_ETB == 3


def test_minimum_conversion_is_ten():
    xcoin = _load_xcoin_module()
    assert xcoin.XCOIN_MIN_CONVERT == 10


def test_etb_minimum_conversion_is_five():
    xcoin = _load_xcoin_module()
    assert xcoin.ETB_MIN_CONVERT == 5


# ---------------------------------------------------------------------------
# Conversion logic tests
# ---------------------------------------------------------------------------


def test_convert_below_minimum_rejected():
    """Exactly 10 XCoins (not > 10) must be rejected."""
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"xcoin_balance": 100.0}

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=1,
            xcoin_amount=10.0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "Minimum" in result["reason"]


def test_convert_zero_rejected():
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"xcoin_balance": 100.0}

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=1,
            xcoin_amount=0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"


def test_convert_insufficient_xcoin_balance():
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"xcoin_balance": 5.0}

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=1,
            xcoin_amount=30.0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "Insufficient" in result["reason"]


def test_convert_success_rate_correct():
    """30 XCoins at rate 3 should yield 10.00 ETB."""
    xcoin = _load_xcoin_module()
    balance_state = {"xcoin_balance": 100.0, "etb_balance": 0.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*args, **kwargs):
        pass

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=1,
            xcoin_amount=30.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    assert result["xcoin_spent"] == 30.0
    assert result["etb_received"] == 10.0
    assert balance_state["xcoin_balance"] == 70.0
    assert balance_state["etb_balance"] == 10.0


def test_convert_minimum_allowed_is_eleven():
    """11 XCoins (first value strictly > 10) must succeed."""
    xcoin = _load_xcoin_module()
    balance_state = {"xcoin_balance": 50.0, "etb_balance": 0.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*args, **kwargs):
        pass

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=1,
            xcoin_amount=11.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    assert result["xcoin_spent"] == 11.0
    assert result["etb_received"] == round(11.0 / 3, 2)


def test_convert_records_transaction():
    xcoin = _load_xcoin_module()
    logged = []

    async def get_profile(user_id):
        return {"xcoin_balance": 60.0, "etb_balance": 0.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        return {"xcoin_balance": 60.0 + xcoin_delta, "etb_balance": etb_delta}

    async def add_tx(user_id, action, amount, currency, status):
        logged.append((user_id, action, amount, currency, status))

    asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=7,
            xcoin_amount=30.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )

    assert len(logged) == 1
    uid, action, amount, currency, status = logged[0]
    assert uid == 7
    assert "XCoin" in action
    assert currency == "ETB"
    assert status == "completed"
    assert amount == 10.0


def test_convert_exact_balance_succeeds():
    """User with exactly the requested amount should succeed."""
    xcoin = _load_xcoin_module()
    balance_state = {"xcoin_balance": 30.0, "etb_balance": 0.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=2,
            xcoin_amount=30.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    assert balance_state["xcoin_balance"] == 0.0


def test_convert_returns_updated_balances():
    xcoin = _load_xcoin_module()
    balance_state = {"xcoin_balance": 90.0, "etb_balance": 5.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xcoin.convert_xcoin_to_etb(
            user_id=3,
            xcoin_amount=30.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["new_xcoin_balance"] == 60.0
    assert result["new_etb_balance"] == 15.0


# ---------------------------------------------------------------------------
# ETB → XCoin conversion tests
# ---------------------------------------------------------------------------


def test_convert_etb_below_minimum_rejected():
    """Exactly 5 ETB (not > 5) must be rejected."""
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=1,
            etb_amount=5.0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "Minimum" in result["reason"]


def test_convert_etb_zero_rejected():
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"etb_balance": 100.0}

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=1,
            etb_amount=0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"


def test_convert_etb_insufficient_balance():
    xcoin = _load_xcoin_module()

    async def get_profile(user_id):
        return {"etb_balance": 3.0}

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=1,
            etb_amount=10.0,
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "Insufficient" in result["reason"]


def test_convert_etb_success_rate_correct():
    """6 ETB at rate 3 should yield 18.00 XCoins."""
    xcoin = _load_xcoin_module()
    balance_state = {"etb_balance": 50.0, "xcoin_balance": 0.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*args, **kwargs):
        pass

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=1,
            etb_amount=6.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    assert result["etb_spent"] == 6.0
    assert result["xcoin_received"] == 18.0
    assert balance_state["etb_balance"] == 44.0
    assert balance_state["xcoin_balance"] == 18.0


def test_convert_etb_minimum_allowed_is_six():
    """6 ETB (first value strictly > 5) must succeed."""
    xcoin = _load_xcoin_module()
    balance_state = {"etb_balance": 50.0, "xcoin_balance": 0.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*args, **kwargs):
        pass

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=1,
            etb_amount=6.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["status"] == "success"
    assert result["etb_spent"] == 6.0
    assert result["xcoin_received"] == round(6.0 * 3, 2)


def test_convert_etb_records_transaction():
    xcoin = _load_xcoin_module()
    logged = []

    async def get_profile(user_id):
        return {"etb_balance": 60.0, "xcoin_balance": 0.0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        return {"etb_balance": 60.0 + etb_delta, "xcoin_balance": xcoin_delta}

    async def add_tx(user_id, action, amount, currency, status):
        logged.append((user_id, action, amount, currency, status))

    asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=7,
            etb_amount=6.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )

    assert len(logged) == 1
    uid, action, amount, currency, status = logged[0]
    assert uid == 7
    assert "ETB" in action
    assert currency == "XCoin"
    assert status == "completed"
    assert amount == 18.0


def test_convert_etb_returns_updated_balances():
    xcoin = _load_xcoin_module()
    balance_state = {"etb_balance": 20.0, "xcoin_balance": 5.0}

    async def get_profile(user_id):
        return dict(balance_state)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        balance_state["etb_balance"] += etb_delta
        balance_state["xcoin_balance"] += xcoin_delta
        return dict(balance_state)

    async def add_tx(*a, **k):
        pass

    result = asyncio.run(
        xcoin.convert_etb_to_xcoin(
            user_id=3,
            etb_amount=6.0,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )
    assert result["new_etb_balance"] == 14.0
    assert result["new_xcoin_balance"] == 23.0
