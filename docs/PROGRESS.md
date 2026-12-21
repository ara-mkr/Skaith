# Helix Quant Build Progress

- **Current phase:** Phase 6 — Portfolio and risk engine
- **Branch:** `phase-6-portfolio-risk` (stacked on `phase-5-ai-layer` PR #7)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting** (PR #5 — all 4 CI checks green)
- **Phase 4 — Strategy library and ML** (PR #6 — all 4 CI checks green)
- **Phase 5 — AI layer** (PR #7 — all 4 CI checks green)
- **Phase 6 — Portfolio and risk engine**
  - `helix/portfolio/construction.py`: vol targeting, inverse-vol risk parity, fractional Kelly cap (<= 0.25), asset/sector caps, rebalance bands.
  - `helix/risk/`: deterministic `RiskLimits`, `RiskEngine` (all 12 invariants), persistent `KillSwitch` requiring exact `"RESET"` confirmation.
  - Wired `helix kill` / `helix kill-reset` into CLI and `/api/v1/risk/{status,kill,reset}` into FastAPI.
  - Tests: Hypothesis fuzzing proves random order streams never breach limits; CLI + API kill-switch end-to-end tests; **100% statement and branch coverage on `helix/risk/`**.
  - Updated `docs/RISK.md`.

## Next
- **Phase 7 — Execution and live loop** (`phase-7-execution-live`): `Broker` protocol, `PaperSimBroker`, `AlpacaBroker` (paper default), `CcxtBroker` (sandbox default), idempotent order manager + persisted state machine, minute reconciliation, scheduler live loop, alerts, and 3-gate live mode lock.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull remains pending user `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`.
