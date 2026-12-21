# Helix Quant

A self-hosted AI quant trading system: honest backtesting, paper and live trading, a bring-your-own-key AI layer
(Claude, GPT, Gemini, Ollama), a deterministic risk engine, and a dark terminal dashboard with live charts.

> **Status: Phases 0–9 implemented** (see [`docs/PROGRESS.md`](docs/PROGRESS.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md)).
> Live broker pulls, unattended paper trading soaks, VPS deployment, and Lighthouse/Chromium audits require
> user API keys, a VPS, and elapsed trading days.

## What it does
- **Point-in-time data (`helix/data/`):** DuckDB + Parquet store enforcing `known_time <= as_of` (Hypothesis property-tested), dynamic split/dividend adjustment without overwriting raw prices, quality checks, survivorship-aware universes, and adapters for Alpaca, ccxt, Polygon, News, SEC EDGAR, and FRED.
- **Honest backtesting (`helix/backtest/`):** event-driven NumPy `(T, S)` engine, next-bar fills, strict trade-through limits, volume participation cap, realistic costs/slippage/borrow/funding, cash/margin/PDT accounting, look-ahead canary, and JSON/HTML reports (**100% branch coverage on `fills.py`**).
- **Anti-overfitting validation (`helix/validation/`):** locked 20% single-use holdout, automatic trial registry, Deflated Sharpe Ratio, CSCV Probability of Backtest Overfitting, purged + embargoed K-fold & CPCV, walk-forward OOS curves, Monte Carlo bootstraps, ±20% perturbation checks, and regime breakdowns.
- **Strategies & ML (`helix/strategies/`, `helix/ml/`):** 8 strategy modules (time-series momentum, cross-sectional 12-1 momentum, mean reversion RSI(2)/Bollinger, pairs/Kalman stat-arb, vol overlay, crypto carry/basis/momentum, LightGBM triple-barrier meta-model with purged CV & native TreeSHAP, GMM regime model) plus a capped ensemble. See honest synthetic walk-forward metrics in [`docs/STRATEGIES.md`](docs/STRATEGIES.md).
- **AI analysts (`helix/ai/`):** thin REST adapters for Anthropic, OpenAI, Google Gemini, and Ollama, per-role hot-swapping, daily USD budget cap, content-hash caching, prompt-injection hardening, training-cutoff contamination flags, and append-only audit logging. **LLMs never place orders.**
- **Portfolio & deterministic risk (`helix/portfolio/`, `helix/risk/`):** vol targeting, risk parity, fractional Kelly cap (`≤ 0.25`), exposure caps, rebalance bands, 12-rule deterministic pre-trade engine (**100% branch coverage + Hypothesis fuzzing**), and persistent kill switch (`helix kill`, dashboard modal, API).
- **Execution & live loop (`helix/execution/`, `helix/live/`):** `PaperSimBroker`, `AlpacaBroker` (paper default), `CcxtBroker` (sandbox default), idempotent persisted order manager, position-drift reconciliation, Telegram/webhook alerts, 3-gate live lock, and Phase 9 promotion gate (10% initial live ramp).
- **Dashboard (`web/`):** Next.js 15 dark terminal across 7 routes (`/`, `/chart`, `/backtests`, `/strategies`, `/ai`, `/orders`, `/settings`), interactive `lightweight-charts` v5 chart (Apache-2.0, TradingView attribution, 100k-bar selector), WebSocket status, Fernet-encrypted settings store, Argon2id + optional TOTP auth, PWA manifest, and `helix open`.
- **Deploy (`deploy/`, `docs/RUNBOOK.md`):** Docker Compose + Caddy HTTPS, Fly.io config, daily Postgres backup/restore scripts, and GitHub Codespaces devcontainer.

## Quick start

```bash
cp .env.example .env   # optional for exploration; missing keys disable integrations cleanly
docker compose up --build
```

- Dashboard: `http://localhost:3000` (or `helix open`)
- API + docs: `http://localhost:8000` (`GET /health`, `GET /docs`)
- Local dev: `cd core && uv sync && uv run pytest` · `cd web && npm ci && npm run dev`
- Production VPS, Fly.io, backups, and going-live checklist: [`docs/RUNBOOK.md`](docs/RUNBOOK.md)

## Be real about this
No software can promise profits. Most strategies that look amazing in backtests are overfit and lose money live.
This project is built to catch that before it costs you money: it forces at least 30 days of paper trading and a
statistical promotion gate before any real money is used, and live trading starts at 10% size. Use trade-only API
keys (no withdrawal permission). This is not financial advice.

## API keys
- LLMs need **API keys** from the provider's developer console. A Claude Pro, ChatGPT Plus or Gemini app
  subscription doesn't include API access. Ollama is free and needs no key.
- Free tier to start: Alpaca paper account, FRED, SEC EDGAR, exchange testnets.
