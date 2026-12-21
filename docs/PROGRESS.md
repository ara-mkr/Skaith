# Helix Quant Build Progress

- **Current phase:** Phase 7 — Execution and live loop
- **Branch:** `phase-7-execution-live` (stacked on `phase-6-portfolio-risk` PR #8)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting** (PR #5 — all 4 CI checks green)
- **Phase 4 — Strategy library and ML** (PR #6 — all 4 CI checks green)
- **Phase 5 — AI layer** (PR #7 — all 4 CI checks green)
- **Phase 6 — Portfolio and risk engine** (PR #8 — all 4 CI checks green; 100% branch coverage on `helix/risk/`)
- **Phase 7 — Execution and live loop**
  - `helix/execution/live_gate.py`: 3-gate live lock (`HELIX_MODE=live` + promotion gate passed + exact phrase `"I UNDERSTAND THIS USES REAL MONEY"`).
  - `helix/execution/brokers.py`: `Broker` protocol, `PaperSimBroker`, `AlpacaBroker` (paper default), `CcxtBroker` (sandbox default).
  - `helix/execution/order_manager.py`: idempotent deterministic `client_order_id`, exponential backoff retries, persisted lifecycle state machine surviving restarts with zero duplicate orders.
  - `helix/execution/reconciliation.py` & `alerts.py`: position-drift reconciliation halting & alerting on mismatch; Telegram/webhook/sink dispatcher.
  - `helix/live/loop.py`: `TradingLoop` tying reconciliation, risk engine, and order manager together.
  - Tests: `core/tests/test_execution_live.py`.

## Next
- **Phase 8 — Dashboard** (`phase-8-dashboard`): polished dark terminal UI across all 7 routes, lightweight-charts/canvas interactive candlestick chart with overlays (Apache-2.0, TradingView attribution or Vela), PWA manifest, `helix open`, single-user argon2 + optional TOTP auth, Playwright E2E tests.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull and 5-day unattended Alpaca paper soak require user Alpaca keys (and elapsed trading days).
