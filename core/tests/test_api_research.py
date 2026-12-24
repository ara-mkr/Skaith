"""End-to-end API tests for research, copilot, spaces and persistence."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.api.services import DeskLock, rank_local_models
from helix.config import Settings
from helix.data.history import Quote
from tests.test_evidence import NOW, noise_fetcher


def client_for(path: Path) -> TestClient:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=path,
        helix_secret_key="k" * 40,  # type: ignore[arg-type]
        database_url="sqlite:///:memory:",
    )
    app = create_app(settings)
    svc = app.state.services
    svc.history._fetcher, svc.history._clock = noise_fetcher(), lambda: NOW
    svc.desk._clock = lambda: NOW
    svc.desk._quote = lambda s: Quote(s, 100.0, NOW, "test")
    return TestClient(app)


def finish(client: TestClient, job: dict[str, Any]) -> dict[str, Any]:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        now: dict[str, Any] = client.get(f"/api/v1/jobs/{job['id']}").json()
        if now["status"] in {"done", "failed", "cancelled"}:
            assert now["status"] == "done", now["error"]
            return now
        time.sleep(0.5)  # the API refuses more than 240 requests a minute
    raise AssertionError("job did not finish")


def test_research_to_paper_space_and_back_after_restart(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    catalog = client.get("/api/v1/strategies").json()["strategies"]
    assert len(catalog) == 8 and all(s["latest_run"] is None for s in catalog)

    started = client.post("/api/v1/research/runs", json={"strategy_id": "trend_200"})
    assert started.status_code == 202
    run_id = finish(client, started.json())["result"]["run_id"]
    report = client.get(f"/api/v1/research/runs/{run_id}").json()
    assert report["checks"] and report["holdout"] is None

    opened = client.post(f"/api/v1/research/runs/{run_id}/holdout")
    assert opened.json()["holdout"]["summary"]
    again = client.post(f"/api/v1/research/runs/{run_id}/holdout")
    assert again.status_code == 409 and "fair test" in again.json()["detail"]

    made = client.post("/api/v1/spaces", json={"name": "Trend", "capital": 5000, "run_id": run_id})
    assert made.status_code == 201
    space_id = made.json()["id"]
    client.app.state.services.desk.tick()  # type: ignore[attr-defined]
    home = client.get("/api/v1/overview").json()
    assert home["equity"] == 5000 and home["spaces"] == 1

    # Everything above must still be there after the app restarts.
    second = client_for(tmp_path)
    assert second.get("/api/v1/research/runs").json()["runs"][0]["id"] == run_id
    assert second.get(f"/api/v1/spaces/{space_id}").json()["name"] == "Trend"
    listed = second.get("/api/v1/strategies").json()["strategies"]
    assert next(s for s in listed if s["id"] == "trend_200")["latest_run"]["id"] == run_id

    renamed = second.put(f"/api/v1/spaces/{space_id}/name", json={"name": " Calm "})
    assert renamed.json()["name"] == "Calm"
    assert second.put(f"/api/v1/spaces/{space_id}/name", json={"name": ""}).status_code == 422
    hide = second.put("/api/v1/settings/notifications/amounts", json={"hidden": True}).json()
    assert hide["hide_amounts"] is True and hide["moves"] is True
    assert second.delete(f"/api/v1/spaces/{space_id}").status_code == 409
    assert second.post(f"/api/v1/spaces/{space_id}/pause").json()["status"] == "paused"
    assert second.delete(f"/api/v1/spaces/{space_id}").status_code == 200


def test_validation_explains_problems_in_place(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    bad = client.post("/api/v1/research/validate", json={"spec": {"name": "x"}}).json()
    assert bad["valid"] is False
    assert {"name", "universe"} <= {e["field"] for e in bad["errors"]}
    spec = client.get("/api/v1/strategies").json()["strategies"][0]["spec"]
    good = client.post("/api/v1/research/validate", json={"spec": spec}).json()
    assert good["valid"] and good["rules"][0].startswith("Trade")
    assert client.post("/api/v1/research/runs", json={"spec": {}}).status_code == 422
    assert client.post("/api/v1/research/runs", json={"strategy_id": "nope"}).status_code == 404


def test_copilot_over_http_with_no_model_connected(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    assert client.get("/api/v1/copilot").json()["ai"]["active"]["provider"] == "builtin"
    convo = client.post("/api/v1/copilot/ask", json={"text": "how is SPY doing?"}).json()
    for _ in range(200):
        latest = client.get(f"/api/v1/copilot/{convo['id']}").json()
        if latest["messages"][-1]["status"] != "working":
            break
        time.sleep(0.02)
    assert "SPY" in latest["messages"][-1]["text"]
    assert client.post("/api/v1/copilot/ask", json={"text": "   "}).status_code == 400


def test_preferences_persist(tmp_path: Path) -> None:
    client = client_for(tmp_path)
    limits = client.get("/api/v1/settings").json()["risk_limits"]
    tighter = {**limits, "max_daily_loss_pct": 0.01}
    assert client.put("/api/v1/settings/risk", json={"limits": tighter}).status_code == 200
    client.put("/api/v1/settings/ai", json={"provider": "builtin"})
    reloaded = client_for(tmp_path).get("/api/v1/settings").json()
    assert reloaded["risk_limits"]["max_daily_loss_pct"] == 0.01
    assert reloaded["ai"]["preference"]["provider"] == "builtin"


def test_automatic_local_model_leaves_room_for_the_rest_of_the_computer() -> None:
    rows = [{"name": n, "size_gb": g} for n, g in (("9b", 6.1), ("4b", 3.2), ("2b", 2.6))]
    assert [m["name"] for m in rank_local_models(rows, 16)] == ["4b", "2b", "9b"]
    assert rank_local_models(rows, 64)[0]["name"] == "9b"
    assert rank_local_models(rows, 4)[0]["name"] == "2b", "nothing fits, so take the smallest"


def test_only_one_process_may_trade_a_data_directory(tmp_path: Path) -> None:
    first, second = DeskLock(tmp_path), DeskLock(tmp_path)
    assert first.acquire() is True
    assert second.acquire() is False
    first.release()
    assert second.acquire() is True
    second.release()


@pytest.mark.parametrize("path", ["research/runs/nope", "spaces/nope", "jobs/nope", "copilot/nope"])
def test_missing_things_are_404(tmp_path: Path, path: str) -> None:
    assert client_for(tmp_path).get(f"/api/v1/{path}").status_code == 404
