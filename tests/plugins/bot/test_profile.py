from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HELPERS_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "bot"
    / "profile_helpers.py"
)

spec = spec_from_file_location("profile_helpers", HELPERS_PATH)
profile_helpers = module_from_spec(spec)
spec.loader.exec_module(profile_helpers)


apply_profile_updates = profile_helpers.apply_profile_updates
format_badges_text = profile_helpers.format_badges_text
format_history_text = profile_helpers.format_history_text
format_profile_text = profile_helpers.format_profile_text
validate_payment_value = profile_helpers.validate_payment_value


def test_format_profile_text_displays_user_info_and_xcoin_balance():
    profile = {
        "user_id": 12345,
        "first_name": "Abel",
        "last_name": "K",
        "telebirr": "0912345678",
        "cbe": "1001234567890",
        "etb_balance": 375,
        "xcoin_balance": 145,
        "badges": [{"name": "🥇 First Win", "description": "Won your first game"}],
        "transactions": [
            {"action": "Deposit", "amount": 50, "currency": "ETB", "status": "verified"}
        ],
    }

    text = format_profile_text(profile)

    assert "Name: Abel K" in text
    assert "ID: #12345" in text
    assert "XCoin balance: 145 🪙" in text
    assert "Current ETB balance: 375 ETB" in text
    assert "Deposit — 50 ETB" in text


def test_apply_profile_updates_changes_profile_fields():
    original = {"telebirr": "", "cbe": "", "etb_balance": 0, "xcoin_balance": 0}

    updated = apply_profile_updates(
        original,
        telebirr="0912345678",
        cbe="1001234567890",
        etb_balance=1250,
        xcoin_balance=88,
    )

    assert updated["telebirr"] == "0912345678"
    assert updated["cbe"] == "1001234567890"
    assert updated["etb_balance"] == 1250
    assert updated["xcoin_balance"] == 88
    assert original["xcoin_balance"] == 0


def test_profile_helpers_handle_missing_data_and_invalid_inputs():
    assert "Unknown" in format_profile_text({"user_id": 99})
    assert "No transactions found yet." in format_history_text([])
    assert "not unlocked" in format_badges_text({"badges": []})
    assert not validate_payment_value("telebirr", "123")
    assert not validate_payment_value("cbe", "100123")
