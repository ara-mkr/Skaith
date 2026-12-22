"""Passcode lockout and the Alpaca adapter's order handling (no network)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from helix.api import passcode as passcode_module
from helix.api.passcode import Passcode, PasscodeError
from helix.spaces.venue import AlpacaVenue, VenueError


def test_passcode_locks_after_repeated_failures_even_across_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = {"t": 1_000_000.0}
    monkeypatch.setattr(passcode_module.time, "time", lambda: now["t"])
    code = Passcode(tmp_path)
    with pytest.raises(PasscodeError, match="Set a passcode"):
        code.check("anything")
    with pytest.raises(ValueError, match="8 characters"):
        code.set("short")
    code.set("correct-horse")
    assert "correct-horse" not in code.path.read_text()
    code.check("correct-horse")
    for _ in range(5):
        with pytest.raises(PasscodeError, match="not right"):
            Passcode(tmp_path).check("wrong")
    with pytest.raises(PasscodeError, match="Too many"):
        Passcode(tmp_path).check("correct-horse")
    now["t"] += 16 * 60
    Passcode(tmp_path).check("correct-horse")
    with pytest.raises(PasscodeError):
        code.set("another-long-one", current="wrong")


class Api:
    def __init__(self) -> None:
        self.request: Any = None

    def submit_order(self, request: Any) -> SimpleNamespace:
        self.request = request
        return SimpleNamespace(id="x1", status="accepted", filled_qty=None, filled_avg_price=None)

    def get_order_by_client_id(self, _cid: str) -> SimpleNamespace:
        return SimpleNamespace(
            id="x1", status="partially_filled", filled_qty="1.5", filled_avg_price="10"
        )

    def get_all_positions(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(symbol="spy", qty="2.5")]

    def get_account(self) -> SimpleNamespace:
        return SimpleNamespace(equity="100", cash="40", trading_blocked=False, account_blocked=True)


def test_alpaca_adapter_maps_orders_positions_and_account() -> None:
    api = Api()
    venue = AlpacaVenue("k", "s", client=api)
    state = venue.submit(client_id="sp-1", symbol="SPY", side="buy", quantity=1.23456789)
    assert state.status == "working" and api.request.client_order_id == "sp-1"
    assert api.request.qty == 1.234568
    partial = venue.lookup("sp-1")
    assert partial is not None and partial.status == "working", "a partial fill is not finished"
    assert venue.positions() == {"SPY": 2.5}
    assert venue.account().blocked is True
    with pytest.raises(VenueError, match="stocks"):
        venue.submit(client_id="c", symbol="BTC/USD", side="buy", quantity=1)
