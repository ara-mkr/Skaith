from __future__ import annotations

from helix.research.evidence.models import Check, Verdict


def _verdict(checks: list[Check]) -> Verdict:
    failed = [c for c in checks if not c.passed]
    critical = [c for c in failed if c.critical]
    names = ", ".join(c.label.lower() for c in failed[:3])
    if not failed:
        return Verdict(
            grade="strong",
            headline="Passes every check",
            summary=(
                "Good enough to open the sealed data and start paper trading. "
                "Past results still do not guarantee future ones."
            ),
        )
    if not critical and len(failed) <= 2:
        return Verdict(
            grade="promising",
            headline="Promising, with open questions",
            summary=f"Core checks hold. Still failing: {names}. Paper trade before believing it.",
        )
    if len(critical) <= 1 and len(failed) <= 4:
        return Verdict(
            grade="weak",
            headline="Weak evidence",
            summary=f"Failing: {names}. Do not put money behind this version.",
        )
    return Verdict(
        grade="fail",
        headline="Does not hold up",
        summary=f"Fails {len(failed)} of {len(checks)} checks, including: {names}.",
    )
