"""Which free models answer right now: one tiny question each. Prints their names with commas."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from helix.ai.providers.base import Message
from trials.more_models import FREE, router


def answers(name: str) -> bool:
    try:
        ask = [Message("user", "Reply with the word ok.")]
        return bool(router(60.0).complete(ask, model=FREE[name]).text.strip())
    except Exception:
        return False


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        print(",".join(n for n, ok in zip(FREE, pool.map(answers, FREE), strict=True) if ok))
