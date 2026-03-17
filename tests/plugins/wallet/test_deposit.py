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

    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.add_withdraw_request = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.approve_withdraw_request = _noop
    fake_db.get_user_profile = _noop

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

    result = asyncio.run(
        service.process_deposit(
            user_id=101,
            method="telebirr",
            txid="TELE20260317",
            verify_fn=verify_ok,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )

    assert result["status"] == "success"
    assert result["new_balance"] == 70.0
    assert state["transactions"][0][0] == "Deposit (Telebirr)"


def test_process_deposit_failure_from_verifier():
    service = _load_service_module()

    def verify_fail(txid):
        return {"status": "failed", "reason": "Invalid TxID"}

    result = asyncio.run(
        service.process_deposit(
            user_id=101,
            method="cbe",
            txid="BAD",
            verify_fn=verify_fail,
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

    with pytest.raises(RuntimeError, match="DB unavailable"):
        asyncio.run(
            service.process_deposit(
                user_id=202,
                method="telebirr",
                txid="TELE75TEST",
                verify_fn=verify_ok,
                adjust_balance_fn=adjust_fail,
            )
        )
