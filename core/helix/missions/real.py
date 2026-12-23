"""Real money for AI spaces: the user's own account, their own risk, and their clear consent.

A single strategy goes live by proving itself first (`helix.spaces.live`). An AI space cannot do
that, because it changes its strategies as it goes. It asks for consent instead, and it can only
ever use the amount it was given.
"""

from __future__ import annotations

from pydantic import BaseModel

from helix.execution.live_gate import LIVE_CONFIRMATION_PHRASE, LiveTradingLockedError
from helix.missions.authors import MARKETS
from helix.missions.keeper import MissionKeeper
from helix.missions.models import MIN_CAPITAL, MarketId, Mission, NewMission
from helix.spaces.desk import PaperDesk
from helix.spaces.live import LiveCheck
from helix.spaces.venue import VenueError


class RealMoney(BaseModel):
    """What still stands between an AI space and the user's real account."""

    checks: list[LiveCheck]
    ready: bool
    free: float  # cash in the account that no other space was promised
    least: float = MIN_CAPITAL
    phrase: str = LIVE_CONFIRMATION_PHRASE


def assess_account(
    desk: PaperDesk, *, helix_mode: str, passcode_set: bool, markets: list[MarketId]
) -> RealMoney:
    """Check the settings and the broker account. Says nothing about whether it will make money."""
    checks: list[LiveCheck] = []

    def add(cid: str, label: str, passed: bool, detail: str) -> None:
        checks.append(LiveCheck(id=cid, label=label, passed=passed, detail=detail))

    live = helix_mode == "live"
    add(
        "mode",
        "Real-money mode switched on",
        live,
        "On" if live else "Set HELIX_MODE=live in the settings file, then restart",
    )
    add("passcode", "Passcode set", passcode_set, "Set" if passcode_set else "Add one in Settings")
    free = 0.0
    try:
        venue = desk.broker("broker_live")
        account, held = venue.account(), venue.positions()
        free = max(0.0, round(account.cash - desk.reserved("broker_live"), 2))
    except (VenueError, ValueError, LiveTradingLockedError) as exc:
        add("broker", "Broker connected", False, str(exc))
    else:
        add(
            "broker",
            "Broker connected",
            not account.blocked,
            "The broker has blocked trading on this account" if account.blocked else "Connected",
        )
        add(
            "cash",
            "Money in the account",
            free >= MIN_CAPITAL,
            f"${free:,.2f} free. An AI space needs at least ${MIN_CAPITAL:,.0f}",
        )
        mine = desk.positions_at("broker_live")
        wanted = {s for m in markets for s in [*MARKETS[m].symbols, MARKETS[m].benchmark]}
        yours = sorted(s for s in wanted if held.get(s, 0.0) - mine.get(s, 0.0) > 1e-4)
        add(
            "separate",
            "Nothing of yours in the same funds",
            not yours,
            f"You hold {', '.join(yours)} yourself. Use another account or leave that market out"
            if yours
            else "None found",
        )
    return RealMoney(checks=checks, ready=all(c.passed for c in checks), free=free)


def open_real(
    keeper: MissionKeeper, body: NewMission, *, phrase: str, accepts_risk: bool, ready: RealMoney
) -> Mission:
    """Start an AI space with real money, once the user has agreed and the account is in order."""
    if phrase.strip() != LIVE_CONFIRMATION_PHRASE:
        raise LiveTradingLockedError("Type the confirmation sentence exactly as shown")
    if not accepts_risk:
        raise LiveTradingLockedError("Confirm that you accept the risk of losing this money")
    if not ready.ready:
        failed = ", ".join(c.label.lower() for c in ready.checks if not c.passed)
        raise LiveTradingLockedError(f"Not ready for real money: {failed}")
    if body.capital > ready.free:
        raise LiveTradingLockedError(f"Your broker account has ${ready.free:,.2f} free")
    return keeper.create(body, consented=True)
