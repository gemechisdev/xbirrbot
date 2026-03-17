import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
BALANCE_PY = ROOT / "XbirrBot" / "plugins" / "wallet" / "balance.py"
DEPOSIT_PY = ROOT / "XbirrBot" / "plugins" / "wallet" / "deposit.py"
WITHDRAW_PY = ROOT / "XbirrBot" / "plugins" / "wallet" / "withdraw.py"


def _get_function_node(file_path: Path, function_name: str) -> ast.AsyncFunctionDef:
    module = ast.parse(file_path.read_text())
    for node in module.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name == function_name:
            return node
    raise AssertionError(f"Function {function_name} not found in {file_path}")


def _on_message_group_for_function(file_path: Path, function_name: str) -> int:
    func = _get_function_node(file_path, function_name)
    for decorator in func.decorator_list:
        if not isinstance(decorator, ast.Call):
            continue
        if isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "on_message":
            for keyword in decorator.keywords:
                if keyword.arg == "group" and isinstance(keyword.value, ast.Constant):
                    return keyword.value.value
            return 0
    raise AssertionError(f"on_message decorator missing on {function_name}")


def _has_dict_pop_call(func_node: ast.AST, dict_name: str) -> bool:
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


def test_wallet_main_callback_clears_wallet_flow_state():
    func = _get_function_node(BALANCE_PY, "wallet_main_callback")
    assert _has_dict_pop_call(func, "WALLET_FLOW_STATE")


def test_wallet_deposit_input_runs_after_bot_text_handlers():
    group = _on_message_group_for_function(DEPOSIT_PY, "wallet_deposit_input")
    assert group == 2


def test_wallet_withdraw_input_runs_after_deposit_handler():
    group = _on_message_group_for_function(WITHDRAW_PY, "wallet_withdraw_amount_input")
    assert group == 3
