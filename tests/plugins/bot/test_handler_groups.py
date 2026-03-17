import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def _on_message_decorator_for_function(file_path: Path, function_name: str) -> ast.Call:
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
                return decorator

    raise AssertionError(f"Function {function_name} not found in {file_path}")


def _has_inverted_slash_regex_filter(expr: ast.AST) -> bool:
    for node in ast.walk(expr):
        if not isinstance(node, ast.UnaryOp) or not isinstance(node.op, ast.Invert):
            continue
        operand = node.operand
        if not isinstance(operand, ast.Call):
            continue
        if not (
            isinstance(operand.func, ast.Attribute)
            and isinstance(operand.func.value, ast.Name)
            and operand.func.value.id == "filters"
            and operand.func.attr == "regex"
        ):
            continue
        if not operand.args:
            continue
        arg = operand.args[0]
        if isinstance(arg, ast.Constant) and arg.value == r"^/":
            return True
    return False


def test_profile_edit_input_excludes_slash_commands_from_text_state_handler():
    decorator = _on_message_decorator_for_function(
        ROOT / "XbirrBot" / "plugins" / "bot" / "profile.py",
        "profile_edit_input",
    )
    assert not any(keyword.arg == "group" for keyword in decorator.keywords)
    assert _has_inverted_slash_regex_filter(decorator.args[0])


def test_onboarding_input_excludes_slash_commands_from_text_state_handler():
    decorator = _on_message_decorator_for_function(
        ROOT / "XbirrBot" / "plugins" / "bot" / "start.py",
        "onboarding_payout_input",
    )
    assert not any(keyword.arg == "group" for keyword in decorator.keywords)
    assert _has_inverted_slash_regex_filter(decorator.args[0])
