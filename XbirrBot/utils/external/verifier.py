import logging
import re
from typing import Dict


logger = logging.getLogger(__name__)

_AMOUNT_PATTERN = re.compile(r"(\d{1,6})")


def verify_transaction(txid: str) -> Dict[str, object]:
    cleaned = (txid or "").strip().upper()
    logger.info("Wallet verifier attempt: txid=%s", cleaned)

    if not cleaned or len(cleaned) < 6:
        result = {"status": "failed", "reason": "Invalid TxID"}
        logger.warning("Wallet verifier failed: %s", result["reason"])
        return result

    if "FAIL" in cleaned:
        result = {"status": "failed", "reason": "Verifier rejected this TxID"}
        logger.warning("Wallet verifier failed: %s", result["reason"])
        return result

    if not (
        cleaned.startswith("TELE")
        or cleaned.startswith("CBE")
        or cleaned.startswith("TX")
    ):
        result = {"status": "failed", "reason": "Unsupported TxID format"}
        logger.warning("Wallet verifier failed: %s", result["reason"])
        return result

    amount_match = _AMOUNT_PATTERN.search(cleaned)
    amount = int(amount_match.group(1)) if amount_match else 100
    amount = max(amount, 5)
    result = {"status": "success", "amount": amount}
    logger.info("Wallet verifier success: amount=%s", amount)
    return result
