"""English text to the sounds Kokoro reads, from dictionaries and a few rules.

The usual tool for this, espeak-ng, is GPL and is not used. The dictionaries and the ending rules
come from misaki (Apache-2.0, see THIRD_PARTY_NOTICES.md). Numbers, tickers and unknown words are
handled here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
_TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORDINALS = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth",
    "nine": "ninth", "twelve": "twelfth",
}  # fmt: skip
_MONTHS = {
    m[:3]: m
    for m in (
        "January February March April May June July August September October November December"
    ).split()
}
_SAID = {
    "BTC/USD": "Bitcoin", "ETH/USD": "Ethereum", "SOL/USD": "Solana", "BTC": "Bitcoin",
    "ETH": "Ethereum", "vs.": "versus", "vs": "versus", "e.g.": "for example", "i.e.": "that is",
    "AI": "A I", "OK": "okay",
}  # fmt: skip


def number_words(n: int) -> str:
    """A whole number as a British person says it: 1234 is one thousand two hundred and ..."""
    if n < 0:
        return f"minus {number_words(-n)}"
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (f" {_ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        rest = f" and {number_words(n % 100)}" if n % 100 else ""
        return f"{_ONES[n // 100]} hundred{rest}"
    for size, name in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "")):
        if n >= size:
            head, rest_n = divmod(n, size)
            out = f"{number_words(head)} {name or 'thousand'}"
            if rest_n:
                out += (" and " if rest_n < 100 else " ") + number_words(rest_n)
            return out
    raise AssertionError("unreachable")


def ordinal_words(n: int) -> str:
    first, _, last = number_words(n).rpartition(" ")
    end = _ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return f"{first} {end}".strip()


def year_words(n: int) -> str:
    if 2000 <= n < 2010 or n % 1000 < 10 or not 1100 <= n < 2100:
        return number_words(n)
    tail = n % 100
    if not tail:
        return f"{number_words(n // 100)} hundred"
    return f"{number_words(n // 100)} {'oh ' if tail < 10 else ''}{number_words(tail)}"


def _decimal(text: str) -> str:
    whole, _, part = text.replace(",", "").partition(".")
    words = number_words(int(whole or 0))
    return f"{words} point {' '.join(_ONES[int(d)] for d in part)}" if part else words


def _money(m: re.Match[str]) -> str:
    sign = "minus " if m["sign"] and m["sign"] in "-\u2212" else ""
    amount = m["amount"].replace(",", "")
    if m["scale"]:
        scale = {"k": "thousand", "m": "million", "b": "billion", "t": "trillion"}[
            m["scale"].lower()
        ]
        return f"{sign}{_decimal(amount)} {scale} dollars"
    whole, _, part = amount.partition(".")
    dollars, cents = int(whole or 0), int((part + "00")[:2]) if part else 0
    if len(part) > 2 and dollars == 0:
        return f"{sign}{_decimal(amount)} dollars"
    if dollars >= 1000 or not cents:  # nobody reads out the cents of a large amount
        dollars += cents >= 50
        return f"{sign}{number_words(dollars)} dollar{'' if dollars == 1 else 's'}"
    small = f"{number_words(cents)} cent{'' if cents == 1 else 's'}"
    if not dollars:
        return f"{sign}{small}"
    return f"{sign}{number_words(dollars)} dollar{'' if dollars == 1 else 's'} and {small}"


def _date(day: str, month: str, year: str | None) -> str:
    said = f"the {ordinal_words(int(day))} of {_MONTHS[month[:3].title()]}"
    return f"{said} {year_words(int(year))}" if year else said


_NUM = r"\d[\d,]*(?:\.\d+)?"
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"


def spell_out(text: str) -> str:
    """Write numbers, money, dates and symbols as the words to be said."""
    text = text.replace("\u2019", "'").replace("\u2212", "-")
    text = re.sub(r"[*_`#]+", "", text)
    for short, said in _SAID.items():
        text = re.sub(rf"(?<![\w/]){re.escape(short)}(?![\w/])", said, text)
    text = re.sub(
        r"\b(\d{4})-(\d\d)-(\d\d)\b",
        lambda m: _date(m[3], list(_MONTHS)[(int(m[2]) - 1) % 12], m[1]),
        text,
    )
    text = re.sub(
        rf"\b(\d{{1,2}}) ({_MONTH})\b(?:,? (\d{{4}})\b)?", lambda m: _date(m[1], m[2], m[3]), text
    )
    text = re.sub(
        rf"(?P<sign>(?<![\w)])[-+])?\$(?P<amount>{_NUM})(?P<scale>[kKmMbBtT]\b)?", _money, text
    )
    text = re.sub(
        r"\b(\d{1,2}):(\d\d)\b",
        lambda m: (
            number_words(int(m[1]))
            + (
                ""
                if m[2] == "00"
                else f" {'oh ' if m[2][0] == '0' else ''}{number_words(int(m[2]))}"
            )
        ),
        text,
    )
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: ordinal_words(int(m[1])), text)
    text = re.sub(rf"(?<![\w)])-(?={_NUM})", "minus ", text)
    text = re.sub(rf"(?<![\w)])\+(?={_NUM})", "plus ", text)
    text = re.sub(rf"({_NUM})\s?%", lambda m: f"{_decimal(m[1])} percent", text)
    text = re.sub(r"\bin (19\d\d|20\d\d)\b", lambda m: f"in {year_words(int(m[1]))}", text)
    text = re.sub(
        _NUM, lambda m: _decimal(m[0].rstrip(",")) + ("," if m[0][-1] == "," else ""), text
    )
    text = text.replace("&", " and ").replace("%", " percent").replace("/", " ")
    return re.sub(r"\s+", " ", text).strip()


# Sounds ----------------------------------------------------------------------------------------

_VOWELS = frozenset("AIQWYaiuɑɒɔəɛɜɪʊʌ")
_MARKS = ";:,.!?\u2014\u2026"
_WORD = re.compile(r"[A-Za-z][A-Za-z']*|[;:,.!?\u2014\u2026]|-+")
_VERB_AFTER = frozenset(
    "to will would can could should may might must do does did don't doesn't didn't won't can't "
    "couldn't shouldn't wouldn't cannot not you we they i let's never".split()
)
_NOUN_AFTER = frozenset("the a an your my his her our their this that its each every no".split())
_ADJ_AFTER = frozenset("is are was were be very too so quite more stay stays really".split())

# Whole letter groups first. Good enough for a surname or a new coin, and only used for words that
# are in no dictionary.
_LETTERS = [
    ("tion", "ʃən"), ("sion", "ʒən"), ("ough", "ɔː"), ("augh", "ɔː"), ("eigh", "A"), ("igh", "I"),
    ("tch", "ʧ"), ("sch", "sk"), ("dge", "ʤ"), ("ear", "ɪə"), ("air", "ɛː"), ("are", "ɛː"),
    ("ore", "ɔː"), ("ure", "jʊə"), ("ch", "ʧ"), ("sh", "ʃ"), ("th", "θ"), ("ph", "f"), ("wh", "w"),
    ("ck", "k"), ("ng", "ŋ"), ("qu", "kw"), ("ee", "iː"), ("ea", "iː"), ("oo", "uː"), ("ou", "W"),
    ("ow", "Q"), ("oa", "Q"), ("oi", "Y"), ("oy", "Y"), ("ai", "A"), ("ay", "A"), ("ey", "i"),
    ("au", "ɔː"), ("aw", "ɔː"), ("ie", "iː"), ("ar", "ɑː"), ("er", "ə"), ("ir", "ɜː"),
    ("ur", "ɜː"), ("or", "ɔː"), ("a", "a"), ("b", "b"), ("c", "k"), ("d", "d"), ("e", "ɛ"),
    ("f", "f"), ("g", "ɡ"), ("h", "h"), ("i", "ɪ"), ("j", "ʤ"), ("k", "k"), ("l", "l"), ("m", "m"),
    ("n", "n"), ("o", "ɒ"), ("p", "p"), ("q", "k"), ("r", "ɹ"), ("s", "s"), ("t", "t"), ("u", "ʌ"),
    ("v", "v"), ("w", "w"), ("x", "ks"), ("y", "i"), ("z", "z"), ("'", ""),
]  # fmt: skip
_LONG = {"a": "A", "e": "iː", "i": "I", "o": "Q", "u": "uː"}

Entry = str | dict[str, str | None]


class Pronouncer:
    """Looks words up, builds the common endings, and sounds out whatever is left."""

    def __init__(self, gold: dict[str, Entry], silver: dict[str, Entry]) -> None:
        self._gold = gold
        self._silver = silver

    @classmethod
    def load(cls, gold: Path, silver: Path) -> Pronouncer:
        read: list[dict[str, Any]] = [
            json.loads(p.read_text(encoding="utf-8")) for p in (gold, silver)
        ]
        return cls(*read)

    def __call__(self, text: str) -> str:
        """The sounds of a sentence, with its punctuation kept for the pauses."""
        tokens = _WORD.findall(spell_out(text))
        out: list[str] = []
        after: str | None = None  # first sound of the word that follows
        for i in range(len(tokens) - 1, -1, -1):
            token = tokens[i]
            if token[0] in _MARKS or token[0] == "-":
                if token[0] in _MARKS:
                    out.append(token)
                    after = None
                continue
            before = tokens[i - 1].lower() if i else ""
            following = tokens[i + 1].lower() if i + 1 < len(tokens) else ""
            sound = self.word(token, before, following, after)
            out.append(sound)
            after = next((c for c in sound if c not in "ˈˌ"), None)
        said = ""
        for sound in reversed(out):
            said += sound if sound in _MARKS or not said else f" {sound}"
        return said

    def word(
        self, word: str, before: str = "", following: str = "", after: str | None = None
    ) -> str:
        low = word.lower()
        vowel_next = after is not None and after in _VOWELS
        if low == "a":
            return "ɐ" if following and following[0].isalpha() else "ˈA"
        if low == "the":
            return "ði" if vowel_next else "ðə"
        if low == "to":
            return "tʊ" if vowel_next else "tə" if after else "tˈuː"
        if low == "an":
            return "ɐn"
        if len(word) == 1:
            return self._letters(word)
        found = self._find(word, before, following)
        if found is not None:
            return found
        if word.isupper() and len(word) <= 5:  # a ticker is read letter by letter
            return self._letters(word)
        return self._two_words(low, before, following) or sound_out(low)

    def _entry(self, word: str) -> Entry | None:
        for form in (word, word.lower(), word.capitalize()):
            if (hit := self._gold.get(form) or self._silver.get(form)) is not None:
                return hit
        return None

    def _known(self, word: str, before: str, following: str) -> str | None:
        entry = self._entry(word)
        if isinstance(entry, dict):
            return entry.get(_role(word, before, following, entry)) or entry.get("DEFAULT")
        return entry

    def _find(self, word: str, before: str, following: str) -> str | None:
        if word.isupper() and word not in self._gold and len(word) <= 4:
            return None  # IBM and QQQ are not words, even where a dictionary has something close
        if (hit := self._known(word, before, following)) is not None:
            return hit
        low = word.lower()
        for ending, join in (("s", _plural), ("ed", _past), ("ing", _ing)):
            for stem in _stems(low, ending):
                base = self._known(stem, before, following)
                if base and (made := join(base)):
                    return made
        if low.endswith("ly") and (base := self._known(low[:-2], before, following)):
            return f"{base}li"
        return None

    def _two_words(self, low: str, before: str, following: str) -> str | None:
        """Drawdown and pullback are two words written as one."""
        for cut in range(len(low) - 3, 2, -1):
            first = self._find(low[:cut], before, "")
            second = self._find(low[cut:], "", following)
            if first and second:
                return first + second.replace("ˈ", "ˌ")
        return None

    def _letters(self, word: str) -> str:
        names = [
            str(self._gold.get(c) or sound_out(c.lower())) for c in word.upper() if c.isalpha()
        ]
        return " ".join(names)


def _role(word: str, before: str, following: str, entry: dict[str, str | None]) -> str:
    """Pick a reading of a word such as close, use or lead from the words around it."""
    if not following and "None" in entry:
        return "None"
    verb = "VERB" if "VERB" in entry else "VB"
    if word.lower() == "close" and following in {"to", "by", "together"} and before != "to":
        return "ADJ" if "ADJ" in entry else "DEFAULT"
    opens = not before or before[0] in _MARKS or before in {"and", "or", "then", "please"}
    if before in _VERB_AFTER or (opens and following in _NOUN_AFTER | {"it", "them"}):
        return verb  # "close the position" is an instruction
    if before in _ADJ_AFTER:
        return "ADJ" if "ADJ" in entry else "DEFAULT"
    if before in _NOUN_AFTER:
        return "NOUN" if "NOUN" in entry else "ADJ" if "ADJ" in entry else "DEFAULT"
    return "DEFAULT"


def _stems(word: str, ending: str) -> list[str]:
    if ending == "s":
        if word.endswith("'s"):
            return [word[:-2]]
        if not word.endswith("s") or word.endswith("ss"):
            return []
        out = [word[:-1]]
        if word.endswith("ies"):
            out.append(word[:-3] + "y")
        elif word.endswith("es"):
            out.append(word[:-2])
        return out
    if not word.endswith(ending) or len(word) < len(ending) + 2:
        return []
    stem = word[: -len(ending)]
    out = [stem, stem + "e"]
    if len(stem) > 2 and stem[-1] == stem[-2]:
        out.append(stem[:-1])
    if ending == "ed" and stem.endswith("i"):
        out.append(stem[:-1] + "y")
    return out


def _plural(sound: str) -> str:
    if sound[-1] in "ptkfθ":
        return sound + "s"
    return sound + ("ɪz" if sound[-1] in "szʃʒʧʤ" else "z")


def _past(sound: str) -> str:
    if sound[-1] in "td":
        return sound + "ɪd"
    return sound + ("t" if sound[-1] in "pkfθʃsʧ" else "d")


def _ing(sound: str) -> str:
    # A British r is silent until a vowel follows it: wear, but wearing.
    return sound + ("ɹɪŋ" if sound[-1] in "əː" and not sound.endswith(("iː", "uː")) else "ɪŋ")


def sound_out(word: str) -> str:
    """A fair guess at a word that is in no dictionary."""
    out, i = "", 0
    while i < len(word):
        silent_e = i + 2 == len(word) - 1 and word[-1] == "e" and word[i] in _LONG
        if silent_e and word[i + 1] not in "aeiouwy":  # the a in "trade"
            out += _LONG[word[i]] + sound_out(word[i + 1])
            break
        for letters, sound in _LETTERS:
            if word.startswith(letters, i):
                doubled = i > 0 and len(letters) == 1 and word[i] == word[i - 1]
                out += "" if doubled else sound
                i += len(letters)
                break
        else:
            i += 1
    first = next((k for k, c in enumerate(out) if c in _VOWELS), None)
    return out if first is None else f"{out[:first]}ˈ{out[first:]}"
