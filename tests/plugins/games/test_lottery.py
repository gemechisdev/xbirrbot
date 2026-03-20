import asyncio
import logging as _stdlib_logging
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock


LOTTERY_PATH = (
    Path(__file__).resolve().parents[3]
    / "XbirrBot"
    / "plugins"
    / "games"
    / "lottery.py"
)


def _inject_mock_modules():
    """Pre-populate sys.modules so lottery.py loads without real Pyrogram/XbirrBot."""
    async def _noop(*args, **kwargs):
        return {}

    # XbirrBot.utils.database
    fake_db = ModuleType("XbirrBot.utils.database")
    fake_db.add_user_transaction = _noop
    fake_db.adjust_user_balances = _noop
    fake_db.get_served_users = _noop
    fake_db.get_user_profile = _noop
    fake_db.record_lottery_ticket_purchase = _noop
    fake_db.record_lottery_win = _noop
    sys.modules["XbirrBot.utils.database"] = fake_db

    # XbirrBot and XbirrBot.logging
    fake_xbirrbot = ModuleType("XbirrBot")
    fake_xbirrbot.app = MagicMock()
    sys.modules["XbirrBot"] = fake_xbirrbot
    fake_xbirrbot_logging = ModuleType("XbirrBot.logging")
    fake_xbirrbot_logging.LOGGER = lambda name: _stdlib_logging.getLogger(name)
    sys.modules["XbirrBot.logging"] = fake_xbirrbot_logging

    # XbirrBot.utils.decorators.language
    fake_lang = ModuleType("XbirrBot.utils.decorators.language")
    fake_lang.language = lambda f: f
    fake_lang.languageCB = lambda f: f
    sys.modules["XbirrBot.utils.decorators"] = ModuleType("XbirrBot.utils.decorators")
    sys.modules["XbirrBot.utils.decorators.language"] = fake_lang

    # XbirrBot.utils.decorators.leaderboard
    fake_lb_dec = ModuleType("XbirrBot.utils.decorators.leaderboard")
    fake_lb_dec.leaderboard = lambda f: f
    sys.modules["XbirrBot.utils.decorators.leaderboard"] = fake_lb_dec

    # pyrogram
    fake_pyrogram = ModuleType("pyrogram")
    fake_pyrogram.filters = MagicMock()
    sys.modules["pyrogram"] = fake_pyrogram
    fake_types = ModuleType("pyrogram.types")
    for cls_name in ("CallbackQuery", "InlineKeyboardButton", "InlineKeyboardMarkup", "Message"):
        setattr(fake_types, cls_name, type(cls_name, (), {}))
    fake_pyrogram.types = fake_types
    sys.modules["pyrogram.types"] = fake_types


def _load_lottery_module():
    _inject_mock_modules()
    spec = spec_from_file_location("lottery_module_for_tests", LOTTERY_PATH)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fresh_state():
    return {
        "pools": {
            "pool_10": {
                "config": {"entry_fee_etb": 10.0, "draw_time": "9:20 PM EAT"},
                "tickets": [],
                "history": [],
                "pending_result": None,
            }
        }
    }


def test_enter_lottery_deducts_etb_balance_and_creates_ticket():
    lottery = _load_lottery_module()
    state = _fresh_state()
    transactions = []
    adjustments = []

    async def get_profile(user_id):
        return {"etb_balance": 50, "xcoin_balance": 0}

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(user_id, action, amount, currency, status):
        transactions.append((user_id, action, amount, currency, status))

    result = asyncio.run(
        lottery.enter_lottery(
            user_id=11,
            pool_id="pool_10",
            pay_with="ETB",
            state=state,
            get_profile_fn=get_profile,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
        )
    )

    assert result["status"] == "success"
    assert result["ticket_number"] == 1
    assert adjustments == [(11, -10.0, 0)]
    assert transactions == [
        (11, "Lottery ticket (pool_10)", 10.0, "ETB", "completed")
    ]


def test_enter_lottery_rejects_insufficient_xcoin():
    lottery = _load_lottery_module()
    state = _fresh_state()

    async def get_profile(user_id):
        return {"etb_balance": 0, "xcoin_balance": 5}

    result = asyncio.run(
        lottery.enter_lottery(
            user_id=12,
            pool_id="pool_10",
            pay_with="XCOIN",
            state=state,
            get_profile_fn=get_profile,
        )
    )

    assert result == {"status": "failed", "reason": "Insufficient XCoin balance."}


def test_prepare_draw_result_selects_winner_with_seed_transparency():
    lottery = _load_lottery_module()
    state = _fresh_state()
    pool = state["pools"]["pool_10"]
    pool["tickets"] = [
        {"ticket_number": 1, "user_id": 101, "entry_fee_etb": 10.0},
        {"ticket_number": 2, "user_id": 102, "entry_fee_etb": 10.0},
        {"ticket_number": 3, "user_id": 103, "entry_fee_etb": 10.0},
    ]

    result = lottery.prepare_draw_result("pool_10", seed=7, state=state)

    assert result["status"] == "pending"
    assert result["draw_status"] == "winner_selected"
    assert result["seed"] == 7
    assert result["winner_ticket_number"] in {1, 2, 3}
    assert result["prize_etb"] == 27.0


def test_approve_draw_result_notifies_winner_and_non_winners():
    lottery = _load_lottery_module()
    state = _fresh_state()
    pool = state["pools"]["pool_10"]
    pool["tickets"] = [
        {"ticket_number": 1, "user_id": 201, "entry_fee_etb": 10.0, "paid_currency": "ETB", "paid_amount": 10.0},
        {"ticket_number": 2, "user_id": 202, "entry_fee_etb": 10.0, "paid_currency": "ETB", "paid_amount": 10.0},
        {"ticket_number": 3, "user_id": 203, "entry_fee_etb": 10.0, "paid_currency": "ETB", "paid_amount": 10.0},
    ]
    lottery.prepare_draw_result("pool_10", seed=1, state=state)
    notifications = []
    adjustments = []

    async def adjust(user_id, etb_delta=0, xcoin_delta=0):
        adjustments.append((user_id, etb_delta, xcoin_delta))

    async def add_tx(*args, **kwargs):
        pass

    async def notify(user_id, text):
        notifications.append((user_id, text))

    result = asyncio.run(
        lottery.approve_draw_result(
            "pool_10",
            admin_id=999,
            approved=True,
            state=state,
            adjust_balance_fn=adjust,
            add_transaction_fn=add_tx,
            notify_user_fn=notify,
        )
    )

    assert result["status"] == "approved"
    assert len(adjustments) == 1
    assert any("You won" in text for _, text in notifications)
    assert any("Result — pool_10" in text for _, text in notifications)
    assert state["pools"]["pool_10"]["tickets"] == []


def test_admin_broadcast_sends_latest_result_to_all_users():
    lottery = _load_lottery_module()
    state = _fresh_state()
    state["pools"]["pool_10"]["history"].append(
        {
            "draw_status": "winner_selected",
            "winner_ticket_number": 4,
            "prize_etb": 90.0,
        }
    )
    sent = []

    async def get_users():
        return [{"user_id": 1}, {"user_id": 2}, {"user_id": 3}]

    async def send_message(user_id, text):
        sent.append((user_id, text))

    total = asyncio.run(
        lottery.broadcast_latest_result(
            "pool_10",
            send_message_fn=send_message,
            get_recipients_fn=get_users,
            state=state,
        )
    )

    assert total == 3
    assert all("winner ticket #4" in text for _, text in sent)
