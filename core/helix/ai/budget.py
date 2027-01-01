"""Daily LLM spend tracking, cost estimation, and hard budget cap enforcement."""

from __future__ import annotations

from datetime import UTC, date, datetime

from pydantic import BaseModel

from helix.ai.providers.base import LLMResponse

# Approximate USD per 1M tokens (configurable per deployment; Ollama is self-hosted $0).
DEFAULT_PRICE_PER_M_TOKENS: dict[str, tuple[float, float]] = {
    "anthropic": (4.0, 20.0),
    "openai": (2.5, 10.0),
    "gemini": (1.25, 5.0),
    "ollama": (0.0, 0.0),
    "openai_compat": (0.0, 0.0),
    "claude_plan": (0.0, 0.0),
    "chatgpt_plan": (0.0, 0.0),
    "grok_plan": (0.0, 0.0),
    "muse_plan": (0.0, 0.0),
    "kimi": (0.0, 0.0),  # a membership with a flat price
    "meta": (1.25, 4.25),
    "fused_free": (0.0, 0.0),
}


class BudgetExceededError(RuntimeError):
    """Raised when an LLM call would exceed the configured daily USD budget cap."""


class CostRecord(BaseModel):
    timestamp: datetime
    provider: str
    model: str
    role: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


def estimate_cost_usd(
    provider: str,
    input_tokens: int,
    output_tokens: int,
    *,
    pricing: dict[str, tuple[float, float]] | None = None,
) -> float:
    table = pricing or DEFAULT_PRICE_PER_M_TOKENS
    in_rate, out_rate = table.get(provider.lower(), (5.0, 15.0))
    return (max(0, input_tokens) * in_rate + max(0, output_tokens) * out_rate) / 1_000_000.0


def response_cost(resp: LLMResponse) -> float:
    """What a call cost: the provider's own figure when it gives one, otherwise an estimate."""
    if resp.cost_usd is not None:
        return resp.cost_usd
    return estimate_cost_usd(resp.provider, resp.input_tokens, resp.output_tokens)


class BudgetTracker:
    def __init__(self, daily_budget_usd: float = 5.0) -> None:
        self.daily_budget_usd = max(0.0, daily_budget_usd)
        self._records: list[CostRecord] = []

    def today_spend_usd(self, *, day: date | None = None) -> float:
        target = day or datetime.now(tz=UTC).date()
        return sum(rec.cost_usd for rec in self._records if rec.timestamp.date() == target)

    def can_spend(self, *, day: date | None = None) -> bool:
        return self.daily_budget_usd > 0.0 and self.today_spend_usd(day=day) < self.daily_budget_usd

    def assert_within_budget(self, provider: str, *, day: date | None = None) -> None:
        if provider.lower() == "ollama":
            return  # free self-hosted
        if self.daily_budget_usd <= 0.0 or self.today_spend_usd(day=day) >= self.daily_budget_usd:
            raise BudgetExceededError(
                f"Daily LLM budget exhausted (${self.today_spend_usd(day=day):.4f} / "
                f"${self.daily_budget_usd:.2f})"
            )

    def record(
        self,
        *,
        provider: str,
        model: str,
        role: str,
        input_tokens: int,
        output_tokens: int,
        timestamp: datetime | None = None,
    ) -> CostRecord:
        cost = estimate_cost_usd(provider, input_tokens, output_tokens)
        rec = CostRecord(
            timestamp=timestamp or datetime.now(tz=UTC),
            provider=provider.lower(),
            model=model,
            role=role,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost,
        )
        self._records.append(rec)
        return rec

    def spend_by_provider(self, *, day: date | None = None) -> dict[str, float]:
        totals: dict[str, float] = {}
        for rec in self._records:
            if day is not None and rec.timestamp.date() != day:
                continue
            totals[rec.provider] = totals.get(rec.provider, 0.0) + rec.cost_usd
        return totals
