import re
from typing import Dict

from XbirrBot.logging import LOGGER

_AMOUNT_PATTERN = re.compile(r"(\d{1,6})")


def _validate_result(result: Dict[str, object]) -> Dict[str, object]:
    """Validate that a verifier result dict has the required shape.

    Ensures callers can safely access ``result["status"]`` and, on success,
    ``result["amount"]`` without KeyError.  If the dict is malformed the
    function returns a normalised failure result.
    """
    if not isinstance(result, dict) or "status" not in result:
        LOGGER(__name__).error("Verifier returned unexpected payload: %r", result)
        return {"status": "failed", "reason": "Unexpected verifier response"}
    if result["status"] == "success" and not isinstance(result.get("amount"), (int, float)):
        LOGGER(__name__).error("Verifier success payload missing valid 'amount': %r", result)
        return {"status": "failed", "reason": "Verifier response missing amount"}
    return result


def verify_transaction(txid: str) -> Dict[str, object]:
    cleaned = (txid or "").strip().upper()
    LOGGER(__name__).info("Wallet verifier attempt: txid=%s", cleaned)

    if not cleaned or len(cleaned) < 6:
        result = {"status": "failed", "reason": "Invalid TxID"}
        LOGGER(__name__).warning("Wallet verifier failed: %s", result["reason"])
        return _validate_result(result)

    if "FAIL" in cleaned:
        result = {"status": "failed", "reason": "Verifier rejected this TxID"}
        LOGGER(__name__).warning("Wallet verifier failed: %s", result["reason"])
        return _validate_result(result)

    # Simulation mode: accept any TxID that is long enough and not explicitly
    # marked as a failure.  In production this block would call a real payment
    # gateway API instead.  The response from that API must be validated with
    # ``_validate_result`` before accessing any keys.
    amount_match = _AMOUNT_PATTERN.search(cleaned)
    amount = int(amount_match.group(1)) if amount_match else 100
    amount = max(amount, 5)
    result = {"status": "success", "amount": amount}
    LOGGER(__name__).info("Wallet verifier success: amount=%s", amount)
    return _validate_result(result)
