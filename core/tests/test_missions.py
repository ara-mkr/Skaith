"""AI spaces: the money adds up, bad ideas get none, and the end is final."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from helix.ai.providers.base import LLMResponse
from helix.data.history import CorporateAction
from helix.missions import keeper as keeper_module
from helix.missions.authors import textbook
from helix.missions.keeper import CADENCE, RUNNERS_UP, MissionKeeper
from helix.missions.models import Mission, NewMission, Planned, Team
from helix.missions.odds import Track, align, risk_weights, year_ahead
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceReport
from helix.research.search import Entry, SearchGoal, StrategySearch, growth_floor, rehearse
from helix.research.spec import StrategySpec
from helix.spaces.desk import DESK_LIMITS, CreateSpace
from tests.test_copilot_and_search import ScriptedModel
from tests.test_evidence import noise_fetcher
from tests.test_paper_desk import HOLD, MONDAY, TUESDAY_OPEN, World

TREND = {
    "name": "Slow trend",
    "universe": ["SPY"],
    "benchmark": "SPY",
    "signal": {
        "kind": "rules",
        "entry": [
            {
                "left": {"indicator": "price"},
                "op": "above",
                "right": {"indicator": "sma", "window": 180},
            }
        ],
    },
}


class Pot:
    """A desk, an AI space keeper and a clock."""

    def __init__(self, path: Path, *models: ScriptedModel, budget_ok: bool = True) -> None:
        self.world, self.models, self.budget_ok = World(path), list(models), budget_ok
        self.launched: list[str] = []
        self.job_alive = True
        self.world.now = MONDAY
        self.world.fetch = noise_fetcher(1900)  # enough for a rehearsal, and quick to test on
        self.world.price["SPY"] = 100.0
        self.attach()

    def attach(self) -> None:
        desk = self.world.desk
        self.keeper = MissionKeeper(
            self.world.path,
            desk=desk,
            lab=desk.lab,
            search=StrategySearch(self.world.path, desk.lab),
            audit=self.world.audit,
            notices=self.world.notices,
            kill_switch=self.world.kill,
            assemble=lambda _t: [(m, m.default_model) for m in self.models],  # type: ignore[misc]
            within_budget=lambda _c: self.budget_ok,
            launch=self.launch,
            attempts=8,
        )
        desk.after_tick = [self.keeper.tick]
        desk.ledgers = self.keeper.ledgers
        desk.promised = self.keeper.promised

    def launch(self, mission_id: str) -> Any:
        self.launched.append(mission_id)
        return lambda: self.job_alive

    def reboot(self) -> None:
        self.world.desk = self.world.boot()
        self.attach()
        self.keeper.start()

    def open(self, **kw: Any) -> str:
        body = {
            "name": "Seed",
            "capital": 1000.0,
            "markets": ["us_index"],
            "idle_money": "cash",
            **kw,
        }
        return self.keeper.create(NewMission(**body)).id

    def jump(self, **prices: float) -> None:
        """A move that looks like a split, and the half hour the desk waits for the list."""
        self.world.tick(**prices)
        self.world.tick(self.world.now + timedelta(minutes=30))

    def think(self, mission_id: str) -> Mission:
        self.keeper.run_cycle(mission_id, lambda _f, _t: None)
        return self.keeper.get(mission_id)

    def fund(self, mission_id: str, report: EvidenceReport, weight: float = 1.0) -> Mission:
        """Skip the thinking: put a known strategy to work."""
        self.keeper._finish_live(mission_id)
        m = self.keeper._own(mission_id)
        m.plan = [
            Planned(
                market="us_index", name=report.spec.name, author="test", run_id=report.id,
                fingerprint=report.spec_fingerprint, weight=weight,
            )
        ]  # fmt: skip
        m.next_cycle_at = self.world.now + CADENCE
        for _ in range(3):  # fund, decide, fill
            self.world.tick()
        return self.keeper.get(mission_id)


@pytest.fixture
def pot(tmp_path: Path) -> Pot:
    return Pot(tmp_path)


@pytest.fixture
def report(pot: Pot) -> EvidenceReport:
    return pot.world.desk.lab.evaluate(HOLD)


def total(pot: Pot, mission_id: str) -> float:
    m = pot.keeper.get(mission_id)
    return m.cash + sum(pot.world.desk.get(s.space_id).value() for s in m.sleeves)


def test_the_pot_funds_a_strategy_and_the_totals_agree(pot: Pot, report: EvidenceReport) -> None:
    mid = pot.open()
    m = pot.fund(mid, report, 0.6)
    assert [s.name for s in m.sleeves] == ["Always long"] and m.plan == []
    assert m.cash == pytest.approx(400.0)
    child = pot.world.desk.get(m.sleeves[0].space_id)
    assert child.mission_id == mid and child.capital == 600.0 and child.holdings
    pot.world.tick(SPY=110.0)
    m = pot.keeper.get(mid)
    assert m.value == pytest.approx(total(pot, mid)) and 1055 < m.value < 1060
    summary = pot.world.desk.summary()
    assert summary["equity"] == pytest.approx(m.value) and summary["capital"] == 1000.0
    assert summary["spaces"] == 1 and summary["cash"] == pytest.approx(400, abs=1)


def test_at_the_floor_everything_is_sold_and_it_never_comes_back(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open(floor=0.5, style="bold")
    pot.fund(mid, report)
    pot.world.tick(SPY=45.0)
    m = pot.keeper.get(mid)
    assert m.status == "dead" and "floor" in m.end_reason
    for _ in range(3):
        pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.sleeves == [] and 0 < m.cash == m.value < 500, "it can lose, but never owe"
    assert [n.title for n in pot.world.notices.list_notices()].count("Seed was shut down") == 1
    with pytest.raises(ValueError, match="for good"):
        pot.keeper.resume(mid)
    with pytest.raises(ValueError, match="not running"):
        pot.keeper.think_now(mid)
    pot.launched.clear()
    pot.world.tick(MONDAY + timedelta(days=30), SPY=500.0)
    assert pot.keeper.get(mid).status == "dead" and pot.launched == []


def test_a_stopped_strategy_returns_its_cash_is_remembered_and_triggers_a_new_round(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open(style="careful")
    sleeve = pot.fund(mid, report).sleeves[0]
    pot.launched.clear()
    pot.world.tick(SPY=80.0)
    assert pot.world.desk.get(sleeve.space_id).status == "halted"
    pot.world.tick()
    assert pot.keeper.get(mid).sleeves, "its lesson has to be written before it goes"
    pot.world.desk.set_review(sleeve.space_id, {"headline": "x", "decision": "replace"})
    before = total(pot, mid)
    pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.sleeves == [] and m.cash == pytest.approx(before)
    assert m.retired[0].fingerprint == report.spec_fingerprint and m.retired[0].came_out < 1000
    assert pot.launched == [mid] and m.next_trigger == "stop"
    assert m.status == "alive"


def test_a_review_that_never_arrives_does_not_lock_the_money(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open(style="careful")
    pot.fund(mid, report)
    pot.world.tick(SPY=80.0)
    pot.world.tick()
    pot.world.tick(pot.world.now + timedelta(hours=2))
    assert pot.keeper.get(mid).sleeves == []


def test_an_ai_space_losing_everything_cannot_stop_the_rest_of_the_desk(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open(floor=0.05, style="bold", capital=50_000.0)
    pot.fund(mid, report)
    pot.jump(SPY=65.0)
    assert not pot.world.kill.is_halted(), "a 35% fall in a pot is allowed to happen"
    other = pot.world.desk.create(CreateSpace(name="Own", capital=1000), HOLD).id
    pot.jump()
    pot.world.tick()
    assert pot.world.desk.get(other).holdings, "the desk's daily loss limit must not see the pot"
    equity, day_start, peak = pot.world.desk._desk_marks()
    assert equity == pytest.approx(1000, abs=2) and day_start <= 1000 and peak <= 1000.01


def test_the_kill_switch_stops_ai_spaces_too(pot: Pot, report: EvidenceReport) -> None:
    mid = pot.open()
    pot.keeper._finish_live(mid)
    pot.launched.clear()
    pot.world.kill.trigger("test")
    pot.keeper._own(mid).plan = [
        Planned(
            market="us_index", name="x", author="x", run_id=report.id, fingerprint="f", weight=1
        )
    ]
    pot.world.tick()
    assert pot.keeper.get(mid).sleeves == [] and pot.launched == []


def test_selling_everything_from_the_kill_switch_brings_the_money_home(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open()
    pot.fund(mid, report)
    pot.launched.clear()
    pot.world.kill.trigger("test")
    pot.world.desk.liquidate_all()
    pot.world.tick()
    pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.sleeves == [] and m.cash == pytest.approx(m.value) and pot.launched == []
    pot.world.kill.reset(confirmation="RESET")
    pot.world.tick()
    assert pot.launched == [mid], "once trading is allowed again it starts over"


def test_pause_resume_and_cash_out(pot: Pot, report: EvidenceReport) -> None:
    mid = pot.open()
    sid = pot.fund(mid, report).sleeves[0].space_id
    pot.keeper.pause(mid)
    pot.world.tick()
    assert pot.world.desk.get(sid).status == "paused" and pot.world.desk.get(sid).holdings
    assert pot.keeper.get(mid).sleeves, "pausing keeps what it holds"
    pot.keeper.resume(mid)
    assert pot.world.desk.get(sid).status == "running"
    with pytest.raises(ValueError, match="Cash it out"):
        pot.keeper.delete(mid)
    pot.keeper.cash_out(mid)
    with pytest.raises(ValueError, match="still selling"):
        pot.keeper.delete(mid)
    pot.world.tick()
    m = pot.keeper.get(mid)
    assert m.status == "cashed_out" and m.sleeves == [] and m.cash == pytest.approx(m.value)
    pot.launched.clear()
    pot.keeper.resume(mid)
    pot.world.tick()
    assert pot.launched == [mid]
    pot.keeper.cash_out(mid)
    pot.keeper.delete(mid)
    assert pot.keeper.list_missions() == []
    with pytest.raises(KeyError):
        pot.keeper.get(mid)


def test_a_crash_between_funding_and_saving_never_creates_money(
    pot: Pot, report: EvidenceReport
) -> None:
    mid = pot.open()
    pot.world.desk.create(CreateSpace(name="lost", capital=600), HOLD, mission_id=mid)
    pot.reboot()
    assert pot.world.desk.list_spaces() == []
    assert pot.keeper.get(mid).cash == 1000.0

    m = pot.fund(mid, report)
    pot.reboot()
    again = pot.keeper.get(mid)
    assert again.sleeves == m.sleeves and again.cash == m.cash
    assert len(pot.world.desk.list_spaces()) == 1

    (pot.keeper.dir / f"{mid}.json").write_text("damaged", encoding="utf-8")
    pot.reboot()
    assert len(pot.world.desk.list_spaces()) == 1, "an unreadable pot must not delete its sleeves"


def test_doubling_is_announced_once(pot: Pot, report: EvidenceReport) -> None:
    mid = pot.open()
    pot.fund(mid, report)
    pot.jump(SPY=210.0)
    pot.world.tick()
    titles = [n.title for n in pot.world.notices.list_notices()]
    assert titles.count("Seed is now 2x") == 1


def test_a_round_cancelled_before_it_started_is_forgotten(pot: Pot) -> None:
    mid = pot.open()
    assert pot.keeper.thinking(mid) is not None and pot.launched == [mid]
    with pytest.raises(ValueError, match="already"):
        pot.keeper.think_now(mid)
    pot.job_alive = False
    pot.world.tick()
    assert pot.keeper.thinking(mid) is None
    pot.world.tick(pot.world.now + timedelta(hours=2))
    assert pot.launched == [mid, mid]


def test_noise_earns_no_money_and_the_round_is_written_down(tmp_path: Path) -> None:
    batch = {
        "view": "Trends persist.",
        "ideas": [
            {"market": "us_index", "strategy": TREND},
            {"market": "us_index", "strategy": {**TREND, "name": "Cheat", "universe": ["NVDA"]}},
            {"market": "crypto", "strategy": TREND},
            {"market": "us_index", "strategy": {"name": "Broken"}},
        ],
    }
    pot = Pot(tmp_path, ScriptedModel(batch), ScriptedModel(RuntimeError("down")))
    mid = pot.open()
    m = pot.think(mid)
    cycle = m.cycles[0]
    assert m.plan == [] and m.cash == 1000.0 and cycle.chosen == []
    assert "Staying in cash" in cycle.decision and cycle.decided_by == "fixed rules"
    mine = {i.name: i for i in cycle.ideas[::-1] if i.author == "scripted"}
    assert mine["Slow trend"].status == "tested" and mine["Slow trend"].sharpe is not None
    assert mine["Slow trend"].code and mine["Slow trend"].rules
    assert "NVDA" in mine["Cheat"].problem and mine["Broken"].status == "rejected"
    assert cycle.views == [{"author": "scripted", "text": "Trends persist."}]
    assert any("went wrong" in n for n in cycle.notes), "the partner's failure is shown"
    assert cycle.markets[0].tried >= 8 and not cycle.markets[0].passed
    assert m.next_cycle_at == pot.world.now + CADENCE and pot.keeper.thinking(mid) is None


def passing(pot: Pot, monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend the evidence is good, to reach the steps behind the checks."""
    real = pot.world.desk.lab.evaluate

    def kind(spec: StrategySpec, **kw: Any) -> EvidenceReport:
        out = real(spec, **kw)
        good = out.verdict.model_copy(update={"grade": "strong", "summary": "Holds up."})
        out = out.model_copy(update={"verdict": good, "dsr": 0.99})
        pot.world.desk.lab._write(out)
        return out

    def trial(*a: Any, **kw: Any) -> Any:
        out = rehearse(*a, **kw)
        assert out is not None
        return out.model_copy(update={"growth": 0.05})

    # Each round draws its own ideas. About one draw in nine makes no money at all on this made-up
    # history, and then staying in cash is right, so use a draw that has a winner.
    search = pot.keeper.search.run
    monkeypatch.setattr(
        pot.keeper.search,
        "run",
        lambda goal, **kw: search(goal.model_copy(update={"seed": 1}), **kw),
    )
    monkeypatch.setattr(pot.world.desk.lab, "evaluate", kind)
    monkeypatch.setattr("helix.research.search.rehearse", trial)


def test_a_passing_winner_is_sized_by_risk_and_funded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pot = Pot(tmp_path)
    passing(pot, monkeypatch)
    mid = pot.open(style="careful")
    m = pot.think(mid)
    assert len(m.plan) == 1 and 0 < m.plan[0].weight <= 1.0
    odds = m.cycles[0].odds
    assert odds is not None and 0 <= odds.shut_down <= 1 and odds.low <= odds.middle <= odds.high
    assert odds.exposure == pytest.approx(m.plan[0].weight)
    pot.world.tick()
    m = pot.keeper.get(mid)
    assert len(m.sleeves) == 1 and m.cash == pytest.approx(
        1000 * (1 - m.sleeves[0].weight), abs=0.02
    )
    pot.keeper._own(mid).next_cycle_at = pot.world.now
    m = pot.think(mid)
    assert m.cycles[-1].ideas == [] and "as expected" in m.cycles[-1].notes[0]
    assert len(m.sleeves) == 1, "a working strategy is left alone"


def test_models_can_veto_but_not_approve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Critic(ScriptedModel):
        def complete(self, messages: Any, schema: Any = None, *, model: Any = None) -> Any:
            text = messages[-1].content
            if "passed" not in text:
                return LLMResponse("ollama", "critic", '{"view":"","ideas":[]}', 1, 1, 1.0)
            name = json.loads(text.removeprefix("FACTS: "))["passed"][0]["name"]
            told = {
                "veto": [{"name": name, "reason": "Too fragile"}, {"name": "Ghost", "reason": "x"}],
                "summary": "It would make 999.9% a year.",
            }
            return LLMResponse("ollama", "critic", json.dumps(told), 1, 1, 1.0)

    pot = Pot(tmp_path, Critic())
    passing(pot, monkeypatch)
    m = pot.think(pot.open())
    cycle = m.cycles[0]
    assert m.plan == [] and [v["reason"] for v in cycle.vetoed] == ["Too fragile"]
    assert "999" not in cycle.decision and cycle.decided_by == "fixed rules"


def test_budget_stops_the_models_but_not_the_round(tmp_path: Path) -> None:
    model = ScriptedModel()
    pot = Pot(tmp_path, model, budget_ok=False)
    m = pot.think(pot.open())
    assert model.seen == [] and any("budget" in n for n in m.cycles[0].notes)
    assert m.cycles[0].markets and m.ai_cost == 0.0


def test_a_failed_round_is_retried_later_not_at_once(
    pot: Pot, monkeypatch: pytest.MonkeyPatch
) -> None:
    mid = pot.open()

    def broken(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("boom")

    monkeypatch.setattr(pot.keeper, "_think", broken)
    with pytest.raises(RuntimeError):
        pot.think(mid)
    m = pot.keeper.get(mid)
    assert pot.keeper.thinking(mid) is None
    assert m.next_cycle_at == pot.world.now + timedelta(hours=1)


def test_a_space_that_ends_while_thinking_funds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pot = Pot(tmp_path)
    passing(pot, monkeypatch)
    mid = pot.open()
    real = pot.keeper._think

    def slow(m: Mission, report: Any) -> Any:
        out = real(m, report)
        pot.keeper.cash_out(mid)
        return out

    monkeypatch.setattr(pot.keeper, "_think", slow)
    m = pot.think(mid)
    assert m.plan == [] and m.status == "cashed_out" and len(m.cycles) == 1


def test_the_rehearsal_cannot_see_the_future() -> None:
    rng = np.random.default_rng(3)
    returns = rng.normal(0.0004, 0.01, (900, 5))
    dates = [MONDAY + timedelta(days=i) for i in range(900)]
    kw: dict[str, Any] = {"bars_per_year": 252, "max_drawdown": 0.9, "switch_cost": 0.001}
    first = rehearse(returns, returns[:, 0], dates, **kw)
    changed = returns.copy()
    changed[700:] = rng.normal(0.01, 0.01, (200, 5))
    second = rehearse(changed, returns[:, 0], dates, **kw)
    assert first is not None and second is not None
    assert first.returns[: 700 - 504] == second.returns[: 700 - 504]
    assert first.returns != second.returns
    assert rehearse(returns[:300], returns[:300, 0], dates[:300], **kw) is None
    losing = rehearse(returns - 0.01, returns[:, 0], dates, **kw)
    assert losing is not None and set(losing.returns) == {0.0}, "with nothing good it holds cash"


def test_growth_ranking_prefers_believable_growth() -> None:
    n = 1000
    steady = np.full(n, 0.0004) + np.tile([0.002, -0.002], n // 2)
    wild = np.full(n, 0.0009) + np.tile([0.06, -0.06], n // 2)
    scores = growth_floor(np.column_stack([steady, wild]), 252)
    assert scores[0] > scores[1]


def test_an_entry_may_only_trade_the_searched_symbols(pot: Pot) -> None:
    with pytest.raises(ValueError, match="only trade"):
        pot.keeper.search.run(
            SearchGoal(universe_id="crypto", attempts=8), entries=[Entry(HOLD, "me")]
        )


def test_the_earliest_seal_binds_every_idea(pot: Pot) -> None:
    lab = pot.world.desk.lab
    bars, _ = lab.history.panel(["SPY", "QQQ", "IWM"])
    early = MONDAY - timedelta(days=700)
    lab._pins.parent.mkdir(parents=True, exist_ok=True)
    lab._pins.write_text(json.dumps({"SPY": early.isoformat()}), encoding="utf-8")
    result = pot.keeper.search.run(
        SearchGoal(universe_id="us_index", attempts=8), entries=[Entry(CATALOG["trend_200"], "me")]
    )
    assert result.rehearsal is not None and max(result.rehearsal.dates) < early
    assert bars.height


def test_odds_shrink_past_gains_and_count_the_dead() -> None:
    rng = np.random.default_rng(1)
    good = rng.normal(0.002, 0.01, (2000, 1))
    one = np.array([1.0])
    odds = year_ahead(good, one, value=100.0, floor_value=10.0)
    assert odds is not None and odds.shut_down == 0.0
    naive = float(np.exp(np.log1p(good).mean() * 252))
    assert 1.0 < odds.middle < naive, "half the past gain is not counted on"
    assert odds.fan[0]["p50"] == 1.0 and len(odds.fan) == 13
    awful = year_ahead(rng.normal(-0.02, 0.05, (2000, 1)), one, value=100.0, floor_value=50.0)
    assert awful is not None and awful.shut_down > 0.9 and awful.lose_money > 0.9
    assert year_ahead(good[:100], one, value=100.0, floor_value=10.0) is None


def test_weights_spread_risk_and_never_borrow() -> None:
    rng = np.random.default_rng(2)
    calm, wild = rng.normal(0, 0.005, 800), rng.normal(0, 0.02, 800)
    both = np.column_stack([calm, wild])
    free = risk_weights(both, None)
    assert free.sum() == pytest.approx(1.0) and free[0] > 3 * free[1]
    capped = risk_weights(both, 0.05)
    assert capped.sum() < 1.0
    assert float((both @ capped).std(ddof=1) * np.sqrt(252)) == pytest.approx(0.05, rel=0.01)
    assert risk_weights(both, 5.0).sum() == pytest.approx(1.0)
    assert risk_weights(both[:10], 0.05).tolist() == [0.5, 0.5]
    assert risk_weights(np.zeros((0, 0)), None).size == 0


def test_weekend_moves_are_kept_when_calendars_are_joined() -> None:
    days = [MONDAY + timedelta(days=i) for i in range(8)]
    crypto = Track(days, [0.0, 0.01, 0.01, 0.01, 0.01, 0.10, 0.10, 0.01])
    stocks = Track([d for d in days if d.weekday() < 5], [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    joined = align([crypto, stocks])
    assert joined.shape == (5, 2)
    assert joined[-1, 0] == pytest.approx(1.1 * 1.1 * 1.01 - 1)
    assert align([]).size == 0


def test_settings_are_checked() -> None:
    for bad in ({"capital": 1}, {"floor": 0}, {"markets": []}, {"name": "  "}, {"style": "yolo"}):
        with pytest.raises(ValueError):
            NewMission(**{"name": "ok", **bad})
    assert Team().lead is None and keeper_module.MIN_SLEEVE == 10.0


def test_a_pot_cannot_start_above_the_largest_order(tmp_path: Path) -> None:
    pot = Pot(tmp_path)
    assert pot.keeper.get(pot.open(name="Full", capital=250_000)).capital == 250_000
    for too_much in (250_000.01, 1_000_000):
        with pytest.raises(ValueError, match=r"at most \$250,000\."):
            pot.open(name="Big", capital=too_much)
    pot.world.limits = DESK_LIMITS.model_copy(update={"max_order_notional": 5_000.0})
    with pytest.raises(ValueError, match=r"at most \$5,000\."):
        pot.open(name="Big", capital=5_001)
    pot.world.limits = DESK_LIMITS.model_copy(update={"max_order_notional": 2_000_000.0})
    with pytest.raises(ValueError, match=r"at most \$250,000\."):
        pot.open(name="Big", capital=250_001)
    assert [m.name for m in pot.keeper.list_missions()] == ["Full"], "a refused pot leaves nothing"


def test_a_pot_from_before_the_maximum_keeps_working(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pot = Pot(tmp_path)
    with monkeypatch.context() as earlier:
        earlier.setattr(keeper_module, "MAX_CAPITAL", 1_000_000.0)
        pot.world.limits = DESK_LIMITS.model_copy(update={"max_order_notional": 1_000_000.0})
        mid = pot.open(name="Old", capital=1_000_000)
    pot.world.limits = DESK_LIMITS
    pot.reboot()
    pot.world.tick()
    assert pot.keeper.get(mid).capital == 1_000_000 and pot.keeper.get(mid).status == "alive"
    assert pot.keeper.pause(mid).status == "paused"
    assert pot.keeper.resume(mid).status == "alive"
    assert pot.keeper.cash_out(mid).status == "cashed_out"


def test_a_reasoned_runner_up_gets_a_hearing_but_a_generated_one_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pot = Pot(
        tmp_path, ScriptedModel({"view": "", "ideas": [{"market": "us_index", "strategy": TREND}]})
    )
    lab, real = pot.world.desk.lab, pot.world.desk.lab.evaluate
    mine = StrategySpec.model_validate(TREND).fingerprint()
    checked: list[str] = []
    luck = {"dsr": 0.9}

    def picky(spec: StrategySpec, **kw: Any) -> EvidenceReport:
        """Only the model's own idea passes."""
        checked.append(spec.fingerprint())
        out = real(spec, **kw)
        grade = "promising" if spec.fingerprint() == mine else "weak"
        out = out.model_copy(
            update={"verdict": out.verdict.model_copy(update={"grade": grade}), **luck}
        )
        lab._write(out)
        return out

    def ranked(goal: SearchGoal, **kw: Any) -> Any:
        """Put a generated idea first and make every idea look profitable."""
        out = StrategySearch.run(pot.keeper.search, goal, **kw)
        rows = sorted(out.attempts, key=lambda r: r["author"] != "generator")
        rows = [{**r, "rank": i, "score": 1.0, "in_bounds": True} for i, r in enumerate(rows)]
        return out.model_copy(update={"attempts": rows, "winner_run_id": real(HOLD).id})

    monkeypatch.setattr(lab, "evaluate", picky)
    monkeypatch.setattr(pot.keeper.search, "run", ranked)
    mid = pot.open()
    m = pot.think(mid)
    verdict = m.cycles[0].markets[0]
    assert verdict.passed and verdict.author == "scripted" and verdict.beaten
    assert [p.fingerprint for p in m.plan] == [mine]
    allowed = {s.fingerprint() for s in textbook("us_index")} | {mine}
    assert len([c for c in checked if c in allowed]) <= RUNNERS_UP + 1

    # The same idea is turned away when so much was tried that luck explains it.
    luck["dsr"] = 0.2
    pot.models = [ScriptedModel({"view": "", "ideas": [{"market": "us_index", "strategy": TREND}]})]
    m = pot.think(pot.open())
    assert m.plan == [] and not m.cycles[0].markets[0].passed


def test_the_yardstick_keeps_its_dividends(pot: Pot) -> None:
    mid = pot.open()
    pot.world.tick(MONDAY + timedelta(minutes=6), SPY=100.0)
    pot.world.actions = [CorporateAction("SPY", TUESDAY_OPEN, "dividend", 2.0)]
    for minutes in (1, 7, 13):
        pot.world.tick(TUESDAY_OPEN + timedelta(minutes=minutes), SPY=98.0)
    assert pot.keeper.get(mid).equity[-1].benchmark == pytest.approx(1000.0)
