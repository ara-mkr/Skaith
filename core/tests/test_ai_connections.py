"""Subscriptions, OpenRouter and fused pairs."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import httpx
import pytest

from helix.ai.budget import response_cost
from helix.ai.copilot import over_budget
from helix.ai.fusion import FusedProvider
from helix.ai.providers import subscription
from helix.ai.providers.adapters import VENDORS, openrouter, openrouter_models, vendor
from helix.ai.providers.base import LLMResponse, Message
from helix.ai.providers.subscription import (
    ChatGPTPlanProvider,
    ClaudePlanProvider,
    GrokPlanProvider,
    MusePlanProvider,
    SubscriptionError,
)
from helix.api.services import AIChoice, Services
from helix.audit.log import AuditLog
from helix.config import Settings
from helix.missions.models import ModelRef, Team
from tests.test_copilot_and_search import ScriptedModel

ASK = [Message("system", "Be brief"), Message("user", "What is up?")]


class FakeShell:
    """Stands in for the vendor's app and records how it was started."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, stdout: str, code: int = 0) -> None:
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

        def run(args: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
            self.calls.append((args, kw))
            return subprocess.CompletedProcess(args, code, stdout, "")

        monkeypatch.setattr(subscription.subprocess, "run", run)
        monkeypatch.setattr(subscription.shutil, "which", lambda name, path=None: f"/bin/{name}")


def test_subscription_apps_get_no_tools_and_none_of_our_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ALPACA_LIVE_SECRET_KEY", "do-not-share")
    monkeypatch.setenv("HELIX_SECRET_KEY", "do-not-share")
    reply = {"result": '{"word":"hi"}', "is_error": False, "usage": {"input_tokens": 7}}
    shell = FakeShell(monkeypatch, json.dumps(reply))
    answer = ClaudePlanProvider().complete(ASK, model="opus")
    args, kw = shell.calls[0]
    assert answer.text == '{"word":"hi"}' and answer.input_tokens == 7
    assert response_cost(answer) == 0.0
    assert args[args.index("--tools") + 1] == ""
    assert "do-not-share" not in kw["env"].values()
    assert kw["input"] == "What is up?" and "What is up?" not in args
    assert Path(kw["cwd"]) != Path.cwd()

    stream = "\n".join(
        [
            "2026 ERROR a log line in the middle",
            json.dumps({"item": {"type": "agent_message", "text": "first"}}),
            json.dumps({"item": {"type": "agent_message", "text": "final"}}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 9}}),
        ]
    )
    shell = FakeShell(monkeypatch, stream)
    answer = ChatGPTPlanProvider().complete(ASK, model="plan default")
    args, kw = shell.calls[0]
    assert (answer.text, answer.input_tokens) == ("final", 9)
    assert args[args.index("--sandbox") + 1] == "read-only" and "shell_tool" in args
    assert "--model" not in args and "do-not-share" not in kw["env"].values()


@pytest.mark.parametrize(
    ("provider", "stdout", "says"),
    [
        (
            ClaudePlanProvider,
            json.dumps({"is_error": True, "result": "Failed to authenticate: expired"}),
            "signed out",
        ),
        (ClaudePlanProvider, json.dumps({"is_error": True, "result": "busy"}), "busy"),
        (ClaudePlanProvider, "not json", "could not be read"),
        (ClaudePlanProvider, "", "sign in"),
        (
            ChatGPTPlanProvider,
            json.dumps({"type": "turn.failed", "error": {"message": "limit reached"}}),
            "limit reached",
        ),
        (ChatGPTPlanProvider, json.dumps({"type": "turn.completed"}), "empty answer"),
    ],
)
def test_subscription_problems_are_explained(
    monkeypatch: pytest.MonkeyPatch, provider: Any, stdout: str, says: str
) -> None:
    FakeShell(monkeypatch, stdout)
    with pytest.raises(SubscriptionError, match=says):
        provider().complete(ASK)


def test_windows_gets_long_rules_by_file_and_no_shell_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subscription, "WINDOWS", True)
    seen: list[str] = []
    npm = r"C:\Users\me\AppData\Roaming\npm\claude.cmd"

    def run(args: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        rules = args[args.index("--system-prompt-file") + 1]
        seen.append((Path(kw["cwd"]) / rules).read_text(encoding="utf-8"))
        return subprocess.CompletedProcess(args, 0, json.dumps({"result": "fine"}), "")

    monkeypatch.setattr(subscription.subprocess, "run", run)
    monkeypatch.setattr(subscription.shutil, "which", lambda name, path=None: npm)
    quoted = [Message("system", 'Say "50%" & stop'), Message("user", "Hi")]
    assert ClaudePlanProvider().complete(quoted, model="opus").text == "fine"
    assert seen == ['Say "50%" & stop']
    with pytest.raises(SubscriptionError, match="characters"):
        ClaudePlanProvider().complete(quoted, model="opus & calc")
    assert len(seen) == 1  # the second one never started


def test_sign_in_is_read_from_the_vendor_app(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeShell(monkeypatch, json.dumps({"loggedIn": True}))
    assert ClaudePlanProvider.signed_in() is True
    FakeShell(monkeypatch, "Logged in using ChatGPT")
    assert ChatGPTPlanProvider.signed_in() is True
    assert ClaudePlanProvider.signed_in() is False  # that text is not JSON
    FakeShell(monkeypatch, "Not logged in", code=1)
    assert ChatGPTPlanProvider.signed_in() is False


def test_openrouter_reports_its_own_price_and_errors() -> None:
    replies = [
        {
            "choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 2, "cost": 0.0123},
        },
        {"error": {"message": "no credit"}},
    ]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/models"):
            kinds = {"output_modalities": ["text"]}
            rows = [
                {"id": "a/b", "name": "B", "architecture": kinds},
                {"id": "a/b:batch", "architecture": kinds},
                {"id": "a/b:tee", "architecture": kinds},
                {"id": "a/b:free", "name": "B (free)", "architecture": kinds},
                {"id": "a/paint", "architecture": {"output_modalities": ["image"]}},
            ]
            return httpx.Response(200, json={"data": rows})
        return httpx.Response(200, json=replies.pop(0))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = openrouter("sk-or-1", client=client)
    answer = model.complete(ASK, model="a/b")
    assert answer.provider == "openrouter" and response_cost(answer) == pytest.approx(0.0123)
    assert str(seen[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    with pytest.raises(ValueError, match="no credit"):
        model.complete(ASK)
    assert openrouter_models(client=client) == [
        {"id": "a/b", "name": "B"},
        {"id": "a/b:free", "name": "B (free)"},
    ]


def test_a_pair_answers_apart_and_then_merges() -> None:
    lead, partner = (
        ScriptedModel("one", "merged", name="openai"),
        ScriptedModel("two", name="gemini"),
    )
    pair = FusedProvider((lead, "big"), (partner, "small"))
    answer = pair.complete(ASK)
    assert (answer.text, answer.model, answer.provider) == ("merged", "big + small", "fused")
    assert "two" not in str(lead.seen[0]) and "one" not in str(partner.seen[0])
    assert "one" in lead.seen[1][-1].content and "two" in lead.seen[1][-1].content
    parts = [LLMResponse(p, "", "", 1000, 1000, 0.0) for p in ("openai", "openai", "gemini")]
    assert answer.cost_usd == pytest.approx(sum(response_cost(p) for p in parts))


def test_a_pair_survives_losing_either_half() -> None:
    def pair(lead: ScriptedModel, partner: ScriptedModel) -> LLMResponse:
        return FusedProvider((lead, "a"), (partner, "b")).complete(ASK)

    broken = RuntimeError("down")
    assert pair(ScriptedModel(broken), ScriptedModel("two")).text == "two"
    assert pair(ScriptedModel("one"), ScriptedModel(broken)).text == "one"
    assert pair(ScriptedModel("one", broken), ScriptedModel("two")).text == "one"
    agree = ScriptedModel("same")
    assert pair(agree, ScriptedModel("same")).text == "same" and len(agree.seen) == 1
    with pytest.raises(RuntimeError, match="down"):
        pair(ScriptedModel(broken), ScriptedModel(broken))


def test_free_pairs_ignore_the_budget_and_paid_ones_do_not(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    audit.append(category="llm", action="copilot", payload={"cost_usd": 9.0})
    for name, blocked in {"fused_free": False, "claude_plan": False, "fused": True}.items():
        assert over_budget(audit, name, 5.0) is blocked


def test_model_choice_builds_pairs_and_teams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = {"openai_api_key": "x", "openrouter_api_key": "y"}
    svc = Services(Settings(_env_file=None, helix_data_dir=tmp_path, **keys))  # type: ignore[arg-type]
    router = ModelRef(provider="openrouter", model="a/b")
    svc.preferences.update(ai=AIChoice(provider="openai", model="m", partner=router))
    choice = svc.choose_provider()
    assert choice is not None and choice[1] == "m + a/b"
    assert [c[1] for c in svc.assemble(Team())] == ["m", "a/b"]
    assert [c[1] for c in svc.assemble(Team(lead=router))] == ["a/b"]
    assert [c[1] for c in svc.assemble(Team(lead=router, partner=router))] == ["a/b"]

    svc.preferences.update(ai=AIChoice(provider="openrouter", model="a/b", partner=router))
    same = svc.choose_provider()
    assert same is not None and same[0].provider_name == "openrouter"

    # A subscription is used only when chosen, never picked automatically.
    monkeypatch.setattr(svc, "plans", lambda: {"claude_plan": (True, True)})
    svc.settings = svc.settings.model_copy(
        update={k: type(v)("") for k, v in svc.settings if k in keys}
    )
    svc.preferences.update(ai=AIChoice())
    assert svc.choose_provider() is None
    svc.preferences.update(ai=AIChoice(provider="claude_plan"))
    plan = svc.choose_provider()
    assert plan is not None and plan[0].provider_name == "claude_plan"


def test_grok_and_muse_run_locked_down_with_the_prompt_in_a_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HELIX_SECRET_KEY", "do-not-share")
    monkeypatch.setattr(subscription.shutil, "which", lambda name, path=None: f"/bin/{name}")
    seen: list[tuple[list[str], str, dict[str, str]]] = []
    said = {"out": ""}

    def run(args: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        prompt = (Path(kw["cwd"]) / "prompt.txt").read_text(encoding="utf-8")
        seen.append((args, prompt, kw["env"]))
        return subprocess.CompletedProcess(args, 0, said["out"], "")

    monkeypatch.setattr(subscription.subprocess, "run", run)
    usage = {"input_tokens": 5, "cache_read_input_tokens": 2, "output_tokens": 3}
    said["out"] = json.dumps({"text": "fine", "stopReason": "end_turn", "usage": usage})
    answer = GrokPlanProvider().complete(ASK, model="grok-4.6")
    args, prompt, env = seen[0]
    assert (answer.text, answer.input_tokens, answer.output_tokens) == ("fine", 7, 3)
    assert args[args.index("--tools") + 1] == "" and args[args.index("--sandbox") + 1] == "strict"
    assert "--always-approve" not in args and args[args.index("--model") + 1] == "grok-4.6"
    assert "What is up?" in prompt and not any("What is up?" in a for a in args)
    assert "do-not-share" not in env.values()

    said["out"] = "fine too\n"
    assert MusePlanProvider().complete(ASK).text == "fine too"
    args, prompt, _ = seen[1]
    assert args[args.index("--contributor-mode") + 1] == "off"  # Meta must not train on it
    assert "--yolo" not in args and "--disable-approval" not in args and "--model" not in args
    assert response_cost(answer) == 0.0


@pytest.mark.parametrize(
    ("stdout", "says"),
    [
        (json.dumps({"type": "error", "message": "Not signed in. To authenticate"}), "signed out"),
        (json.dumps({"type": "error", "message": "rate limited"}), "rate limited"),
        ("garbage", "could not be read"),
    ],
)
def test_grok_problems_are_explained(
    monkeypatch: pytest.MonkeyPatch, stdout: str, says: str
) -> None:
    FakeShell(monkeypatch, stdout, code=1)
    with pytest.raises(SubscriptionError, match=says):
        GrokPlanProvider().complete(ASK)


def test_grok_and_muse_sign_in(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeShell(monkeypatch, "You are not authenticated.\n\nDefault model: grok-4.6")
    assert GrokPlanProvider.signed_in() is False
    FakeShell(monkeypatch, "Default model: grok-4.6")
    assert GrokPlanProvider.signed_in() is True and MusePlanProvider.signed_in() is True
    FakeShell(monkeypatch, "", code=1)
    assert MusePlanProvider.signed_in() is False


def test_vendor_keys_reach_their_own_address_under_our_own_name(tmp_path: Path) -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    client = httpx.Client(transport=httpx.MockTransport(answer))
    for name in VENDORS:
        got = vendor(name, "secret", client=client).complete(ASK)
        assert (got.provider, got.text) == (name, "hi")
    hosts = [r.url.host for r in asked]
    assert hosts == ["api.kimi.ai", "api.meta.ai", "api.x.ai"]
    assert all(r.headers["user-agent"].startswith("Skaith/") for r in asked)
    china = vendor("kimi", "secret", "https://api.kimi.com/coding/v1", client=client)
    china.complete(ASK)
    assert asked[-1].url.host == "api.kimi.com"

    svc = Services(Settings(_env_file=None, helix_data_dir=tmp_path, kimi_api_key="k"))
    ready = {p["id"]: p["ready"] for p in svc.ai_status()["providers"]}
    assert ready["kimi"] and not ready["meta"] and not ready["xai"]
    svc.preferences.update(ai=AIChoice(provider="kimi"))
    chosen = svc.choose_provider()
    assert chosen is not None and chosen[1] == "k3.2-flash"
    assert svc.paper_results() == []
