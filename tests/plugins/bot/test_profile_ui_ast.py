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
