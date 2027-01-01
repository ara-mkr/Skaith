from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from helix.ai.providers.base import LLMProvider
from helix.research.spec import StrategySpec


class CopilotAction(BaseModel):
    """The only things a model can ask for."""

    action: Literal[
        "answer", "test_strategy", "search", "read_report", "list_reports", "market", "my_spaces"
    ]
    text: str = Field(default="", description="For answer: the reply. Otherwise a short note.")
    strategy_id: str | None = Field(default=None, description="A built-in strategy id")
    # Typed, so providers that support schemas cannot even write a malformed strategy.
    strategy: StrategySpec | None = Field(default=None, description="A full custom strategy")
    run_id: str | None = None
    universe_id: str | None = None
    min_sharpe: float | None = None
    max_drawdown: float | None = None
    symbols: list[str] | None = None


class Step(BaseModel):
    kind: str
    label: str
    status: Literal["running", "done", "failed"] = "running"
    detail: str = ""


class ChatMessage(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    text: str = ""
    status: Literal["working", "done", "failed"] = "done"
    steps: list[Step] = Field(default_factory=list)
    run_ids: list[str] = Field(default_factory=list)
    search_ids: list[str] = Field(default_factory=list)
    unverified: list[str] = Field(default_factory=list)
    provider: str = ""
    model: str = ""
    created_at: datetime


class Conversation(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessage] = Field(default_factory=list)


ProviderChoice = tuple[LLMProvider, str]
