"""What an AI space is made of, and what is written down about it."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from helix.spaces.desk import DESK_LIMITS, EquityPoint, SpaceLimits
from helix.spaces.venue import VenueId

MarketId = Literal["crypto", "cross_asset", "sectors", "us_index"]
StyleId = Literal["careful", "balanced", "bold"]
Trigger = Literal["start", "schedule", "stop", "asked"]
IdleMoney = Literal["core", "cash"]
ALL_MARKETS: list[MarketId] = ["crypto", "cross_asset", "sectors", "us_index"]
# A pot may go into one symbol in one order, so it cannot start above the largest order.
MAX_CAPITAL = DESK_LIMITS.max_order_notional
SMALLEST_ORDER = 1.0  # brokers refuse to buy for less than a dollar
MIN_CAPITAL = 2 * SMALLEST_ORDER  # with one dollar, the first cent lost would end all trading


class Style(BaseModel):
    """How hard a space pushes. None of them borrows."""

    label: str
    target_volatility: float | None  # None: always fully invested
    max_drawdown: float  # one strategy is dropped after falling this far
    max_daily_loss: float


def _style(label: str, volatility: float | None, drawdown: float, day: float) -> Style:
    return Style(
        label=label, target_volatility=volatility, max_drawdown=drawdown, max_daily_loss=day
    )


STYLES: dict[StyleId, Style] = {
    "careful": _style("Careful", 0.10, 0.15, 0.05),
    "balanced": _style("Balanced", 0.20, 0.25, 0.08),
    "bold": _style("Bold", None, 0.40, 0.15),
}


class ModelRef(BaseModel):
    provider: str = Field(max_length=40)
    model: str = Field(default="", max_length=120)


class Team(BaseModel):
    """`lead` empty means the app-wide model. `partner` turns one model into a pair."""

    lead: ModelRef | None = None
    partner: ModelRef | None = None


class NewMission(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    capital: float = Field(
        default=100.0,
        ge=MIN_CAPITAL,
        description="At most the largest single order the desk allows",
    )
    style: StyleId = "balanced"
    markets: list[MarketId] = Field(default_factory=lambda: list(ALL_MARKETS), min_length=1)
    floor: float = Field(
        default=0.10, ge=0.05, le=0.90, description="Shut down at this share of the start"
    )
    team: Team = Field(default_factory=Team)
    idle_money: IdleMoney = Field(
        default="core", description="Where money goes that no strategy is using"
    )
    venue: VenueId = Field(default="simulated", description="Where its orders go")

    @model_validator(mode="after")
    def _tidy(self) -> NewMission:
        self.name, self.markets = self.name.strip(), list(dict.fromkeys(self.markets))
        if not self.name:
            raise ValueError("Give the space a name")
        if self.venue != "simulated":
            self.markets = [m for m in self.markets if m != "crypto"]
            if not self.markets:
                raise ValueError("Crypto cannot use a broker account yet. Add a stock market")
        return self


class Idea(BaseModel):
    """One strategy that was tried, kept so the user can read it and the model can learn from it."""

    name: str
    author: str
    market: MarketId
    fingerprint: str
    rules: list[str] = Field(default_factory=list)
    code: dict[str, Any] | None = None
    status: Literal["waiting", "tested", "rejected"] = "waiting"
    problem: str = ""
    sharpe: float | None = None
    cagr: float | None = None
    max_drawdown: float | None = None
    score: float | None = None
    winner: bool = False


class MarketResult(BaseModel):
    """How one market's competition ended."""

    market: MarketId
    tried: int
    luck_sharpe: float
    winner: str = ""
    author: str = ""
    fingerprint: str = ""
    beaten: str = ""  # who came first but failed the checks
    run_id: str | None = None
    search_id: str = ""
    grade: str = ""
    passed: bool = False
    reason: str = ""
    rehearsal_growth: float | None = None
    rehearsal_benchmark: float | None = None
    rehearsal_sharpe: float | None = None


class Odds(BaseModel):
    """Simulated year ahead for the chosen mix, starting from today's value."""

    shut_down: float
    lose_money: float
    double: float
    low: float  # 1 in 20 ends below this multiple
    middle: float
    high: float  # 1 in 20 ends above this multiple
    fan: list[dict[str, float]]  # month, p05, p25, p50, p75, p95
    exposure: float
    years_of_data: float


class Cycle(BaseModel):
    """One round of thinking, from ideas to a decision."""

    id: str
    at: datetime
    trigger: Trigger
    models: list[str]
    views: list[dict[str, str]] = Field(default_factory=list)  # author, text
    ideas: list[Idea] = Field(default_factory=list)
    markets: list[MarketResult] = Field(default_factory=list)
    decision: str = ""
    decided_by: str = ""
    vetoed: list[dict[str, str]] = Field(default_factory=list)  # name, by, reason
    chosen: list[str] = Field(default_factory=list)
    odds: Odds | None = None
    notes: list[str] = Field(default_factory=list)
    cost_usd: float = 0.0
    seconds: float = 0.0


class Sleeve(BaseModel):
    """A running strategy: one ordinary space, funded from the pot."""

    space_id: str
    market: MarketId | Literal["core"]
    name: str
    author: str
    run_id: str
    fingerprint: str
    weight: float
    opened_at: datetime


class Planned(BaseModel):
    """A decision waiting for money, usually because older holdings are still being sold."""

    market: MarketId
    name: str
    author: str
    run_id: str
    fingerprint: str
    weight: float


class Retired(BaseModel):
    name: str
    author: str
    market: MarketId
    fingerprint: str
    opened_at: datetime
    closed_at: datetime
    put_in: float
    came_out: float
    reason: str


class MissionEvent(BaseModel):
    at: datetime
    kind: Literal["info", "decision", "good", "warning", "end"]
    text: str


class Mission(BaseModel):
    """Everything needed to resume an AI space after a restart."""

    id: str
    name: str
    status: Literal["alive", "paused", "cashed_out", "dead"] = "alive"
    capital: float
    cash: float
    floor: float
    style: StyleId
    markets: list[MarketId]
    team: Team
    idle_money: IdleMoney = "cash"  # what spaces from before the core holding keep doing
    core_rests_until: datetime | None = None
    venue: VenueId = "simulated"
    created_at: datetime
    ended_at: datetime | None = None
    end_reason: str = ""
    sleeves: list[Sleeve] = Field(default_factory=list)
    plan: list[Planned] = Field(default_factory=list)
    retired: list[Retired] = Field(default_factory=list)
    cycles: list[Cycle] = Field(default_factory=list)
    events: list[MissionEvent] = Field(default_factory=list)
    equity: list[EquityPoint] = Field(default_factory=list)
    next_cycle_at: datetime | None = None
    next_trigger: Trigger = "start"
    benchmark_start: float | None = None
    benchmark_price: float | None = None
    benchmark_seen: datetime | None = None  # newest split or dividend booked on the benchmark
    peak: float
    value: float  # as of the last update
    day: str = ""
    day_start: float = 0.0
    ai_cost: float = 0.0
    notified_return: float = 0.0
    milestones: int = 0

    @property
    def strategies(self) -> list[Sleeve]:
        """Everything that is running except the core holding."""
        return [s for s in self.sleeves if s.market != "core"]

    @property
    def core(self) -> Sleeve | None:
        return next((s for s in self.sleeves if s.market == "core"), None)

    @property
    def floor_value(self) -> float:
        """Below one dollar nothing can be bought, so that is the end whatever the setting."""
        return max(self.capital * self.floor, SMALLEST_ORDER)

    def limits(self) -> SpaceLimits:
        style = STYLES[self.style]
        return SpaceLimits(
            max_drawdown=style.max_drawdown,
            max_daily_loss=style.max_daily_loss,
            auto_restart=False,
        )

    def log(self, now: datetime, kind: Any, text: str) -> None:
        self.events = [*self.events, MissionEvent(at=now, kind=kind, text=text)][-200:]
