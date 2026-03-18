from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HELPERS_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "bot"
    / "start_helpers.py"
)

spec = spec_from_file_location("start_helpers", HELPERS_PATH)
start_helpers = module_from_spec(spec)
spec.loader.exec_module(start_helpers)


build_start_text = start_helpers.build_start_text
is_valid_cbe_account_number = start_helpers.is_valid_cbe_account_number
is_valid_telebirr_number = start_helpers.is_valid_telebirr_number


# i18n dict using the exact values from strings/langs/en.yml so tests
# accurately reflect what users will see.
_STRINGS = {
    "start_new": (
        "🎉 <b>Welcome to xbirr!</b>\n"
        "ወደ xbirr እንኳን ደህና መጡ!\n\n"
        "💸 Pay via Telebirr or CBE\n"
        "🎲 Play games or join lottery\n"
        "🏆 Win real birr or collect XCoins\n\n"
        "💡 Linking your Telebirr/CBE payout method is optional — you can skip now and add it later in Profile."
    ),
    "start_return": (
        "👋 <b>Welcome back, {0}!</b>\n\n"
        "🎯 Ready for your next xbirr round?\n"
        "Use /help for commands and tips from {1}."
    ),
}


def test_build_start_text_for_new_user_mentions_optional_payout_setup():
    text = build_start_text(
        _STRINGS,
        is_new_user=True,
        user_name="Abel",
        bot_mention="@xbirrbot",
    )

    assert "Welcome to xbirr" in text
    assert "optional" in text
    assert "Telebirr/CBE" in text


def test_build_start_text_for_returning_user_mentions_xbirr_round():
    text = build_start_text(
        _STRINGS,
        is_new_user=False,
        user_name="Abel",
        bot_mention="@xbirrbot",
    )

    assert "Welcome back, Abel" in text
    assert "xbirr round" in text


def test_is_valid_telebirr_number_accepts_expected_formats():
    assert is_valid_telebirr_number("0912345678")
    assert is_valid_telebirr_number("+251912345678")


def test_is_valid_cbe_account_number_requires_13_digits():
    assert is_valid_cbe_account_number("1001234567890")
    assert not is_valid_cbe_account_number("100123456789")
    assert not is_valid_cbe_account_number("10012345678901")
