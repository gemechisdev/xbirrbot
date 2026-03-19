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

    async def _get_referral_info_stub(user_id):
        return None  # no pending referral by default

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.add_withdraw_request = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.approve_withdraw_request = _noop
    fake_db.complete_referral = _noop
    fake_db.get_referral_info = _get_referral_info_stub
    fake_db.get_user_profile = _noop
    fake_db.is_txid_used = _is_txid_used_stub
    fake_db.mark_txid_used = _noop

    # Stub the database sub-module that exposes XCOIN_REFERRAL_REWARD
    fake_db_module = ModuleType("XbirrBot.utils.database.database")
    fake_db_module.XCOIN_REFERRAL_REWARD = 5

    fake_verifier = ModuleType("XbirrBot.utils.external.verifier")
    fake_verifier.verify_transaction = lambda txid: {"status": "failed", "reason": "stub"}

    sys.modules["XbirrBot.plugins.wallet.helpers"] = fake_helpers
    sys.modules["XbirrBot.utils.database"] = fake_db
    sys.modules["XbirrBot.utils.database.database"] = fake_db_module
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


def test_process_deposit_completes_pending_referral():
    """A successful deposit with a pending referral must complete the referral."""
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

    # Pending referral record for the depositing user
    async def get_referral_info_pending(user_id):
        return {"referred_user_id": user_id, "referrer_user_id": 999, "status": "pending"}

    complete_calls = []

    async def complete_referral_fn(user_id):
        complete_calls.append(user_id)
        return {"status": "success", "referrer_id": 999, "referred_id": user_id}

    result = asyncio.run(
        service.process_deposit(
            user_id=700,
            method="telebirr",
            txid="TELEBONUS",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
            get_referral_info_fn=get_referral_info_pending,
            complete_referral_fn=complete_referral_fn,
        )
    )

    assert result["status"] == "success"
    # complete_referral must have been called once for the depositing user
    assert complete_calls == [700]
    # Result must carry referral info for the handler to send notifications
    assert result["referral_completed"]["referrer_id"] == 999
    assert result["referral_completed"]["referred_id"] == 700
    assert result["referral_completed"]["xcoin_reward"] == 5


def test_process_deposit_no_referral_result_when_no_pending():
    """When there is no pending referral, the result must NOT include referral_completed."""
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

    async def get_referral_info_none(user_id):
        return None  # no referral

    complete_calls = []

    async def complete_referral_fn(user_id):
        complete_calls.append(user_id)
        return {"status": "success", "referrer_id": 999, "referred_id": user_id}

    result = asyncio.run(
        service.process_deposit(
            user_id=701,
            method="telebirr",
            txid="TELEBONUSNONE",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
            get_referral_info_fn=get_referral_info_none,
            complete_referral_fn=complete_referral_fn,
        )
    )

    assert result["status"] == "success"
    assert "referral_completed" not in result
    assert complete_calls == []


def test_process_deposit_does_not_complete_already_completed_referral():
    """An already-completed referral must NOT trigger complete_referral again."""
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

    async def get_referral_info_done(user_id):
        return {"referred_user_id": user_id, "referrer_user_id": 999, "status": "completed"}

    complete_calls = []

    async def complete_referral_fn(user_id):
        complete_calls.append(user_id)
        return {"status": "already_completed"}

    result = asyncio.run(
        service.process_deposit(
            user_id=702,
            method="telebirr",
            txid="TELEALREADYDONE",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            is_txid_used_fn=not_used,
            mark_txid_used_fn=mark_used,
            get_referral_info_fn=get_referral_info_done,
            complete_referral_fn=complete_referral_fn,
        )
    )

    assert result["status"] == "success"
    assert "referral_completed" not in result
    # complete_referral_fn must NOT have been called since status != "pending"
    assert complete_calls == []
