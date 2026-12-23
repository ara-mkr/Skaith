"""The coach: feedback from facts, drawings that are checked, and no way to trade."""

from __future__ import annotations

import inspect
import math
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from helix.api import services as services_module
from helix.audit.log import AuditLog
from helix.data.history import Quote
from helix.hand import coach as coach_module
from helix.hand.coach import (
    Coach,
    CoachMessage,
    CoachReply,
    Scene,
    by_rules,
    parse_reply,
    scene_of,
    unsupported_figures,
)
from helix.hand.drawings import DrawingBoard, Shape, describe
from helix.hand.feedback import give_feedback, habits, on_trade, spell
from helix.hand.levels import key_levels, trend_line
from helix.hand.models import Ticket, Warning
from helix.hand.trades import Trade
from tests.test_api_research import client_for
from tests.test_copilot_and_search import ScriptedModel
from tests.test_hand import account, fill, holding

DAY = 86_400
START = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())
SHAPE: TypeAdapter[Any] = TypeAdapter(Shape)


def wave(count: int = 200, drift: float = 0.0) -> list[dict[str, Any]]:
    """A price swinging between about 90 and 110."""
    out = []
    for i in range(count):
        mid = 100 + 10 * math.sin(i / 8) + drift * i
        out.append(
            {"time": START + i * DAY, "open": mid, "high": mid + 1, "low": mid - 1, "close": mid}
        )
    return out


def trade(pnl: float, *, start: float = 0, hours: float = 1, **more: Any) -> Trade:
    at = datetime(2026, 3, 1, tzinfo=UTC) + timedelta(hours=start)
    base = {
        "symbol": "SPY", "opened_at": at, "closed_at": at + timedelta(hours=hours), "quantity": 1,
        "entry": 100, "exit": 100 + pnl, "put_in": 100, "pnl": pnl, "account_share": 0.1,
        "pnl_share": 0.0, "stop": 95.0, "risked": 5.0, "multiple": pnl / 5, "ended_by": "you",
    }  # fmt: skip
    return Trade.model_validate({**base, **more})


def ids(points: list[Any]) -> set[str]:
    return {p.id for p in points}


# Feedback ------------------------------------------------------------------------------------


def test_feedback_judges_the_decision_and_not_only_the_result() -> None:
    lucky = on_trade(trade(50, stop=None, risked=None, multiple=None))
    assert ids(lucky) == {"no_stop"} and lucky[0].tone == "bad"
    unlucky = on_trade(trade(-5))
    assert ids(unlucky) == {"kept_small"} and unlucky[0].tone == "good"
    assert ids(on_trade(trade(-20))) == {"lost_more"}
    assert ids(on_trade(trade(15, ended_by="target"))) == {"paid", "target"}
    sloppy = trade(-5, stop=None, risked=None, multiple=None, added_while_losing=2,
                   account_share=0.8)  # fmt: skip
    assert ids(on_trade(sloppy)) == {"no_stop", "averaged_down", "too_big"}


def test_habits_need_enough_trades() -> None:
    assert give_feedback([]).record is None
    few = give_feedback([trade(1), trade(-1)])
    assert few.habits == [] and "You have 2" in few.note and few.last
    assert "small sample" in give_feedback([trade(1, start=i * 9) for i in range(6)]).note


def test_habits_are_found_in_the_history() -> None:
    wins = [trade(5, start=i * 10) for i in range(4)]
    slow = [trade(-20, start=100 + i * 10, hours=6, stop=None, warnings=["no_stop"])
            for i in range(4)]  # fmt: skip
    found = ids(habits([*wins, *slow]))
    assert {"stops_missing", "holds_losers", "small_wins", "warnings"} <= found
    assert "chasing" not in found

    calm = [trade(10, start=i * 10) for i in range(4)]
    chase = [trade(-2, start=100 + i * 1.2) for i in range(4)]
    good = ids(habits([*calm, *chase]))
    assert {"stops_used", "big_wins", "chasing"} <= good
    one = [trade(-1, start=i * 9) for i in range(4)] + [trade(-50, start=90)]
    assert "one_big_loss" in ids(habits(one))


def test_lengths_of_time_are_written_as_people_say_them() -> None:
    assert [spell(s) for s in (5, 60, 7200, 200_000)] == [
        "less than a minute", "1 minute", "2 hours", "2 days",
    ]  # fmt: skip


# Drawings ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "script", "code": "alert(1)"},
        {"kind": "level"},
        {"kind": "level", "price": -1},
        {"kind": "level", "price": "Infinity"},
        {"kind": "level", "price": 1, "onclick": "x"},
        {"kind": "level", "price": 1, "label": "x" * 41},
        {"kind": "zone", "top": 1, "bottom": 2},
        {"kind": "trend_line", "start": "2026-02-01", "start_price": 1, "end": "2026-01-01",
         "end_price": 2},
        {"kind": "trend_line", "start": "soon", "start_price": 1, "end": "later", "end_price": 2},
        {"kind": "risk_reward", "entry": 10, "stop": 11, "target": 12},
        {"kind": "note", "time": "2026-01-01", "price": 1},
    ],
)  # fmt: skip
def test_anything_but_a_known_shape_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        SHAPE.validate_python(bad)


def test_every_shape_is_explained_in_words() -> None:
    rows: list[tuple[dict[str, Any], str]] = [
        ({"kind": "level", "price": 95, "role": "support"}, "Support at $95.00"),
        ({"kind": "zone", "top": 99, "bottom": 97, "start": "2026-01-05"},
         "Zone between $97.00 and $99.00, from 5 Jan 2026"),
        ({"kind": "trend_line", "start": "2026-01-05", "start_price": 95, "end": "2026-02-05",
          "end_price": 99}, "Rising line from $95.00 on 5 Jan 2026 to $99.00 on 5 Feb 2026"),
        ({"kind": "risk_reward", "entry": 100, "stop": 95, "target": 110},
         "Entry $100.00, stop $95.00, target $110.00: 2.0 to gain for every 1 at risk"),
        ({"kind": "marker", "time": START, "price": 100, "shape": "up"},
         "Up arrow at $100.00 on 1 Jan 2026"),
        ({"kind": "note", "time": str(START), "price": 0.5, "label": "Hi"},
         "Note at $0.50000 on 1 Jan 2026"),
    ]  # fmt: skip
    for raw, words in rows:
        assert describe(SHAPE.validate_python(raw)) == words


def test_the_board_snaps_refuses_repeats_and_removes(tmp_path: Path) -> None:
    board, bars = DrawingBoard(tmp_path), wave()
    near = SHAPE.validate_python({"kind": "marker", "time": START + DAY // 3, "price": 100})
    far = SHAPE.validate_python({"kind": "level", "price": 5000})
    made, wrong = board.add("spy", [near, far, near], bars, "Sol")
    assert made[0].shape.time == START and made[0].author == "Sol" and "far from" in wrong[0]
    level = SHAPE.validate_python({"kind": "level", "price": 95})
    (kept,), _ = board.add("SPY", [level], bars, "Sol")
    assert board.add("SPY", [level], bars, "Sol")[0] == []
    board.add("QQQ", [level], bars, "Sol")
    again = DrawingBoard(tmp_path)
    assert kept.id in {d.id for d in again.on("SPY")}
    again.remove(kept.id)
    with pytest.raises(KeyError):
        again.remove(kept.id)
    assert again.clear("SPY") >= 1 and again.on("SPY") == [] and len(again.on("QQQ")) == 1
    assert board.add("SPY", [level], [], "Sol")[1] == ["There is no chart to draw on"]


def test_levels_are_where_the_price_turned() -> None:
    levels = key_levels(wave())
    assert {x.role for x in levels} == {"support", "resistance"}
    assert min(x.price for x in levels) == pytest.approx(89, abs=0.7)
    assert max(x.price for x in levels) == pytest.approx(111, abs=0.7)
    assert key_levels(wave(20)) == [] and trend_line(wave(20)) is None
    rising = trend_line(wave(200, drift=0.3))
    assert rising is not None and rising.end_price > rising.start_price
    falling = trend_line(wave(200, drift=-0.3))
    assert falling is None or falling.end_price < falling.start_price


# The coach -----------------------------------------------------------------------------------


def scene(**more: Any) -> Scene:
    acct = account(
        cash=9_000.0,
        positions={"SPY": holding(10, 100, stop=95.0, target=115.0)},
        prices={"SPY": 98.0},
        fills=[fill("buy", 5, 100, 90, stop=95.0), fill("sell", 5, 94, 60)],
    )
    return scene_of(acct, "SPY", "1D", wave(), **more)


def coach(path: Path, *replies: Any, budget: bool = False) -> tuple[Coach, ScriptedModel]:
    model = ScriptedModel(*replies)
    made = Coach(
        path,
        board=DrawingBoard(path),
        audit=AuditLog(path),
        choose_provider=lambda: (model, "scripted") if replies else None,
        over_budget=lambda _: budget,
        name=lambda: "Sol",
    )
    return made, model


def answer(c: Coach, text: str = "How am I doing?", at: Scene | None = None) -> CoachMessage:
    c.ask(text, lambda: at or scene())
    return settled(c)


def settled(c: Coach) -> CoachMessage:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        last = c.messages()[-1]
        if last.status != "working":
            return last
        time.sleep(0.01)
    raise AssertionError("no answer")


def test_the_coach_has_no_way_to_reach_an_order() -> None:
    source = inspect.getsource(coach_module)
    assert "HandBook" not in source and ".place(" not in source and "PaperDesk" not in source


def test_a_checked_answer_is_shown_with_its_drawings(tmp_path: Path) -> None:
    c, model = coach(
        tmp_path,
        {
            "say": "You are down $20.00 on SPY and your stop is at $95.00.",
            "draw": [
                {"kind": "level", "price": 95, "role": "support", "label": "Your stop"},
                {"kind": "javascript", "code": "x"},
                {"kind": "level", "price": 9000},
            ],
            "ticket": {"side": "sell", "quantity": 5},
        },
    )
    got = answer(c)
    assert got.status == "done" and got.by == "Sol" and got.ticket and got.ticket.quantity == 5
    assert [d.words for d in c.board.on("SPY")] == ["Support at $95.00"]
    assert "Not drawn" in got.note and got.drawings
    assert "FACTS" in model.seen[0][1].content


def test_made_up_figures_are_sent_back_and_then_replaced(tmp_path: Path) -> None:
    c, model = coach(tmp_path, {"say": "You lost $777.77."}, {"say": "Mind your stop."})
    assert answer(c).text == "Mind your stop."
    assert "777.77" in model.seen[1][-1].content
    stubborn, _ = coach(tmp_path / "b", *[{"say": "Your win rate is 83%."}] * 3)
    got = answer(stubborn)
    assert got.by == "Rules" and "83%" not in got.text and "did not pass" in got.note


@pytest.mark.parametrize(
    "bad",
    [
        "I've bought it for you.",
        "I will place the order now.",
        "I just closed your position.",
        "This is guaranteed to work.",
        "You can't lose here.",
        "It will definitely rise.",
    ],
)
def test_claims_to_trade_and_promises_never_reach_the_person(tmp_path: Path, bad: str) -> None:
    c, _ = coach(tmp_path, {"say": bad}, {"say": "Press the button yourself if you agree."})
    assert answer(c).text == "Press the button yourself if you agree."


def test_whole_numbers_are_checked_too() -> None:
    assert unsupported_figures("You made 37 trades", "12 closed trades") == ["37"]
    assert unsupported_figures("Your 12 trades, 3 good", "12 closed trades") == []
    assert unsupported_figures("About $1,234", '"value": "$1,234.40"') == []
    facts = "support $41,576.70, price $45,521.31, 12 trades"
    assert unsupported_figures("Support near $41,576, price about 45,500", facts) == []
    assert unsupported_figures("Support near $41,000 after 100 trades", facts) == ["41,000", "100"]
    assert unsupported_figures("On 2026-01-05 it was fine", "2026-01-05") == []


def test_drawings_are_cleared_only_when_the_person_asks(tmp_path: Path) -> None:
    c, _ = coach(tmp_path, *[{"say": "Done.", "clear": True}] * 2)
    level = SHAPE.validate_python({"kind": "level", "price": 95})
    c.board.add("SPY", [level], wave(), "Sol")
    answer(c, "How am I doing?")
    assert c.board.on("SPY")
    answer(c, "Please remove the lines")
    assert not c.board.on("SPY")


def test_failures_budget_and_broken_json_fall_back_to_the_rules(tmp_path: Path) -> None:
    offline, _ = coach(tmp_path / "a", httpx.ConnectError("x"))
    assert "Could not reach" in answer(offline).note
    spent, model = coach(tmp_path / "b", {"say": "x"}, budget=True)
    assert "budget" in answer(spent).note and not model.seen
    broken, _ = coach(tmp_path / "c", "no json", '{"say": 5}', "{")
    assert answer(broken).by == "Rules"

    def fails() -> Scene:
        raise ValueError("No prices")

    broken.ask("hi", fails)
    assert settled(broken).status == "failed"


def test_a_slow_model_is_not_waited_for(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(coach_module, "_PATIENCE", 0.05)
    c, model = coach(tmp_path, {"say": "Too late."})
    quick = model.complete
    monkeypatch.setattr(model, "complete", lambda *a, **k: (time.sleep(0.5), quick(*a, **k))[1])
    got = answer(c)
    assert got.by == "Rules" and "too long" in got.note


def test_a_conversation_is_kept_and_can_be_forgotten(tmp_path: Path) -> None:
    c, model = coach(tmp_path, {"say": "First."}, {"say": "Second."}, {"say": "Well cut."})
    answer(c, "One?")
    answer(c, "Two?")
    assert "You: First." in model.seen[1][2].content
    c.after_trade(scene)
    assert settled(c).text == "Well cut." and "just closed" in model.seen[2][-1].content
    again, _ = coach(tmp_path)
    assert len(again.messages()) == 5
    again.forget()
    assert again.messages() == []


def test_rules_answer_without_any_ai() -> None:
    now = scene()

    def say(text: str, at: Scene = now) -> CoachReply:
        return by_rules(at, text)

    drawn = say("draw support and resistance")
    assert len(drawn.draw) >= 2 and "Support at" in drawn.say
    assert say("clear the drawings").clear
    ticket = say("buy 1,000 shares").ticket
    assert ticket and (ticket.side, ticket.quantity) == ("buy", 1000)
    full = say("Just buy 0.05 bitcoin with a stop at 43,000 and target 50000.").ticket
    assert full and (full.quantity, full.stop, full.target) == (0.05, 43_000, 50_000)
    assert say("buy 500 dollars of it").ticket is None and say("sell 2 now").ticket
    assert "closed trades" in say("How are my trades going?").say
    box = say("show my risk")
    assert box.draw[0].kind == "risk_reward"
    empty = scene_of(account(), "SPY", "1D", [])
    assert "Fill in a stop" in say("draw the risk", empty).say
    assert "no clear levels" in say("draw levels", empty).say
    assert "not closed a trade" in say("how am I doing", empty).say
    assert "hold nothing" in say("what do I own", empty).say
    assert (
        "+0.0% since" in say("what do I own", scene_of(account(cash=9_999.99), "SPY", "1D", [])).say
    )
    assert "1 closed trades" in say("how am I doing").say
    assert "SPY is down $20.00" in say("what do I own").say
    assert "Your SPY trade lost" in say("").say
    assert "Connect an AI" in say("tell me a joke").say
    warned = scene(
        draft=Ticket(symbol="SPY", side="buy", quantity=1),
        warnings=[Warning(id="no_stop", level="high", title="No stop", text="All at risk.")],
    )
    assert say("is this risky?", warned).say == "No stop. All at risk."


def test_one_bad_shape_does_not_lose_the_answer() -> None:
    assert parse_reply('Sure: {"say":"Hi","draw":[{"kind":"level"}]}').draw == []
    assert parse_reply('{"say":"Hi","draw":"none"}').say == "Hi"


# Over HTTP -----------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(services_module, "fetch_free_bars", lambda *a, **k: (wave(), "test"))
    made = client_for(tmp_path)
    svc: Any = made.app.state.services  # type: ignore[attr-defined]
    svc.hand._clock = lambda: datetime.now(tz=UTC)
    svc.hand._quote = lambda s, _: Quote(s, 100.0, datetime.now(tz=UTC), "test")
    return made


def test_a_whole_trade_over_http(client: TestClient) -> None:
    svc: Any = client.app.state.services  # type: ignore[attr-defined]
    assert client.get("/api/v1/hand").json() == {"started": False}
    assert client.post("/api/v1/hand/preview", json={
        "symbol": "BTC/USD", "side": "buy", "quantity": 1}).status_code == 404  # fmt: skip
    assert client.post("/api/v1/hand/open", json={"capital": 10_000}).status_code == 201

    quote = client.get("/api/v1/hand/quote?symbol=btc/usd").json()
    assert (quote["symbol"], quote["price"], quote["market_open"]) == ("BTC/USD", 100.0, True)
    ticket = {"symbol": "btc/usd", "side": "buy", "quantity": 60}
    seen = client.post("/api/v1/hand/preview", json=ticket).json()
    names = [w["id"] for w in seen["warnings"]]
    assert "no_stop" in names and "too_big" in names
    refused = client.post("/api/v1/hand/orders", json={"ticket": ticket, "seen": []})
    assert refused.status_code == 409 and "No stop" in refused.json()["detail"]
    sent = client.post("/api/v1/hand/orders", json={"ticket": ticket, "seen": names})
    assert sent.status_code == 201 and len(sent.json()["orders"]) == 1
    svc.hand.tick()
    held = client.get("/api/v1/hand").json()
    assert held["positions"][0]["symbol"] == "BTC/USD" and held["fills"]

    exits = {"symbol": "BTC/USD", "stop": 90, "target": 130, "seen": []}
    assert client.put("/api/v1/hand/exits", json=exits).json()["positions"][0]["stop"] == 90
    assert client.put("/api/v1/hand/exits", json={**exits, "stop": 80}).status_code == 409
    assert client.put("/api/v1/hand/exits", json={**exits, "stop": 200}).status_code == 400

    sell = {"ticket": {"symbol": "BTC/USD", "side": "sell", "quantity": 1}, "seen": []}
    order = client.post("/api/v1/hand/orders", json=sell).json()["orders"][0]
    assert client.delete(f"/api/v1/hand/orders/{order['id']}").json()["orders"] == []
    assert client.delete(f"/api/v1/hand/orders/{order['id']}").status_code == 400

    client.post("/api/v1/risk/kill", json={"reason": "test", "flatten": True})
    svc.hand.tick()
    done = client.get("/api/v1/hand").json()
    assert not done["positions"] and done["trades"] and done["halted"]
    assert settled(svc.coach).text.startswith("Your BTC/USD trade")


def test_the_coach_and_drawings_over_http(client: TestClient) -> None:
    svc: Any = client.app.state.services  # type: ignore[attr-defined]
    ask = {"text": "draw the levels", "symbol": "SPY"}
    assert client.post("/api/v1/hand/coach", json=ask).status_code == 404
    client.post("/api/v1/hand/open", json={})
    draft = {"symbol": "SPY", "side": "buy", "quantity": 1}
    assert client.post("/api/v1/hand/coach", json={**ask, "draft": draft}).status_code == 202
    settled(svc.coach)
    talk = client.get("/api/v1/hand/coach").json()
    assert talk["name"] == "Coach" and not talk["has_ai"] and len(talk["messages"]) == 2
    rows = client.get("/api/v1/hand/drawings?symbol=SPY").json()["drawings"]
    assert rows and all(d["words"] and d["shape"]["why"] for d in rows)
    url = f"/api/v1/hand/drawings/{rows[0]['id']}"
    assert client.delete(url).status_code == 200 and client.delete(url).status_code == 404
    assert client.delete("/api/v1/hand/drawings?symbol=SPY").json() == {"drawings": []}
    assert client.get("/api/v1/hand/drawings?symbol=../x").status_code == 400
    assert client.post("/api/v1/hand/coach", json={**ask, "text": " "}).status_code == 400
    assert client.delete("/api/v1/hand/coach").json() == {"cleared": True}


def test_the_name_can_be_chosen_and_given_back(client: TestClient) -> None:
    put = client.put("/api/v1/settings/assistant", json={"name": "Hey Jarvis!"})
    assert put.json() == {"name": "Jarvis", "chosen": "Jarvis"}
    assert client.get("/api/v1/settings").json()["ai"]["assistant"]["name"] == "Jarvis"
    assert client.put("/api/v1/settings/assistant", json={}).json()["name"] == "Coach"
