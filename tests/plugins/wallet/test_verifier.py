import logging
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


VERIFIER_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "utils"
    / "external"
    / "verifier.py"
)

spec = spec_from_file_location("wallet_verifier", VERIFIER_PATH)
verifier_module = module_from_spec(spec)
spec.loader.exec_module(verifier_module)
verify_transaction = verifier_module.verify_transaction


def test_verify_transaction_success_parses_amount():
    result = verify_transaction("TELE150XYZ")
    assert result["status"] == "success"
    assert result["amount"] == 150


def test_verify_transaction_failure_for_invalid_txid():
    result = verify_transaction("bad")
    assert result["status"] == "failed"
    assert "Invalid TxID" in result["reason"]


def test_verify_transaction_logs_attempt(caplog):
    caplog.set_level(logging.INFO)
    verify_transaction("CBE999ABC")
    assert any("Wallet verifier attempt" in rec.message for rec in caplog.records)


def test_verify_transaction_accepts_arbitrary_txid_in_simulation():
    """Simulation mode: any TxID >= 6 chars without FAIL should succeed."""
    result = verify_transaction("MYRANDOMPAYREF001")
    assert result["status"] == "success"
    assert result["amount"] >= 5


def test_verify_transaction_rejects_fail_marker():
    """TxIDs containing 'FAIL' are still rejected."""
    result = verify_transaction("TX100FAIL")
    assert result["status"] == "failed"


def test_verify_transaction_defaults_amount_to_100_when_no_digits():
    """When no digits are present the default amount of 100 is used."""
    result = verify_transaction("RANDOMTXID")
    assert result["status"] == "success"
    assert result["amount"] == 100
