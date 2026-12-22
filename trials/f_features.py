"""Phase F: use the real server as a person would, over HTTP, with bad input and crashes.

Own port, own data folder, simulated money. Coins trade day and night, so orders really fill.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

from trials.log import record, save

PORT = int(os.environ.get("TRIAL_PORT", "8317"))
URL = f"http://127.0.0.1:{PORT}"
OUT: list[dict[str, Any]] = []
COIN = {
    "name": "Hold bitcoin", "universe": ["BTC/USD"], "benchmark": "BTC/USD",
    "signal": {"kind": "allocation"},
}  # fmt: skip


def check(area: str, what: str, ok: bool, seen: Any = "") -> None:
    OUT.append({"area": area, "what": what, "ok": bool(ok), "seen": str(seen)[:300]})
    record("F", f"{area}: {what}", "pass" if ok else "fail", seen=str(seen)[:200])
    print(
        "ok  " if ok else "FAIL", area, "|", what, "" if ok else f"| {str(seen)[:260]}", flush=True
    )


class App:
    def __init__(self, folder: Path, **env: str) -> None:
        self.folder, self.env = folder, env
        self.start()

    def start(self) -> None:
        env = {
            **os.environ, "HELIX_DATA_DIR": str(self.folder), "HELIX_MODE": "paper",
            "HELIX_ENABLE_FREE_FEEDS": "true", "DATABASE_URL": "sqlite:///:memory:", **self.env,
        }  # fmt: skip
        self.log = (self.folder.parent / f"{self.folder.name}.log").open("a")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "helix.api.main:app", "--port", str(PORT),
             "--host", "127.0.0.1"], env=env, stdout=self.log, stderr=self.log,
        )  # fmt: skip
        for _ in range(600):  # a busy computer can take minutes
            try:
                if httpx.get(f"{URL}/health", timeout=2).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.5)
        self.crash()
        raise RuntimeError("the server did not start")

    def crash(self) -> None:
        self.proc.send_signal(signal.SIGKILL)
        self.proc.wait()

    def stop(self) -> None:
        self.proc.terminate()
        self.proc.wait(timeout=60)


def call(method: str, path: str, body: Any = None) -> tuple[int, Any]:
    r = httpx.request(method, f"{URL}/api/v1{path}", json=body, timeout=60)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, r.text


def wait(path: str, done: Any, seconds: int = 420) -> Any:
    end = time.time() + seconds
    while time.time() < end:
        code, body = call("GET", path)
        if code == 200 and done(body):
            return body
        time.sleep(2)
    return body


def job(answer: tuple[int, Any], seconds: int = 420) -> Any:
    code, body = answer
    assert code == 202, (code, body)
    return wait(f"/jobs/{body['id']}", lambda j: j["status"] not in {"queued", "running"}, seconds)


def ai_spaces(app: App) -> None:
    a = "AI space"
    good = {"name": "Seed", "capital": 100, "markets": ["crypto"], "style": "bold"}
    for what, change in {
        "refuses $49": {"capital": 49}, "refuses $1,000,001": {"capital": 1_000_001},
        "refuses no market": {"markets": []}, "refuses an unknown market": {"markets": ["moon"]},
        "refuses an unknown style": {"style": "yolo"}, "refuses a 95% floor": {"floor": 0.95},
        "refuses an empty name": {"name": ""}, "refuses text as money": {"capital": "lots"},
        "refuses not-a-number": {"capital": "NaN"},
    }.items():  # fmt: skip
        code, body = call("POST", "/missions", {**good, **change})
        check(a, what, code == 422, (code, body))
    code, m = call("POST", "/missions", {**good, "name": "<script>alert(1)</script>"})
    mid = m["id"]
    check(a, "opens with $100", code == 201 and m["value"] == 100, code)
    check(a, "refuses a second round at once", call("POST", f"/missions/{mid}/think")[0] == 409)
    check(a, "cannot be deleted while running", call("DELETE", f"/missions/{mid}")[0] == 409)
    time.sleep(6)
    app.crash()
    app.start()
    code, m = call("GET", f"/missions/{mid}")
    check(a, "survives a crash while thinking", code == 200 and m["status"] == "alive", m)
    check(a, "money unchanged after the crash", m["value"] == 100 and m["cash"] == 100, m["value"])
    m = wait(f"/missions/{mid}", lambda x: x["cycles"] and not x["live"])
    check(a, "thinks again by itself after a crash", bool(m["cycles"]), m["events"][:3])
    if m["cycles"]:
        c = m["cycles"][0]
        check(a, "every round gives a reason", len(c["decision"]) > 20, c["decision"])
        check(a, "names no model when none took part", c["decided_by"] == "fixed rules", c)
    code, p = call("POST", f"/missions/{mid}/pause")
    check(a, "pauses", code == 200 and p["status"] == "paused")
    check(a, "will not think while paused", call("POST", f"/missions/{mid}/think")[0] == 409)
    code, p = call("POST", f"/missions/{mid}/resume")
    check(a, "resumes", code == 200 and p["status"] == "alive")
    team = {"lead": {"provider": "ollama", "model": "qwen3.5:2b"}, "partner": None}
    code, p = call("PUT", f"/missions/{mid}/team", team)
    check(a, "changes its model", code == 200 and p["team"] == ["qwen3.5:2b"], p.get("team"))
    code, p = call("POST", f"/missions/{mid}/cash-out")
    check(a, "cashes out", code == 200 and p["status"] == "cashed_out")
    time.sleep(3)
    p = wait(f"/missions/{mid}", lambda x: not x["sleeves"], 90)
    check(a, "cash-out leaves only cash", abs(p["cash"] - p["value"]) < 1e-9, p["cash"])
    check(a, "can be deleted after that", call("DELETE", f"/missions/{mid}")[0] == 200)
    check(a, "is gone", call("GET", f"/missions/{mid}")[0] == 404)
    check(a, "unknown space is a clean 404", call("GET", "/missions/ms-nope")[0] == 404)


def research(app: App) -> None:
    a = "Research"
    bad = {**COIN, "universe": ["BTC/USD", "SPY"]}
    check(
        a,
        "refuses mixing coins and stocks",
        call("POST", "/research/runs", {"spec": bad})[0] == 422,
    )
    check(
        a,
        "refuses an unknown strategy",
        call("POST", "/research/runs", {"strategy_id": "x"})[0] == 404,
    )
    done = job(call("POST", "/research/runs", {"spec": {**COIN, "universe": ["ZZZZQQ"],
                                                       "benchmark": "SPY"}}))  # fmt: skip
    check(a, "says when a symbol has no prices", done["status"] == "failed" and done["error"], done)
    done = job(call("POST", "/research/runs", {"strategy_id": "crypto_trend"}))
    run = (done.get("result") or {}).get("run_id")
    code, rep = call("GET", f"/research/runs/{run}")
    check(a, "writes a full report", code == 200 and len(rep["checks"]) >= 12, done)
    check(a, "warns about coins that survived", any("survived" in w for w in rep["warnings"]))
    check(a, "sealed data starts closed", rep["holdout"] is None)
    code, opened = call("POST", f"/research/runs/{run}/holdout")
    check(a, "opens the sealed data once", code == 200 and opened["holdout"], code)
    check(a, "never opens it twice", call("POST", f"/research/runs/{run}/holdout")[0] == 409)
    done = job(call("POST", "/research/runs", {"strategy_id": "crypto_trend"}))
    again = done["result"]["run_id"]
    check(a, "a second report does not reopen it",
          call("POST", f"/research/runs/{again}/holdout")[0] == 409)  # fmt: skip
    code, j = call("POST", "/research/searches", {"universe_id": "crypto", "attempts": 40})
    time.sleep(3)
    call("POST", f"/jobs/{j['id']}/cancel")
    j = wait(f"/jobs/{j['id']}", lambda x: x["status"] not in {"queued", "running"}, 90)
    check(a, "a search can be cancelled", j["status"] == "cancelled", j["status"])
    done = job(call("POST", "/research/searches", {"universe_id": "crypto", "attempts": 8}))
    code, s = call("GET", f"/research/searches/{(done.get('result') or {}).get('search_id')}")
    check(a, "a search reports the overfitting check", code == 200 and s["pbo"] is not None, done)
    if code == 200 and s["winner_run_id"]:
        _, w = call("GET", f"/research/runs/{s['winner_run_id']}")
        check(a, "the winner gets all 13 checks", len(w["checks"]) == 13, len(w["checks"]))


def single_spaces(app: App) -> None:
    a = "Single space"
    done = job(call("POST", "/research/runs", {"spec": COIN}))
    run = done["result"]["run_id"]
    check(
        a,
        "refuses under $100",
        call("POST", "/spaces", {"name": "x", "capital": 50, "run_id": run})[0] == 400,
    )
    code, s = call("POST", "/spaces", {"name": "Coin", "capital": 500, "run_id": run})
    sid = s["id"]
    check(a, "opens from a report", code == 201, s)
    s = wait(f"/spaces/{sid}", lambda x: x["fills"], 200)
    check(a, "buys on live prices", len(s["fills"]) == 1, s["events"][:2])
    cost = 500 - s["equity"] if isinstance(s.get("equity"), float) else None
    check(a, "pays realistic costs", s["fills"][0]["cost"] > 1.0, (s["fills"][0], cost))
    app.crash()
    app.start()
    time.sleep(35)
    _, t = call("GET", f"/spaces/{sid}")
    check(a, "does not buy twice after a crash", len(t["fills"]) == 1, len(t["fills"]))
    code, live = call("GET", f"/spaces/{sid}/live")
    check(a, "live checklist says no", code == 200 and live["ready"] is False)
    failing = [c["id"] for c in live["checks"] if not c["passed"]]
    check(a, "live checklist names what is missing",
          {"sealed", "paper", "stocks", "mode", "passcode", "broker"} <= set(failing),
          failing)  # fmt: skip
    ask = {"capital": 100, "phrase": "I UNDERSTAND THIS USES REAL MONEY", "passcode": "whatever1"}
    check(
        a,
        "real money refused without a passcode",
        call("POST", f"/spaces/{sid}/live", ask)[0] == 403,
    )
    call("PUT", "/settings/passcode", {"new": "trial-pass-1"})
    code, body = call("POST", f"/spaces/{sid}/live", {**ask, "passcode": "trial-pass-1"})
    check(a, "real money refused with passcode and phrase", code == 409, (code, body))
    check(a, "wrong passcode refused", call("POST", f"/spaces/{sid}/live", ask)[0] == 403)
    code, body = call("POST", "/spaces", {"name": "b", "capital": 100, "strategy_id": "trend_200",
                                          "venue": "broker_paper"})  # fmt: skip
    check(a, "broker route refused without keys", code == 400, body)
    code, body = call("POST", "/spaces", {"name": "b", "capital": 100, "strategy_id": "trend_200",
                                          "venue": "broker_live"})  # fmt: skip
    check(a, "live venue cannot be asked for directly", code == 422, code)
    a = "Kill switch"
    code, _ = call("POST", "/risk/kill", {"reason": "trial", "flatten": True})
    s = wait(f"/spaces/{sid}", lambda x: not x["holdings"], 90)
    check(a, "sells everything when asked", not s["holdings"], s["holdings"])
    code, m = call("POST", "/missions", {"name": "k", "capital": 100, "markets": ["crypto"]})
    time.sleep(35)
    _, m = call("GET", f"/missions/{m['id']}")
    check(a, "funds nothing while on", not m["sleeves"], m["sleeves"])
    check(
        a,
        "needs the exact word to reset",
        call("POST", "/risk/reset", {"confirmation": "yes"})[0] >= 400,
    )
    check(a, "resets with it", call("POST", "/risk/reset", {"confirmation": "RESET"})[0] == 200)
    call("POST", f"/spaces/{sid}/pause")
    check(a, "space can be removed after", call("DELETE", f"/spaces/{sid}")[0] == 200)


def settings(app: App) -> None:
    a = "Settings"
    check(
        a, "short passcode refused", call("PUT", "/settings/passcode", {"new": "short"})[0] == 400
    )
    check(a, "passcode set", call("PUT", "/settings/passcode", {"new": "trial-pass-1"})[0] == 200)
    bad = {"new": "other-pass-2", "current": "nope"}
    codes = [call("PUT", "/settings/passcode", bad) for _ in range(6)]
    check(a, "locks after repeated wrong passcodes", "Too many" in str(codes[-1]), codes[-1])
    app.crash()
    app.start()
    check(a, "the lock survives a restart",
          "Too many" in str(call("PUT", "/settings/passcode", bad)[1]))  # fmt: skip
    code, shown = call("GET", "/settings")
    text = json.dumps(shown)
    check(
        a,
        "settings show no secrets",
        code == 200 and "argon2" not in text and "trial-pass" not in text,
    )
    check(a, "mode is paper", '"paper"' in text, text[:200])
    code, over = call("GET", "/overview")
    check(a, "overview loads empty", code == 200 and over["equity"] == 0, code)
    prefs = {"moves": True, "move_step": 0.05, "trades": True, "daily": False}
    code, now = call("PUT", "/settings/notifications", prefs)
    check(a, "notification choices are kept", code == 200 and now == prefs, now)
    check(a, "silly notification step refused",
          call("PUT", "/settings/notifications", {**prefs, "move_step": 9})[0] == 422)  # fmt: skip
    code, wl = call("GET", "/watchlist")
    check("Charts", "watchlist loads", code == 200 and wl, code)
    for tf in ("1m", "1h", "1D", "1W"):
        code, bars = call("GET", f"/bars?symbol=BTC/USD&timeframe={tf}&count=200")
        rows = bars.get("bars") or []
        check("Charts", f"BTC {tf} bars are real", code == 200 and len(rows) > 50
              and "kraken" in json.dumps({k: v for k, v in bars.items() if k != "bars"}),
              {k: v for k, v in bars.items() if k != "bars"})  # fmt: skip
    code, bars = call("GET", "/bars?symbol=ZZZZQQ&timeframe=1D&count=200")
    check(
        "Charts", "an unknown symbol gets no made-up prices", not bars.get("bars"), str(bars)[:200]
    )
    code, _ = call("GET", "/audit")
    check("Activity log", "loads", code == 200, code)


def offline(app: App) -> None:
    a = "No network"
    _code, m = call("POST", "/missions", {"name": "dark", "capital": 100, "markets": ["crypto"]})
    m = wait(f"/missions/{m['id']}", lambda x: x["cycles"], 120)
    check(a, "stays in cash and says why", m["cash"] == 100 and m["cycles"]
          and any("skipped" in n for n in m["cycles"][0]["notes"]), m["events"][:2])  # fmt: skip
    _, bars = call("GET", "/bars?symbol=SPY&timeframe=1D&count=200")
    check(a, "shows no made-up chart", not bars.get("bars"), str(bars)[:200])
    done = job(call("POST", "/research/runs", {"strategy_id": "trend_200"}))
    check(a, "a backtest fails with a clear reason", done["status"] == "failed"
          and "feed" in str(done["error"]).lower(), done["error"])  # fmt: skip


SUITES: dict[str, tuple[Any, dict[str, str]]] = {
    "ai": (ai_spaces, {}), "research": (research, {}), "single": (single_spaces, {}),
    "settings": (settings, {}), "offline": (offline, {"HELIX_ENABLE_FREE_FEEDS": "false"}),
}  # fmt: skip


if __name__ == "__main__":
    name = sys.argv[1]
    suite, env = SUITES[name]
    app = App(Path(tempfile.mkdtemp(prefix="trial-f-")) / name,
              **{"HELIX_ENABLE_LIVE_OLLAMA": "0", "HELIX_ENABLE_PLANS": "0", **env})  # fmt: skip
    try:
        suite(app)
    except Exception as exc:
        check("Harness", f"{name} stopped early", False, repr(exc))
    finally:
        app.stop()
    save(f"f_{name}", OUT)
    print(sum(r["ok"] for r in OUT), "of", len(OUT), "passed")
