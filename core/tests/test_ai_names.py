"""The name a person says to wake the assistant."""

import pytest

from helix.ai.names import MAX_NAME, assistant_name, clean_name, spoken_name


@pytest.mark.parametrize(
    ("model", "name"),
    [
        ("ChatGPT Astra", "Astra"),
        ("gpt-6.2-sol", "Sol"),
        ("openai/gpt-6.2-astra", "Astra"),
        ("gpt-6.2", "ChatGPT"),
        ("gpt-6.2-mini", "ChatGPT"),
        ("claude-opus-5-6", "Opus"),
        ("anthropic/claude-sonnet-5.6", "Sonnet"),
        ("claude", "Claude"),
        ("deepseek-r1:14b", "DeepSeek"),
        ("deepseek/deepseek-chat-v3", "DeepSeek"),
        ("deepseek-r1-distill-qwen-32b", "DeepSeek"),
        ("qwen3.5:9b", "Qwen"),
        ("qwen/qwen3-coder", "Qwen"),
        ("gemini-4-hydrogen", "Gemini"),
        ("llama3.2", "Llama"),
        ("mistral-small:24b", "Mistral"),
        ("rules", "Coach"),
        ("ChatGPT (your plan)", "ChatGPT"),
        ("Claude opus (your plan)", "Opus"),
        ("gpt-6.2-sol + anthropic/claude-opus-5-6", "Sol"),
        ("", "Coach"),
        ("7b", "Coach"),
    ],
)
def test_default_name_has_no_version(model: str, name: str) -> None:
    assert spoken_name(model) == name


def test_name_follows_the_model_until_the_person_chooses() -> None:
    assert assistant_name("gpt-6.2-sol") == "Sol"
    assert assistant_name("qwen3.5:9b") == "Qwen"
    assert assistant_name("qwen3.5:9b", "Jarvis") == "Jarvis"
    assert assistant_name("gpt-6.2-sol", "   ") == "Sol"


def test_chosen_name_is_tidied() -> None:
    assert clean_name("Hey  John!") == "John"
    assert clean_name("<b>Zoë</b>") == "bZoëb"
    assert len(clean_name("x" * 90)) == MAX_NAME
