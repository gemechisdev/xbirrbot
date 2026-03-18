"""Tests verifying that states are cleared on navigation changes and slash commands."""
import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
PROFILE_PY = ROOT / "XbirrBot" / "plugins" / "bot" / "profile.py"
START_PY = ROOT / "XbirrBot" / "plugins" / "bot" / "start.py"


def _get_function_node(file_path: Path, function_name: str) -> ast.AsyncFunctionDef:
    module = ast.parse(file_path.read_text())
    for node in ast.walk(module):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == function_name:
            return node
    raise AssertionError(f"Function {function_name} not found in {file_path}")


def _has_dict_pop_call(func_node: ast.AST, dict_name: str) -> bool:
    """Return True if func_node contains a `dict_name.pop(...)` call."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "pop"
            and isinstance(func.value, ast.Name)
            and func.value.id == dict_name
        ):
            return True
    return False


def _has_startswith_slash_check(func_node: ast.AST) -> bool:
    """Return True if func_node checks message.text.startswith('/') (or "/")."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "startswith"):
            continue
        if node.args and isinstance(node.args[0], ast.Constant):
            if node.args[0].value == "/":
                return True
    return False


# ── profile_main_callback ────────────────────────────────────────────────────

def test_profile_main_callback_clears_profile_edit_state():
    """Navigating back to profile must clear any pending profile edit state."""
    func = _get_function_node(PROFILE_PY, "profile_main_callback")
    assert _has_dict_pop_call(func, "PROFILE_EDIT_STATE"), (
        "profile_main_callback must call PROFILE_EDIT_STATE.pop() "
        "so the edit flow is cancelled when the user navigates back."
    )


# ── start_back_callback ──────────────────────────────────────────────────────

def test_start_back_callback_clears_onboarding_payout_state():
    """Navigating back to the main menu must clear any pending onboarding state."""
    func = _get_function_node(START_PY, "start_back_callback")
    assert _has_dict_pop_call(func, "ONBOARDING_PAYOUT_STATE"), (
        "start_back_callback must call ONBOARDING_PAYOUT_STATE.pop() "
        "so the onboarding flow is cancelled when the user navigates back."
    )


def test_start_back_callback_clears_wallet_flow_state():
    """Navigating back to the main menu must clear any pending wallet deposit/withdraw state."""
    func = _get_function_node(START_PY, "start_back_callback")
    assert _has_dict_pop_call(func, "WALLET_FLOW_STATE"), (
        "start_back_callback must call WALLET_FLOW_STATE.pop() "
        "so a pending deposit or withdrawal input is cancelled when the user goes to the main menu."
    )


def test_start_back_callback_clears_profile_edit_state():
    """Navigating back to the main menu must clear any pending profile edit state."""
    func = _get_function_node(START_PY, "start_back_callback")
    assert _has_dict_pop_call(func, "PROFILE_EDIT_STATE"), (
        "start_back_callback must call PROFILE_EDIT_STATE.pop() "
        "so a pending Telebirr/CBE edit is cancelled when the user goes to the main menu."
    )


# ── profile_edit_input ───────────────────────────────────────────────────────

def test_profile_edit_input_exits_on_slash_command():
    """Sending a command while in the edit flow must cancel the flow, not validate."""
    func = _get_function_node(PROFILE_PY, "profile_edit_input")
    assert _has_startswith_slash_check(func), (
        "profile_edit_input must detect slash commands (startswith('/')) "
        "and exit the flow without showing a validation error."
    )


def test_profile_edit_input_pops_state_on_slash_command():
    """The command check in profile_edit_input must remove the user from state."""
    func = _get_function_node(PROFILE_PY, "profile_edit_input")
    assert _has_dict_pop_call(func, "PROFILE_EDIT_STATE"), (
        "profile_edit_input must call PROFILE_EDIT_STATE.pop() "
        "when a slash command is detected, so future messages are not validated."
    )


# ── onboarding_payout_input ──────────────────────────────────────────────────

def test_onboarding_payout_input_exits_on_slash_command():
    """Sending a command while in the onboarding flow must cancel the flow."""
    func = _get_function_node(START_PY, "onboarding_payout_input")
    assert _has_startswith_slash_check(func), (
        "onboarding_payout_input must detect slash commands (startswith('/')) "
        "and exit the flow without showing a validation error."
    )


def test_onboarding_payout_input_pops_state_on_slash_command():
    """The command check in onboarding_payout_input must remove the user from state."""
    func = _get_function_node(START_PY, "onboarding_payout_input")
    assert _has_dict_pop_call(func, "ONBOARDING_PAYOUT_STATE"), (
        "onboarding_payout_input must call ONBOARDING_PAYOUT_STATE.pop() "
        "when a slash command is detected."
    )
