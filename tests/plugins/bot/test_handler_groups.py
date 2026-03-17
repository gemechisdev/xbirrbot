import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def _on_message_group_for_function(file_path: Path, function_name: str) -> int:
    module = ast.parse(file_path.read_text())

    for node in module.body:
        if not isinstance(node, ast.AsyncFunctionDef) or node.name != function_name:
            continue

        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue

            if (
                isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "on_message"
            ):
                for keyword in decorator.keywords:
                    if keyword.arg == "group" and isinstance(keyword.value, ast.Constant):
                        return keyword.value.value
                return 0

    raise AssertionError(f"Function {function_name} not found in {file_path}")


def test_profile_edit_input_is_registered_after_command_handlers():
    group = _on_message_group_for_function(
        ROOT / "XbirrBot" / "plugins" / "bot" / "profile.py",
        "profile_edit_input",
    )
    assert group == 1


def test_onboarding_input_is_registered_after_command_handlers():
    group = _on_message_group_for_function(
        ROOT / "XbirrBot" / "plugins" / "bot" / "start.py",
        "onboarding_payout_input",
    )
    assert group == 1
