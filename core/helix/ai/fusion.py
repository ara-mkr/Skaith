"""Two models working as one.

Both answer the same question without seeing each other. The lead then gets both drafts, unlabelled,
and writes the final answer. Mistakes made by only one of them tend to be caught at that step. The
result behaves like any other model, so the copilot and the loss review can use a pair unchanged.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel

from helix.ai.budget import response_cost
from helix.ai.providers.base import LLMProvider, LLMResponse, Message
from helix.ai.providers.subscription import model_label

logger = logging.getLogger(__name__)
_FREE = {"ollama", "openai_compat", "claude_plan", "chatgpt_plan"}

_MERGE = """Two analysts answered the request above independently.

DRAFT A:
{a}

DRAFT B:
{b}

Check both against the request and the facts given. Where they disagree, work out which is right
rather than averaging. Drop anything neither the request nor a tool result supports. Then write the
single best final answer in exactly the format the request asked for. Do not mention the drafts."""


class FusedProvider:
    """Presents a lead and a partner model as one `LLMProvider`."""

    def __init__(self, lead: tuple[LLMProvider, str], partner: tuple[LLMProvider, str]) -> None:
        self.lead, self.partner = lead, partner
        free = lead[0].provider_name in _FREE and partner[0].provider_name in _FREE
        self.provider_name = "fused_free" if free else "fused"
        self.default_model = " + ".join(model_label(p.provider_name, m) for p, m in (lead, partner))

    def complete(
        self,
        messages: list[Message],
        schema: type[BaseModel] | None = None,
        *,
        model: str | None = None,
    ) -> LLMResponse:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(provider.complete, messages, schema, model=name)
                for provider, name in (self.lead, self.partner)
            ]
        drafts: list[LLMResponse] = []
        errors: list[BaseException] = []
        for job in jobs:
            if (problem := job.exception()) is not None:
                errors.append(problem)
            else:
                drafts.append(job.result())
        if not drafts:
            raise errors[0]
        if errors:  # one half still works on its own, and the label says which one answered
            logger.warning("One of two models failed: %s", type(errors[0]).__name__)
            return drafts[0]
        a, b = drafts
        if a.text.strip() == b.text.strip():
            return self._joined(a.text, drafts)
        merge = _MERGE.format(a=a.text.strip(), b=b.text.strip())
        try:
            final = self.lead[0].complete(
                [*messages, Message("user", merge)], schema, model=self.lead[1]
            )
        except Exception as exc:  # two good drafts are in hand; losing them would be worse
            logger.warning("Joining two answers failed: %s", type(exc).__name__)
            return self._joined(a.text, drafts)
        return self._joined(final.text or a.text, [*drafts, final])

    def _joined(self, text: str, parts: list[LLMResponse]) -> LLMResponse:
        return LLMResponse(
            provider=self.provider_name,
            model=self.default_model,
            text=text,
            input_tokens=sum(p.input_tokens for p in parts),
            output_tokens=sum(p.output_tokens for p in parts),
            latency_ms=sum(p.latency_ms for p in parts[2:]) + max(p.latency_ms for p in parts[:2]),
            cost_usd=sum(response_cost(p) for p in parts),
        )
