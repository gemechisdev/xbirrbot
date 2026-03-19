import asyncio
import pytest
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType


SERVICE_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "wallet"
    / "service.py"
)


def _load_service_module():
    fake_helpers = ModuleType("XbirrBot.plugins.wallet.helpers")
    fake_helpers.get_method_label = lambda method: "Telebirr" if method == "telebirr" else "CBE"

    async def _noop(*args, **kwargs):
        return {}

    async def _is_txid_used_stub(txid):
        return False

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.add_withdraw_request = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.approve_withdraw_request = _noop
    fake_db.get_user_profile = _noop
    fake_db.is_txid_used = _is_txid_used_stub
    fake_db.mark_txid_used = _noop

    fake_verifier = ModuleType("XbirrBot.utils.external.verifier")
    fake_verifier.verify_transaction = lambda txid: {"status": "failed", "reason": "stub"}

    sys.modules["XbirrBot.plugins.wallet.helpers"] = fake_helpers
    sys.modules["XbirrBot.utils.database"] = fake_db
    sys.modules["XbirrBot.utils.external.verifier"] = fake_verifier

    spec = spec_from_file_location("wallet_service_test_deposit", SERVICE_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_process_deposit_success_updates_balance_and_transaction():
    service = _load_service_module()
    state = {"etb_balance": 20.0, "transactions": []}

    def verify_ok(txid):
        return {"status": "success", "amount": 50}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        state["etb_balance"] += etb_delta
        return {"etb_balance": state["etb_balance"]}

    async def add_tx(user_id, action, amount, currency, status):
        state["transactions"].append((action, amount, currency, status))

    async def not_used(txid):
        return False

    async def mark_used(txid, user_id):
        pass

    result = asyncio.run(
        service.process_deposit(
            user_id=101,
            method="telebirr",
            txid="TELE20260317",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
        )
    )

    assert result["status"] == "success"
    assert result["new_balance"] == 70.0
    assert state["transactions"][0][0] == "Deposit (Telebirr)"


def test_process_deposit_failure_from_verifier():
    service = _load_service_module()

    def verify_fail(txid):
        return {"status": "failed", "reason": "Invalid TxID"}

    async def not_used(txid):
        return False

    result = asyncio.run(
        service.process_deposit(
            user_id=101,
            method="cbe",
            txid="BAD",
            verify_fn=verify_fail,
            is_txid_used_fn=not_used,
        )
    )

    assert result == {"status": "failed", "reason": "Invalid TxID"}


def test_process_deposit_propagates_db_exception():
    """When the DB balance-update raises, the exception must propagate so the
    handler layer can catch it and reply to the user (instead of silent failure)."""
    service = _load_service_module()

    def verify_ok(txid):
        return {"status": "success", "amount": 75}

    async def adjust_fail(user_id, etb_delta=0, xcoin_delta=0):
        raise RuntimeError("DB unavailable")

    async def not_used(txid):
        return False

    async def mark_used(txid, user_id):
        pass

    with pytest.raises(RuntimeError, match="DB unavailable"):
        asyncio.run(
            service.process_deposit(
                user_id=202,
                method="telebirr",
                txid="TELE75TEST",
                verify_fn=verify_ok,
                adjust_balance_fn=adjust_fail,
                is_txid_used_fn=not_used,
                mark_txid_used_fn=mark_used,
            )
        )


def test_process_deposit_rejects_duplicate_txid():
    """The same TxID must never be verified twice."""
    service = _load_service_module()

    def verify_ok(txid):
        return {"status": "success", "amount": 100}

    async def already_used(txid):
        return True

    result = asyncio.run(
        service.process_deposit(
            user_id=303,
            method="telebirr",
            txid="TELE999USED",
            verify_fn=verify_ok,
            is_txid_used_fn=already_used,
        )
    )

    assert result["status"] == "failed"
    assert "already been used" in result["reason"]


def test_process_deposit_marks_txid_used_on_success():
    """After a successful deposit, the TxID must be recorded as used."""
    service = _load_service_module()
    marked = []

    def verify_ok(txid):
        return {"status": "success", "amount": 20}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        return {"etb_balance": etb_delta}

    async def add_tx(*args, **kwargs):
        pass

    async def not_used(txid):
        return False

    async def mark_used(txid, user_id):
        marked.append(txid)

    asyncio.run(
        service.process_deposit(
            user_id=404,
            method="cbe",
            txid="CBE20ABC",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
        )
    )

    assert marked == ["CBE20ABC"]


def test_process_deposit_rejects_txid_over_64_chars():
    """TxIDs longer than 64 characters must be rejected before verification."""
    service = _load_service_module()

    verify_calls = []

    def verify_ok(txid):
        verify_calls.append(txid)
        return {"status": "success", "amount": 10}

    async def not_used(txid):
        return False

    long_txid = "T" * 65

    result = asyncio.run(
        service.process_deposit(
            user_id=505,
            method="telebirr",
            txid=long_txid,
            verify_fn=verify_ok,
            is_txid_used_fn=not_used,
        )
    )

    assert result["status"] == "failed"
    assert "64" in result["reason"]
    # Verifier must NOT have been called
    assert verify_calls == []


def test_process_deposit_accepts_txid_exactly_64_chars():
    """A TxID of exactly 64 characters must pass the length check."""
    service = _load_service_module()

    def verify_ok(txid):
        return {"status": "success", "amount": 10}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        return {"etb_balance": etb_delta}

    async def add_tx(*args, **kwargs):
        pass

    async def not_used(txid):
        return False

    async def mark_used(txid, user_id):
        pass

    txid_64 = "A" * 64

    result = asyncio.run(
        service.process_deposit(
            user_id=506,
            method="cbe",
            txid=txid_64,
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
        )
    )

    assert result["status"] == "success"
