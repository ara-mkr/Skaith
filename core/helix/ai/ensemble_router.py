"""Multi-model AI Ensemble Router combining two providers/models for efficiency & rigor.

Routing strategies:
- `single`: Invoke `primary` only.
- `cascade`: Invoke fast/cheap `primary` first; escalate to `secondary` only if `primary`
  fails or returns a short/uncertain answer. Maximizes speed and cost efficiency.
- `blend`: Dual-model council — `primary` drafts the research analysis and `secondary`
  acts as a Quant Red-Team Critic auditing look-ahead, overfitting, costs, and sizing.
- `vote`: Run `primary` and `secondary` independently and compute lexical agreement score
  alongside both responses.

Safety invariant: LLMs are research analysts only and never place orders.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, Field

from helix.ai.providers.base import LLMProvider, LLMResponse, Message
from helix.ai.quant_playbook import build_quant_system_prompt, offline_playbook_response

EnsembleStrategy = Literal["single", "cascade", "blend", "vote"]
_WORD_RE = re.compile(r"[a-z0-9_]{3,}")
_UNCERTAIN_HINTS = ("i don't know", "not sure", "cannot determine", "unable to answer")


class ModelSlot(BaseModel):
    provider: str = "ollama"
    model: str = "qwen3.5:2b"


class EnsembleConfig(BaseModel):
    strategy: EnsembleStrategy = "blend"
    primary: ModelSlot = Field(
        default_factory=lambda: ModelSlot(provider="ollama", model="qwen3.5:2b")
    )
    secondary: ModelSlot | None = Field(
        default_factory=lambda: ModelSlot(provider="ollama", model="qwen3.5:9b")
    )
    min_cascade_chars: int = Field(default=80, ge=10, le=2000)


class StepTrace(BaseModel):
    slot: Literal["primary", "secondary"]
    provider: str
    model: str
    role: str
    ok: bool
    latency_ms: float
    input_tokens: int
    output_tokens: int
    text: str
    error: str = ""


class EnsembleResult(BaseModel):
    strategy: EnsembleStrategy
    mode: Literal["live_llm", "partial_live", "offline_playbook"]
    final_reply: str
    escalated: bool = False
    agreement_score: float | None = None
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_latency_ms: float = 0.0
    steps: list[StepTrace] = Field(default_factory=list)


ProviderResolver = Callable[[str], LLMProvider | None]


def _jaccard_agreement(a: str, b: str) -> float:
    sa = set(_WORD_RE.findall(a.lower()))
    sb = set(_WORD_RE.findall(b.lower()))
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    return round(len(sa & sb) / len(sa | sb), 3)


def _invoke(
    slot_name: Literal["primary", "secondary"],
    slot: ModelSlot,
    role: str,
    messages: list[Message],
    resolver: ProviderResolver,
) -> tuple[StepTrace, LLMResponse | None]:
    provider = resolver(slot.provider)
    if provider is None:
        return (
            StepTrace(
                slot=slot_name,
                provider=slot.provider,
                model=slot.model,
                role=role,
                ok=False,
                latency_ms=0.0,
                input_tokens=0,
                output_tokens=0,
                text="",
                error="provider_not_configured_or_offline",
            ),
            None,
        )
    try:
        resp = provider.complete(messages, model=slot.model)
        return (
            StepTrace(
                slot=slot_name,
                provider=resp.provider,
                model=resp.model,
                role=role,
                ok=bool(resp.text.strip()),
                latency_ms=round(resp.latency_ms, 1),
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
                text=resp.text.strip(),
            ),
            resp,
        )
    except Exception as exc:
        return (
            StepTrace(
                slot=slot_name,
                provider=slot.provider,
                model=slot.model,
                role=role,
                ok=False,
                latency_ms=0.0,
                input_tokens=0,
                output_tokens=0,
                text="",
                error=type(exc).__name__,
            ),
            None,
        )


def _needs_escalation(trace: StepTrace, min_chars: int) -> bool:
    if not trace.ok or len(trace.text) < min_chars:
        return True
    low = trace.text.lower()
    return any(hint in low for hint in _UNCERTAIN_HINTS)


def run_ensemble(
    question: str,
    config: EnsembleConfig,
    resolver: ProviderResolver,
    *,
    context: str = "",
) -> EnsembleResult:
    """Execute `question` through the configured single or dual-model routing strategy."""
    sys_prompt = build_quant_system_prompt("research_assistant")
    user_content = f"Context: {context}\nQuestion: {question}" if context else question
    base_msgs = [
        Message(role="system", content=sys_prompt),
        Message(role="user", content=user_content),
    ]
    steps: list[StepTrace] = []
    escalated = False
    agreement: float | None = None

    t1, _ = _invoke("primary", config.primary, "analyst", base_msgs, resolver)
    steps.append(t1)

    sec = config.secondary
    final_reply = ""

    if config.strategy == "single" or sec is None:
        final_reply = t1.text
    elif config.strategy == "cascade":
        if _needs_escalation(t1, config.min_cascade_chars):
            escalated = True
            t2, _ = _invoke("secondary", sec, "escalated_analyst", base_msgs, resolver)
            steps.append(t2)
            final_reply = t2.text if t2.ok else t1.text
        else:
            final_reply = t1.text
    elif config.strategy == "blend":
        if t1.ok:
            critic_msgs = [
                Message(
                    role="system",
                    content=(
                        build_quant_system_prompt("red_team_critic")
                        + "\nReview the draft analysis below for look-ahead bias, overfitting, "
                        "missing costs/slippage, and weak sizing. Produce a concise, sharpened "
                        "final synthesis."
                    ),
                ),
                Message(
                    role="user",
                    content=(
                        f"Original question: {question}\n\n"
                        f"Draft from {t1.provider}:{t1.model}:\n{t1.text}"
                    ),
                ),
            ]
            t2, _ = _invoke("secondary", sec, "red_team_critic", critic_msgs, resolver)
            steps.append(t2)
            final_reply = t2.text if t2.ok else t1.text
        else:
            escalated = True
            t2, _ = _invoke("secondary", sec, "fallback_analyst", base_msgs, resolver)
            steps.append(t2)
            final_reply = t2.text
    else:  # vote
        t2, _ = _invoke("secondary", sec, "independent_analyst", base_msgs, resolver)
        steps.append(t2)
        if t1.ok and t2.ok:
            agreement = _jaccard_agreement(t1.text, t2.text)
            final_reply = (
                f"[{t1.provider}:{t1.model}]\n{t1.text}\n\n[{t2.provider}:{t2.model}]\n{t2.text}"
            )
        else:
            final_reply = t1.text if t1.ok else t2.text

    ok_count = sum(1 for s in steps if s.ok)
    mode: Literal["live_llm", "partial_live", "offline_playbook"]
    if ok_count == 0 or not final_reply:
        mode = "offline_playbook"
        final_reply = offline_playbook_response(
            question,
            context=f"{config.strategy} fallback ({context or 'no live provider reachable'})",
        )
    elif ok_count < len(steps):
        mode = "partial_live"
    else:
        mode = "live_llm"

    return EnsembleResult(
        strategy=config.strategy,
        mode=mode,
        final_reply=final_reply,
        escalated=escalated,
        agreement_score=agreement,
        total_input_tokens=sum(s.input_tokens for s in steps),
        total_output_tokens=sum(s.output_tokens for s in steps),
        total_latency_ms=round(sum(s.latency_ms for s in steps), 1),
        steps=steps,
    )


def describe_strategies() -> list[dict[str, Any]]:
    return [
        {
            "id": "cascade",
            "label": "Cascade (Max Efficiency)",
            "summary": (
                "Runs fast Primary first; escalates to Secondary only when uncertain or failed."
            ),
        },
        {
            "id": "blend",
            "label": "Blend (Draft + Red-Team Critic)",
            "summary": (
                "Primary drafts analysis; Secondary audits for overfitting, costs, and sizing."
            ),
        },
        {
            "id": "vote",
            "label": "Vote (Parallel Consensus)",
            "summary": "Runs both models independently and scores lexical agreement side by side.",
        },
        {
            "id": "single",
            "label": "Single Model",
            "summary": "Routes directly to the Primary model slot.",
        },
    ]
