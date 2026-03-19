from XbirrBot.plugins.wallet.helpers import get_method_label
from XbirrBot.utils.database import (
    add_user_transaction,
    add_withdraw_request,
    adjust_user_balances,
    approve_withdraw_request,
    get_user_profile,
    is_txid_used,
    mark_txid_used,
)
from XbirrBot.utils.external.verifier import verify_transaction


async def process_deposit(
    user_id: int,
    method: str,
    txid: str,
    verify_fn=verify_transaction,
    adjust_balance_fn=adjust_user_balances,
    add_transaction_fn=add_user_transaction,
    is_txid_used_fn=is_txid_used,
    mark_txid_used_fn=mark_txid_used,
) -> dict:
    if len(txid) > 64:
        return {
            "status": "failed",
            "reason": "TxID must be 64 characters or fewer.",
        }

    if await is_txid_used_fn(txid):
        return {
            "status": "failed",
            "reason": "This TxID has already been used for a deposit.",
        }

    verification = verify_fn(txid)
    if verification.get("status") != "success":
        return {
            "status": "failed",
            "reason": verification.get("reason", "Verification failed"),
        }

    amount = float(verification.get("amount", 0))
    if amount <= 0:
        return {"status": "failed", "reason": "Invalid verified amount"}

    profile = await adjust_balance_fn(user_id, etb_delta=amount)
    method_label = get_method_label(method)
    await add_transaction_fn(
        user_id,
        f"Deposit ({method_label})",
        amount,
        "ETB",
        "verified",
    )
    await mark_txid_used_fn(txid, user_id)
    return {
        "status": "success",
        "amount": amount,
        "method": method_label,
        "txid": txid,
        "new_balance": float(profile.get("etb_balance", 0)),
    }


async def request_withdrawal(
    user_id: int,
    amount: float,
    method: str,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_withdraw_request_fn=add_withdraw_request,
    add_transaction_fn=add_user_transaction,
) -> dict:
    profile = await get_profile_fn(user_id)
    linked_account = (profile.get(method) or "").strip()
    balance = float(profile.get("etb_balance", 0))
    if not linked_account:
        return {"status": "failed", "reason": "No linked payout account for this method."}
    if amount < 10:
        return {"status": "failed", "reason": "Minimum withdrawal is 10 ETB."}
    if amount > balance:
        return {"status": "failed", "reason": "Insufficient balance."}

    updated = await adjust_balance_fn(user_id, etb_delta=-amount)
    request = await add_withdraw_request_fn(user_id, amount, method, linked_account)
    method_label = get_method_label(method)
    await add_transaction_fn(
        user_id,
        f"Withdrawal request ({method_label})",
        amount,
        "ETB",
        "pending_manual_review",
    )
    return {
        "status": "success",
        "reference": request["reference"],
        "amount": amount,
        "method": method_label,
        "account": linked_account,
        "remaining_balance": float(updated.get("etb_balance", 0)),
    }


async def manual_verify_withdrawal(
    reference: str,
    admin_id: int,
    approved: bool = True,
    approve_withdraw_fn=approve_withdraw_request,
):
    return await approve_withdraw_fn(reference, admin_id, approved=approved)
