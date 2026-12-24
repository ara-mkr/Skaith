"""AI spaces over HTTP."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helix.missions import keeper
from tests.test_api_research import client_for


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(keeper, "ATTEMPTS", 8)
    made = client_for(tmp_path)
    made.app.state.services.missions._attempts = 8  # type: ignore[attr-defined]
    return made


def wait(client: TestClient, mission_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 180  # a busy computer is not a failure
    while time.monotonic() < deadline:
        now: dict[str, Any] = client.get(f"/api/v1/missions/{mission_id}").json()
        if now["live"] is None and now["cycles"]:
            return now
        time.sleep(0.5)  # the API refuses more than 240 requests a minute
    raise AssertionError("the round did not finish")


def test_a_space_thinks_at_once_and_shows_its_work(client: TestClient) -> None:
    body = {"name": "Seed", "capital": 100, "markets": ["us_index"], "style": "bold"}
    made = client.post("/api/v1/missions", json=body)
    assert made.status_code == 201, made.text
    first = made.json()
    assert first["floor_value"] == 10.0 and first["live"] is not None and first["stage"]
    done = wait(client, first["id"])
    cycle = done["cycles"][0]
    assert cycle["markets"][0]["tried"] >= 8 and cycle["decision"]
    assert any("rules did the work" in n for n in cycle["notes"])

    home = client.get("/api/v1/overview").json()
    assert home["ai_spaces"][0]["id"] == first["id"] and home["equity"] == pytest.approx(100)
    assert client.get("/api/v1/missions").json()["styles"]["bold"]["target_volatility"] is None

    url = f"/api/v1/missions/{first['id']}"
    team = {"lead": {"provider": "chatgpt_plan", "model": ""}, "partner": None}
    assert client.put(f"{url}/team", json=team).json()["team"] == ["ChatGPT (your plan)"]
    assert client.put(f"{url}/name", json={"name": "  Sprout "}).json()["name"] == "Sprout"
    assert client.put(f"{url}/name", json={"name": "  "}).status_code == 422
    assert client.get("/api/v1/jobs").json()["jobs"][0]["subject"] == first["id"]
    assert client.post(f"{url}/pause").json()["status"] == "paused"
    assert client.post(f"{url}/think").status_code == 409
    assert client.post(f"{url}/resume").json()["status"] == "alive"
    assert client.delete(url).status_code == 409
    assert client.post(f"{url}/cash-out").json()["status"] == "cashed_out"
    assert client.delete(url).json() == {"deleted": first["id"]}
    assert client.get(url).status_code == 404 and client.delete(url).status_code == 404


def test_bad_requests_are_refused(client: TestClient) -> None:
    for bad in ({"capital": 1}, {"markets": ["moon"]}, {"style": "yolo"}, {"floor": 0.99}):
        reply = client.post("/api/v1/missions", json={"name": "x", **bad})
        assert reply.status_code == 422, bad


def test_too_much_starting_money_is_refused_in_plain_words(client: TestClient) -> None:
    reply = client.post("/api/v1/missions", json={"name": "x", "capital": 1_000_000})
    assert reply.status_code == 422
    assert reply.json()["detail"] == (
        "An AI space can start with at most $250,000. The app refuses any single order above that."
    )
    assert client.get("/api/v1/missions").json()["missions"] == []


def test_its_strategies_cannot_be_moved_from_outside(client: TestClient) -> None:
    from helix.spaces.desk import CreateSpace
    from tests.test_paper_desk import HOLD

    desk = client.app.state.services.desk  # type: ignore[attr-defined]
    sid = desk.create(CreateSpace(name="Sleeve", capital=50), HOLD, mission_id="ms-1").id
    for action in ("pause", "resume", "liquidate"):
        reply = client.post(f"/api/v1/spaces/{sid}/{action}")
        assert reply.status_code == 409 and "AI space" in reply.json()["detail"], action
    assert client.delete(f"/api/v1/spaces/{sid}").status_code == 409
    assert client.get(f"/api/v1/spaces/{sid}").json()["mission_id"] == "ms-1"
    assert client.get("/api/v1/spaces").json() == {"spaces": []}


def test_a_second_window_touches_nothing(tmp_path: Path) -> None:
    from helix.spaces.desk import CreateSpace
    from tests.test_paper_desk import HOLD

    with client_for(tmp_path) as first:
        desk = first.app.state.services.desk  # type: ignore[attr-defined]
        # The first window has funded a sleeve but has not yet saved the pot that owns it.
        sid = desk.create(CreateSpace(name="Sleeve", capital=50), HOLD, mission_id="ms-1").id
        with client_for(tmp_path) as second:
            assert second.get(f"/api/v1/spaces/{sid}").status_code == 200
            assert (tmp_path / "spaces" / f"{sid}.json").exists()
            refused = second.post("/api/v1/missions", json={"name": "x"})
            assert refused.status_code == 409 and "window" in refused.json()["detail"]
