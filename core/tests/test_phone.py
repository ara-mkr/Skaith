"""The phone page: only with the secret, only to read, and only when switched on."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.config import Settings
from helix.phone.server import PhoneServer, phone_app
from helix.phone.snapshot import read_test, snapshot, thin


@pytest.fixture
def phone() -> TestClient:
    return TestClient(phone_app(lambda: {"value": 1.0}, lambda: "s3cret"))


def test_figures_need_the_secret(phone: TestClient) -> None:
    assert phone.get("/data").status_code == 401
    assert phone.get("/data", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert phone.get("/data", headers={"Authorization": "Bearer é".encode()}).status_code == 401
    good = phone.get("/data", headers={"Authorization": "Bearer s3cret"})
    assert good.json() == {"value": 1.0}
    assert good.headers["cache-control"] == "no-store"


def test_guessing_is_slowed_down_but_the_owner_still_gets_in(phone: TestClient) -> None:
    codes = [phone.get("/data").status_code for _ in range(25)]
    assert codes.count(401) == 20 and codes[-1] == 429
    assert phone.get("/data", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_nothing_can_be_changed_and_the_page_holds_no_figures(phone: TestClient) -> None:
    for method in ("post", "put", "patch", "delete"):
        for path in ("/", "/data", "/api/v1/risk/kill"):
            assert getattr(phone, method)(path).status_code in {404, 405}
    for path in ("/api/v1/overview", "/docs", "/openapi.json"):
        assert phone.get(path).status_code == 404
    page = phone.get("/")
    assert "s3cret" not in page.text and "__NONCE__" not in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert (
        phone.get("/").headers["content-security-policy"] != page.headers["content-security-policy"]
    )
    assert phone.get("/icon.png").status_code == 200


def test_an_empty_secret_never_opens_it(tmp_path: Path) -> None:
    (tmp_path / "phone.json").write_text('{"on": true, "token": ""}')
    server = PhoneServer(tmp_path, dict, port=0)
    assert server.on is False
    shut = TestClient(phone_app(dict, lambda: ""))
    assert shut.get("/data").status_code == 401
    assert shut.get("/data", headers={"Authorization": "Bearer "}).status_code == 401


def test_switching_on_off_and_renewing(tmp_path: Path) -> None:
    server = PhoneServer(tmp_path, lambda: {"value": 7}, port=0)
    server.start()
    assert server.view() == {
        "on": False, "running": False, "problem": "", "link": "", "by_address": "", "qr": "",
    }  # fmt: skip
    try:
        server.switch(True)
        view = server.view()
        assert view["running"] and "<svg" in view["qr"]
        where, secret = view["link"].split("#")
        port = where.rstrip("/").rsplit(":", 1)[1]
        here = f"http://127.0.0.1:{port}/data"

        def ask(token: str) -> int:
            return httpx.get(here, headers={"Authorization": f"Bearer {token}"}).status_code

        assert ask(secret) == 200
        server.renew()
        assert ask(secret) == 401
        assert ask(server.view()["link"].split("#")[1]) == 200
        server.switch(False)
        with pytest.raises(httpx.TransportError):
            ask(secret)
    finally:
        server.stop()
    if sys.platform != "win32":
        assert (tmp_path / "phone.json").stat().st_mode & 0o077 == 0
    assert PhoneServer(tmp_path, dict).on is False


def test_a_taken_port_is_said_and_not_fatal(tmp_path: Path) -> None:
    first = PhoneServer(tmp_path / "a", dict, port=0)
    first.switch(True)
    try:
        second = PhoneServer(tmp_path / "b", dict, port=first._port)
        second.switch(True)
        assert not second.view()["running"] and "in use" in second.view()["problem"]
    finally:
        first.stop()


def test_settings_switch_it_and_the_snapshot_is_real_state(tmp_path: Path) -> None:
    app = create_app(Settings(_env_file=None, helix_data_dir=tmp_path))
    svc = app.state.services
    svc.phone._port = 0
    client = TestClient(app)
    try:
        assert client.get("/api/v1/settings/phone").json()["on"] is False
        on = client.put("/api/v1/settings/phone", json={"on": True}).json()
        assert on["running"]
        new = client.post("/api/v1/settings/phone/renew").json()
        assert new["link"] != on["link"]
        svc.is_spectator = True
        assert client.put("/api/v1/settings/phone", json={"on": False}).status_code == 409
    finally:
        svc.phone.stop()
    shown = snapshot(svc)
    assert shown["value"] == 0 and shown["spaces"] == [] and shown["tests"] == []
    json.dumps(shown)
    svc.kill_switch.trigger("testing")
    assert snapshot(svc)["halted"] == "testing"


def test_thinning_keeps_both_ends() -> None:
    assert thin(list(range(5)), 10) == list(range(5))
    some = thin(list(range(1000)), 50)
    assert len(some) == 50 and some[0] == 0 and some[-1] == 999


def test_a_live_test_is_read_from_its_files(tmp_path: Path) -> None:
    now = datetime(2026, 12, 31, 20, tzinfo=UTC)
    home = tmp_path / "skaith-forward-trial-stocks"
    assert read_test(home, now) is None
    data = home / "data"
    data.mkdir(parents=True)
    lines = [
        {"at": "2026-12-31T19:00:00+00:00", "space": "hold-spy", "value": 990.0},
        {"at": "2026-12-31T19:00:00+00:00", "space": "stocks-no-ai", "value": 900.0},
        {"at": "2026-12-31T19:55:00+00:00", "space": "stocks-no-ai", "value": 1010.0},
    ]
    text = "\n".join(json.dumps(x) for x in lines) + '\n{"at": "2026-'
    (data / "snapshots.jsonl").write_text(text)
    seen = read_test(home, now)
    assert seen and seen["running"] and seen["name"] == "stocks"
    assert [(r["name"], round(r["total"], 4), r["holds"]) for r in seen["rows"]] == [
        ("stocks-no-ai", 0.01, False),
        ("hold-spy", -0.01, True),
    ]
    (data / "heartbeat").write_text((now - timedelta(minutes=11)).isoformat())
    stopped = read_test(home, now)
    assert stopped and not stopped["running"]
    (data / "snapshots.jsonl").write_text("nothing useful\n")
    assert read_test(home, now) is None
