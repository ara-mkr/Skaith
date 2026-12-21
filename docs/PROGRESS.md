# Helix Quant Build Progress

- **Current phase:** Phase 0 — Scaffolding
- **Branch:** `phase-0-scaffolding` (based on `initial-plan` while PR #1 is open)

## Done
- **Phase 0 — Scaffolding**
  - Exact repo layout from `PLAN.md` Section 3 (`core/helix/*`, `web/*`, `docs/*`).
  - `core/`: `uv` Python 3.12 package (`helix-quant`), `config.py` (`pydantic-settings` with safe defaults, `SecretStr` redaction, non-secret `feature_flags()`), FastAPI app (`GET /`, `GET /health`), APScheduler `worker` with liveness heartbeat, `helix` CLI (`version`, `status`), `Dockerfile`, unit tests.
  - `web/`: Next.js 15 App Router + TypeScript + Tailwind CSS v4 + ESLint dark shell with all 7 routes (`/`, `/chart`, `/backtests`, `/strategies`, `/ai`, `/orders`, `/settings`), typed `lib/api.ts`, live `ApiHealthPanel`, `ChartPlaceholder`, standalone `Dockerfile`.
  - Infra: `docker-compose.yml` (`postgres`, `api`, `worker`, `web` with healthchecks and optional `.env`), `.devcontainer/devcontainer.json`, `.github/workflows/ci.yml` (`core`, `web`, `security` via gitleaks, `docker` compose build + smoke test), `.github/dependabot.yml`.
  - Docs: `README.md`, `docs/PROGRESS.md`, `docs/DECISIONS.md`, `docs/ARCHITECTURE.md`, `docs/BACKTESTING.md`, `docs/RISK.md`, `docs/RUNBOOK.md`.

## Next
- **Phase 1 — Data layer** (`phase-1-data-layer`): domain types, DuckDB/Parquet point-in-time store (`known_time <= as_of`), data quality checks, survivorship-aware universes, source adapters (Alpaca, ccxt, Polygon, News, SEC EDGAR, FRED), and `helix data pull`.

## Known Issues / Notes
- Docker and `gitleaks` are not installed on the current macOS workstation; `docker compose up --build` and `gitleaks` are verified in GitHub Actions CI (`ci.yml`).
- PR #1 (`initial-plan`) has not been merged to `main` yet, so `phase-0-scaffolding` branches off `initial-plan`.
