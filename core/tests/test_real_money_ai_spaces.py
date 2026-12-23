"""AI spaces with real money: only what was given, only with consent, and a final end.

Everything here runs against a fake broker. Nothing in the tests can reach a real account.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helix.execution.live_gate import LIVE_CONFIRMATION_PHRASE, LiveTradingLockedError
from helix.missions.models import NewMission
from helix.missions.real import RealMoney, assess_account, open_real
from helix.research.evidence import EvidenceReport
from helix.spaces.desk import CreateSpace
from helix.spaces.venue import AccountState, VenueError
from tests.test_api_research import client_for
from tests.test_missions import Pot
from tests.test_paper_desk import HOLD


class Account:
    """The fake broker's cash, which a test can change."""

    def __init__(self, pot: Pot, cash: float = 1000.0) -> None:
        self.cash, self.blocked, self.down = cash, False, False
        pot.world.broker.account = self.read  # type: ignore[method-assign]

    def read(self) -> AccountState:
        if self.down:
            raise VenueError("The broker could not be reached")
        return AccountState(equity=self.cash, cash=self.cash, blocked=self.blocked)


@pytest.fixture
def pot(tmp_path: Path) -> Pot:
    return Pot(tmp_path)


@pytest.fixture
def account(pot: Pot) -> Account:
    return Account(pot)


@pytest.fixture
def report(pot: Pot) -> EvidenceReport:
    return pot.world.desk.lab.evaluate(HOLD)


def body(**kw: Any) -> NewMission:
    given = {
        "name": "Real", "capital": 100.0, "markets": ["us_index"], "style": "bold",
        "venue": "broker_live", **kw,
    }  # fmt: skip
    return NewMission(**given)


def state(pot: Pot, **kw: Any) -> RealMoney:
    given = {"helix_mode": "live", "passcode_set": True, "markets": ["us_index"], **kw}
    return assess_account(pot.world.desk, **given)


def go(pot: Pot, **kw: Any) -> str:
    return open_real(
        pot.keeper, body(**kw), phrase=LIVE_CONFIRMATION_PHRASE, accepts_risk=True, ready=state(pot)
    ).id


def test_real_money_needs_every_part_of_the_consent(pot: Pot, account: Account) -> None:
    with pytest.raises(LiveTradingLockedError, match="consent"):
        pot.keeper.create(body())
    good = {"phrase": LIVE_CONFIRMATION_PHRASE, "accepts_risk": True}
    for change, why in (
        ({"phrase": "yes"}, "sentence"),
        ({"accepts_risk": False}, "risk"),
        ({"ready": state(pot, helix_mode="paper")}, "real-money mode"),
        ({"ready": state(pot, passcode_set=False)}, "passcode"),
    ):
        with pytest.raises(LiveTradingLockedError, match=why):
            open_real(pot.keeper, body(), **{"ready": state(pot), **good, **change})  # type: ignore[arg-type]
    assert pot.keeper.list_missions() == []
    assert pot.keeper.get(go(pot)).venue == "broker_live"


def test_the_account_is_checked_before_any_money_moves(pot: Pot, account: Account) -> None:
    def failing() -> set[str]:
        return {c.id for c in state(pot).checks if not c.passed}

    assert failing() == set() and state(pot).free == 1000.0
    account.blocked = True
    assert failing() == {"broker"}
    account.blocked, account.cash = False, 1.5
    assert failing() == {"cash"}
    account.cash, account.down = 1000.0, True
    assert failing() == {"broker"} and state(pot).free == 0.0
    account.down = False
    pot.world.broker.book["SPY"] = 3.0  # shares the user bought themselves
    assert failing() == {"separate"}


def test_its_own_shares_are_not_mistaken_for_the_users(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    pot.fund(go(pot), report)
    pot.world.tick()
    assert pot.world.broker.book["SPY"] > 0
    assert all(c.passed for c in state(pot).checks)


def test_it_never_spends_more_than_it_was_given(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    mid = go(pot, capital=100.0)
    pot.fund(mid, report)
    pot.world.tick()
    m = pot.keeper.get(mid)
    space = pot.world.desk.get(m.sleeves[0].space_id)
    assert space.venue == "broker_live" and space.holdings
    spent = sum(f.quantity * f.price for f in space.fills)
    assert 90 < spent <= 100.0, "the account holds $1,000, but this space was given $100"
    assert space.cash >= 0 and m.cash >= 0


def test_money_given_to_one_space_cannot_be_given_twice(pot: Pot, account: Account) -> None:
    go(pot, capital=700.0)
    assert state(pot).free == 300.0
    with pytest.raises(LiveTradingLockedError, match=r"\$300"):
        go(pot, capital=301.0)
    with pytest.raises(ValueError, match="free"):
        pot.world.desk.create(CreateSpace(name="B", capital=400), HOLD, venue="broker_live")
    go(pot, capital=300.0)


def test_at_the_floor_real_holdings_are_sold_and_it_cannot_return(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    mid = go(pot, floor=0.5)
    pot.fund(mid, report)
    pot.world.tick()
    pot.world.live_on = False  # selling must work even with real-money mode off
    pot.jump(SPY=45.0)
    for _ in range(4):
        pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.status == "dead" and m.sleeves == []
    assert pot.world.broker.book["SPY"] == pytest.approx(0.0, abs=1e-6)
    with pytest.raises(ValueError, match="closed permanently"):
        pot.keeper.resume(mid)
    assert state(pot).free == 1000.0, "what is left is the user's again"


def test_a_few_dollars_work_and_less_than_an_order_does_not(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    with pytest.raises(ValueError, match="greater than or equal to 2"):
        body(capital=0.01)
    mid = go(pot, capital=5.0)
    assert pot.keeper.get(mid).floor_value == 1.0, "below a dollar nothing can be bought"
    pot.fund(mid, report, weight=0.3)  # $1.50, too little for a share of its own
    pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.sleeves == [] and any("under $2" in e.text for e in m.events)
    pot.fund(mid, report)
    pot.world.tick()
    space = pot.world.desk.get(pot.keeper.get(mid).sleeves[0].space_id)
    assert space.holdings["SPY"].quantity * 100 == pytest.approx(4.975, abs=0.01)


def test_crypto_is_left_out_of_real_money(pot: Pot) -> None:
    assert "crypto" not in body(markets=["crypto", "sectors"]).markets
    with pytest.raises(ValueError, match="Crypto"):
        body(markets=["crypto"])
    assert body(venue="simulated", markets=["crypto"]).markets == ["crypto"]


def test_a_broker_that_is_down_delays_funding_without_losing_money(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    mid = go(pot)
    account.down = True
    m = pot.fund(mid, report)
    assert m.sleeves == [] and m.cash == 100.0 and len(m.plan) == 1
    assert sum("could not be reached" in e.text for e in m.events) == 1, "said once, not each tick"
    account.down = False
    for _ in range(3):
        pot.world.tick()
    m = pot.keeper.get(mid)
    assert len(m.sleeves) == 1 and m.plan == [] and m.cash == 0.0


def test_money_taken_out_of_the_account_is_not_spent(
    pot: Pot, account: Account, report: EvidenceReport
) -> None:
    mid = go(pot)
    account.cash = 40.0
    m = pot.fund(mid, report)
    assert m.sleeves == [] and m.plan == [] and m.cash == 100.0
    assert any("free" in e.text for e in m.events) and pot.world.broker.sent == []


def test_restarting_after_a_cash_out_needs_the_money_to_still_be_there(
    pot: Pot, account: Account
) -> None:
    mid = go(pot)
    pot.keeper.cash_out(mid)
    account.cash = 40.0
    with pytest.raises(ValueError, match="free"):
        pot.keeper.resume(mid)
    account.down = True
    with pytest.raises(ValueError, match="reached"):
        pot.keeper.resume(mid)
    account.down, account.cash = False, 100.0
    assert pot.keeper.resume(mid).status == "alive"


def test_over_http_the_passcode_guards_real_money(tmp_path: Path) -> None:
    client: TestClient = client_for(tmp_path)
    ready = client.get("/api/v1/missions/real-money", params={"markets": ["us_index"]}).json()
    assert ready["ready"] is False
    assert {c["id"] for c in ready["checks"] if not c["passed"]} >= {"mode", "passcode", "broker"}
    ask = {
        "name": "Real", "capital": 5, "venue": "broker_live", "markets": ["us_index"],
        "accepts_risk": True, "phrase": LIVE_CONFIRMATION_PHRASE, "passcode": "wrong",
    }  # fmt: skip
    assert client.post("/api/v1/missions", json=ask).status_code == 403
    client.app.state.services.passcode.set("correct-horse")  # type: ignore[attr-defined]
    refused = client.post("/api/v1/missions", json={**ask, "passcode": "correct-horse"})
    assert refused.status_code == 409 and "real-money mode" in refused.json()["detail"]
    assert client.get("/api/v1/missions").json()["missions"] == []

    svc = client.app.state.services  # type: ignore[attr-defined]
    svc.settings.helix_mode = "live"
    svc.desk._venues = lambda _where: SimpleNamespace(
        account=lambda: AccountState(equity=50.0, cash=50.0, blocked=False), positions=dict
    )
    made = client.post("/api/v1/missions", json={**ask, "passcode": "correct-horse"})
    assert made.status_code == 201 and made.json()["venue"] == "broker_live", made.text
    assert "correct-horse" not in "".join(p.read_text() for p in svc.missions.dir.glob("*.json"))
    url = f"/api/v1/missions/{made.json()['id']}"
    assert client.post(f"{url}/pause").json()["status"] == "paused"
    assert client.post(f"{url}/resume").status_code == 403
    again = client.post(f"{url}/resume", json={"passcode": "correct-horse"})
    assert again.json()["status"] == "alive"

    paper = client.post("/api/v1/missions", json={"name": "Paper", "markets": ["us_index"]})
    assert paper.status_code == 201 and paper.json()["venue"] == "simulated"
