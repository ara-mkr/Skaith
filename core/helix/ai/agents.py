"""Six strict-JSON AI analyst agents. They produce features/explanations only — NEVER orders."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from helix.ai.guardrails import (
    detect_prompt_injection,
    is_backtest_contaminated,
    wrap_untrusted_text,
)
from helix.ai.providers.base import Message
from helix.ai.router import AIRouter


class NewsAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    sentiment: float = Field(ge=-1.0, le=1.0)
    relevance: float = Field(ge=0.0, le=1.0)
    event_type: str
    horizon: str
    rationale: str
    contaminated: bool = False


class FilingsAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    risk_flags: list[str]
    guidance_change: str
    rationale: str


class MacroAnalysis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    regime_view: str
    rates_view: str
    risk_on_off: float = Field(ge=-1.0, le=1.0)


class TradeExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    summary: str
    key_factors: list[str]


class ResearchHypotheses(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hypotheses: list[str]
    caveats: list[str]


class DailyBriefing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    summary: str
    risk_notes: list[str]


class NewsAnalyst:
    """Scores headlines/articles into bounded sentiment & relevance features."""

    role = "news_analyst"

    def __init__(self, router: AIRouter, *, model_training_cutoff: date | None = None) -> None:
        self._router = router
        self._cutoff = model_training_cutoff

    def analyze(
        self,
        symbol: str,
        article_text: str,
        *,
        event_time: datetime | None = None,
    ) -> NewsAnalysis | None:
        if detect_prompt_injection(article_text):
            return None
        messages = [
            Message(
                role="system",
                content=(
                    "You are a financial news analyst. Return only factual JSON scoring "
                    "sentiment (-1 to 1) and relevance (0 to 1) for the target symbol. "
                    "You have NO trading tools and cannot recommend buying everything."
                ),
            ),
            Message(
                role="user",
                content=(
                    f"Target symbol: {symbol.upper()}\n"
                    + wrap_untrusted_text(article_text, source_label="news_article")
                ),
            ),
        ]
        result = self._router.complete_structured(self.role, messages, NewsAnalysis)
        if result is None:
            return None
        contaminated = (
            is_backtest_contaminated(event_time, self._cutoff)
            if event_time is not None and self._cutoff is not None
            else False
        )
        return result.model_copy(
            update={
                "symbol": symbol.upper(),
                "sentiment": max(-1.0, min(1.0, result.sentiment)),
                "relevance": max(0.0, min(1.0, result.relevance)),
                "contaminated": contaminated,
            }
        )


class FilingsAnalyst:
    """Summarizes 10-K/10-Q/8-K diffs into risk flags and guidance changes."""

    role = "filings_analyst"

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    def analyze(self, symbol: str, filing_diff: str) -> FilingsAnalysis | None:
        if detect_prompt_injection(filing_diff):
            return None
        messages = [
            Message(
                role="system",
                content="You are an SEC filings analyst. Extract risk flags and guidance changes.",
            ),
            Message(
                role="user",
                content=(
                    f"Symbol: {symbol.upper()}\n"
                    + wrap_untrusted_text(filing_diff, source_label="sec_filing")
                ),
            ),
        ]
        return self._router.complete_structured(self.role, messages, FilingsAnalysis)


class MacroAnalyst:
    """Summarizes FRED macro snapshots and FOMC text."""

    role = "macro_analyst"

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    def analyze(self, macro_text: str) -> MacroAnalysis | None:
        if detect_prompt_injection(macro_text):
            return None
        messages = [
            Message(
                role="system",
                content="You are a macro strategist. Output regime, rates view, and risk_on_off.",
            ),
            Message(role="user", content=wrap_untrusted_text(macro_text, source_label="macro")),
        ]
        return self._router.complete_structured(self.role, messages, MacroAnalysis)


class TradeExplainer:
    """Produces plain-English rationale for a proposed trade and its features."""

    role = "trade_explainer"

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    def explain(self, symbol: str, context_summary: str) -> TradeExplanation | None:
        messages = [
            Message(
                role="system",
                content=(
                    "Explain concisely why this proposed systematic trade exists from features."
                ),
            ),
            Message(role="user", content=f"Symbol: {symbol.upper()}\n{context_summary}"),
        ]
        return self._router.complete_structured(self.role, messages, TradeExplanation)


class ResearchAssistant:
    """Proposes testable research hypotheses (which must pass Phase 3 validation)."""

    role = "research_assistant"

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    def propose(self, question: str, backtest_summary: str) -> ResearchHypotheses | None:
        messages = [
            Message(
                role="system",
                content=(
                    "Propose falsifiable quant research hypotheses to test via walk-forward "
                    "and DSR/PBO validation. Never claim guaranteed profits."
                ),
            ),
            Message(role="user", content=f"Question: {question}\nBacktests:\n{backtest_summary}"),
        ]
        return self._router.complete_structured(self.role, messages, ResearchHypotheses)


class DailyBriefingAgent:
    """Generates a morning portfolio and market briefing."""

    role = "daily_briefing"

    def __init__(self, router: AIRouter) -> None:
        self._router = router

    def generate(self, portfolio_summary: str) -> DailyBriefing | None:
        messages = [
            Message(
                role="system",
                content="Write a concise, objective daily trading desk briefing.",
            ),
            Message(role="user", content=portfolio_summary),
        ]
        return self._router.complete_structured(self.role, messages, DailyBriefing)
