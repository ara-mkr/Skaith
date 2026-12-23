from __future__ import annotations

import json
import re

from pydantic import ValidationError

from helix.ai.copilot.models import CopilotAction


def parse_action(raw: str) -> CopilotAction:
    """Read the first JSON object in the reply. Raises ValueError with a model-readable message."""
    start = raw.find("{")
    if start < 0:
        raise ValueError('Reply with one JSON object, for example {"action":"answer",...}')
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        return CopilotAction.model_validate(obj)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(
            f"That was not a valid action. Fix this and retry: {short_errors(exc)}"
        ) from exc


def short_errors(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'strategy'}: {e['msg']}"
            for e in exc.errors()[:4]
        )
    return str(exc)


_PROMISE = re.compile(
    r"^\W*(i will|i'll|i am going to|i'm going to|let me)\b[^.]{0,80}"
    r"\b(test|run|compare|check|backtest|search|look)",
    re.IGNORECASE,
)
