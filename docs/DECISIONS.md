# Design & Deviation Decisions

## 2026-12-20 — Branch base for Phase 0
- **Problem:** `main` only contains the initial commit; `PLAN.md`, `AGENTS.md`, `.env.example`, and `README.md` live on branch `initial-plan` (open PR #1).
- **Fix:** Branched `phase-0-scaffolding` from `initial-plan` so Phase 0 builds directly on the plan and rules without rewriting or prematurely merging PR #1.

## 2026-12-20 — `DATABASE_URL` default in `core/helix/config.py`
- **Problem:** `.env.example` sets `DATABASE_URL=postgresql://helix:helix@postgres:5432/helix`, which only resolves inside Docker Compose.
- **Fix:** `Settings.database_url` defaults to `sqlite:///./data/helix.db` when unset in local dev, matching `PLAN.md` Section 2 ("Postgres (SQLite in dev)"). `docker-compose.yml` explicitly supplies `postgresql://helix:helix@postgres:5432/helix` when `DATABASE_URL` is unset.

## 2026-12-20 — Local `docker` and `gitleaks` availability
- **Problem:** Neither Docker nor `gitleaks` is installed on the local development machine, so `docker compose up` and local secret scanning cannot execute directly here.
- **Fix:** Added a `docker` smoke-test job (validate config, `docker compose up -d --build --wait`, curl `/health` and `/`, tear down) and a `security` (`gitleaks/gitleaks-action@v2`) job in `.github/workflows/ci.yml` so GitHub Actions verifies both on every push/PR.

## 2026-12-20 — Worker liveness heartbeat path
- **Problem:** Ruff rule `S108` flags hardcoded `/tmp` paths, and the worker container should not fail healthchecks if `./data` is mounted read-only.
- **Fix:** `helix.worker.default_heartbeat_path()` uses `Path(tempfile.gettempdir()) / "helix_worker.heartbeat"` and the Docker Compose healthcheck uses `tempfile.gettempdir()` as well.

## 2026-12-20 — `core/Dockerfile` `uv` version pinning
- **Problem:** Local `uv` is `0.12.4`; pinning an older `uv` binary inside `core/Dockerfile` could fail to read newer `uv.lock` revisions.
- **Fix:** `core/Dockerfile` installs `uv==0.12.4` via `pip` and runs `uv sync --no-dev --frozen` against the committed `core/uv.lock`.
