"""Feedback on finished trades. Judges the decision, not only whether it made money."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from statistics import fmean
from typing import Literal

from pydantic import BaseModel

from helix.hand.rules import AFTER_LOSS
from helix.hand.trades import Trade

ENOUGH = 5  # fewer finished trades than this say nothing about habits
SOME = 3  # smallest group worth comparing


class Point(BaseModel):
    id: str
    tone: Literal["good", "bad"]
    title: str
    text: str


class Record(BaseModel):
    """Totals over every finished trade."""

    trades: int
    wins: int
    win_rate: float
    average_win: float
    average_loss: float
    total: float
    per_trade: float
    best: float
    worst: float


class Feedback(BaseModel):
    record: Record | None
    last: list[Point]
    habits: list[Point]
    note: str


def give_feedback(trades: list[Trade]) -> Feedback:
    """Everything the finished trades support saying, and nothing more."""
    if not trades:
        return Feedback(record=None, last=[], habits=[], note="Feedback starts with a closed trade")
    short = len(trades) < ENOUGH
    return Feedback(
        record=_record(trades),
        last=on_trade(trades[-1]),
        habits=[] if short else habits(trades),
        note=(
            f"Habits show up after {ENOUGH} closed trades. You have {len(trades)}"
            if short
            else f"From {len(trades)} closed trades. That is still a small sample"
            if len(trades) < 30
            else f"From {len(trades)} closed trades"
        ),
    )


def _record(trades: list[Trade]) -> Record:
    wins = [t.pnl for t in trades if t.pnl > 0]
    losses = [t.pnl for t in trades if t.pnl <= 0]
    total = sum(t.pnl for t in trades)
    return Record(
        trades=len(trades),
        wins=len(wins),
        win_rate=len(wins) / len(trades),
        average_win=fmean(wins) if wins else 0.0,
        average_loss=fmean(losses) if losses else 0.0,
        total=total,
        per_trade=total / len(trades),
        best=max(t.pnl for t in trades),
        worst=min(t.pnl for t in trades),
    )


def on_trade(t: Trade) -> list[Point]:
    """What was done well and badly in one trade."""
    out: list[Point] = []

    def say(tone: Literal["good", "bad"], id_: str, title: str, text: str) -> None:
        out.append(Point(id=id_, tone=tone, title=title, text=text))

    if t.stop is None:
        ending = (
            f"It made ${t.pnl:,.2f}, but nothing limited the loss if you had been wrong."
            if t.pnl > 0
            else f"It lost ${-t.pnl:,.2f}, and nothing had been set to limit that."
        )
        say("bad", "no_stop", "No stop from the start", ending)
    elif t.multiple is not None and t.risked is not None:
        if t.multiple < -1.5:
            say(
                "bad",
                "lost_more",
                "Lost more than planned",
                f"You planned to risk ${t.risked:,.2f} and lost ${-t.pnl:,.2f}.",
            )
        elif t.pnl <= 0:
            say(
                "good",
                "kept_small",
                "The loss stayed within the plan",
                f"You planned to risk ${t.risked:,.2f} and lost ${-t.pnl:,.2f}. Losing trades are "
                "normal, and this one was controlled.",
            )
        else:
            say(
                "good",
                "paid",
                "You were paid for the risk",
                f"You risked ${t.risked:,.2f} and made ${t.pnl:,.2f}, {t.multiple:.1f} times that.",
            )
    if t.ended_by == "target":
        say(
            "good", "target", "You let it reach the target", "You did not sell early out of nerves."
        )
    if t.added_while_losing:
        times = "once" if t.added_while_losing == 1 else f"{t.added_while_losing} times"
        say(
            "bad",
            "averaged_down",
            "You bought more while it was losing",
            f"This happened {times}. It makes a wrong idea more expensive.",
        )
    if t.account_share > 0.5:
        say(
            "bad",
            "too_big",
            "Too much in one trade",
            f"{t.account_share:.0%} of your account went into {t.symbol}.",
        )
    return out


def habits(trades: list[Trade]) -> list[Point]:
    """Patterns across trades. Each needs enough cases on both sides to be worth saying."""
    out: list[Point] = []
    wins = [t for t in trades if t.pnl > 0]
    losses = [t for t in trades if t.pnl <= 0]

    with_stop = sum(t.stop is not None for t in trades)
    share = with_stop / len(trades)
    if share < 0.6:
        out.append(
            Point(
                id="stops_missing",
                tone="bad",
                title="You often trade without a stop",
                text=f"Only {with_stop} of {len(trades)} trades had one.",
            )
        )
    elif share >= 0.8:
        out.append(
            Point(
                id="stops_used",
                tone="good",
                title="You use stops",
                text=f"{with_stop} of {len(trades)} trades had one from the start.",
            )
        )

    if len(wins) >= SOME and len(losses) >= SOME:
        kept, cut = (fmean(t.held_seconds for t in group) for group in (losses, wins))
        if kept > 1.5 * cut:
            out.append(
                Point(
                    id="holds_losers",
                    tone="bad",
                    title="You hold losers longer than winners",
                    text=f"Losing trades stayed open {spell(kept)} on average, winning ones "
                    f"{spell(cut)}.",
                )
            )
        win, loss = fmean(t.pnl for t in wins), -fmean(t.pnl for t in losses)
        if loss > 1.3 * win:
            out.append(
                Point(
                    id="small_wins",
                    tone="bad",
                    title="Your losses are bigger than your wins",
                    text=f"An average win makes ${win:,.2f} and an average loss costs "
                    f"${loss:,.2f}, so you need to be right more than "
                    f"{loss / (win + loss):.0%} of the time to break even.",
                )
            )
        elif win > 1.3 * loss:
            out.append(
                Point(
                    id="big_wins",
                    tone="good",
                    title="Your wins are bigger than your losses",
                    text=f"An average win makes ${win:,.2f} and an average loss costs "
                    f"${loss:,.2f}.",
                )
            )

    quick = _after_losses(trades)
    others = [t for t in trades if t not in quick]
    if len(quick) >= SOME and len(others) >= SOME:
        fast, calm = _per_trade(quick), _per_trade(others)
        if fast < 0 and fast < calm:
            out.append(
                Point(
                    id="chasing",
                    tone="bad",
                    title="Trades right after a loss go badly",
                    text=f"{len(quick)} trades began within 30 minutes of a loss. They averaged "
                    f"{_signed(fast)}, against {_signed(calm)} for the rest.",
                )
            )

    ignored = [t for t in trades if t.warnings]
    clean = [t for t in trades if not t.warnings]
    if len(ignored) >= SOME and len(clean) >= SOME:
        risky, calm = _per_trade(ignored), _per_trade(clean)
        if risky < calm:
            out.append(
                Point(
                    id="warnings",
                    tone="bad",
                    title="Trades with a warning did worse",
                    text=f"{len(ignored)} trades went ahead after a warning and averaged "
                    f"{_signed(risky)}. The {len(clean)} without one averaged {_signed(calm)}.",
                )
            )

    if len(losses) >= SOME + 1:
        worst, all_losses = min(t.pnl for t in losses), sum(t.pnl for t in losses)
        if worst < 0.5 * all_losses:
            out.append(
                Point(
                    id="one_big_loss",
                    tone="bad",
                    title="One loss did most of the damage",
                    text=f"A single trade lost ${-worst:,.2f} of the ${-all_losses:,.2f} you lost "
                    "in total.",
                )
            )
    return out


def _after_losses(trades: list[Trade]) -> list[Trade]:
    out = []
    for t in trades:
        earlier = [o for o in trades if o.closed_at <= t.opened_at]
        last = max(earlier, key=lambda o: o.closed_at, default=None)
        if last and last.pnl < 0 and t.opened_at - last.closed_at <= AFTER_LOSS:
            out.append(t)
    return out


def _per_trade(group: Sequence[Trade]) -> float:
    return fmean(t.pnl for t in group)


def _signed(value: float) -> str:
    return f"{'-' if value < 0 else '+'}${abs(value):,.2f}"


def spell(seconds: float) -> str:
    """A length of time in the largest unit that fits."""
    span = timedelta(seconds=seconds)
    for unit, size in (("day", 86_400), ("hour", 3_600), ("minute", 60)):
        if (n := span.total_seconds() / size) >= 1:
            count = round(n)
            return f"{count} {unit}{'' if count == 1 else 's'}"
    return "less than a minute"
