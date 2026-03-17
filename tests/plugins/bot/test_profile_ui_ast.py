import ast
from pathlib import Path


PROFILE_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "bot"
    / "profile.py"
)


def test_profile_keyboard_includes_remove_actions():
    source = PROFILE_PATH.read_text()
    assert "profile_remove_telebirr" in source
    assert "profile_remove_cbe" in source
    assert 'if (profile.get("telebirr") or "").strip()' in source
    assert 'if (profile.get("cbe") or "").strip()' in source


def test_profile_keyboard_uses_two_button_rows_for_main_actions():
    module = ast.parse(PROFILE_PATH.read_text())
    labels = {
        node.value
        for node in ast.walk(module)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert "💳 Edit Telebirr" in labels
    assert "🏦 Edit CBE account" in labels
    assert "📊 Full history" in labels
    assert "🏅 My badges" in labels


def test_profile_cancel_button_is_back_profile():
    module = ast.parse(PROFILE_PATH.read_text())
    labels = [
        node.value
        for node in ast.walk(module)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    assert "🔙 Back profile" in labels


def test_edit_prompt_shows_current_value_context():
    source = PROFILE_PATH.read_text()
    assert "Current: <code>" in source
    assert "Current: Not linked yet." in source
