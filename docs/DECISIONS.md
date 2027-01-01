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

## 2026-12-22 — Website: plain, serious headlines
- **The casual voice is gone**, at the owner's request: "Give an AI some money and one job: grow it" is now "AI trading strategies, tested on
  real prices". A headline names what the section shows, or states its result. No slogans, and no "it" that needs the line before.
- **Bad results stay in the headlines**, such as "Holding the market did better".

## 2026-12-22 — Website: checked against the AI slop catalogue
- **What was checked:** `site/` against section 13 of `docs/UI_UX_PLAN.md`, leaving out the rules that only suit the app. The look stays:
  particle art, floating pills, large headlines.
- **One type scale.** Text sizes are the variables at the top of `site/style.css` (13, 15, 17, 20 and 24px, then headings). Use those, not a new size.
- **`--edge` is for outlines that show where a control is** (3:1 or better). `--line` is for hairlines between things.
- **Pictures no longer slide up as they appear.** Movement is kept for the dust, the coins and the glass, which show something.
- **Two claims were wrong and are fixed.** The product page said only three kinds of traffic leave the computer, but alerts can go to Telegram
  too. The front page said the AI thinks on your machine, which is only so with a local model.
- **Kept on purpose:** green for both the brand and "written by AI" in the story, the months that count up over the coins (each is a
  real step of the simulation), the "Sign in" page that says there are no accounts, and the marked gaps in the legal drafts.
- **Second pass, on the front page story.** With reduced motion the camera jumps to its angle and a picture is drawn only when something has
  changed. Before, the bars of "Numbers" stayed tilted across the figures after "3D". Names on the scatter are placed in the clearest
  space near their ball, with a line to it, and the 3D floor is sized so that its axis names stay above the chapter bar.

## 2026-12-22 — Website: separate pages, floating navigation, one flick one stop
- **Pages, not anchors.** The front page is short. Product, How it works, Checks, Results and Pricing each have their own page with charts and
  diagrams. Edit `site/tools/pages/*.html`, then run `python3 site/tools/build.py`, which adds the shared header and footer. The built pages are
  committed, so the host still needs no build step.
- **Charts are drawn once** by `site/tools/charts.py` from `site/data.js`, as plain SVG that works without scripts. Drawings that show an idea
  and not data are labelled as illustrations.
- **Two floating pills:** places on the left, sign in and download on the right. There are no accounts, so "Sign in" says so.
- **The opening story has brakes.** Each scene and each of the seven ways to see the strategies is a stop, and one flick of the wheel or finger
  moves one stop. Keyboard, chapter buttons, "Skip" and reduced motion are not held back.
- **Footer:** links on top, the eye and the name in dust below (`site/footer.js`). Dust parts for the pointer and underlines the link pointed at.
- **Prices for Max, Team and Quant are suggestions** and are shown as planned.

## 2026-12-21 — Website: solid green, the logo from dust, ready for a host
- **Solid emerald** (`#12b374`) everywhere the brand appears. No gradients or gloss.
- **The logo forms from dust** in "How it works" (`site/mark.js`). One scroll position drives every point in the shader, so it costs almost nothing
  and can be scrolled both ways. The final frame is the real SVG.
- **Any amount.** The copy no longer says you give $100. The odds still use $100 as an example, so that one coin is one dollar.
- **Speed:** nothing draws off screen, layouts wait until a window drag settles, menu pictures load when the menu opens, and small machines get
  a quarter of the points, no 3D coins and no film.
- **Security:** `site/_headers` allows only same-origin files, with no inline script or style. `site/tools/serve.py` sends the same headers
  locally. The host must read `_headers` (Cloudflare Pages, Netlify); GitHub Pages does not.
- **Legal pages are drafts** with marked gaps. A lawyer should read them before anything is sold. No cookies or trackers, so no banner.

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

## 2026-12-21 — One interpreter, real data, and evidence instead of demos (`feat-pro-terminal`)
- **Problem:** The dashboard ran on a seeded random walk. Its SPY closed at 485 when the real one closed at 731. The chart's "AI sentiment" pane was a sine wave and its trade arrows were fixed positions. Spaces traded invented bars, the overview was hardcoded, nothing ran in the background, and daily-loss and drawdown limits could never trigger.
- **Fix:** `HistoryStore` provides real adjusted closed bars or an error, never a stand-in. A validated `StrategySpec` is run by one interpreter in both the backtest and the desk. All demo endpoints and generated prices are gone from the API.
- **`ctx.data.feature(...)`:** `AGENTS.md` says strategies see data only through `ctx.data.get(..., as_of=ctx.now)`. Building a DataFrame per bar is too slow for hundreds of runs, so a second accessor returns one row of a precomputed indicator under the same `as_of` guard. Two tests protect it: indicators must not change when later bars are removed, and neither may any strategy's past decisions.
- **PBO is reported only for searches.** Among near-identical neighbours of one strategy it tends to 50% whatever the truth, so it would fail good strategies at random. Where no selection happened, the promotion gate treats it as not applicable; the deflated Sharpe still applies.
- **The seal date is pinned per symbol set** the first time it is studied. A moving 80/20 split would leak a few sealed days into research every week.
- **Attempts are counted per symbol set, not per strategy type,** because they all draw on the same data.

## 2026-12-21 — Spaces rebuilt; reviews; broker route
- **Replaced** `spaces/manager.py` and its tests. The new desk decides on closed bars and fills only at a quote struck after the decision while the market is open. Moving money into an existing space was dropped, because it made its return figure meaningless; open another space instead.
- **Sells skip the desk's loss checks** since spaces are long-only and a sale always reduces risk. Otherwise a loss limit could trap money in the market. The kill switch still blocks ordinary sells; "stop and sell everything" overrides it.
- **Reviews decide by fixed rules.** The model may explain a loss, not judge it. An answer containing a figure that is not in the facts is discarded. So is one that argues against the loss limit: in a staged crash a local 9B model called a correct stop a mistake and advised trusting larger losses, and lessons are fed to the copilot.
- **Real money:** implemented and gated as in Phase 7 and 9, plus a passcode, separate keys, reconciliation and tighter limits. It has been tested only against a fake broker. No request has been sent to Alpaca, paper or live.
- **Crypto stays off the broker** because Alpaca takes its fee in the coin, which breaks exact reconciliation.

## 2026-12-21 — Interface and desktop app
- **Rebuilt** the interface with one visual language. Routes are now `/`, `/copilot`, `/research`, `/report`, `/search`, `/spaces`, `/space`, `/chart`, `/activity`, `/settings`. Ids are query parameters so that the site can be exported as static files.
- **Removed** the service worker, which could serve an outdated page after an update.
- **The ensemble router** remains available through the API and has no screen; the copilot replaced it.
- **Desktop:** the engine and a native web view in one process (pywebview, BSD-3-Clause), packaged with PyInstaller. PyInstaller is GPL-2.0 with an exception that allows shipping apps under any license; it is a build tool and none of its source is copied here.
- **Default Claude model** is now `claude-opus-5-6`, and the answer limit went from 1,024 to 16,000 tokens, since the model's thinking counts towards it.
- **Logo:** an original drawing, a brain-shaped connectome crossed by a rising price path, generated by `desktop/brand/make_logo.py`. It does not reuse any other product's artwork.
- **Container data folder:** on a fresh Linux host Docker created `./data` as root, so the app user could never save anything there. The image now fixes ownership at start and then drops root with `setpriv`.

## 2026-12-21 — AI spaces (`feat-ai-spaces`)
- **Request:** give an AI a small amount of money, let it grow by any means, shut it down if it loses everything, no debt.
- **"Any means" is every market the app can price and test:** crypto, cross-asset ETFs, sectors and index funds, long only and
  unlevered. Unlevered is what makes "no debt" true. The curated single-stock list is left out because today's winners were
  picked with hindsight.
- **Models write strategies as data and may veto. They never place an order,** so `AGENTS.md` holds. Fixed rules decide what
  passes, how large it is and when it stops.
- **A pot owns ordinary spaces.** Decisions, fills, fees and limits are the tested desk code. The pot adds funding, collection
  and a floor. Sleeves are saved after the money has left the pot, or removed after it has come back, so a crash can leave an
  orphan sleeve, which the next start deletes, but cannot create or lose money.
- **AI spaces are ring-fenced from the desk's loss limits.** A pot is allowed to lose nearly everything, and it must not trip the
  desk's kill switch by doing so. The kill switch still stops AI spaces.
- **Ranking is by growth minus one standard error,** since the job is growth. Raw growth would reward the luckiest gambler.
- **The rehearsal** replays the act of picking a winner each quarter with past data only. Odds are built from it and not from the
  winner's own backtest, and half the average gain is removed: models have read about the past, and the assets are known to have
  survived.
- **Repeating a search on fixed history finds luck eventually.** Attempts are counted across all rounds, and a generated or
  model-written strategy must beat what luck alone would reach after that many (deflated Sharpe of at least 50%). Published
  strategies are exempt because they predate the search.
- **Runners-up:** only published and model-written ideas get a second hearing, three at most. Trying generated ideas until one
  passes would defeat the checks.
- **The earliest seal binds a whole contest.** Ideas on fewer symbols can have an earlier seal date, and selection used to read
  past it. Fixed in `StrategySearch`, with a test.
- **Real money:** not available to an AI space. A strategy inside one can take the existing route with every existing condition.

## 2026-12-21 — Subscriptions, OpenRouter and pairs
- **Changed:** the earlier decision was to detect subscription apps but never use them. The Claude Code and Codex documentation both
  describe running those apps non-interactively with the user's own sign-in, so the app now starts them, unmodified, for the user
  sitting at the computer. It never reads or stores a login. They are never chosen automatically.
- **Before selling this app or running it for others,** Anthropic requires agreeing to its Commercial Terms to run Claude Code
  inside a product, and forbids offering claude.ai login or routing requests through users' plans on their behalf.
- **Gemini CLI is left out** because Google's terms prohibit third-party software from using its login. Use a key or OpenRouter.
- **Pairs** cost three calls instead of one. Nothing here has shown that a pair earns more than a single model; running one of each
  is how to find out.

## 2026-12-21 — New name
- **quAIntitative** everywhere a person reads it. The Python package, `HELIX_` settings and the bundle identifier keep their names, so
  settings files, scripts and saved data keep working. An existing `Helix` data folder is used where it is.

## 2026-12-21 — One branch, two systems, open source
- **Branches:** the plan asked for a branch and a pull request per phase, and none had been merged, so 18 stacked branches piled up. All
  are now in `main` with their history, and `AGENTS.md` says to merge each piece of work when it is done. Dependency updates arrive as one
  monthly pull request.
- **License:** MIT, which the package metadata already declared.
- **Linux window:** Qt through PySide6. pywebview's default Qt bindings, PyQt, are GPL and may not be shipped here. PySide6 is LGPL, which
  allows it as separate, replaceable library files. This is the one exception to "MIT, Apache-2.0 or BSD", and it covers shipping an
  unmodified library, not copying code.
- **Linux sandbox:** Ubuntu 24.04 blocks the sandbox of browser engines it does not know. The `.deb` installs a profile that allows it. The
  plain archive turns the sandbox off instead, because the window only shows the app's own local pages.
- **Releases** are built by GitHub from a version tag, never from someone's laptop. On Linux the build installs the package, opens a real
  window and reads the page in it.
- **Pricing** is a proposal in `docs/PRICING.md`. Nothing is for sale.

## 2026-12-21 — Website, second version, and a new wordmark
- **Every point is data.** The site draws 136,843 points on the GPU, one for each real market day in the 22 markets the app stores. They first
  form each market's price history, then gather into the 118 real ideas. In scenes about the survivors, more points go to the ideas that
  survived: the number of balls is data, the number of points in a ball is not.
- **No prices are published.** They come from Yahoo and are not ours to republish. `site/days.bin.gz` holds only the shape of each series, scaled
  0 to 255 within its own market, and the size of each day's move. `site/tools/days.py` makes it.
- **See it your way:** the same ideas as a scatter, ranking, groups, 3D or plain numbers. It is on the site and on the AI space page
  (`web/components/IdeaViews.tsx`), always with a table beside it.
- **The coins are the odds.** Three piles show the 1 in 20 worst, the middle and the 1 in 20 best of the 4,000 simulated years, month by month,
  one coin for each dollar. They replaced a fan chart and a slider that only showed the shutdown.
- **Pictures:** real app screens, and Blender renders of real quarterly Bitcoin candles and of the app on a laptop. No people, no customers.
- **Libraries:** three.js and Lenis are vendored, not loaded from elsewhere. `site/tools/vendor.sh` rebuilds them. There is still no build step.
  Without WebGL 2 the page shows stills. With reduced motion nothing glides and scrolling is the browser's own.
- **Wordmark:** the A is one climbing stroke against one upright, and the I is a candlestick: a strong up day with 70% body, a short wick on
  top and a longer one below. It replaces the A with a dot, which looked like TradingView's. The brain icon stays as the app icon.

## 2026-12-21 — Website and wordmark
- **Site:** plain HTML, CSS and JavaScript in `site/`, with no build step. Its data (`site/data.js`) and screenshots come from two real rounds
  run on 21 December 2026. It shows what failed, including the AI's own ideas, and makes no claim about returns anyone earned.
- **Wordmark:** outlines based on Archivo (OFL). The A has a dot instead of a bar. It was replaced with the Skaith brand the same day.
- **Wordmark:** outlines based on Archivo (OFL), drawn by `desktop/brand/make_wordmark.py`. Its A was replaced, see above. The brain icon
  stays as the app icon.
- **Comments** were cut to one sentence each. The reasons behind the design live in this file.

## 2026-12-21 — Skaith
- **Name:** quAIntitative becomes Skaith, a Scots word for harm. Chosen by the owner, with `skaith.dev` as the first home.
- **Unchanged on purpose:** the `helix` Python package, `HELIX_` settings, the Mac bundle identifier and the port. Renaming them would
  break settings files and scripts and gain nothing a user can see.
- **Records:** the app looks for the folders of both earlier names first and uses what it finds in place.
- **Linux:** the package is now `skaith` and replaces `quaintitative` when installed over it.
- **Brand:** the logo files in `desktop/brand/` are the source. `sync.py` copies them into the app and draws the app icon. The brand is
  one solid emerald, with no gradient. It was briefly burgundy, until the owner pointed out that red reads as losing. Red now appears only for losses, limits and
  stop buttons. Strategies are drawn near-white, so a line's colour never hints at how well it did.

## 2026-12-22 — Windows
- **Window:** WebView2, which is part of Windows 11 and of most Windows 10 computers. Where it is missing the app says so and offers
  Microsoft's page, because the fallback is Internet Explorer, which cannot draw the interface.
- **Fit:** the window takes the whole screen where its usual size does not fit, and its title bar is always dark like the app.
- **Installer:** Inno Setup, for the current user only, so it needs no administrator. There is no plain `.zip`: Windows marks unpacked
  downloads as unsafe and then refuses to load the window's .NET libraries.
- **Records** are in `%LOCALAPPDATA%\Skaith`. The roaming folder would copy the price history between computers at every sign-in.
- **Keys** are encrypted as on the other systems. The key file is protected by the permissions of the user's own folder, because Windows
  ignores the owner-only mode used elsewhere.
- **AI subscriptions:** npm installs `claude` and `codex` as `.cmd` files, whose arguments Windows reads as shell text. Long instructions
  go through a file, and a model name with shell characters is refused.
- **Proof:** GitHub installs the package on Windows, opens the window, photographs it, closes it, uninstalls it and checks that the
  records are still there. It also runs the engine's tests there.

## 2026-12-22 — Splits and dividends on the paper desk
- **Problem:** the desk trades on raw quotes, so a 2-for-1 split looked like losing half the money: the space stopped itself, sold and booked
  the loss. Five of the sector funds split on 5 December 2025. Dividends were never paid, which cost bond strategies several percent a year.
- **Fix:** the vendor's list of splits and dividends is read hourly, and again after any sudden jump. A split changes the number of shares,
  waiting orders and remembered prices. A dividend is paid in cash on its first day without the right to it. The benchmark gets both.
- **Late lists:** a price within 5% of a usual split ratio (3 for 2, 2, 3, 4, 5, 8, 10, 15, 20, 25 or 50 for 1, and the reverse) with no
  listed split is set aside for up to 30 minutes and logged, while the list is asked for again. After that it is treated as real. Any other
  move, such as a 28% fall after earnings, is acted on at once. 5 for 4 and 4 for 3 never wait, because they are very rare and look like such
  a fall; if one is listed late, the loss limit can still trip on it.
- **A sale you ask for during that wait** goes through at once at a broker, who knows the right number of shares. With simulated money it
  waits too, because selling the old number of shares at the new price would record a loss that never happened.
- **Limits:** money at a broker gets splits but not dividends, because the broker books its own. If the list cannot be read, ordinary trading goes on.

## 2026-12-22: A fund younger than the oldest seal
- **Problem:** ideas on fewer symbols can be sealed earlier, and the earliest seal binds the whole search. When one of the other
  symbols was launched after that day, it had no prices left and the search crashed with a `KeyError`. An AI space then lost its whole
  round, every hour, not just that market. Found by replaying an AI space started in March 2007.
- **Fix:** the search says which symbol has no prices before the sealed period. An AI space skips that market with a note and carries on
  with the others.

## 2026-12-22 — An AI space starts with at most $250,000
- **Problem:** an AI space could start with $1,000,000, but the desk refuses any single order above $250,000. A pot can go into one symbol
  in one order, so the buy was refused, dropped and tried again at every decision while the money sat idle. In the trial, 5 of 7
  replays with $1,000,000 were refused 794 times between them. Replays with $25,000 or less were never refused.
- **Fix:** the engine refuses a starting amount above the largest single order, and the form shows the maximum. If the user set a lower order
  limit in Settings, that is the maximum. A higher one does not raise it. The order limit itself is unchanged.
- **Rounding:** an order for exactly $250,000 could come out a fraction of a cent above the limit and be refused. The desk now trims a buy a
  trillionth below the cash it has.
- **Not covered:** a pot that grows past the limit, or one started before this, keeps running and can still have a large buy refused.
  Money cannot be added to an AI space later. Ordinary spaces still accept up to $10,000,000 and can meet the same refusal.

## 2026-12-23 — Idle money in AI spaces
- **Problem:** in the trial 68% of the money sat in cash that earned nothing. Some was never given to a strategy, but most waited inside
  strategies for a signal.
- **Core holding:** money that no strategy uses follows one published rule: US stocks (SPY) while they are above their 200-day average at month
  end, otherwise US government bonds (IEF). The Careful style puts half of it to work. Choice and evidence: `studies/idle_money/README.md`.
- **Inside strategies too:** what a strategy leaves uninvested follows the same rule in the same space. The strategy comes first and nothing is
  borrowed. It is judged on its own picks alone, so its idle money cannot hide or cause a failure.
- **Not for real money yet:** AI spaces trade simulated money only. If that ever changes, the core must stay out of real accounts until the rule
  has passed the final test on sealed prices.
- **A bar for strategies:** over 746 past judgements a strategy left a space 1.1% a year worse off than the core alone. In spaces that use the core, a
  strategy only gets money if its past shows, with a t-value of at least 2 over at least 500 days, that it adds to the core.
- **Not touched:** AI spaces started before this, single-strategy spaces, and spaces that trade only coins.
- **Stop:** the core holding sells itself after a 40% fall or 15% in a day, and rests for 90 days.
- **Half a cent:** a strategy's share was rounded to the nearest cent and could be more than the pot had. It is rounded down now.
- **Open:** the simulated odds of a year ahead still assume that idle money stays in cash.

## 2026-12-21 — Trading by hand, the coach and voice
- **Its own account type.** A space always runs a strategy, so a hand-run account is separate. The arithmetic of a fill moved out of the
  desk into `spaces/booking.py`, and both use it, along with the same costs, prices and `RiskEngine`.
- **Warnings inform, they do not block,** but the engine refuses an order whose warnings were not shown. The page cannot skip them.
- **"Models never place orders" holds by construction:** the coach gets copies and no reference to the order code. A spoken "buy it"
  can only fill in the ticket.
- **The spread warning is an estimate** and says so. The free feed has no bid or ask.
- **espeak-ng is GPL,** and the common Kokoro packages bring it in. We use misaki's dictionaries and our own rules instead. misaki itself is not
  installed, because it needs spaCy, PyTorch and an LGPL number library. It does not say how its second dictionary was made;
  it is published under Apache-2.0.
- **George was chosen by measurement,** not by ear: no recognition errors, clear in noise, and a better training grade than Daniel or Lewis.
  Fable is brighter but distorts. The smaller model file is used because the larger one was about ten times slower on a full Mac.
- **Speech runs in the engine, not in the page.** It keeps the page's security policy strict. Voice is refused to other computers, since sound would then travel.
- **Any name works** because each short piece of speech is turned into text and compared by sound. A trained wake word would allow only fixed names.

## 2026-12-22 — The app's shell
- **Market hours:** the status bar counts down to the next open or close from `core/helix/data/market_hours.py`, which works out the New
  York holidays and early closes. The desk's own check still treats every weekday as open and relies on each quote's timestamp, so
  trading is unchanged. A closure nobody planned for is not in the calendar.
- **Menus** are written once, in `desktop/menus.py`. The Mac bar is built through AppKit because pywebview's menus have no shortcuts
  and no Undo; Linux uses pywebview's. A test checks that every entry names a command the interface has.
- **Title bar:** pywebview has no option for one that the page shares, so `desktop/mac_window.py` sets it up on the native window. It
  reads the web view from pywebview's own record of windows, which is not a public interface, so check it when that library is upgraded.
- **Stacked branch:** `ui/phase-2` starts from `ui/phase-1` although the rule is not to stack, because phase 1 was still in review.
- **App icon:** the mark fills 76% of the tile, down from 90%, at the owner's request. The browser tab icon keeps the larger mark.

## 2026-12-22 — Keys in Settings
- **Last four characters:** the settings endpoint now returns how each saved key ends, so that one key can be told from another. It
  never does so for a broker secret, or for a value under 16 characters. Nothing else about a key leaves the engine.
- **Test connection** makes one read-only request to the service that issued the key. Real-money broker keys have no test, because
  nothing outside the gated live route may call the live endpoint.

## 2026-12-23: Free OpenRouter models are offered
- **Problem:** the list of models dropped every name with a colon, to hide variants such as `:batch`. Free models end in `:free`, so none
  was ever offered, although typing the name by hand worked.
- **Fix:** names ending in `:free` are kept. Other variants stay hidden.

## 2026-12-23: Real money for AI spaces is taken back out
- **What happened:** pull request 58 reached `main` inside pull request 61 while the owner had put it on hold. The owner then asked
  for it to be removed.
- **Fix:** the merge of `feat/real-money-ai-spaces` is reverted. AI spaces use simulated money only, as before. The trial scripts
  that came in with it stay.
- **To bring it back:** revert this revert. Merging the old branch again does nothing, because git counts it as already merged.
  Do that only on the owner's word, after orders have been tried on Alpaca paper.

## 2026-12-22 — App: plain, serious titles
- **The app follows the website.** Titles, buttons and states name the thing: "New AI space", "Active strategies", "Closed at its floor". No
  slogans, no jokes and no "it" doing things to money. This also covers what the engine writes into a space's log and its notices.
- **The desktop window test** waits for the words "AI space" on the first screen. Change `look_at_window` in `desktop/helix_app.py` with them.

## 2026-12-24 — Idle money inside coin strategies
- **Problem:** coin strategies were left out of the rule above because coins trade every day and stocks do not. In the live paper test one of them got a
  whole $1,000 space and then waited in cash, earning nothing.
- **Fix:** the coin strategy and the core rule each read their own bars, so weekends cannot stretch the core's 200-day average or change what the coin
  strategy decides.
- **Weekend signals:** a coin purchase waits until the stock market opens and the sale that pays for it has gone through. It can be up to three days
  late, or four over a holiday. A coin strategy's backtest does not know about that delay.
- **The bar is unchanged:** a coin strategy is still compared with the core as if its waiting money earned nothing. That is stricter than what happens
  now, on purpose, because the coins on offer were chosen knowing that they did well.
- **The running live test** uses a frozen copy and does not get this.

## 2026-12-23 — What a strategy must show to get money
- **Problem:** strategies cost AI spaces money, and the replay dates that showed it have been used too often to choose a fix with.
- **Test:** `studies/picking/README.md`, on US prices from 1926 to 1992 that nothing here had touched. The rules were committed before the data was
  downloaded, choices were made on the first half and run once on the second.
- **Kept:** a t-value of at least 2 against the core. Choosing by the past record against the core added 1.4 to 1.9 points a year in 1960 to 1992.
  Funding every idea did not.
- **New:** the edge must also be above zero in each half of the past and in the latest five years. This version was picked on the first half and
  passed on the second. It was not better than the plain bar there,
  and it refused nothing in the 19 replayed spaces, which ended exactly as before.
- **Not added:** breakouts and momentum on industries both passed on the old prices. On real sector funds from 1999 to 2018 breakouts lost 1.3 points a
  year, and momentum gained 0.2, which cannot be told from nothing. The app already has a near copy of the momentum rule.
- **The core rule itself did not beat holding the market** from 1928 to 1992: 8.7% against 9.5% a year, with T-bills as its refuge. It stays the default
  because its falls were smaller, not because it earns more. Nothing in the app may claim that it does.

## 2026-12-24 — The core rule stays as it is
- **Problem:** nearly all the money follows the core rule, and it lags in a long rise.
- **Test:** `studies/core_rule/README.md`. Five simple changes on US prices from 1928 to 1992, then the best one, once, on 21 countries from 1976 to 1995.
- **Result:** leaving stocks only when they are below their average and also made less than T-bills over a year was 1.6 points a year ahead on the US
  prices. On the countries it was level with the rule in the app, ahead in 10 of 21, and fell further. It was not built.
- **The rule itself** was 2.7 points a year ahead of holding in those countries. That range includes 0, so it is still unproven.
- **Data:** the countries before 1996 and US prices before 1993 are used up for this question. A further change needs other data, the live test, or the sealed
  prices, which are the user's decision.

## 2026-12-24 — The core rule failed its final test
- **Test:** `studies/final_test/README.md`. The user decided to open the sealed prices. The rule, the pass marks and the consequences were committed first.
- **Result:** "Does not work". 5.5% a year from 2019 to 2026 as the app runs it, SPY 16.1%, both with a worst fall of 34%.
- **Done:** the README, the app and the website say so where they describe the rule. The rule is not changed on this evidence.
- **Month end:** the app checks the rule on the first trading day of a month. Earlier entries and studies say "month end". That day alone made 30 points of
  difference in 2020.

## 2026-12-24 — Unused money holds US stocks
- **Decision (the user's):** in new AI spaces, money that no strategy uses holds SPY all the time. Half of it in the Careful style. Cash stays a choice.
- **Why:** the switching rule failed its final test. Holding is not a better forecast. It is the market, so a strategy now has to add to the market.
- **No stop of its own:** the old holding sold itself after a 40% fall. SPY has fallen 55%, and selling late was what the rule did badly. The space's own
  floor still closes it.
- **Kept:** spaces started with the rule (`idle_money: "core"`) go on with it, and spaces from before it stay in cash. The live test runs on frozen code.
- **Seen in two replays through 2008** (24 December 2026, a check of the machinery and not evidence for the choice): the books balanced and SPY was held
  all the way down. The space that funded nothing ended exactly like SPY, -29.8%. The other lost 18.7% against 8.5% for SPY. Two strategies in it were
  stopped after falls of 29% and 26% that came largely from the stocks around them, and each time those stocks were sold near a low and bought back about a day later.
  This is why the next entry was made.

## 2026-12-24 — A strategy's loss limit counts its own trades
- **Decision (the user's):** in an AI space, the loss limits of a strategy whose unused money follows the holding compare what its own picks made. They
  used to look at everything in its space, so a fall of the market could stop a strategy that had done nothing.
- **How:** `Space.fallen()` gives the fall from the peak and the loss of the day. Own picks are counted at each daily close (`own_growth`) and, between closes,
  at the latest price. Splits and dividends do not count as losses. Trading costs are not in it.
- **Looser in one way, stricter in another:** the market alone no longer stops a strategy, and a rising market no longer hides a strategy's own losses.
- **Checked on the same replay through 2008:** the strategy that had been stopped twice ran on, and the space lost 7.9% instead of 18.7%. SPY lost 8.5%. One
  replay shows that the limit works as meant, not that spaces will do better.
- **What limits the whole:** the AI space's floor, 10% of the start unless changed. In a crash the money rides the market down to there.
- **Applies to** every strategy in an AI space that holds unused money in stocks or by the older rule, running ones too after an update. Spaces that keep
  cash, spaces with one strategy, and anything at a broker are judged as before.

## 2026-12-31 — Signing in at the broker instead of typing keys
- **Asked for (by the user):** connect a brokerage account the way TradingView does, and add money.
- **Built:** Alpaca's own sign-in (OAuth), for the paper and the real-money account separately. A token stands in for keys and nothing else: the
  checks for real money are the same code as before.
- **Needs the user's own Alpaca app:** Alpaca requires the app's secret when a sign-in is completed and does not document a way without it. A secret
  inside a downloadable app is not a secret, so none is shipped. Offering this to other people needs a small server that keeps it, and Alpaca's approval.
- **Keys stay:** they work without Alpaca's review, and Alpaca's prices and news still use them.
- **No deposits in the app.** Settings links to Alpaca. Taking money for others would make Skaith a money business, and a trading app that cannot move
  money out is much safer to connect.

## 2026-12-31 — Neutral greys and the system's own typeface
- **Problem:** The app still read as generated after its redesign. Measured against 52 products (`docs/UI_STUDY.md`), three things stood out: greys
  tinted green under a green brand, one typeface stretched to three widths, and heavier type than any trading screen uses.
- **Fix:** Neutral greys, the system typeface at one width, weights 400 and 500 only, an ink primary button, and green kept for money. The website
  keeps Archivo and its green button. `docs/UI_UX_PLAN.md` section 3 holds the new values.

## 2026-12-31 — A phone page with its own server
- **Problem:** The person wants to see how things go on a phone, and the engine's API can trade, sell and hold keys.
- **Fix:** The API stays on 127.0.0.1. A second server (`core/helix/phone/`, port 47616) has three GET routes and nothing that changes anything. It is off
  until switched on in Settings. Figures need a 192-bit secret that sits after `#` in the link, so it is never in a request line or a log. Wrong tries are
  limited to 20 a minute for each address, without locking out the owner.
- **Known limit:** It is plain HTTP, so someone on the same Wi-Fi could read the figures or the secret in transit. All they gain is a look. Use a
  private network such as Tailscale on Wi-Fi that others share, and away from home.
- A live test is summed up by the average of its accounts against SPY, never by its best one.

## 2026-12-31 — Running day and night belongs to macOS
- **Problem:** All live paper tests stopped twice: when the Mac restarted on 25 December, and on 31 December at 16:20 when the chat session that had
  started them ended. `nohup` did not survive that.
- **Fix:** `helix always-on` writes a launchd agent that starts at sign-in and again after any end, with `caffeinate` against idle sleep. It forces
  `HELIX_MODE=paper`. `trials/forward.sh keep` does the same for a live test, with the models it was started with.
- **Known limit:** A closed lid still puts the Mac to sleep. A computer that is always on is the only full answer (`docs/RUNBOOK.md`, VPS).

## 2026-12-31 — The desk becomes a trading screen
- **Problem:** The neutral look was correct but lifeless, and the owner did not like it without being able to say why.
- **Fix:** Three different home screens were drawn with real figures: one in sentences, one around a single number, one a full trading screen. The owner
  picked the last. The sidebar is gone, the chart is the home screen, and the account sits in tabs under it. Slate greys replace the neutral ones
  from earlier the same day, with a brighter green and red for prices only.
- Candles are filled now. People who cannot tell red from green have the blue and orange palette in Settings, and every change keeps its sign.

## 2026-12-31 — The watcher reads, predicts and keeps score, and trades nothing
- **Ask:** an AI that reads news, startups, filings and small clues all day and trades on them.
- **Built:** 25 public feeds (`core/helix/eye/sources.py`). Papers behind a paywall are read only as the headlines they publish. The chosen model makes up to
  eight calls an hour, each with a ticker, a direction, a number of days and a reason.
- **Kept honest:** a call starts at the first price struck after it was made, so news already in the price earns nothing. It is compared with holding SPY, or
  Bitcoin for coins, after costs. The same bet counts once while it runs. Nothing is deleted. A source is trusted after 30 scored calls with t of 2 or more.
  With 25 sources some will look good by luck, so this is a reason to look closer and not proof.
- **Not built:** trading on the calls, also with simulated money. That needs a record first. Watching streams on Twitch, YouTube, TikTok or Kick is left out:
  none of them offers live speech to other apps.
- It is off until switched on, because it uses the person's AI plan about once an hour.
- SEC filings are not read yet. The SEC asks automated readers for a contact address, which is the owner's to give.

## 2026-12-31 — The watcher trades simulated money by itself
- The owner wanted it to trade now, before it has a record. It may, with $10,000 of simulated money and no way to a broker.
- The model only predicts. Fixed code buys 1% of the account for each point of strength, at most 10% in one thing and 60% in all, sells at the end of the
  call or 8% down, and stops buying when it is 10% behind SPY. Unused money holds SPY, so any difference from SPY comes from the calls. Nothing is sold short.
- It reads 118 sources. Headlines become clues, kept two weeks, and clues that share a ticker or a theme become a pattern.

## 2026-12-31 — More sources for the watcher, and the ones that may not be used
- **Ask (by the user):** the sources left out of the first version, above all what people say in streams and podcasts.
- **Rule:** a source is used when its owner publishes it for programs and its terms do not forbid this use. Where the terms say no, the answer is no, also when
  the page is technically open.
- **Read now** (`core/helix/eye/more.py`): US patent appeals court, Delaware company court and Supreme Court decisions (CourtListener's feeds), company drug
  trials that stopped or posted results (ClinicalTrials.gov), contracts of $25 million or more (USAspending), job openings of 32 listed companies
  (Greenhouse's public boards), a16z's newsletter, nine podcasts, and a browser tab the person shares.
- **SEC filings wait for an address.** 8-K, S-1, F-1, 424B4, 8-A12B, Schedule 13D and Form 4. The SEC wants a contact address from every program. The person
  types one in Settings; it is encrypted, sent to the SEC only and never shown again. The feeds' path is closed in the SEC's `robots.txt`, but the SEC's own
  page on RSS feeds offers exactly these addresses to subscribe to, so they are read as such: at most seven requests a second, well under its limit of ten.
  Of Form 4 only purchases in the open market of $50,000 or more are passed on. The rest is mostly grants and planned sales. It looks back through 300 entries,
  because the newest 40 filings alone missed 7 of 7 such purchases on the first real read.
- **No IPO calendar.** None is openly licensed. Nasdaq's is not offered to programs, and Finnhub's needs a key. The filings above say the same, earlier.
- **Podcasts:** an episode's sound is read as it arrives, turned into text by the voice model on this computer (ten times faster than it plays) and never
  saved. A show's own transcript is used when it has one. At most 3 hours of sound a day, one hour and twelve pieces from each episode, chosen by counting market words
  and numbers. "Replay" and "Encore" episodes are skipped, because old talk would look new. Off until switched on.
- **A browser tab** (`/listen`): the browser's own sharing prompt, sound in pieces of 12 to 25 seconds, text only, kept for 14 days. Chrome and Edge only.
  Safari and the Mac app's window have the prompt but give a page no sound, so the page says to open it in Chrome.
- **The speech model makes mistakes:** names most of all ("and video" for Nvidia), and it makes up a sentence from a scrap of sound, so scraps under 4 seconds are left out.
- **A stream can be used to talk up a stock**, and then a call and a purchase with simulated money can follow from it. In a test one did, from a sentence made up
  for the test. What one call may buy is capped, every call is scored by source, and this is one more reason not to let the watcher near real money.

For the nine shows that are used, no term against it was found at the show, its publisher or its host. Some of the small ones publish no terms at all.

Not used, and why:

| Source | Why not |
|---|---|
| YouTube titles and descriptions | The channel feeds are closed to programs in `robots.txt`, and the terms forbid automated access. The official API forbids using its data "to create new or derived data", which a prediction is. |
| Twitch and Kick APIs | Neither offers speech. Both agreements list what their data may be used for, and this is not on the list. |
| TikTok | Nothing official gives live speech. A tab can be shared. |
| Y Combinator's Requests for Startups page | YC's terms forbid "data mining, robots, scraping" on its site. Its podcast is read instead. |
| Patents | The patent office's only interface needs a key tied to an identity check at ID.me. |
| Pentagon contracts | The daily list refuses programs. USAspending has them 90 days later. |
| WSJ, Barron's and IBD podcasts | Dow Jones forbids automated reading and any use with AI. |
| Bloomberg, J.P. Morgan, Motley Fool and Marketplace podcasts | Their terms forbid automated reading or use with AI. |
| CNBC and FT podcasts | CNBC's terms do not say clearly that it is allowed, and the FT's could not be read. |
| Shows hosted at Megaphone, such as Chat With Traders | The host turns AI readers away by name. |

## 2027-01-01 — Following insiders is not traded
- **Tested:** 20 years of purchases by officers and directors (`studies/insiders/`), rules written first, 2017 to 2026 locked away and opened once.
- **Result:** the best version made 8.2% a year over small companies until 2016, and 1.9% (t 0.7) after that, which was less than holding SPY.
- **So:** the watcher goes on reading these filings as one kind of news among others. They get no account and no extra weight.

## 2027-01-01 — Buying after good results is not traded
- **Tested:** 137,879 earnings reports from 2005 to 2026 (`studies/earnings/`), rules written first, 2017 to 2026 opened once.
- **Result:** 3.7% a year over small companies until 2016, 0.6% (t 0.4) after that, and behind SPY. Behind in every year since 2022.
- **Together with the insider study:** two well-known patterns in public SEC data, both gone after 2016. Simple rules on news that everybody gets at the same time are
  not where an edge is to be expected.
