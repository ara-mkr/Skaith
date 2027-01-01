from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from helix.ai import builtin
from helix.ai.budget import response_cost
from helix.ai.copilot.actions import _PROMISE, parse_action, short_errors
from helix.ai.copilot.budget import over_budget
from helix.ai.copilot.errors import explain_failure
from helix.ai.copilot.models import ChatMessage, Conversation, CopilotAction, ProviderChoice, Step
from helix.ai.copilot.numbers import unverified_numbers
from helix.ai.copilot.prompts import system_prompt
from helix.ai.copilot.summaries import market_snapshot, summarise_report
from helix.ai.providers.base import Message
from helix.audit.log import AuditLog, sha256_text
from helix.data.history import DataUnavailableError
from helix.fsio import atomic_write_text
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab
from helix.research.jobs import JobCancelledError, JobRunner
from helix.research.search import SearchGoal, StrategySearch
from helix.research.spec import StrategySpec

logger = logging.getLogger(__name__)
MAX_STEPS = 7
_HISTORY_TURNS = 8


class Copilot:
    """Runs conversations in the background and stores them on disk."""

    def __init__(
        self,
        *,
        data_dir: Path,
        lab: EvidenceLab,
        search: StrategySearch,
        jobs: JobRunner,
        audit: AuditLog,
        choose_provider: Callable[[], ProviderChoice | None],
        daily_budget_usd: Callable[[], float],
        lessons: Callable[[], list[dict[str, Any]]] = list,
        paper: Callable[[], list[dict[str, Any]]] = list,
    ) -> None:
        self.dir = Path(data_dir) / "copilot"
        self.lab = lab
        self.search = search
        self.jobs = jobs
        self.audit = audit
        self._choose = choose_provider
        self._budget = daily_budget_usd
        self._lessons = lessons
        self._paper = paper
        self._lock = threading.RLock()
        self._live: dict[str, Conversation] = {}
        self._jobs: dict[str, str] = {}  # conversation to the job that is answering it

    def _path(self, conversation_id: str) -> Path:
        return self.dir / f"{Path(conversation_id).name}.json"

    def _save(self, convo: Conversation) -> None:
        convo.updated_at = datetime.now(tz=UTC)
        atomic_write_text(self._path(convo.id), convo.model_dump_json())

    def get(self, conversation_id: str) -> Conversation:
        with self._lock:
            if conversation_id in self._live:
                return self._live[conversation_id].model_copy(deep=True)
            path = self._path(conversation_id)
            if not path.exists():
                raise KeyError(f"No such conversation: {conversation_id}")
            convo = Conversation.model_validate_json(path.read_text(encoding="utf-8"))
        for m in convo.messages:
            if m.status == "working":  # the app closed mid-answer
                m.status, m.text = "failed", "The app was closed before this finished."
        return convo

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.dir.exists():
            return []
        rows = []
        for path in self.dir.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                rows.append({k: raw[k] for k in ("id", "title", "updated_at")})
            except (OSError, ValueError, KeyError):
                continue
        return sorted(rows, key=lambda r: r["updated_at"], reverse=True)[:limit]

    def delete(self, conversation_id: str) -> None:
        with self._lock:
            if conversation_id in self._live:
                raise ValueError("Wait for the current answer to finish first")
            self._path(conversation_id).unlink(missing_ok=True)

    def stop(self, conversation_id: str) -> Conversation:
        """End the answer in progress at once. Work already under way finishes unseen."""
        with self._lock:
            convo = self._live.pop(conversation_id, None)
            if convo is None:
                return self.get(conversation_id)  # it finished first
            kept = convo.model_copy(deep=True)
            reply = kept.messages[-1]
            reply.status, reply.text = "done", "Stopped before it finished."
            for step in reply.steps:
                if step.status == "running":
                    step.status = "failed"
            self._save(kept)
            job = self._jobs.pop(conversation_id, None)
        if job:
            self.jobs.cancel(job)
        return kept

    def ask(
        self, text: str, conversation_id: str | None = None, *, replace: bool = False
    ) -> Conversation:
        """Store the question, start answering in the background, return immediately.

        With `replace`, the last question and its answer make way for this one.
        """
        now = datetime.now(tz=UTC)
        with self._lock:
            if conversation_id and conversation_id in self._live:
                raise ValueError("Still answering the previous message")
            convo = (
                self.get(conversation_id)
                if conversation_id
                else Conversation(
                    id=uuid.uuid4().hex[:12],
                    title=text.strip().splitlines()[0][:60],
                    created_at=now,
                    updated_at=now,
                )
            )
            if replace:
                asked = [i for i, m in enumerate(convo.messages) if m.role == "user"]
                del convo.messages[asked[-1] if asked else 0 :]
            convo.messages.append(
                ChatMessage(id=uuid.uuid4().hex[:8], role="user", text=text, created_at=now)
            )
            reply = ChatMessage(
                id=uuid.uuid4().hex[:8], role="assistant", status="working", created_at=now
            )
            convo.messages.append(reply)
            self._live[convo.id] = convo
            self._save(convo)
            job = self.jobs.submit(
                "copilot", convo.title, lambda report: self._answer(convo, reply, report)
            )
            self._jobs[convo.id] = job.id
        return convo.model_copy(deep=True)

    def _answer(
        self, convo: Conversation, reply: ChatMessage, report: Callable[[float, str], None]
    ) -> dict[str, Any]:
        ending = reply.status
        try:
            choice = self._choose()
            if choice is not None and self._over_budget(choice[0].provider_name):
                self._step(reply, "note", "Daily AI budget reached, using the built-in assistant")
                reply.steps[-1].status = "done"
                choice = None
            if choice is None:
                self._answer_builtin(convo, reply, report)
            else:
                self._answer_with_model(convo, reply, choice, report)
            ending = "done"
        except JobCancelledError:
            raise
        except Exception as exc:
            ending = "failed"
            for step in reply.steps:
                if step.status == "running":
                    step.status = "failed"
            reply.text = explain_failure(exc)
            logger.warning("Copilot turn failed: %s", type(exc).__name__)
        finally:
            with self._lock:
                # Set in here, so nobody sees a finished answer while the next question is refused.
                reply.status = ending
                # A stopped answer has already been saved, and the talk may have moved on since.
                if self._live.get(convo.id) is convo:
                    del self._live[convo.id]
                    self._jobs.pop(convo.id, None)
                    self._save(convo)
        return {"conversation_id": convo.id}

    def _over_budget(self, provider: str) -> bool:
        return over_budget(self.audit, provider, self._budget())

    @staticmethod
    def _step(reply: ChatMessage, kind: str, label: str) -> Step:
        step = Step(kind=kind, label=label)
        reply.steps.append(step)
        return step

    def _answer_with_model(
        self,
        convo: Conversation,
        reply: ChatMessage,
        choice: ProviderChoice,
        report: Callable[[float, str], None],
    ) -> None:
        provider, model = choice
        reply.provider, reply.model = provider.provider_name, model
        prompt = system_prompt()
        if learned := self._lessons():
            prompt += "\n\nLessons from past losses on this desk. Apply them:\n" + "\n".join(
                f"- {row['lesson']}" for row in learned
            )
        messages = [Message("system", prompt)]
        evidence: list[str] = []
        for m in convo.messages[:-1][-_HISTORY_TURNS:]:
            content = m.text
            if m.role == "assistant":
                for run_id in m.run_ids:
                    try:
                        facts = json.dumps(summarise_report(self.lab.get(run_id)))
                    except KeyError:
                        continue
                    evidence.append(facts)
                    content += f"\n[Report from that turn: {facts}]"
            messages.append(Message(m.role, content))
        evidence += [m.text for m in convo.messages if m.role == "user"]

        asked = convo.messages[-2].text
        earlier = any(m.run_ids or m.search_ids for m in convo.messages[:-1])
        plain_reading = builtin.parse_request(asked)["action"]
        must_act = not earlier and plain_reading != "answer"
        acted, slips = False, 0
        for turn in range(MAX_STEPS):
            report(turn / MAX_STEPS, "Thinking")
            thinking = self._step(reply, "think", "Thinking")
            resp = provider.complete(messages, CopilotAction, model=model)
            self._log_call(resp, messages)
            thinking.status = "done"
            messages.append(Message("assistant", resp.text))
            try:
                act = parse_action(resp.text)
                if act.action == "answer":
                    if not act.text.strip():
                        raise ValueError("An answer needs text")
                    if must_act and not acted and turn < 2:
                        raise ValueError(
                            "Nothing has been run yet, and promising to do it later is not "
                            "possible: this answer ends the turn. Reply with an action such as "
                            "test_strategy now, then answer from its result."
                        )
                    if must_act and not acted:
                        break  # the model will not act, so run the plain reading of the request
                    reply.steps.remove(thinking)
                    reply.text = act.text.strip()
                    if _PROMISE.search(reply.text):  # it is over: say what was found instead
                        reply.text = self._fallback_summary(reply) or reply.text
                    reply.unverified = unverified_numbers(reply.text, "\n".join(evidence))
                    return
                if act.action == "search" and plain_reading == "test_strategy" and not acted:
                    raise ValueError(
                        "The user described one specific strategy. Turn exactly that into rules "
                        "with test_strategy. Do not search for a different one."
                    )
                result = self._perform(act, reply, report, asked=asked)
                acted = True
            except (ValueError, KeyError, DataUnavailableError) as exc:
                if reply.steps and reply.steps[-1].status == "running":
                    reply.steps[-1].status = "failed"
                    reply.steps[-1].detail = short_errors(exc)
                reply.steps = [s for s in reply.steps if s is not thinking]
                result = {"error": short_errors(exc)}
                slips += 1
                if slips == 2 and plain_reading == "test_strategy" and must_act and not acted:
                    # The idea is clear even if the model cannot spell it.
                    spec = builtin.parse_request(asked)["strategy"]
                    result = self._test(spec, None, reply, report)
                    result["note"] = (
                        "The app built these rules from the request. Now answer from this."
                    )
                    acted = True
            else:
                reply.steps.remove(thinking)
            payload = json.dumps(result)
            evidence.append(payload)
            messages.append(Message("user", f"TOOL RESULT: {payload}"))
        if must_act and not acted:
            reply.steps = [s for s in reply.steps if s.status == "failed"]
            self._answer_builtin(convo, reply, report)
            return
        reply.text = self._fallback_summary(reply) or (
            "I could not finish that in a reasonable number of steps. Try asking for one thing."
        )

    def _perform(
        self,
        act: CopilotAction,
        reply: ChatMessage,
        report: Callable[[float, str], None],
        *,
        asked: str = "",
    ) -> dict[str, Any]:
        """Execute one research action and return a JSON-safe result for the model."""
        if act.action == "test_strategy":
            if act.strategy is not None:
                spec = act.strategy
                sid = None
                missing = [s for s in builtin.mentioned_symbols(asked) if s not in spec.symbols()]
                if missing:  # small models sometimes swap in the ticker from the example
                    raise ValueError(
                        f"The user asked about {', '.join(missing)} but this strategy trades "
                        f"{', '.join(spec.universe)}. Put the requested symbols in universe."
                    )
            elif act.strategy_id in CATALOG:
                sid, spec = act.strategy_id, CATALOG[act.strategy_id]
            else:
                raise ValueError(f"Unknown strategy_id. Choose one of: {', '.join(CATALOG)}")
            return self._test(spec, sid, reply, report)
        if act.action == "search":
            goal = SearchGoal(
                universe_id=act.universe_id or "cross_asset",
                symbols=act.symbols,
                **{
                    k: v
                    for k, v in (
                        ("min_sharpe", act.min_sharpe),
                        ("max_drawdown", abs(act.max_drawdown) if act.max_drawdown else None),
                    )
                    if v is not None
                },
            )
            step = self._step(reply, "search", "Searching for strategies")
            found = self.search.run(goal, progress=self._relay(step, report))
            step.status, step.detail = "done", f"{len(found.attempts)} ideas tried"
            reply.search_ids.append(found.id)
            out: dict[str, Any] = {
                "summary": found.summary,
                "met_goal": found.met_goal,
                "top": [
                    {"name": a["name"], "sharpe": f"{a['sharpe']:.2f}"} for a in found.attempts[:5]
                ],
            }
            if found.winner_run_id:
                reply.run_ids.append(found.winner_run_id)
                out["winner"] = summarise_report(self.lab.get(found.winner_run_id))
            return out
        if act.action == "read_report":
            step = self._step(reply, "read", "Reading a report")
            facts = summarise_report(self.lab.get(act.run_id or ""))
            step.status = "done"
            return facts
        if act.action == "list_reports":
            keys = ("id", "name", "headline", "sharpe", "benchmark_sharpe")
            return {"reports": [{k: r[k] for k in keys} for r in self.lab.list_runs(15)]}
        if act.action == "my_spaces":
            step = self._step(reply, "read", "Looking at your spaces")
            rows = self._paper()
            step.status, step.detail = "done", ", ".join(str(r["name"]) for r in rows[:4])
            return {"spaces": rows or "The user has no spaces yet"}
        step = self._step(reply, "market", "Checking prices")
        quotes = market_snapshot(self.lab.history, act.symbols or ["SPY"])
        step.status, step.detail = "done", ", ".join(r["symbol"] for r in quotes)
        return {"markets": quotes}

    def _relay(
        self, step: Step, report: Callable[[float, str], None]
    ) -> Callable[[float, str], None]:
        def tell(fraction: float, message: str) -> None:
            step.detail = message
            report(fraction, message)

        return tell

    def _test(
        self,
        spec: StrategySpec,
        strategy_id: str | None,
        reply: ChatMessage,
        report: Callable[[float, str], None],
    ) -> dict[str, Any]:
        step = self._step(reply, "test", f"Testing {spec.name}")
        result = self.lab.evaluate(
            spec, strategy_id=strategy_id, progress=self._relay(step, report)
        )
        passed = sum(c.passed for c in result.checks)
        step.status, step.detail = "done", f"{passed} of {len(result.checks)} checks passed"
        reply.run_ids.append(result.id)
        return summarise_report(result)

    def _log_call(self, resp: Any, messages: list[Message]) -> None:
        self.audit.append(
            category="llm",
            action="copilot",
            payload={
                "provider": resp.provider,
                "model": resp.model,
                "input_tokens": resp.input_tokens,
                "output_tokens": resp.output_tokens,
                "latency_ms": round(resp.latency_ms),
                "cost_usd": response_cost(resp),
                "prompt_sha256": sha256_text(messages[-1].content),
            },
        )

    def _answer_builtin(
        self, convo: Conversation, reply: ChatMessage, report: Callable[[float, str], None]
    ) -> None:
        reply.provider, reply.model = "builtin", "rules"
        request = builtin.parse_request(convo.messages[-2].text)
        kind = request["action"]
        if kind == "test_strategy":
            spec: StrategySpec = request["strategy"]
            sid = next((k for k, s in CATALOG.items() if s == spec), None)
            self._test(spec, sid, reply, report)
        elif kind == "search":
            self._perform(
                CopilotAction(action="search", universe_id=request["universe_id"]), reply, report
            )
        elif kind == "market":
            rows = self._perform(
                CopilotAction(action="market", symbols=request["symbols"]), reply, report
            )
            reply.text = "\n".join(
                f"**{r['symbol']}** closed at {r['close']} on {r['as_of']}: {r['1_month']} over a "
                f"month, {r['1_year']} over a year, {r['vs_200_day_average']} against its 200-day "
                "average."
                for r in rows["markets"]
            )
            return
        reply.text = self._fallback_summary(reply) or builtin.CAPABILITIES

    def _fallback_summary(self, reply: ChatMessage) -> str:
        """Report facts without a model: every word is generated from the stored result."""
        if reply.search_ids:
            return self.search.get(reply.search_ids[-1]).summary
        if not reply.run_ids:
            return ""
        r = self.lab.get(reply.run_ids[-1])
        failed = [c for c in r.checks if not c.passed]
        lines = [
            f"**{r.verdict.headline}.** {r.spec.name} returned {r.strategy.cagr:.1%} a year with a "
            f"Sharpe of {r.strategy.sharpe:.2f}, against {r.benchmark.cagr:.1%} and "
            f"{r.benchmark.sharpe:.2f} for holding {r.spec.benchmark}. Its worst drop was "
            f"{r.strategy.max_drawdown:.0%} against {r.benchmark.max_drawdown:.0%}."
        ]
        lines += [f"- Failed: {c.label.lower()} ({c.value})" for c in failed[:4]]
        return "\n".join(lines)
