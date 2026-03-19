import asyncio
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
        return None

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

    spec = spec_from_file_location("wallet_service_test_withdraw", SERVICE_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_request_withdrawal_success_and_manual_verification():
    service = _load_service_module()
    profile = {"etb_balance": 100.0, "telebirr": "0912345678", "cbe": ""}

    async def get_profile(user_id):
        return dict(profile)

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        profile["etb_balance"] += etb_delta
        return {"etb_balance": profile["etb_balance"]}

    async def add_request(user_id, amount, method, account_value):
        return {"reference": "WD-20260317-0001"}

    async def add_tx(user_id, action, amount, currency, status):
        return None

    result = asyncio.run(
        service.request_withdrawal(
            user_id=99,
            amount=30,
            method="telebirr",
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_withdraw_request_fn=add_request,
            add_transaction_fn=add_tx,
        )
    )

    assert result["status"] == "success"
    assert result["remaining_balance"] == 70.0
    assert result["reference"] == "WD-20260317-0001"

    async def approve(reference, admin_id, approved=True):
        return {"reference": reference, "status": "approved", "processed_by": admin_id}

    approved = asyncio.run(
        service.manual_verify_withdrawal(
            "WD-20260317-0001",
            admin_id=7,
            approved=True,
            approve_withdraw_fn=approve,
        )
    )
    assert approved["status"] == "approved"


def test_request_withdrawal_fails_for_unlinked_method():
    service = _load_service_module()

    async def get_profile(user_id):
        return {"etb_balance": 100.0, "telebirr": "", "cbe": ""}

    result = asyncio.run(
        service.request_withdrawal(
            user_id=99,
            amount=20,
            method="telebirr",
            get_profile_fn=get_profile,
        )
    )
    assert result["status"] == "failed"
    assert "No linked payout account" in result["reason"]
