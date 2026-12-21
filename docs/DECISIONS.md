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

## 2026-12-20 — Phase 1 live Alpaca pull vs credentials
- **Problem:** No `ALPACA_API_KEY`/`ALPACA_SECRET_KEY` are present in this environment, so pulling 10y daily / 2y 1m equity data from Alpaca cannot run unauthenticated here.
- **Fix:** Implemented `AlpacaDataSource` (`alpaca-py`, `Adjustment.RAW`), `CcxtDataSource` (public, no key needed), `PolygonDataSource`, `news.py`, `SecEdgarSource`, and `FredDataSource` with comprehensive mock-transport/fake-client tests and a Hypothesis property test proving `known_time <= as_of`. Live pull acceptance remains documented as pending user credentials (and `ccxt` public connectivity tested where available).

## 2026-12-20 — Conservative `known_time` defaults for bars, filings, and FRED
- **Problem:** Market bars, SEC filings without `acceptanceDateTime`, and FRED observations only carry open/date timestamps; setting `known_time = event_time` introduces intra-bar / intra-day look-ahead.
- **Fix:** Bars set `known_time = event_time + timeframe.duration` (and `ccxt` drops unclosed trailing candles). Filings without `acceptanceDateTime` and FRED observations set `known_time` to `23:59:59Z` of their filing/vintage date (`max(obs_date, realtime_start)`).

## 2026-12-20 — Stacked PRs (`phase-1-data-layer` off `phase-0-scaffolding`)
- **Problem:** PR #1 (`initial-plan`) and PR #2 (`phase-0-scaffolding`) are open and unmerged.
- **Fix:** Branched `phase-1-data-layer` from `phase-0-scaffolding` without force-merging earlier PRs.

## 2026-12-20 — `.gitignore` `data/` masked `core/helix/data/`
- **Problem:** The original unanchored `data/` pattern in `.gitignore` matched the Python package `core/helix/data/`, preventing it from being tracked in git.
- **Fix:** Anchored it to `/data/` (and keep `core/data/` ignored if created) so only runtime Parquet/DuckDB directories are ignored.

## 2026-12-20 — Phase 2 cross-check without adding `vectorbt` dependency
- **Problem:** `PLAN.md` Section 1 notes `vectorbt` uses Apache-2.0 + Commons Clause (research only), and `AGENTS.md` limits copied/bundled code strictly to MIT, Apache-2.0, or BSD.
- **Fix:** Verified SMA(5, 20) crossover and buy-and-hold against independent hand-calculation reference loops in `core/tests/test_backtest_engine.py` (< 0.1% and < 0.05% error) without adding `vectorbt` to `core/pyproject.toml`.

## 2026-12-20 — Phase 4 TreeSHAP via LightGBM native `pred_contrib=True`
- **Problem:** The standalone `shap` package pulls heavy transitive dependencies (e.g., `numba`/`llvmlite`) that frequently lag behind new Python minor releases.
- **Fix:** Used LightGBM's built-in exact TreeSHAP engine (`booster.predict(features, pred_contrib=True)`) directly inside `helix/ml/meta_model.py`, keeping dependencies minimal and exact.

## 2026-12-20 — Phase 5 LLM adapters over `httpx` REST endpoints
- **Problem:** Bundling four vendor SDKs (`anthropic`, `openai`, `google-genai`, `ollama`) adds substantial version churn and transitive dependencies.
- **Fix:** Implemented thin, strictly typed `httpx` REST adapters behind the single `LLMProvider` protocol in `helix/ai/providers/adapters.py`, using current verified API model IDs (`claude-sonnet-5-5`, `gpt-6.2-sol`, `gemini-4-hydrogen`, Ollama `llama3.2`) and clean `httpx.MockTransport` unit tests.

## 2026-12-20 — Phase 7 5-day unattended Alpaca paper soak
- **Problem:** Running 5 consecutive trading days unattended on Alpaca paper requires real Alpaca paper keys and 5 calendar trading days of wall-clock uptime.
- **Fix:** Built and deterministically verified `PaperSimBroker`, `AlpacaBroker` (paper default), `CcxtBroker` (sandbox default), 3-gate live lock, persisted idempotent `OrderManager` restart recovery (zero duplicates), minute-cadence `reconcile_positions` (halt + alert on drift), and `TradingLoop`. The live 5-day Alpaca paper soak remains documented as pending user credentials and elapsed trading days.

## 2026-12-20 — Phase 8 chart renderer (`lightweight-charts` v5 Apache-2.0)
- **Problem:** LuxAlgo Vela's Pine addon is AGPL-3.0 (explicitly forbidden) and `PLAN.md` Section 1 designates `tradingview/lightweight-charts` (Apache-2.0 with attribution link) as the approved fallback canvas renderer.
- **Fix:** Integrated `lightweight-charts@^5.4.0` directly on `/chart` with candlestick, volume histogram, SMA 20, AI sentiment pane, entry/exit markers, 100k-bar stress selector, WebSocket status, required TradingView attribution link, and entry in `THIRD_PARTY_NOTICES.md`.

## 2026-12-20 — Phase 8 Playwright / Lighthouse headless browser execution
- **Problem:** Installing full Playwright Chromium binaries inside CI slows every PR and isn't pre-installed locally.
- **Fix:** Added `web/playwright.config.ts` and `web/tests/dashboard.spec.ts` covering all 7 routes and the kill-switch modal; live Chromium E2E and Lighthouse ≥ 90 audits remain documented as ready to execute against a running stack.

## 2026-12-21 — Terminal UI Redesign (TradingView / Vela Dark Palette, zero glow)
- **Problem:** The initial Phase 8 dashboard used generic `#09090b`/`#0f0f12` zinc cards with glowing emerald/rose/amber/purple badges, a wide `w-52` sidebar, and a boxed 460px chart page.
- **Fix:** Replaced the entire dashboard shell and all 7 routes with the flat TradingView/Vela dark palette (`#131722` canvas, `#161A25` panels, `#1E222D` elevated surfaces, `#2A2E39` 1px hairlines, `#2962FF` single cobalt accent, `#089981`/`#F23645` semantic market colors), `Inter` + `JetBrains Mono` typography (`tabular-nums`), a compact collapsible `48px` icon rail, `40px` utility bar with instant `⌘K` symbol/command palette, full-bleed `/chart` terminal workbench (left drawing/tool strip, OHLCV crosshair legend, EMA/SMA/BB/VWAP/RSI/Sentiment overlays, horizontal price levels, bottom Strategy Tester/Audit/Levels drawer, right Watchlist/AI Analyst/Signals dock), interactive `lightweight-charts` equity vs benchmark & drawdown reports, monthly return heatmap, interactive Phase 9 Promotion Gate evaluator, and editable Risk Limits form with `confirm_loosen` guard.
- **API enrichments:** Added `timeframe` query parameter to `GET /api/v1/bars`, added `GET /api/v1/watchlist` computing metrics/sparklines from the same deterministic demo bars plotted on `/chart`, and enriched `run_demo_backtest` with `benchmark_curve`, `drawdown_curve`, `monthly_returns`, and `trades` derived strictly from the Phase 2 `BacktestEngine`. All demo feeds remain visibly marked `DEMO`.
- **License note:** Continued using `tradingview/lightweight-charts` (Apache-2.0, with required attribution link); LuxAlgo Vela's AGPL-3.0 Pine addon remains excluded.

## 2026-12-21 — Quant Spaces (Isolated Paper-Only Sleeves with Auto-Cooldown & Post-Mortems)
- **Problem:** User asked for multiple independent funded "spaces/accounts" where the bot allocates capital, liquidates and re-enters continuously, notifies on losses/depletion, and pauses to analyze what went wrong — without compromising `AGENTS.md` hard rules.
- **Fix:** Added `core/helix/spaces/manager.py` (`SpaceManager`), `/api/v1/spaces*` REST endpoints, `core/tests/test_spaces.py`, and `/spaces` dashboard route. Spaces are hard-locked to `mode="paper"` with unlevered cash limits (`<= 1x`), deterministic signals (never an LLM placing orders directly), persisted JSON state (`helix_data_dir/spaces.json`), automatic flatten-to-cash circuit breakers (`max_loss_streak`, `max_drawdown_pct`, `min_equity_floor`), `AlertDispatcher` + `AuditLog` notifications, and structured deterministic post-mortem diagnostics (`analyst_mode="deterministic_rules"`). No guaranteed returns are claimed, and live capital stays gated behind Phase 9.

## 2026-12-21 — Free Feeds, API Firewall, Zero-Custody Funding, Quant Playbook & Installable App
- **Zero-key real market data:** Added `core/helix/data/sources/free_market.py` pulling live public OHLCV bars from Kraken (`BTC/USD`, `ETH/USD`, `SOL/USD`) and Yahoo Finance (`SPY`, `QQQ`, `AAPL`, etc.), plus live Fear & Greed (Alternative.me) and ECB FX rates (Frankfurter), cached in memory with graceful fallback to `demo` when offline or rate-limited. All responses label exact `source` (`kraken_public`, `yahoo_public`, or `demo`).
- **Funding (zero-custody):** Helix never collects card/bank credentials or holds customer deposits. Users deposit directly at regulated brokers and supply **trade-only** API keys with withdrawals disabled; virtual top-up/withdrawal inside paper Quant Spaces uses `POST /api/v1/spaces/{id}/transfer`. Live orders remain locked behind Phase 7/9.
- **Security & firewalls:** Added `SecurityFirewallMiddleware` (`core/helix/api/security.py`) with CIDR IP allowlist (`HELIX_ALLOWED_IPS`), sliding-window rate limiting (`10/min` login, `240/min` API), `2 MB` body cap, strict security headers, and optional strict bearer-session enforcement (`HELIX_REQUIRE_AUTH=true`), plus `deploy/firewall-ufw.sh`, `deploy/fail2ban-helix.conf`, hardened `deploy/Caddyfile`, and `docs/SECURITY.md`.
- **Quant Playbook (honest framing):** Added `core/helix/ai/quant_playbook.py` (6 institutional research chapters covering microstructure, multiple testing/DSR/PBO, Fractional Kelly/vol targeting, alpha families, red-team checks, and post-mortems) injected into `ResearchAssistant`/`TradeExplainer` prompts alongside an inline AI provider/model selector on `/ai`. No prompt guarantees trading profits, and LLMs never place orders.
- **Downloadable app:** Added PWA service worker (`web/public/sw.js`), one-click Chromium install prompt (`InstallAppButton`), and cross-platform standalone app launchers (`desktop/launch-macos.command`, `launch-windows.bat`, `launch-linux.sh`).

## 2026-12-21 — Multi-Model AI Ensemble Router, Local Model Discovery & Subscription CLIs
- **Multi-model combining:** Added `core/helix/ai/ensemble_router.py` supporting `single`, `cascade` (fast/free primary → deep secondary on short/uncertain/failed replies), `blend` (primary draft → secondary red-team critic checking overfitting, costs, and Kelly sizing), and `vote` (parallel responses with lexical agreement score), plus full per-step latency/token trace. Supports any custom model ID (never hardcoding nonexistent fictional model names).
- **Local models:** Added `OpenAICompatibleProvider` (LM Studio, vLLM, llama.cpp, OpenRouter) and read-only `discover_local_models()` probing Ollama `/api/tags` and optional `LOCAL_LLM_BASE_URL/models` (`1.5s` timeout). Local Ollama models work out of the box at `$0/token`.
- **Subscriptions honesty & security:** Consumer chat subscriptions (Claude Pro/Max, ChatGPT Plus/Pro, Gemini Advanced) do not expose reusable headless API keys for third-party web apps, and Helix never scrapes browser cookies or reads CLI token/keychain files. `detect_cli_subscriptions()` reports binary presence only (`claude`, `codex`, `gemini`, `ollama`) alongside official docs links; 24/7 headless VPS deployments use developer API keys or free local Ollama.
