import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
START_PATH = ROOT / "XbirrBot" / "plugins" / "bot" / "start.py"
GAMES_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "games.py"
LOTTERY_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "lottery.py"
XO_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "xo.py"
RPS_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "rps.py"
NG_PATH = ROOT / "XbirrBot" / "plugins" / "games" / "number_guess.py"


def _string_constants(path: Path) -> set[str]:
    module = ast.parse(path.read_text())
    return {
        node.value
        for node in ast.walk(module)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def test_start_main_keyboard_includes_games_and_lottery_buttons():
    labels = _string_constants(START_PATH)
    assert "🎲 Games" in labels
    assert "🎟 Lottery" in labels
    assert "games_main" in labels
    assert "lottery_main" in labels


def test_games_menu_has_correct_buttons():
    labels = _string_constants(GAMES_PATH)
    assert "🔴 XO (Tic-Tac-Toe) – 5 ETB" in labels
    assert "xo_main" in labels
    assert "✂️ Rock-Paper-Scissors – 5 ETB" in labels
    assert "rps_main" in labels
    assert "🔢 Number Guess (1–100) – 5 ETB" in labels
    assert "numguess_main" in labels
    assert "🚧 More games soon..." in labels
    assert "games_coming_soon" in labels
    assert "🔙 Main menu" in labels
    assert "start_back" in labels


def test_games_and_lottery_commands_registered():
    source = GAMES_PATH.read_text()
    lottery_source = LOTTERY_PATH.read_text()
    assert 'filters.command("games") & filters.private' in source
    assert 'filters.command("lottery") & filters.private' in lottery_source


def test_xo_balance_selector_callbacks_present():
    """Balance selection handler regex patterns must be present in xo.py."""
    source = XO_PATH.read_text()
    assert "^xo_random:(etb|xcoin)$" in source
    assert "^xo_invite:(etb|xcoin)$" in source


def test_rps_balance_selector_callbacks_present():
    """Balance selection handler regex patterns must be present in rps.py."""
    source = RPS_PATH.read_text()
    assert "^rps_random:(etb|xcoin)$" in source
    assert "^rps_invite:(etb|xcoin)$" in source


def test_ng_balance_selector_callbacks_present():
    """Balance selection handler regex patterns must be present in number_guess.py."""
    source = NG_PATH.read_text()
    assert "^ng_random:(etb|xcoin)$" in source
    assert "^ng_invite:(etb|xcoin)$" in source
