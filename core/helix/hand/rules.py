"""Warnings before an order. Fixed arithmetic, so they are the same with or without an AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import polars as pl

from helix.hand.models import Exits, HandAccount, Position, Ticket, Warning
from helix.hand.trades import finished_trades

SIZE_CAUTION, SIZE_HIGH = 0.25, 0.50  # of the account in one symbol
RISK_CAUTION, RISK_HIGH = 0.02, 0.05  # of the account lost if the stop is hit
LOSER_MARGIN = 0.005  # a position this far under water is a loser
BUSY_HOUR, BUSY_DAY = 5, 12  # own orders in the last hour, and in the last 24 hours
AFTER_LOSS = timedelta(minutes=30)
TOGETHER = 0.7  # correlation of daily moves
GROUP_COUNT, GROUP_SHARE = 3, 0.60
VOLUME_CAUTION, VOLUME_HIGH = 0.01, 0.05  # order as a part of an average day's trading
THIN_DAY = 2_000_000.0  # dollars traded on an average day
SPREAD_CAUTION, SPREAD_HIGH = 0.0075, 0.02
NOISE = 0.5  # a stop closer than this part of a normal day's range


@dataclass(frozen=True, slots=True)
class MarketFacts:
    """What closed daily bars say about one symbol. None means it could not be worked out."""

    day_value: float | None = None
    day_range: float | None = None
    spread: float | None = None
    moves_with: dict[str, float] = field(default_factory=dict)


def estimate_spread(frame: pl.DataFrame) -> float:
    """Corwin and Schultz (2012): the gap between buyers and sellers, read off highs and lows.

    The free price feed carries no bid and ask, so this is an estimate and is labelled as one.
    """
    rows = frame.tail(61)
    high, low, close = (rows[c].to_numpy().astype(float) for c in ("high", "low", "close"))
    if len(close) < 21:
        return 0.0
    up = np.maximum(low[1:] - close[:-1], 0.0)  # take overnight jumps out of the range
    down = np.maximum(close[:-1] - high[1:], 0.0)
    top, bottom = high[1:] - up + down, low[1:] - up + down
    one_day = np.log(top / bottom) ** 2 + np.log(high[:-1] / low[:-1]) ** 2
    two_day = np.log(np.maximum(top, high[:-1]) / np.minimum(bottom, low[:-1])) ** 2
    k = 3.0 - 2.0 * np.sqrt(2.0)
    alpha = (np.sqrt(2.0 * one_day) - np.sqrt(one_day)) / k - np.sqrt(two_day / k)
    spread = 2.0 * (np.exp(alpha) - 1.0) / (1.0 + np.exp(alpha))
    return max(0.0, float(spread.mean()))


def market_facts(frame: pl.DataFrame, held: dict[str, pl.DataFrame]) -> MarketFacts:
    """Volume, normal range, estimated spread, and what already held moves with this symbol."""
    recent = frame.tail(20)
    close = recent["close"].to_numpy()
    mine = _returns(frame)
    together: dict[str, float] = {}
    for symbol, other in held.items():
        both = mine.join(_returns(other), on="event_time", how="inner").tail(90)
        if both.height < 40:
            continue
        a, b = both["r"].to_numpy(), both["r_right"].to_numpy()
        if a.std() > 0 and b.std() > 0:
            together[symbol] = float(np.corrcoef(a, b)[0, 1])
    return MarketFacts(
        day_value=float((close * recent["volume"].to_numpy()).mean()),
        day_range=float(((recent["high"] - recent["low"]) / recent["close"]).to_numpy().mean()),
        spread=estimate_spread(frame),
        moves_with=together,
    )


def _returns(frame: pl.DataFrame) -> pl.DataFrame:
    return frame.select("event_time", r=pl.col("close").pct_change()).drop_nulls()


def problems(ticket: Ticket, account: HandAccount, price: float) -> list[str]:
    """Reasons an order cannot exist at all, as opposed to being unwise."""
    held = account.positions.get(ticket.symbol)
    if ticket.side == "sell":
        free = (held.quantity if held else 0.0) - sum(
            o.quantity for o in account.orders if o.symbol == ticket.symbol and o.side == "sell"
        )
        if free <= 1e-9:
            return [f"You hold no {ticket.symbol} to sell. Bets on a falling price are not offered"]
        if ticket.quantity > free * (1 + 1e-6):
            return [f"You can sell at most {free:,.6g} {ticket.symbol}"]
        return []
    out = exit_problems(Exits(stop=ticket.stop, target=ticket.target), price)
    waiting = sum(o.quantity * o.decision_price for o in account.orders if o.side == "buy")
    free_cash = account.cash - waiting
    if ticket.quantity * price > free_cash * (1 + 1e-6):
        out.append(f"That costs ${ticket.quantity * price:,.2f} and you have ${free_cash:,.2f}")
    if ticket.quantity * price < 1.0:
        out.append("An order must be worth at least $1")
    return out


def exit_problems(exits: Exits, price: float) -> list[str]:
    out = []
    if exits.stop is not None and exits.stop >= price:
        out.append("The stop must be below the current price")
    if exits.target is not None and exits.target <= price:
        out.append("The target must be above the current price")
    return out


def order_warnings(
    ticket: Ticket, account: HandAccount, price: float, facts: MarketFacts, now: datetime
) -> list[Warning]:
    """Everything worth saying about a buy. A sale only ever lowers risk, so it has none."""
    if ticket.side == "sell":
        return []
    held, equity = account.positions.get(ticket.symbol), account.value()
    if equity <= 0:
        return []
    old = held.quantity if held else 0.0
    stop = ticket.stop if ticket.stop is not None else (held.stop if held else None)
    target = ticket.target if ticket.target is not None else (held.target if held else None)
    size = (old + ticket.quantity) * price
    found = [
        _size(ticket.symbol, size, equity),
        *_risk(old + ticket.quantity, price, stop, target, equity, facts),
        _loser(ticket.symbol, held, price),
        _busy(account, now),
        _after_loss(account, now),
        _thin(ticket.symbol, ticket.quantity * price, facts),
        _spread(ticket.symbol, ticket.quantity * price, facts),
        _together(ticket.symbol, size, account, equity, facts),
    ]
    return sorted((w for w in found if w), key=lambda w: w.level != "high")


def exit_warnings(position: Position, new: Exits, price: float, equity: float) -> list[Warning]:
    """Taking a stop away, or moving it further off, is how small losses become large ones."""
    if position.stop is None or equity <= 0:
        return []
    worth = position.quantity * price
    if new.stop is None:
        return [
            Warning(
                id="stop_removed",
                level="high",
                title="This takes your stop away",
                text=f"Nothing would limit the loss on ${worth:,.2f}, "
                f"{worth / equity:.0%} of your account.",
            )
        ]
    if new.stop >= position.stop:
        return []
    before, after = ((price - s) * position.quantity for s in (position.stop, new.stop))
    return [
        Warning(
            id="stop_widened",
            level="high",
            title="This makes room for a bigger loss",
            text=f"From today's price you would lose ${after:,.2f} at the new stop instead of "
            f"${before:,.2f} at the old one.",
        )
    ]


# One function per rule ---------------------------------------------------------------------


def _size(symbol: str, size: float, equity: float) -> Warning | None:
    share = size / equity
    if share <= SIZE_CAUTION:
        return None
    return Warning(
        id="too_big",
        level="high" if share > SIZE_HIGH else "caution",
        title="A lot in one trade",
        text=f"{symbol} would be {share:.0%} of your account. If it fell 10%, you would lose "
        f"${size * 0.1:,.2f}, {share * 0.1:.1%} of everything.",
    )


def _risk(
    quantity: float,
    price: float,
    stop: float | None,
    target: float | None,
    equity: float,
    facts: MarketFacts,
) -> list[Warning]:
    if stop is None:
        worth = quantity * price
        return [
            Warning(
                id="no_stop",
                level="high",
                title="No stop",
                text=f"Nothing would sell this if it falls, so all ${worth:,.2f} of it is at "
                "risk. A stop decides the most you are willing to lose before you start.",
            )
        ]
    out, loss = [], (price - stop) * quantity
    if loss / equity > RISK_CAUTION:
        out.append(
            Warning(
                id="risk_too_high",
                level="high" if loss / equity > RISK_HIGH else "caution",
                title="A big loss if the stop is hit",
                text=f"You would lose about ${loss:,.2f}, {loss / equity:.1%} of your account. "
                f"Many traders keep one trade below {RISK_CAUTION:.0%}.",
            )
        )
    if target is not None and target - price < price - stop:
        out.append(
            Warning(
                id="poor_reward",
                level="caution",
                title="Risking more than you could make",
                text=f"The target makes ${(target - price) * quantity:,.2f} and the stop loses "
                f"${loss:,.2f}. You would have to be right well over half the time.",
            )
        )
    if facts.day_range and (price - stop) / price < NOISE * facts.day_range:
        out.append(
            Warning(
                id="stop_too_close",
                level="caution",
                title="The stop is very close",
                text=f"It is {(price - stop) / price:.2%} away, and on a normal day the price "
                f"moves {facts.day_range:.2%} from low to high. Ordinary moves could sell you out.",
            )
        )
    return out


def _loser(symbol: str, held: Position | None, price: float) -> Warning | None:
    if held is None or price >= held.average_price * (1 - LOSER_MARGIN):
        return None
    down = 1 - price / held.average_price
    lost = (held.average_price - price) * held.quantity
    return Warning(
        id="adding_to_loser",
        level="high",
        title="Adding to a losing trade",
        text=f"Your {symbol} is down {down:.1%} (${lost:,.2f}). Buying more makes the loss grow "
        "faster if it keeps falling.",
    )


def _busy(account: HandAccount, now: datetime) -> Warning | None:
    mine = [f.decided_at for f in account.fills if f.reason == "you"]
    mine += [o.decided_at for o in account.orders]
    hour = sum(now - t < timedelta(hours=1) for t in mine)
    today = sum(now - t < timedelta(hours=24) for t in mine)
    if hour < BUSY_HOUR and today < BUSY_DAY:
        return None
    count, when = (hour, "the last hour") if hour >= BUSY_HOUR else (today, "the last 24 hours")
    return Warning(
        id="too_often",
        level="caution",
        title="You are trading a lot",
        text=f"This would be order {count + 1} in {when}. Every trade pays costs, and fast "
        "decisions are often worse ones.",
    )


def _after_loss(account: HandAccount, now: datetime) -> Warning | None:
    trades = finished_trades(account.fills)
    if not trades or trades[-1].pnl >= 0 or now - trades[-1].closed_at > AFTER_LOSS:
        return None
    last = trades[-1]
    minutes = max(1, round((now - last.closed_at).total_seconds() / 60))
    return Warning(
        id="after_loss",
        level="caution",
        title="Straight after a loss",
        text=f"You lost ${-last.pnl:,.2f} on {last.symbol} {minutes} "
        f"minute{'' if minutes == 1 else 's'} ago. Is this trade part of a plan, or an attempt "
        "to win it back?",
    )


def _thin(symbol: str, order: float, facts: MarketFacts) -> Warning | None:
    if facts.day_value is None:
        return None
    share = order / facts.day_value if facts.day_value > 0 else 1.0
    if share <= VOLUME_CAUTION and facts.day_value >= THIN_DAY:
        return None
    return Warning(
        id="low_liquidity",
        level="high" if share > VOLUME_HIGH else "caution",
        title="Not much trading in this",
        text=f"About ${facts.day_value:,.0f} of {symbol} changes hands on a normal day, and your "
        f"order is {share:.1%} of that. With real money it could be hard to sell quickly, and "
        "this simulation does not show that.",
    )


def _spread(symbol: str, order: float, facts: MarketFacts) -> Warning | None:
    if facts.spread is None or facts.spread <= SPREAD_CAUTION:
        return None
    return Warning(
        id="wide_spread",
        level="high" if facts.spread > SPREAD_HIGH else "caution",
        title="Probably a wide spread",
        text=f"Buyers and sellers of {symbol} look about {facts.spread:.1%} apart. With real "
        f"money, buying and selling this once could cost about ${order * facts.spread:,.2f}. "
        "This is an estimate from daily highs and lows, because the price feed shows no bid or "
        "ask.",
    )


def _together(
    symbol: str, size: float, account: HandAccount, equity: float, facts: MarketFacts
) -> Warning | None:
    group = {
        s: p.quantity * account.prices.get(s, p.average_price)
        for s, p in account.positions.items()
        if s != symbol and facts.moves_with.get(s, 0.0) >= TOGETHER
    }
    share = (size + sum(group.values())) / equity
    if not group or (len(group) + 1 < GROUP_COUNT and share <= GROUP_SHARE):
        return None
    return Warning(
        id="moves_together",
        level="high" if share > GROUP_SHARE else "caution",
        title="These move together",
        text=f"{symbol} usually rises and falls with your {_list(sorted(group))}. Together they "
        f"would be {share:.0%} of your account, so this is closer to one big trade than "
        f"{len(group) + 1} separate ones.",
    )


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
