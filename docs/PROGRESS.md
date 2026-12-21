# Helix Quant Build Progress

- **Current phase:** Phase 8 — Dashboard
- **Branch:** `phase-8-dashboard` (stacked on `phase-7-execution-live` PR #9)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting** (PR #5 — all 4 CI checks green)
- **Phase 4 — Strategy library and ML** (PR #6 — all 4 CI checks green)
- **Phase 5 — AI layer** (PR #7 — all 4 CI checks green)
- **Phase 6 — Portfolio and risk engine** (PR #8 — all 4 CI checks green; 100% branch coverage on `helix/risk/`)
- **Phase 7 — Execution and live loop** (PR #9 — all 4 CI checks green)
- **Phase 8 — Dashboard**
  - `core/helix/api/auth.py` (Argon2id + optional TOTP + signed HMAC tokens), `secrets_store.py` (Fernet encrypted at rest, booleans only returned), `state.py` (strategy catalog, demo bars up to 100k, backtest runner, risk-loosening detector), expanded `main.py` (REST endpoints for all 7 pages + `/ws/live` WebSocket hub), `helix open` CLI launcher.
  - `web/`: terminal UI across all 7 routes (`/`, `/chart`, `/backtests`, `/strategies`, `/ai`, `/orders`, `/settings`), interactive `TopBar` kill-switch modal wired to `/api/v1/risk/{kill,reset}`, `TradingChart` (`lightweight-charts` v5 Apache-2.0 with TradingView attribution, volume, SMA 20, AI sentiment pane, markers, 100k-bar stress selector, WS indicator), PWA `manifest.ts` + `icon.svg`, and `web/tests/dashboard.spec.ts`.
  - Updated `THIRD_PARTY_NOTICES.md`.

## Next
- **Phase 9 — Promotion gate and deployment** (`phase-9-promotion-deploy`): enforced promotion checklist (OOS Sharpe ≥ 1.0, DSR ≥ 0.95, PBO ≤ 0.3, holdout passed once, MC 95th DD tolerance, ≥ 30 paper trading days, dashboard sign-off, 10% live ramp), Caddy HTTPS Compose config, Fly.io config, Postgres backup + restore script, expanded `docs/RUNBOOK.md`.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull, 5-day unattended Alpaca paper soak, and headless Chromium Playwright/Lighthouse runs are documented in `docs/DECISIONS.md`.
