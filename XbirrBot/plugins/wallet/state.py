# Re-exported from the central state registry so existing wallet modules that
# do ``from XbirrBot.plugins.wallet.state import WALLET_FLOW_STATE`` continue
# to reference the same shared dict without any changes.
from XbirrBot.plugins.state_registry import WALLET_FLOW_STATE  # noqa: F401
