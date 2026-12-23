from __future__ import annotations

import json

from pydantic import BaseModel

from helix.ai.providers.base import Message


class LLMRefusedError(RuntimeError):
    """The provider answered, but declined the request for policy reasons."""


def schema_instruction(schema: type[BaseModel] | None) -> str:
    if schema is None:
        return ""
    return (
        "\n\nRespond ONLY with a valid JSON object matching this JSON Schema "
        "(no markdown fences, no commentary):\n" + json.dumps(schema.model_json_schema())
    )


def split_system(messages: list[Message]) -> tuple[str, list[dict[str, str]]]:
    system_parts: list[str] = []
    chat: list[dict[str, str]] = []
    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
        else:
            chat.append({"role": msg.role, "content": msg.content})
    return "\n\n".join(system_parts), chat
