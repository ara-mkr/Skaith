# Architecture

Helix Quant is built so that **backtesting and live trading execute the exact same feature, strategy, portfolio, and risk code**. Only the clock (`Context.now`) and execution adapter change between simulation, paper, and live execution.

## Current state (Phase 0)

- **`core/` (`helix` Python package):**
  - `helix/config.py` — `pydantic-settings` configuration with `SecretStr` masking and clean feature-flag disabling when optional keys are omitted.
  - `helix/api/main.py` — FastAPI app exposing `GET /` and `GET /health` (non-secret status, mode, DB connectivity check, integration flags).
  - `helix/worker.py` — APScheduler blocking worker process emitting periodic liveness heartbeats.
  - `helix/cli.py` — `helix` CLI (`version`, `status`).
  - Reserved package layout matching `PLAN.md` Section 3 (`domain`, `data`, `features`, `labels`, `strategies`, `ml`, `ai`, `portfolio`, `risk`, `backtest`, `validation`, `execution`, `live`, `audit`).
- **`web/` (Next.js 15 App Router):**
  - Standalone dark dashboard shell with routes `/`, `/chart`, `/backtests`, `/strategies`, `/ai`, `/orders`, and `/settings`.
  - Live `ApiHealthPanel` polling `${NEXT_PUBLIC_API_URL}/health`.
- **Infrastructure:**
  - `docker-compose.yml` runs `postgres`, `api`, `worker`, and `web`, bound to `127.0.0.1` by default.
  - `.devcontainer/devcontainer.json` provides a turnkey GitHub Codespaces environment.

## Target pipeline (Phases 1–9)

```
Data sources (Alpaca, ccxt, Polygon, News, SEC EDGAR, FRED)
  -> Quality checks -> DuckDB/Parquet (event_time + known_time)
  -> Feature pipeline (shared backtest & live)
  -> Rule strategies | ML meta-model | AI analyst agents | Regime model
  -> Signal combiner / ensemble -> Portfolio construction
  -> Deterministic risk engine (no AI) -> Execution adapter (paper_sim | alpaca | ccxt)
  -> Fills -> Ledger -> Reconciliation -> Append-only audit log
  -> FastAPI + WebSocket -> Next.js dashboard (Vela charts)
```
