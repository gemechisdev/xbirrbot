import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
START_PATH = ROOT / "XbirrBot" / "plugins" / "bot" / "start.py"
MENU_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "menu.py"


def _string_constants(path: Path) -> set[str]:
    module = ast.parse(path.read_text())
    return {
        node.value
        for node in ast.walk(module)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def test_start_main_keyboard_includes_games_callback_button():
    labels = _string_constants(START_PATH)
    assert "🎲 Games" in labels
    assert "🎟 Lottery" in labels
    assert "games_main" in labels
    assert "lottery_main" in labels


def test_games_menu_exposes_lottery_navigation():
    labels = _string_constants(MENU_PATH)
    assert "🎟 Open Lottery" in labels
    assert "lottery_main" in labels
    assert "🔙 Main menu" in labels


def test_games_menu_registers_games_and_lottery_commands():
    source = MENU_PATH.read_text()
    assert 'filters.command("games") & filters.private' in source
    assert 'filters.command("lottery") & filters.private' in source
