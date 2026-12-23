"""Did somebody say "Hey <name>"? Works for any name, by comparing how words sound."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

# Ways the word "hey" is commonly written down by a speech model.
_HEYS = frozenset({"hey", "hay", "hei", "hi", "eh", "ey", "a", "okay", "ok", "hello"})
_SURE = frozenset({"hey", "hay", "hei"})
# Words that often follow "hey" or "hi" and are not a name, however close they sound.
_COMMON = frozenset(
    {"so", "when", "what", "who", "there", "you", "how", "why", "can", "is", "it", "the", "this",
     "guys", "all", "no", "see", "are", "do", "we", "i"}
)  # fmt: skip
_SAME = (
    ("ph", "f"), ("ck", "k"), ("qu", "kw"), ("q", "kw"), ("x", "ks"), ("wh", "w"), ("gh", "g"),
    ("kn", "n"), ("wr", "r"), ("ce", "se"), ("ci", "si"), ("cy", "si"), ("c", "k"), ("z", "s"),
    ("ee", "i"), ("ea", "i"), ("ie", "i"), ("y", "i"), ("oo", "u"), ("ou", "u"), ("w", "v"),
    ("j", "g"), ("dg", "g"), ("ai", "e"), ("ei", "e"), ("au", "o"), ("aw", "o"),
)  # fmt: skip


def sound_key(word: str) -> str:
    """A rough spelling by sound, so that Qwen, Quen and Kwen agree."""
    key = re.sub(r"[^a-z]", "", word.lower())
    for old, new in _SAME:
        key = key.replace(old, new)
    key = re.sub(r"(.)\1+", r"\1", key)
    if len(key) > 3:
        key = re.sub(r"e$", "", key)
    return re.sub(r"(?<=.)h", "", key)


def _alike(heard: str, name: str) -> float:
    a, b = sound_key(heard), sound_key(name)
    if not a or not b:
        return 0.0
    whole = SequenceMatcher(None, a, b).ratio()
    bones = [re.sub(r"(?<=.)[aeiou]", "", k) for k in (a, b)]
    return whole if bones[0] != bones[1] or len(bones[0]) < 2 else max(whole, 0.85)


def after_wake(heard: str, name: str) -> str | None:
    """What was said after "Hey <name>". Empty when only the name was said, None when it was not."""
    words = re.findall(r"[A-Za-z0-9'$%.,\-+]+[?!]?", heard)
    plain = [re.sub(r"[^a-z]", "", w.lower()) for w in words]
    parts = len(name.split())
    for i, first in enumerate(plain[:4]):  # the call comes first; later mentions are just talk
        if first not in _HEYS:
            continue
        # A name can be heard as one word more or less than it is written: "deep seek".
        for count in dict.fromkeys((parts, parts + 1, max(1, parts - 1))):
            said = "".join(plain[i + 1 : i + 1 + count])
            need = 0.72 if first in _SURE else 0.88
            if said in _COMMON and said != name.lower():
                continue
            if said and _alike(said, name) >= need:
                return " ".join(words[i + 1 + count :]).strip(" ,.-")
    return None
