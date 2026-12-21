# Helix Quant Build Progress

- **Current phase:** Phase 1 — Data layer
- **Branch:** `phase-1-data-layer` (stacked on `phase-0-scaffolding` PR #2)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
  - Exact repo layout, `core/` FastAPI/worker/CLI/config, `web/` Next.js 15 dark shell (7 routes), Docker Compose, devcontainer, CI (`core`, `web`, `security`/gitleaks, `docker`), Dependabot, baseline docs.
- **Phase 1 — Data layer**
  - `helix/domain/types.py`: immutable Pydantic models (`Bar`, `CorporateAction`, `OrderBookSnapshot`, `NewsItem`, `FilingRecord`, `MacroObservation`, `UniverseMember`, `Timeframe`, `AssetClass`, UTC enforcement, SHA-256 content hashes).
  - `helix/data/store.py`: DuckDB + Parquet point-in-time store with atomic writes, mandatory timezone-aware `as_of` filtering (`known_time <= as_of`), revision preservation, and dynamic point-in-time corporate-action adjustment (raw prices never overwritten).
  - `helix/data/quality.py`: checks for missing columns, nulls, duplicates, bad OHLC envelopes/non-finite prices, negative volume, gaps, flatlines, robust MAD outlier jumps (with corporate-action `handled` attribution), and stale feeds.
  - `helix/data/universe.py`: point-in-time universe storage plus built-in `us_core_20` and `crypto_liquid_major` definitions with explicit survivorship-bias disclosures.
  - `helix/data/sources/`: `alpaca.py` (`alpaca-py`, raw adjustment, stocks + crypto), `ccxt_src.py` (`ccxt`, public OHLCV pagination dropping still-open candles + order book snapshots), `polygon.py`, `news.py` (Alpaca, Finnhub, Polygon), `sec_edgar.py` (User-Agent enforcement, rate limiter, CIK lookup, acceptance timestamps), `fred.py` (ALFRED vintage `known_time`).
  - `helix/cli.py`: `helix data pull`, `helix data quality`, `helix data status`, `helix data seed-universe`.
  - Tests: Hypothesis PIT property test across bars/news/macro, corporate-action adjustment tests, quality-check suite, mock-transport adapter tests, and CLI tests.

## Next
- **Phase 2 — Backtesting engine** (`phase-2-backtest-engine`): order types, next-bar fill models, cost/slippage models, cash/margin accounting, metrics, reports, look-ahead canary, and vectorbt/hand-calc cross-checks.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull requires `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` (not configured in this environment); public crypto pulls work via `ccxt` where outbound exchange access is allowed.
- Built-in universes (`us_core_20`, `crypto_liquid_major`) are explicitly marked `survivorship_bias_free=False`.
