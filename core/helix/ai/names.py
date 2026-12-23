"""What the person calls the AI out loud: the model's everyday name, never its version."""

from __future__ import annotations

import re

FALLBACK = "Coach"
MAX_NAME = 24

# Families people know by one name, whatever the variant or whoever hosts it.
_FAMILIES = {
    "deepseek": "DeepSeek",
    "qwen": "Qwen",
    "qwq": "Qwen",
    "gemini": "Gemini",
    "gemma": "Gemma",
    "llama": "Llama",
    "mixtral": "Mistral",
    "mistral": "Mistral",
    "grok": "Grok",
    "kimi": "Kimi",
    "glm": "GLM",
    "phi": "Phi",
    "command": "Command",
}
# Makers whose models each have a name of their own, such as ChatGPT Sol or Claude Opus.
_MAKERS = {"chatgpt": "ChatGPT", "gpt": "ChatGPT", "claude": "Claude"}
# Words that describe a size, date or use, and are not a name anyone would say.
_NOT_NAMES = frozenset(
    {
        "ai",
        "api",
        "auto",
        "beta",
        "builtin",
        "chat",
        "code",
        "codex",
        "default",
        "exp",
        "experimental",
        "fast",
        "free",
        "high",
        "instruct",
        "it",
        "large",
        "latest",
        "local",
        "low",
        "max",
        "medium",
        "mini",
        "model",
        "nano",
        "oss",
        "plan",
        "plus",
        "preview",
        "pro",
        "rules",
        "small",
        "subscription",
        "thinking",
        "turbo",
        "ultra",
        "via",
        "with",
        "your",
    }
)


def spoken_name(model: str) -> str:
    """`gpt-6.2-sol` is Sol, `deepseek/deepseek-r1:14b` is DeepSeek, `claude-opus-5-6` is Opus."""
    lead = model.split(" + ")[0]  # a pair answers to its first model
    leaf = lead.strip().rsplit("/", 1)[-1].split(":", 1)[0]
    words = re.findall(r"[a-z]+", leaf.lower())
    # A distilled model is known by the first family in its name: deepseek-r1-distill-qwen.
    for word in words:
        if word in _FAMILIES:
            return _FAMILIES[word]
    maker = next((_MAKERS[w] for w in words if w in _MAKERS), "")
    own = [w for w in words if len(w) > 2 and w not in _NOT_NAMES and w not in _MAKERS]
    return own[0].capitalize() if own else maker or FALLBACK


def assistant_name(model: str, chosen: str = "") -> str:
    """The person's own choice when they made one, otherwise a name that follows the model."""
    return clean_name(chosen) or spoken_name(model)


def clean_name(raw: str) -> str:
    """Keep letters, digits, spaces, hyphens and apostrophes, and drop a leading "hey"."""
    kept = "".join(c for c in raw if c.isalnum() or c in " -'")
    text = re.sub(r"^hey\s+", "", " ".join(kept.split()), flags=re.IGNORECASE)
    return text[:MAX_NAME].strip()
