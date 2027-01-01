"""Copilot, strategy search and background jobs."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from helix.ai import builtin
from helix.ai.copilot import Copilot, compare_with_holding, parse_action, unverified_numbers
from helix.ai.providers.base import LLMResponse, Message
from helix.audit.log import AuditLog
from helix.data.history import HistoryStore, RawHistory
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab
from helix.research.jobs import Job, JobRunner
from helix.research.search import Entry, SearchGoal, StrategySearch
from tests.test_evidence import NOW, noise_fetcher


class ScriptedModel:
    """Replays canned replies and records what it was sent."""

    default_model = "scripted"

    def __init__(self, *replies: Any, name: str = "ollama") -> None:
        self.provider_name = name
        self.replies = list(replies)
        self.seen: list[list[Message]] = []

    def complete(self, messages: list[Message], schema: Any = None, *, model: Any = None) -> Any:
        self.seen.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return LLMResponse(self.provider_name, "scripted", text, 1000, 1000, 5.0)


def build(tmp_path: Path, model: ScriptedModel | None, budget: float = 5.0) -> Copilot:
    lab = EvidenceLab(tmp_path, HistoryStore(tmp_path, fetcher=noise_fetcher(), clock=lambda: NOW))
    return Copilot(
        data_dir=tmp_path,
        lab=lab,
        search=StrategySearch(tmp_path, lab),
        jobs=JobRunner(tmp_path),
        audit=AuditLog(tmp_path),
        choose_provider=lambda: (model, "scripted") if model else None,
        daily_budget_usd=lambda: budget,
    )


def talk(pilot: Copilot, text: str, conversation: str | None = None) -> Any:
    return talk_until_done(pilot, pilot.ask(text, conversation).id)


def talk_until_done(pilot: Copilot, conversation: str) -> Any:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        latest = pilot.get(conversation)
        if latest.messages[-1].status != "working":
            return latest
        time.sleep(0.02)
    raise AssertionError("copilot did not finish")


def answer(text: str) -> dict[str, str]:
    return {"action": "answer", "text": text}


def test_model_proposal_is_validated_tested_and_explained(tmp_path: Path) -> None:
    bad = {"name": "Oops", "universe": ["SPY"], "benchmark": "SPY", "signal": {"kind": "magic"}}
    good = CATALOG["trend_200"].model_dump(mode="json")
    model = ScriptedModel(
        {"action": "test_strategy", "strategy": bad},
        {"action": "test_strategy", "strategy": good},
        answer("It failed: the Sharpe was 9.99."),
    )
    reply = talk(build(tmp_path, model), "test a trend filter").messages[-1]
    assert reply.status == "done" and len(reply.run_ids) == 1
    assert "not a valid action" in model.seen[1][-1].content
    assert "verdict" in model.seen[2][-1].content
    assert reply.unverified == ["9.99"], "an invented figure must be flagged"


def test_model_cannot_swap_the_requested_ticker(tmp_path: Path) -> None:
    spy = CATALOG["trend_200"].model_dump(mode="json")
    model = ScriptedModel(
        {"action": "test_strategy", "strategy": spy}, answer("Understood."), answer("Understood.")
    )
    pilot = build(tmp_path, model)
    reply = talk(pilot, "trend filter on QQQ please").messages[-1]
    assert pilot.lab.get(reply.run_ids[0]).spec.universe == ["QQQ"], "falls back to what was asked"
    assert "asked about QQQ" in model.seen[1][-1].content


def test_model_cannot_promise_a_test_instead_of_running_it(tmp_path: Path) -> None:
    promise = answer("I will test that for you and compare the results.")
    act = {"action": "test_strategy", "strategy_id": "trend_200"}
    nudged = ScriptedModel(promise, act, answer("Tested."))
    reply = talk(build(tmp_path / "a", nudged), "test a trend strategy").messages[-1]
    assert reply.text == "Tested." and len(reply.run_ids) == 1
    stubborn = ScriptedModel(promise, promise, promise)
    forced = talk(build(tmp_path / "b", stubborn), "test a trend strategy").messages[-1]
    assert len(forced.run_ids) == 1 and "Sharpe" in forced.text


def test_request_is_still_tested_when_the_model_cannot_write_it_correctly(tmp_path: Path) -> None:
    spec = CATALOG["trend_200"].model_dump(mode="json")
    slip = {"action": "test_strategy", "strategy": {**spec, "exits": {"trailing_stop": True}}}
    model = ScriptedModel(slip, slip, answer("It did worse than holding."))
    pilot = build(tmp_path, model)
    ask = "Hold QQQ only while it is above its 150-day average, with a 10% trailing stop."
    reply = talk(pilot, ask).messages[-1]
    built = pilot.lab.get(reply.run_ids[0]).spec
    assert built.universe == ["QQQ"] and built.exits.trailing_stop == 0.10
    assert built.signal.entry[0].right.window == 150  # type: ignore[union-attr]
    assert reply.text == "It did worse than holding."


def test_describing_a_strategy_never_turns_into_a_search_for_another_one(tmp_path: Path) -> None:
    model = ScriptedModel(
        {"action": "search", "universe_id": "sectors"},
        {"action": "test_strategy", "strategy_id": "trend_200"},
        answer("Tested."),
    )
    reply = talk(build(tmp_path, model), "hold SPY above its 200-day average").messages[-1]
    assert reply.search_ids == [] and len(reply.run_ids) == 1
    assert "one specific strategy" in model.seen[1][-1].content


@pytest.mark.parametrize("attempt", ["place_order", "start_bot", "set_risk_limits", "read_secret"])
def test_there_is_no_action_that_touches_money_or_secrets(attempt: str) -> None:
    with pytest.raises(ValueError, match="not a valid action"):
        parse_action(json.dumps({"action": attempt, "symbol": "SPY", "quantity": 100}))


def test_budget_exhaustion_falls_back_to_the_builtin_assistant(tmp_path: Path) -> None:
    model = ScriptedModel(answer("One."), answer("Two."), name="anthropic")
    pilot = build(tmp_path, model, budget=0.01)
    assert talk(pilot, "hi").messages[-1].text == "One."
    second = talk(pilot, "hello again").messages[-1]
    assert second.provider == "builtin" and len(model.replies) == 1


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectError("boom"), "Could not reach"),
        (
            httpx.HTTPStatusError(
                "x", request=httpx.Request("POST", "http://x"), response=httpx.Response(401)
            ),
            "rejected the API key",
        ),
        (RuntimeError("secret internals"), "Something went wrong"),
    ],
)
def test_provider_failures_become_plain_messages(
    tmp_path: Path, error: Exception, expected: str
) -> None:
    reply = talk(build(tmp_path, ScriptedModel(error)), "hi").messages[-1]
    assert reply.status == "failed" and expected in reply.text
    assert "secret internals" not in reply.text


def test_conversations_persist_and_follow_ups_see_earlier_reports(tmp_path: Path) -> None:
    first = ScriptedModel({"action": "test_strategy", "strategy_id": "trend_200"}, answer("Done."))
    convo = talk(build(tmp_path, first), "test the trend filter")
    second = ScriptedModel(answer("As before."))
    pilot = build(tmp_path, second)
    assert [c["id"] for c in pilot.list_conversations()] == [convo.id]
    talk(pilot, "why?", convo.id)
    assert any("Report from that turn" in m.content for m in second.seen[0])


def test_builtin_assistant_works_with_no_model(tmp_path: Path) -> None:
    pilot = build(tmp_path, None)
    tested = talk(pilot, "buy dips in QQQ above the 200-day average with a 5% stop").messages[-1]
    spec = pilot.lab.get(tested.run_ids[0]).spec
    assert spec.universe == ["QQQ"] and spec.exits.stop_loss == 0.05
    assert "Sharpe" in tested.text
    assert "closed at" in talk(pilot, "how is SPY doing?").messages[-1].text
    assert talk(pilot, "hello").messages[-1].text == builtin.CAPABILITIES


def test_comparisons_state_the_direction_correctly(tmp_path: Path) -> None:
    report = build(tmp_path, None).lab.evaluate(CATALOG["trend_200"])
    fall = {"max_drawdown": -0.64, "cagr": 0.05, "sharpe": 0.49}
    hold = {"max_drawdown": -0.83, "cagr": 0.09, "sharpe": 0.48}
    lines = compare_with_holding(
        report.model_copy(
            update={
                "strategy": report.strategy.model_copy(update=fall),
                "benchmark": report.benchmark.model_copy(update=hold),
            }
        )
    )
    assert "WORSE" in lines[0] and "about the same" in lines[1] and "BETTER" in lines[2]


def test_number_checker_accepts_rounding_and_flags_inventions() -> None:
    facts = '{"sharpe": "0.63", "yearly_return": "8.4%", "stop": 0.05}'
    assert unverified_numbers("Sharpe 0.63, about 8% a year, 5% stop, top 3 of 40", facts) == []
    assert unverified_numbers("It will return 25% with a 2.10 Sharpe", facts) == ["25%", "2.10"]


def test_search_charges_for_every_attempt_and_picks_in_sample(tmp_path: Path) -> None:
    lab = EvidenceLab(tmp_path, HistoryStore(tmp_path, fetcher=noise_fetcher(), clock=lambda: NOW))
    goal = SearchGoal(universe_id="us_index", attempts=12, min_sharpe=1.5)
    found = StrategySearch(tmp_path, lab).run(goal)
    assert found.met_goal is False, "there is nothing to find in noise"
    allowed = [a for a in found.attempts if a["in_bounds"]] or found.attempts
    assert found.attempts[0]["sharpe"] == max(a["sharpe"] for a in allowed)
    if found.winner_run_id:
        report = lab.get(found.winner_run_id)
        assert report.trials == len(found.attempts)
        assert report.pbo == found.pbo is not None
    assert StrategySearch(tmp_path, lab).get(found.id) == found


class SlowModel(ScriptedModel):
    """Holds its first reply until it is let go."""

    def __init__(self, *replies: Any) -> None:
        super().__init__(*replies)
        self.asked, self.go = threading.Event(), threading.Event()

    def complete(self, messages: list[Message], schema: Any = None, *, model: Any = None) -> Any:
        if not self.asked.is_set():
            self.asked.set()
            assert self.go.wait(20)
        return super().complete(messages, schema, model=model)


def test_an_answer_can_be_stopped_at_once_and_its_late_reply_is_dropped(tmp_path: Path) -> None:
    model = SlowModel(answer("Too late."), answer("The second one."))
    pilot = build(tmp_path, model)
    convo = pilot.ask("What is a Sharpe ratio?")
    assert model.asked.wait(20)
    stopped = pilot.stop(convo.id).messages[-1]
    assert stopped.status == "done" and "Stopped" in stopped.text
    assert all(s.status != "running" for s in stopped.steps)

    # The talk goes on while the first model call is still open, and only the new answer lands.
    pilot.ask("And a drawdown?", convo.id)
    model.go.set()
    after = talk_until_done(pilot, convo.id)
    assert [m.role for m in after.messages] == ["user", "assistant"] * 2
    assert "Stopped" in after.messages[1].text
    assert after.messages[3].status == "done"
    # Stopping something that has finished changes nothing.
    assert pilot.stop(convo.id) == pilot.get(convo.id)
    with pytest.raises(KeyError):
        pilot.stop("nope")


def test_the_last_question_can_be_replaced(tmp_path: Path) -> None:
    pilot = build(tmp_path, ScriptedModel(answer("One."), answer("Two."), answer("Three.")))
    first = talk(pilot, "What is a Sharpe ratio?")
    talk(pilot, "What is a drawdwon?", first.id)
    pilot.ask("What is a drawdown?", first.id, replace=True)
    after = talk_until_done(pilot, first.id)
    assert [m.text for m in after.messages] == [
        "What is a Sharpe ratio?",
        "One.",
        "What is a drawdown?",
        "Three.",
    ]


class WatchedLock:
    """Notes what readers are told about an answer whenever its worker reaches for the lock."""

    def __init__(self, pilot: Copilot) -> None:
        self.pilot, self.inner, self.told = pilot, pilot._lock, list[str]()
        self.reader = threading.get_ident()

    def __enter__(self) -> None:
        if threading.get_ident() != self.reader:
            self.told += [c.messages[-1].status for c in list(self.pilot._live.values())]
        self.inner.acquire()

    def __exit__(self, *_: object) -> None:
        self.inner.release()


@pytest.mark.parametrize(
    ("reply", "ending"), [(answer("One."), "done"), (RuntimeError("no"), "failed")]
)
def test_an_answer_is_not_called_finished_while_the_next_question_would_be_refused(
    tmp_path: Path, reply: Any, ending: str
) -> None:
    pilot = build(tmp_path, ScriptedModel(reply))
    lock = WatchedLock(pilot)
    pilot._lock = lock  # type: ignore[assignment]
    assert talk(pilot, "What is a Sharpe ratio?").messages[-1].status == ending
    assert lock.told and set(lock.told) == {"working"}


def test_a_fund_younger_than_the_oldest_seal_is_refused_in_words(tmp_path: Path) -> None:
    whole, young = noise_fetcher(5000), noise_fetcher(900)

    def fetch(symbol: str) -> RawHistory:
        return young(symbol) if symbol == "DBC" else whole(symbol)

    lab = EvidenceLab(tmp_path, HistoryStore(tmp_path, fetcher=fetch, clock=lambda: NOW))
    lab.evaluate(CATALOG["trend_200"])  # seals SPY on a day when DBC did not exist
    ideas = [Entry(CATALOG["trend_200"], "textbook")]
    with pytest.raises(ValueError, match="DBC"):
        StrategySearch(tmp_path, lab).run(SearchGoal(attempts=8), entries=ideas)


def wait_for(runner: JobRunner, job: Job, done: Callable[[Job], bool]) -> Job:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        now = runner.get(job.id)
        if done(now):
            return now
        time.sleep(0.01)
    raise AssertionError("job did not settle")


def test_jobs_report_progress_cancel_and_survive_restart(tmp_path: Path) -> None:
    runner = JobRunner(tmp_path)
    started = threading.Event()

    def slow(report: Callable[[float, str], None]) -> dict[str, Any]:
        while True:
            report(0.5, "halfway")
            started.set()
            time.sleep(0.01)

    job = runner.submit("demo", "Slow", slow)
    assert started.wait(5)
    runner.cancel(job.id)
    assert wait_for(runner, job, lambda j: j.finished_at is not None).status == "cancelled"

    def broken(_report: Callable[[float, str], None]) -> dict[str, Any]:
        raise RuntimeError("/private/path/leak")

    failed = runner.submit("demo", "Broken", broken)
    result = wait_for(runner, failed, lambda j: j.finished_at is not None)
    assert result.status == "failed" and "leak" not in result.error

    path = tmp_path / "jobs.json"
    rows = json.loads(path.read_text())
    rows.append(
        Job(
            id="z", kind="demo", title="Was running", status="running", created_at=datetime.now(UTC)
        ).model_dump(mode="json")
    )
    path.write_text(json.dumps(rows))
    assert JobRunner(tmp_path).get("z").status == "failed"


def test_the_persons_own_results_come_from_the_desk(tmp_path: Path) -> None:
    model = ScriptedModel(
        {"action": "my_spaces"}, {"action": "answer", "text": "Balanced core is at -1.60%."}
    )
    pilot = build(tmp_path, model)
    pilot._paper = lambda: [{"name": "Balanced core", "return_since_start": "-1.60%"}]
    reply = talk(pilot, "How is my account doing?").messages[-1]
    assert reply.status == "done" and reply.unverified == []
    assert [s.label for s in reply.steps] == ["Looking at your spaces"]
    assert "-1.60%" in model.seen[1][-1].content
