"""What the phone page shows: real recorded state, cut down to what fits a phone."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from helix.data.market_hours import us_session

if TYPE_CHECKING:
    from helix.api.services import Services

POINTS = 300
TEST_CAPITAL = 1000.0  # what trials/forward.py gives every space
SILENT = timedelta(minutes=10)  # a live test looks at prices every minute
_TAIL = 64 * 1024


def thin(points: list[Any], most: int = POINTS) -> list[Any]:
    """Evenly spaced points, always with the first and the last."""
    if len(points) <= most:
        return points
    step = (len(points) - 1) / (most - 1)
    return [points[round(i * step)] for i in range(most)]


def snapshot(svc: Services) -> dict[str, Any]:
    now = datetime.now(tz=UTC)
    book, halt = svc.desk.summary(), svc.kill_switch.state()
    is_open, changes_at = us_session(now)
    spaces = svc.desk.list_spaces()
    today = now.date().isoformat()
    rows = [
        {
            "name": s.name,
            "state": s.status,
            "real": s.venue == "broker_live",
            "value": s.value(),
            "day": s.value() / s.day_start - 1 if s.day == today and s.day_start else 0.0,
            "total": s.value() / s.capital - 1,
        }
        for s in spaces
        if s.mission_id is None
    ] + [
        {
            "name": m.name,
            "state": "running" if m.status == "alive" else str(m.status),
            "real": False,
            "value": m.value,
            "day": m.value / m.day_start - 1 if m.day == today and m.day_start else 0.0,
            "total": m.value / m.capital - 1,
        }
        for m in svc.missions.list_missions()
    ]
    trades = sorted(
        (
            {
                "at": f.filled_at.isoformat(),
                "space": s.name,
                "side": f.side,
                "symbol": f.symbol,
                "value": f.quantity * f.price,
            }
            for s in spaces
            for f in s.fills
        ),
        key=lambda t: str(t["at"]),
        reverse=True,
    )
    folders = [p.strip() for p in svc.settings.helix_live_tests.split(",") if p.strip()]
    return {
        "at": now.isoformat(),
        "looked": svc.desk.last_tick.isoformat() if svc.desk.last_tick else None,
        "halted": halt.reason or "Stopped" if halt.halted else "",
        "market": {"open": is_open, "changes_at": changes_at.astimezone(UTC).isoformat()},
        "value": book["equity"],
        "day": book["day_pnl"],
        "curve": [[p["at"], p["equity"], p["benchmark"]] for p in thin(book["curve"])],
        "spaces": sorted(rows, key=lambda r: -float(r["value"])),
        "trades": trades[:12],
        "tests": [t for f in folders if (t := read_test(Path(f).expanduser(), now))],
    }


def read_test(home: Path, now: datetime) -> dict[str, Any] | None:
    """The newest figures of one live paper test, from the files it writes. None if it has none."""
    try:
        with (home / "data" / "snapshots.jsonl").open("rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - _TAIL))
            lines = f.read().decode("utf-8", "replace").splitlines()[1 if size > _TAIL else 0 :]
    except OSError:
        return None
    latest: dict[str, dict[str, Any]] = {}
    for line in lines:
        try:
            row = json.loads(line)
            latest[str(row["space"])] = {"value": float(row["value"]), "at": str(row["at"])}
        except (ValueError, KeyError, TypeError):
            continue  # half a line, written as the computer went down
    if not latest:
        return None
    try:
        beat = datetime.fromisoformat((home / "data" / "heartbeat").read_text().strip())
    except (OSError, ValueError):
        beat = datetime.fromisoformat(max(r["at"] for r in latest.values()))
    rows = [
        {"name": name, "total": row["value"] / TEST_CAPITAL - 1, "holds": name.startswith("hold-")}
        for name, row in latest.items()
    ]
    return {
        "name": home.name.removeprefix("skaith-forward-trial").strip("-") or "first test",
        "running": now - beat < SILENT,
        "seen": beat.isoformat(),
        "rows": sorted(rows, key=lambda r: -float(str(r["total"]))),
    }
