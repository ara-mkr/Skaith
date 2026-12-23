"""Hides which markets and dates a model is looking at, without touching the app.

It sits between the app and the model. Symbols become made-up codes, dates become "today", and price
levels become 100. The answer is translated back before the app reads it.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

import numpy as np

from helix.ai.providers.base import LLMResponse, Message
from trials.data import SYMBOLS

_DATE = re.compile(r"\b\d{2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4}\b")
_CLOSE = re.compile(r'("close": ")[\d,.]+(")')
_ERAS = re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b")


def aliases(seed: int) -> dict[str, str]:
    rng = np.random.default_rng([seed, 4242])
    codes = [f"{a}{b}{n}" for a in "HJKQVWZ" for b in "BCDFGKMN" for n in range(2, 9)]
    picked = rng.choice(codes, size=len(SYMBOLS), replace=False)
    # Coins keep their form, because the app's instructions describe it.
    return {
        s: f"{c}/USD" if "/" in s else str(c) for s, c in zip(SYMBOLS, picked, strict=True)
    }  # fmt: skip


def _swap(text: str, book: dict[str, str]) -> str:
    keys = sorted(book, key=len, reverse=True)
    pattern = re.compile(r"(?<![\w/])(?:" + "|".join(map(re.escape, keys)) + r")(?![\w/])")
    return pattern.sub(lambda m: book[m.group()], text)


class Blind:
    def __init__(self, inner: Any, seed: int) -> None:
        self.inner, self.names = inner, aliases(seed)
        self.back = {v: k for k, v in self.names.items()}
        self.provider_name, self.default_model = inner.provider_name, inner.default_model
        self.last_prompt = ""

    def hide(self, text: str) -> str:
        text = _ERAS.sub("an earlier date", _DATE.sub("today", text))
        return _swap(_CLOSE.sub(r"\g<1>100.00\g<2>", text), self.names)

    def complete(self, messages: list[Message], schema: Any = None, **kw: Any) -> LLMResponse:
        hidden = [Message(m.role, self.hide(m.content)) for m in messages]
        self.last_prompt = "\n".join(m.content for m in hidden)
        resp = self.inner.complete(hidden, schema, **kw)
        return replace(resp, text=_swap(resp.text, self.back))
