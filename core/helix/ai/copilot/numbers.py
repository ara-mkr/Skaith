from __future__ import annotations

import re

_NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?%?")


def unverified_numbers(answer: str, evidence: str) -> list[str]:
    """Figures in the answer that appear in no tool result and not in the user's own words."""

    def parse(token: str) -> float:
        return abs(float(token.replace(",", "").rstrip("%")))

    known = [parse(t) for t in _NUMBER.findall(evidence)]
    out: list[str] = []
    for token in _NUMBER.findall(answer):
        if "%" not in token and "." not in token:
            continue
        value = parse(token)
        # Accept a coarser rounding of a known figure, and fraction/percent spellings of it.
        places = len(token.rstrip("%").partition(".")[2])
        slack = 0.5 * 10.0**-places + 1e-9
        if not any(
            abs(value - k) <= slack
            or abs(value - k * 100) <= slack
            or abs(value - k / 100) <= slack
            for k in known
        ):
            out.append(token)
    return list(dict.fromkeys(out))
