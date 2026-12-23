"""Finished trades, rebuilt from fills: from the first buy until nothing is left."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from helix.hand.models import HandFill, Reason


class Trade(BaseModel):
    """One round trip, with every cost counted."""

    symbol: str
    opened_at: datetime
    closed_at: datetime
    quantity: float
    entry: float
    exit: float
    put_in: float
    pnl: float
    account_share: float = Field(description="Money put in, as a part of the account at the time")
    pnl_share: float = Field(description="Result as a part of the account at the time")
    stop: float | None = Field(description="The first stop of the trade")
    risked: float | None = Field(description="Money at risk between the first entry and that stop")
    multiple: float | None = Field(description="Result divided by the money risked")
    ended_by: Reason
    added_while_losing: int = 0
    warnings: list[str] = Field(default_factory=list)

    @property
    def held_seconds(self) -> float:
        return (self.closed_at - self.opened_at).total_seconds()


def finished_trades(fills: list[HandFill]) -> list[Trade]:
    """Closed trades, oldest first. Whatever is still open is left out."""
    done: list[Trade] = []
    open_: dict[str, list[HandFill]] = {}
    held: dict[str, float] = {}
    for fill in fills:
        s = fill.symbol
        open_.setdefault(s, []).append(fill)
        held[s] = held.get(s, 0.0) + (fill.quantity if fill.side == "buy" else -fill.quantity)
        if fill.side == "sell" and held[s] * fill.price < 0.01:
            done.append(_trade(open_.pop(s)))
            del held[s]
    return done


def _trade(fills: list[HandFill]) -> Trade:
    first, last = fills[0], fills[-1]
    buys = [f for f in fills if f.side == "buy"]
    sells = [f for f in fills if f.side == "sell"]
    bought = sum(f.quantity for f in buys)
    sold = sum(f.quantity for f in sells)
    put_in = sum(f.quantity * f.price for f in buys)
    came_out = sum(f.quantity * f.price for f in sells)
    pnl = came_out - put_in - sum(f.cost for f in fills)

    added, size, average = 0, 0.0, 0.0
    for f in fills:
        if f.side == "sell":
            size -= f.quantity
            continue
        if size > 0 and f.price < average:
            added += 1
        average = (size * average + f.quantity * f.price) / (size + f.quantity)
        size += f.quantity

    risked = None
    if first.stop is not None and first.stop < first.price:
        risked = (first.price - first.stop) * first.quantity
    return Trade(
        symbol=first.symbol,
        opened_at=first.filled_at,
        closed_at=last.filled_at,
        quantity=bought,
        entry=put_in / bought,
        exit=came_out / sold,
        put_in=put_in,
        pnl=pnl,
        account_share=put_in / first.equity if first.equity > 0 else 0.0,
        pnl_share=pnl / first.equity if first.equity > 0 else 0.0,
        stop=first.stop,
        risked=risked,
        multiple=pnl / risked if risked else None,
        ended_by=last.reason,
        added_while_losing=added,
        warnings=list(dict.fromkeys(w for f in buys for w in f.warnings)),
    )
