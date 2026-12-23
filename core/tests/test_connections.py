"""Saved keys are tested against the right service, and are never shown or repeated."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from helix.api.connections import SERVICES, check_connection
from helix.api.main import create_app
from helix.config import Settings

KEY = "key-0123456789-wxyz"


def settings(**keys: str) -> Settings:
    return Settings(_env_file=None, **keys)  # type: ignore[arg-type,call-arg]


def answering(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("name", list(SERVICES))
def test_each_service_gets_its_own_key_in_a_header(name: str) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={})

    keys = {k: f"{KEY}-{k}" for k in SERVICES[name].keys}
    result = check_connection(name, settings(**keys), client=answering(handler))
    assert result.ok and "accepted" in result.message
    [request] = seen
    assert request.method == "GET" and request.url.scheme == "https"
    assert KEY not in str(request.url)
    assert all(any(v in h for h in request.headers.values()) for v in keys.values())


def test_the_real_money_endpoint_is_never_asked() -> None:
    assert all("live" not in name for name in SERVICES)
    assert SERVICES["alpaca"].url.startswith("https://paper-api.")


@pytest.mark.parametrize(
    ("code", "words"), [(400, "refused"), (401, "refused"), (429, "limiting"), (503, "503")]
)
def test_a_refusal_says_what_happened(code: int, words: str) -> None:
    client = answering(lambda _: httpx.Response(code, text=KEY))
    result = check_connection("openai", settings(openai_api_key=KEY), client=client)
    assert not result.ok and words in result.message and KEY not in result.message


@pytest.mark.parametrize(
    ("error", "words"), [(httpx.ReadTimeout, "in time"), (httpx.ConnectError, "online")]
)
def test_no_answer_is_explained_without_the_key(error: type[Exception], words: str) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise error(f"failed with {KEY}")

    result = check_connection("openai", settings(openai_api_key=KEY), client=answering(handler))
    assert not result.ok and words in result.message and KEY not in result.message


def test_a_key_that_cannot_be_sent_does_not_crash() -> None:
    client = answering(lambda _: httpx.Response(200))
    result = check_connection("openai", settings(openai_api_key="kéy→1234567890123"), client=client)
    assert not result.ok


def test_half_a_broker_key_is_not_sent() -> None:
    client = answering(lambda _: pytest.fail("nothing should be sent"))
    result = check_connection("alpaca", settings(alpaca_api_key=KEY), client=client)
    assert not result.ok and "No key" in result.message


def test_settings_show_only_how_a_key_ends(tmp_path: Path) -> None:
    app = create_app(
        settings(helix_data_dir=tmp_path, helix_secret_key="k" * 40, database_url="sqlite://")  # type: ignore[arg-type]
    )
    client = TestClient(app)
    for name, value in {
        "ANTHROPIC_API_KEY": KEY,
        "OPENAI_API_KEY": "short-key",
        "ALPACA_SECRET_KEY": KEY,
    }.items():
        assert client.put("/api/v1/settings/keys", json={"key": name, "value": value}).is_success
    body = client.get("/api/v1/settings")
    assert body.json()["key_endings"] == {"ANTHROPIC_API_KEY": "wxyz"}
    assert KEY not in body.text
    assert client.post("/api/v1/settings/connections/alpaca_live/test").status_code == 404
    missing = client.post("/api/v1/settings/connections/gemini/test").json()
    assert missing == {"ok": False, "message": "No key is saved."}
