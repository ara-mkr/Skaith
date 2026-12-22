"""Per-role LLM router with runtime hot-swapping, caching, budget, and audit logging."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from helix.ai.budget import BudgetExceededError, BudgetTracker
from helix.ai.guardrails import (
    ContentHashCache,
    RateLimiter,
    content_cache_key,
)
from helix.ai.providers.base import LLMProvider, Message
from helix.audit.log import AuditLog, sha256_text

SchemaT = TypeVar("SchemaT", bound=BaseModel)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_text(raw: str) -> str:
    match = _FENCE_RE.search(raw)
    return match.group(1).strip() if match else raw.strip()


class AIRouter:
    """Routes analyst roles to configurable LLM providers without restarting."""

    def __init__(
        self,
        providers: dict[str, LLMProvider],
        *,
        role_map: dict[str, tuple[str, str | None]] | None = None,
        budget: BudgetTracker | None = None,
        audit_log: AuditLog | None = None,
        cache: ContentHashCache | None = None,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        self._providers = dict(providers)
        self._role_map: dict[str, tuple[str, str | None]] = dict(role_map or {})
        self.budget = budget or BudgetTracker()
        self.audit_log = audit_log
        self.cache = cache or ContentHashCache()
        self.rate_limiter = rate_limiter or RateLimiter()

    def register_provider(self, provider: LLMProvider) -> None:
        self._providers[provider.provider_name] = provider

    def set_role_provider(self, role: str, provider_name: str, model: str | None = None) -> None:
        """Hot-swap the provider (and optional model) assigned to `role`."""
        if provider_name not in self._providers:
            raise KeyError(f"Unknown LLM provider: {provider_name}")
        self._role_map[role] = (provider_name, model)

    def get_role_assignment(self, role: str) -> tuple[LLMProvider, str]:
        if role in self._role_map:
            pname, override_model = self._role_map[role]
            provider = self._providers[pname]
            return provider, override_model or provider.default_model
        if not self._providers:
            raise RuntimeError("No LLM providers are configured")
        provider = next(iter(self._providers.values()))
        return provider, provider.default_model

    def complete_structured(
        self,
        role: str,
        messages: list[Message],
        schema: type[SchemaT],
    ) -> SchemaT | None:
        """Invoke the role's LLM and validate strict JSON output. Returns None on any failure."""
        try:
            provider, model = self.get_role_assignment(role)
            self.budget.assert_within_budget(provider.provider_name)
        except (BudgetExceededError, RuntimeError, KeyError) as exc:
            self._log_audit(role, "none", "none", 0, 0, 0.0, 0.0, messages, f"blocked:{exc}")
            return None

        joined = json.dumps([(m.role, m.content) for m in messages], sort_keys=True)
        cache_key = content_cache_key(role, provider.provider_name, model, joined)
        cached_text = self.cache.get(cache_key)
        if cached_text is not None:
            try:
                return schema.model_validate_json(_extract_json_text(cached_text))
            except ValidationError:
                return None

        try:
            self.rate_limiter.acquire()
            resp = provider.complete(messages, schema=schema, model=model)
        except Exception as exc:
            self._log_audit(
                role,
                provider.provider_name,
                model,
                0,
                0,
                0.0,
                0.0,
                messages,
                f"error:{type(exc).__name__}",
            )
            return None

        rec = self.budget.record(
            provider=resp.provider,
            model=resp.model,
            role=role,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
        )
        self.cache.set(cache_key, resp.text)

        try:
            parsed = schema.model_validate_json(_extract_json_text(resp.text))
            status = "ok"
        except ValidationError:
            parsed = None
            status = "invalid_json_dropped"

        self._log_audit(
            role,
            resp.provider,
            resp.model,
            resp.input_tokens,
            resp.output_tokens,
            rec.cost_usd,
            resp.latency_ms,
            messages,
            status,
            output_preview=parsed.model_dump() if parsed is not None else None,
        )
        return parsed

    def _log_audit(
        self,
        role: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        latency_ms: float,
        messages: list[Message],
        status: str,
        output_preview: dict[str, object] | None = None,
    ) -> None:
        if self.audit_log is None:
            return
        prompt_text = "\n".join(f"{m.role}:{m.content}" for m in messages)
        self.audit_log.append(
            category="llm",
            action=role,
            payload={
                "provider": provider,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": round(cost_usd, 6),
                "latency_ms": round(latency_ms, 2),
                "prompt_hash": sha256_text(prompt_text),
                "status": status,
                "output": output_preview,
            },
        )
