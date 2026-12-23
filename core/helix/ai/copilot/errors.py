from __future__ import annotations

import httpx

from helix.ai.providers.adapters import LLMRefusedError
from helix.ai.providers.subscription import SubscriptionError
from helix.data.history import DataUnavailableError


def explain_failure(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in {401, 403}:
            return "The AI provider rejected the API key. Check it in Settings."
        if code == 404:
            return "The AI provider does not know that model. Pick another in Settings."
        if code == 429:
            return "The AI provider is rate limiting or out of credit. Try again shortly."
        return f"The AI provider returned an error ({code}). Try again shortly."
    if isinstance(exc, httpx.TimeoutException):
        return "The AI model took too long to answer. A smaller or hosted model will be faster."
    if isinstance(exc, httpx.HTTPError):
        return "Could not reach the AI provider. Check that it is running and you are online."
    if isinstance(exc, LLMRefusedError | SubscriptionError):
        return str(exc)
    if isinstance(exc, ValueError | KeyError | DataUnavailableError):
        return str(exc.args[0] if exc.args else exc)
    return "Something went wrong while answering. Details are in the log."
