"""Conditions for trading real money. Every one is computed from recorded facts, not from claims."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import BaseModel

from helix.audit.log import AuditLog
from helix.execution.live_gate import LIVE_CONFIRMATION_PHRASE, LiveTradingLockedError
from helix.execution.promotion import PromotionCriteria, PromotionInput, evaluate_promotion_gate
from helix.research.evidence import EvidenceLab
from helix.spaces.desk import CreateSpace, PaperDesk, Space
from helix.spaces.venue import Venue, VenueError

RAMP_DAYS = 30


class LiveCheck(BaseModel):
    id: str
    label: str
    passed: bool
    detail: str


class LiveReadiness(BaseModel):
    space_id: str
    checks: list[LiveCheck]
    ready: bool
    max_capital: float
    phrase: str = LIVE_CONFIRMATION_PHRASE


def trading_days(space: Space, since: datetime | None = None) -> int:
    """Distinct weekdays with recorded results; app-off days do not count."""
    return len(
        {
            p.at.date()
            for p in space.equity
            if p.at.weekday() < 5 and (since is None or p.at >= since)
        }
    )


def assess(
    space: Space,
    *,
    desk: PaperDesk,
    lab: EvidenceLab,
    helix_mode: str,
    passcode_set: bool,
    venue: Callable[[], Venue],
    signed_off: bool = False,
    audit: AuditLog | None = None,
) -> LiveReadiness:
    """Evaluate a paper space for promotion to the user's real broker account."""
    checks: list[LiveCheck] = []

    def add(cid: str, label: str, passed: bool, detail: str) -> None:
        checks.append(LiveCheck(id=cid, label=label, passed=passed, detail=detail))

    report = None
    if space.source_run_id:
        try:
            report = lab.get(space.source_run_id)
        except (KeyError, ValueError):
            report = None
    crit = PromotionCriteria()
    tracking = desk.tracking(space) or {}
    days, in_range = trading_days(space), tracking.get("in_range") is True
    if report is None:
        add(
            "evidence", "Has an evidence report", False, "Run a backtest and fund the space from it"
        )
        gate_passed = False
    else:
        hold = report.holdout
        drawdown = -report.monte_carlo.max_drawdown.p05
        gate = evaluate_promotion_gate(
            PromotionInput(
                strategy_id=report.family,
                version=report.spec_fingerprint,
                oos_sharpe_after_costs=hold.strategy.sharpe if hold else 0.0,
                dsr=report.dsr,
                pbo=report.pbo or 0.0,
                holdout_passed=bool(hold and hold.passed),
                holdout_logged=hold is not None,
                mc_p95_drawdown=drawdown,
                paper_trading_days=days,
                paper_in_expected_range=in_range,
                user_signed_off=signed_off,
            ),
            crit,
            audit_log=audit,
        )
        gate_passed = all(v for k, v in gate.checks.items() if k != "user_sign_off")
        add(
            "sealed",
            "Passed on sealed data",
            gate.checks["holdout_once_passed"] and gate.checks["oos_sharpe_after_costs"],
            f"Sharpe {hold.strategy.sharpe:.2f}, needs {crit.min_oos_sharpe:.1f}"
            if hold
            else "The sealed data has not been opened yet",
        )
        add(
            "luck",
            "Not explained by luck",
            gate.checks["deflated_sharpe"] and gate.checks["pbo_limit"],
            f"{report.dsr:.0%} confidence after {report.trials} attempts, needs {crit.min_dsr:.0%}",
        )
        add(
            "drawdown",
            "Bearable worst case",
            gate.checks["mc_p95_drawdown"],
            f"{drawdown:.0%} simulated drop, limit {crit.max_mc_p95_drawdown:.0%}",
        )
        add(
            "paper",
            f"{crit.min_paper_trading_days} days of paper trading, as expected",
            gate.checks["paper_trading_30d"],
            f"{days} of {crit.min_paper_trading_days} days"
            + ("" if in_range or days < 1 else ", results outside the expected range"),
        )
    clean = space.halts == 0 and space.status == "running"
    add(
        "clean",
        "Never hit its loss limit",
        clean,
        "No stops so far" if clean else f"Stopped {space.halts} time(s)",
    )
    add(
        "stocks",
        "Stocks and ETFs only",
        not space.spec.crypto,
        "Crypto stays on paper for now" if space.spec.crypto else "Supported",
    )
    add(
        "mode",
        "Real-money mode switched on",
        helix_mode == "live",
        "On" if helix_mode == "live" else "Set HELIX_MODE=live in the settings file, then restart",
    )
    add("passcode", "Passcode set", passcode_set, "Set" if passcode_set else "Add one in Settings")
    cap = 0.0
    try:
        account = venue().account()
        cap = account.equity * live_fraction(space, desk)
        add(
            "broker",
            "Broker connected",
            not account.blocked,
            "The broker has blocked trading on this account"
            if account.blocked
            else f"${account.equity:,.0f} in the account",
        )
    except (VenueError, ValueError, LiveTradingLockedError) as exc:
        add("broker", "Broker connected", False, str(exc))
    return LiveReadiness(
        space_id=space.id,
        checks=checks,
        ready=gate_passed and all(c.passed for c in checks),
        max_capital=round(cap, 2),
    )


def live_fraction(space: Space, desk: PaperDesk) -> float:
    """Start at 10% of the account; all of it only after 30 good days with real money."""
    for other in desk.list_spaces():
        if other.venue != "broker_live" or other.spec.fingerprint() != space.spec.fingerprint():
            continue
        tracking = desk.tracking(other) or {}
        if trading_days(other) >= RAMP_DAYS and tracking.get("in_range") and other.halts == 0:
            return 1.0
    return PromotionCriteria().initial_live_size_fraction


def open_live_space(
    space: Space, capital: float, phrase: str, readiness: LiveReadiness, desk: PaperDesk
) -> Space:
    """Create the real-money twin of a proven paper space. The paper one keeps running."""
    if phrase.strip() != LIVE_CONFIRMATION_PHRASE:
        raise LiveTradingLockedError("Type the confirmation sentence exactly as shown")
    if not readiness.ready:
        failed = ", ".join(c.label.lower() for c in readiness.checks if not c.passed)
        raise LiveTradingLockedError(f"Not ready for real money: {failed}")
    if capital > readiness.max_capital:
        raise LiveTradingLockedError(
            f"The most this space may start with is ${readiness.max_capital:,.0f}"
        )
    limits = space.limits.model_copy(
        update={
            "auto_restart": False,
            "max_drawdown": min(space.limits.max_drawdown, 0.15),
            "max_daily_loss": min(space.limits.max_daily_loss, 0.04),
        }
    )
    return desk.create(
        CreateSpace(name=f"{space.name[:50]} (real)", capital=capital, limits=limits),
        space.spec,
        strategy_id=space.strategy_id,
        run_id=space.source_run_id,
        grade=space.grade,
        venue="broker_live",
    )


def in_cooldown(space: Space, now: datetime) -> timedelta | None:
    """Time left before a reviewed space may restart, if any."""
    after = (space.review or {}).get("restart_after")
    if not after:
        return None
    left = datetime.fromisoformat(after) - now
    return left if left > timedelta() else None
