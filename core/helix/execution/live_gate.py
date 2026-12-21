"""Three-gate lock preventing accidental live (real-money) execution."""

from __future__ import annotations

from pydantic import BaseModel

LIVE_CONFIRMATION_PHRASE = "I UNDERSTAND THIS USES REAL MONEY"


class LiveTradingLockedError(RuntimeError):
    """Raised whenever live execution is requested without passing all three gates."""


class LiveGateStatus(BaseModel):
    """Explicit checklist state of the three mandatory live-trading gates."""

    mode_is_live: bool
    promotion_passed: bool
    confirmation_matched: bool

    @property
    def allowed(self) -> bool:
        return self.mode_is_live and self.promotion_passed and self.confirmation_matched

    @property
    def effective_mode(self) -> str:
        return "live" if self.allowed else "paper"


def evaluate_live_gate(
    *,
    helix_mode: str,
    promotion_passed: bool,
    confirmation_text: str,
) -> LiveGateStatus:
    """Evaluate all three required gates for live trading (default stays paper)."""
    return LiveGateStatus(
        mode_is_live=helix_mode.strip().lower() == "live",
        promotion_passed=bool(promotion_passed),
        confirmation_matched=confirmation_text.strip() == LIVE_CONFIRMATION_PHRASE,
    )


def assert_live_allowed(
    *,
    helix_mode: str,
    promotion_passed: bool,
    confirmation_text: str,
) -> None:
    """Raise `LiveTradingLockedError` unless all three live-trading gates pass."""
    status = evaluate_live_gate(
        helix_mode=helix_mode,
        promotion_passed=promotion_passed,
        confirmation_text=confirmation_text,
    )
    if not status.allowed:
        raise LiveTradingLockedError(
            "Live trading locked; staying on paper "
            f"(mode_is_live={status.mode_is_live}, "
            f"promotion_passed={status.promotion_passed}, "
            f"confirmation_matched={status.confirmation_matched})"
        )
