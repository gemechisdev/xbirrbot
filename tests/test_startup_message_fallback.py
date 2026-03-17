import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from urllib.parse import parse_qs


MAIN_PATH = Path(__file__).resolve().parents[1] / "XbirrBot" / "__main__.py"


def _load_main_module(monkeypatch, logger_id=-1003029976514, bot_token="token123"):
    fake_config = types.ModuleType("config")
    fake_config.USERBOT_ENABLED = False
    fake_config.LOGGER_ID = logger_id
    fake_config.BOT_TOKEN = bot_token

    fake_xbirr = types.ModuleType("XbirrBot")
    fake_xbirr.app = types.SimpleNamespace()
    fake_xbirr.userbot = None
    fake_xbirr.LOGGER = lambda _name: types.SimpleNamespace(
        info=lambda *_args, **_kwargs: None,
        warning=lambda *_args, **_kwargs: None,
        error=lambda *_args, **_kwargs: None,
        critical=lambda *_args, **_kwargs: None,
    )

    fake_misc = types.ModuleType("XbirrBot.misc")

    async def _sudo():
        return None

    fake_misc.sudo = _sudo

    fake_plugins = types.ModuleType("XbirrBot.plugins")
    fake_plugins.ALL_MODULES = []
    fake_psutil = types.ModuleType("psutil")
    fake_psutil.Process = lambda *_args, **_kwargs: types.SimpleNamespace(
        memory_info=lambda: types.SimpleNamespace(rss=0, vms=0),
        memory_percent=lambda: 0,
    )

    monkeypatch.setitem(sys.modules, "config", fake_config)
    monkeypatch.setitem(sys.modules, "XbirrBot", fake_xbirr)
    monkeypatch.setitem(sys.modules, "XbirrBot.misc", fake_misc)
    monkeypatch.setitem(sys.modules, "XbirrBot.plugins", fake_plugins)
    monkeypatch.setitem(sys.modules, "psutil", fake_psutil)

    spec = importlib.util.spec_from_file_location("xbirrbot_main_test", MAIN_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_send_startup_message_via_bot_api_uses_expected_payload(monkeypatch):
    module = _load_main_module(monkeypatch)
    captured = {}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return b'{"ok": true}'

    def _fake_urlopen(url, data, timeout):
        captured["url"] = url
        captured["data"] = data
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr(module, "urlopen", _fake_urlopen)

    sent = asyncio.run(
        module._send_startup_message_via_bot_api(-1003029976514, "<b>up</b>")
    )

    assert sent is True
    assert captured["url"] == "https://api.telegram.org/bottoken123/sendMessage"
    payload = parse_qs(captured["data"].decode())
    assert payload["chat_id"] == ["-1003029976514"]
    assert payload["text"] == ["<b>up</b>"]
    assert payload["parse_mode"] == ["HTML"]
    assert captured["timeout"] == 10


def test_is_peer_id_invalid_error_detects_telegram_variants(monkeypatch):
    module = _load_main_module(monkeypatch)

    assert module._is_peer_id_invalid_error(Exception("Peer id invalid: -1001"))
    assert module._is_peer_id_invalid_error(Exception("PEER_ID_INVALID"))
    assert module._is_peer_id_invalid_error(Exception("rpcerror: [400] pEeR_iD_iNvAlId"))
    assert not module._is_peer_id_invalid_error(Exception("Flood wait 10"))
