from XbirrBot.plugins.wallet.helpers import get_method_label
from XbirrBot.utils.database import (
    add_user_transaction,
    add_withdraw_request,
    adjust_user_balances,
    approve_withdraw_request,
    complete_referral,
    get_referral_info,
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
    get_referral_info_fn=get_referral_info,
    complete_referral_fn=complete_referral,
) -> dict:
    """Verify a user-submitted TxID and credit ETB to their balance on success.

    The TxID is validated via ``verify_fn`` (mocked in tests).  If verification
    succeeds and the TxID has not been used before, the user's ETB balance is
    incremented and the transaction is recorded.

    After a successful deposit this function also checks whether the user was
    referred by another user.  If a *pending* referral exists, it is completed
    immediately: both the referred user and the referrer each receive
    ``XCOIN_REFERRAL_REWARD`` XCoins.  The caller receives a
    ``referral_completed`` key in the return dict that can be used to notify
    both parties.

    Args:
        user_id: Telegram user ID of the depositing user.
        method: Payment method identifier (``"telebirr"`` or ``"cbe"``).
        txid: Transaction ID string provided by the user; must be ≤ 64 chars.
            In simulation mode the verifier accepts any string of ≥ 6 chars
            that does not contain the substring ``"FAIL"``.  Production
            integrations may impose additional format requirements.
        verify_fn: Callable used to verify the transaction; defaults to the
            production verifier.
        adjust_balance_fn: DB helper to increment ETB balance.
        add_transaction_fn: DB helper to record the transaction.
        is_txid_used_fn: DB helper to check for duplicate TxIDs.
        mark_txid_used_fn: DB helper to mark a TxID as consumed.
        get_referral_info_fn: DB helper to look up a pending referral record.
        complete_referral_fn: DB helper to credit referral XCoins to both
            parties and mark the referral as completed.

    Returns:
        A dict with ``status`` (``"success"`` or ``"failed"``) and, on
        success, ``amount``, ``method``, ``txid``, ``new_balance``, and
        optionally ``referral_completed`` (a dict with ``referrer_id``,
        ``referred_id``, and ``xcoin_reward`` when a referral was activated).
    """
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

    result = {
        "status": "success",
        "amount": amount,
        "method": method_label,
        "txid": txid,
        "new_balance": float(profile.get("etb_balance", 0)),
    }

    # Complete any pending referral for this user on their first deposit.
    referral_doc = await get_referral_info_fn(user_id)
    if referral_doc and referral_doc.get("status") == "pending":
        referral_result = await complete_referral_fn(user_id)
        if referral_result.get("status") == "success":
            from XbirrBot.utils.database.database import XCOIN_REFERRAL_REWARD  # noqa: PLC0415
            result["referral_completed"] = {
                "referrer_id": referral_result["referrer_id"],
                "referred_id": referral_result["referred_id"],
                "xcoin_reward": XCOIN_REFERRAL_REWARD,
            }

    return result


async def request_withdrawal(
    user_id: int,
    amount: float,
    method: str,
    get_profile_fn=get_user_profile,
    adjust_balance_fn=adjust_user_balances,
    add_withdraw_request_fn=add_withdraw_request,
    add_transaction_fn=add_user_transaction,
) -> dict:
    """Deduct ETB and queue a manual-review withdrawal request.

    The ETB amount is deducted immediately and a withdrawal record is created
    with ``pending_manual_review`` status.  A sudo user must later call
    ``manual_verify_withdrawal`` to approve or reject the request.

    Args:
        user_id: Telegram user ID of the withdrawing user.
        amount: Amount of ETB to withdraw; must be ≥ 10 and ≤ current balance.
        method: Payout method identifier (``"telebirr"`` or ``"cbe"``); the
            linked account number is looked up from the user's profile.
        get_profile_fn: DB helper to load the user profile.
        adjust_balance_fn: DB helper to decrement ETB balance.
        add_withdraw_request_fn: DB helper to create the withdrawal record.
        add_transaction_fn: DB helper to record the transaction.

    Returns:
        A dict with ``status`` (``"success"`` or ``"failed"``) and, on
        success, ``reference``, ``amount``, ``method``, ``account``, and
        ``remaining_balance``.
    """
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
