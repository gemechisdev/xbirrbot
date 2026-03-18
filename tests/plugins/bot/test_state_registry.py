"""Tests for the central state registry."""
import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PY = ROOT / "XbirrBot" / "plugins" / "state_registry.py"
PROFILE_PY = ROOT / "XbirrBot" / "plugins" / "bot" / "profile.py"
START_PY = ROOT / "XbirrBot" / "plugins" / "bot" / "start.py"
WALLET_STATE_PY = ROOT / "XbirrBot" / "plugins" / "wallet" / "state.py"


def _top_level_assigns(file_path: Path) -> set:
    """Return the set of names assigned at module level (ast.Assign targets)."""
    module = ast.parse(file_path.read_text())
    names = set()
    for node in module.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _imports_from(file_path: Path, module_suffix: str) -> bool:
    """Return True if file_path contains a 'from <...module_suffix> import' statement."""
    module = ast.parse(file_path.read_text())
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.module and module_suffix in node.module:
            return True
    return False


# ── Registry defines all three state dicts ──────────────────────────────────

def test_state_registry_defines_onboarding_payout_state():
    names = _top_level_assigns(REGISTRY_PY)
    assert "ONBOARDING_PAYOUT_STATE" in names


def test_state_registry_defines_profile_edit_state():
    names = _top_level_assigns(REGISTRY_PY)
    assert "PROFILE_EDIT_STATE" in names


def test_state_registry_defines_wallet_flow_state():
    names = _top_level_assigns(REGISTRY_PY)
    assert "WALLET_FLOW_STATE" in names


# ── Consumers import from state_registry, not define their own dicts ─────────

def test_profile_py_imports_profile_edit_state_from_registry():
    assert _imports_from(PROFILE_PY, "state_registry"), (
        "profile.py must import PROFILE_EDIT_STATE from state_registry, "
        "not define its own dict."
    )


def test_profile_py_does_not_define_profile_edit_state_locally():
    names = _top_level_assigns(PROFILE_PY)
    assert "PROFILE_EDIT_STATE" not in names, (
        "profile.py must not define PROFILE_EDIT_STATE at module level; "
        "it should be imported from state_registry."
    )


def test_start_py_imports_states_from_registry():
    assert _imports_from(START_PY, "state_registry"), (
        "start.py must import flow states from state_registry."
    )


def test_start_py_does_not_define_onboarding_state_locally():
    names = _top_level_assigns(START_PY)
    assert "ONBOARDING_PAYOUT_STATE" not in names, (
        "start.py must not define ONBOARDING_PAYOUT_STATE locally; "
        "use state_registry."
    )


def test_wallet_state_py_re_exports_wallet_flow_state():
    """wallet/state.py must re-export from state_registry so existing consumers keep working."""
    assert _imports_from(WALLET_STATE_PY, "state_registry"), (
        "wallet/state.py must re-export WALLET_FLOW_STATE from state_registry."
    )


def test_start_py_no_longer_has_onboarding_payout_data():
    """ONBOARDING_PAYOUT_DATA was unused/redundant; it must be removed."""
    names = _top_level_assigns(START_PY)
    assert "ONBOARDING_PAYOUT_DATA" not in names, (
        "ONBOARDING_PAYOUT_DATA was never persisted and must be removed from start.py."
    )
