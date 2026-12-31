"""Signing in at the broker: approval happens on the broker's page and the real-money lock stays."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from helix.api import broker_login
from helix.api.broker_login import AUTHORIZE_URL, TOKEN_URL, BrokerLogin, LoginError
from helix.api.main import create_app
from helix.config import Settings
from helix.execution.live_gate import LiveTradingLockedError
from helix.spaces.venue import AccountState, AlpacaVenue, VenueError

TOKEN = "token-0123456789-abcdef"
APP = {"alpaca_oauth_client_id": "app-id", "alpaca_oauth_client_secret": "app-secret"}
BACK = "http://127.0.0.1:47615/api/v1/broker/callback"


def broker(status: int = 200, body: object = None) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json={"access_token": TOKEN} if body is None else body)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def asked(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def make(tmp_path: Path, **keys: str) -> tuple[TestClient, Settings]:
    cfg = Settings(
        _env_file=None,
        helix_data_dir=tmp_path,
        helix_secret_key="k" * 40,
        database_url="sqlite://",
        **keys,  # type: ignore[arg-type]
    )
    return TestClient(create_app(cfg)), cfg


# The exchange ------------------------------------------------------------------------------


@pytest.mark.parametrize("account", ["paper", "live"])
def test_the_broker_is_asked_for_one_account_and_trading_only(account: str) -> None:
    url = BrokerLogin().begin(account, "app-id", BACK)  # type: ignore[arg-type]
    query = asked(url)
    assert url.startswith(AUTHORIZE_URL + "?")
    assert query["env"] == account and query["scope"] == "trading"
    assert query["redirect_uri"] == BACK and query["response_type"] == "code"
    assert len(query["state"]) >= 32


def test_the_code_is_swapped_once_and_the_secret_stays_out_of_the_address() -> None:
    login = BrokerLogin()
    state = asked(login.begin("paper", "app-id", BACK))["state"]
    client, seen = broker()
    assert login.finish(state, "c0de", "app-id", "app-secret", client=client) == ("paper", TOKEN)
    [request] = seen
    assert request.method == "POST" and str(request.url) == TOKEN_URL
    sent = parse_qs(request.content.decode())
    assert sent["code"] == ["c0de"] and sent["redirect_uri"] == [BACK]
    with pytest.raises(LoginError, match="expired"):
        login.finish(state, "c0de", "app-id", "app-secret", client=client)
    assert len(seen) == 1, "a used state must not reach the broker again"


def test_an_old_or_made_up_state_is_refused() -> None:
    now = [0.0]
    login = BrokerLogin(clock=lambda: now[0])
    client, seen = broker()
    state = asked(login.begin("paper", "app-id", BACK))["state"]
    now[0] = broker_login.VALID_SECONDS + 1
    for wrong in (state, "made-up", ""):
        with pytest.raises(LoginError, match="expired"):
            login.finish(wrong, "c0de", "app-id", "app-secret", client=client)
    assert not seen


@pytest.mark.parametrize(("status", "body"), [(401, None), (500, None), (200, {}), (200, [])])
def test_a_refusal_never_repeats_what_was_sent(status: int, body: object) -> None:
    login = BrokerLogin()
    state = asked(login.begin("paper", "app-id", BACK))["state"]
    client, _ = broker(status, body)
    with pytest.raises(LoginError) as caught:
        login.finish(state, "c0de", "app-id", "app-secret", client=client)
    assert not any(s in str(caught.value) for s in ("c0de", "app-secret", TOKEN))


def test_a_lost_connection_is_explained() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("failed with app-secret")

    login = BrokerLogin()
    state = asked(login.begin("paper", "app-id", BACK))["state"]
    with pytest.raises(LoginError, match="online"):
        login.finish(
            state,
            "c",
            "app-id",
            "app-secret",
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )


def test_a_token_is_used_in_place_of_keys() -> None:
    venue = AlpacaVenue(token=TOKEN)
    api = venue._api()
    assert api._get_auth_headers() == {"Authorization": f"Bearer {TOKEN}"}
    assert "paper-api" in api._base_url.value


def test_a_token_does_not_open_the_real_money_lock() -> None:
    with pytest.raises(LiveTradingLockedError):
        AlpacaVenue(token=TOKEN, live=True)


# Over HTTP ---------------------------------------------------------------------------------


def test_signing_in_stores_the_token_encrypted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = make(tmp_path, **APP)
    http, _ = broker()
    monkeypatch.setattr(broker_login, "_http", lambda: http)
    begun = client.post("/api/v1/broker/paper/login", json={})
    assert begun.status_code == 200
    query = asked(begun.json()["url"])
    done = client.get("/api/v1/broker/callback", params={"state": query["state"], "code": "c0de"})
    assert done.status_code == 200 and "connected" in done.text
    settings = client.get("/api/v1/settings")
    assert settings.json()["features"]["alpaca_broker"] is True
    assert settings.json()["features"]["alpaca"] is False, "prices still need keys"
    assert query["redirect_uri"] == settings.json()["broker_callback"]
    stored = "".join(p.read_text() for p in tmp_path.rglob("*.json*") if p.is_file())
    assert TOKEN not in stored + done.text + settings.text
    assert "abcdef" not in settings.text, "not even the end of a token is shown"
    assert "broker_connected" in stored


def test_signing_out_forgets_the_token(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = make(tmp_path, **APP)
    http, _ = broker()
    monkeypatch.setattr(broker_login, "_http", lambda: http)
    state = asked(client.post("/api/v1/broker/paper/login", json={}).json()["url"])["state"]
    client.get("/api/v1/broker/callback", params={"state": state, "code": "c"})
    body = {"key": "ALPACA_OAUTH_TOKEN", "value": ""}
    assert client.put("/api/v1/settings/keys", json=body).is_success
    assert client.get("/api/v1/settings").json()["features"]["alpaca_broker"] is False


def test_saying_no_at_the_broker_changes_nothing(tmp_path: Path) -> None:
    client, _ = make(tmp_path, **APP)
    page = client.get(
        "/api/v1/broker/callback", params={"error": "<script>x</script>", "state": "s"}
    )
    assert page.status_code == 400 and "<script>" not in page.text
    assert client.get("/api/v1/settings").json()["features"]["alpaca_broker"] is False


def test_sign_in_needs_the_app_id_first(tmp_path: Path) -> None:
    client, _ = make(tmp_path)
    answer = client.post("/api/v1/broker/paper/login", json={})
    assert answer.status_code == 409 and "app ID" in answer.json()["detail"]
    assert client.post("/api/v1/broker/other/login", json={}).status_code == 422


def test_real_money_sign_in_needs_the_passcode_and_opens_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = make(tmp_path, **APP)
    http, _ = broker()
    monkeypatch.setattr(broker_login, "_http", lambda: http)
    assert client.post("/api/v1/broker/live/login", json={}).status_code == 403
    assert client.put("/api/v1/settings/passcode", json={"new": "long-enough-1"}).is_success
    assert client.post("/api/v1/broker/live/login", json={"passcode": "no"}).status_code == 403
    url = client.post("/api/v1/broker/live/login", json={"passcode": "long-enough-1"}).json()["url"]
    client.get("/api/v1/broker/callback", params={"state": asked(url)["state"], "code": "c"})
    svc = client.app.state.services  # type: ignore[attr-defined]
    assert svc.settings.alpaca_live_enabled and not svc.settings.alpaca_broker_enabled
    with pytest.raises(LiveTradingLockedError):
        svc.venue("broker_live")
    shown = client.get("/api/v1/broker/live/account").json()
    assert shown["connected"] is True and shown["equity"] is None and "locked" in shown["message"]


def test_the_callback_works_when_the_api_needs_a_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HELIX_REQUIRE_AUTH", "1")
    client, _ = make(tmp_path, **APP)
    assert client.post("/api/v1/broker/paper/login", json={}).status_code == 401
    refused = client.get("/api/v1/broker/callback", params={"state": "made-up", "code": "c"})
    assert refused.status_code == 400, "the one-time state is what protects this page"


def test_the_account_is_shown_and_a_failure_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = make(tmp_path)
    empty = client.get("/api/v1/broker/paper/account").json()
    assert empty == {
        "connected": False,
        "equity": None,
        "cash": None,
        "blocked": False,
        "message": "",
    }
    client, _ = make(tmp_path, alpaca_oauth_token=TOKEN)

    class Fake:
        def account(self) -> AccountState:
            return AccountState(equity=1200.0, cash=300.0, blocked=False)

    svc = client.app.state.services  # type: ignore[attr-defined]
    monkeypatch.setattr(svc, "venue", lambda _where: Fake())
    full = client.get("/api/v1/broker/paper/account").json()
    assert (full["connected"], full["equity"], full["cash"]) == (True, 1200.0, 300.0)

    def broken(_where: str) -> None:
        raise VenueError("The broker could not be reached")

    monkeypatch.setattr(svc, "venue", broken)
    assert "reached" in client.get("/api/v1/broker/paper/account").json()["message"]
