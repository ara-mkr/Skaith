# Helix Quant Build Progress

- **Current phase:** Phase 4 — Strategy library and ML
- **Branch:** `phase-4-strategies-ml` (stacked on `phase-3-validation` PR #5)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting** (PR #5 — all 4 CI checks green)
- **Phase 4 — Strategy library and ML**
  - `helix/features/`: `technical.py`, `cross_sectional.py`, `volatility.py`, `microstructure.py`, `sentiment.py`.
  - `helix/labels/labeling.py`: forward returns, triple-barrier labeling, meta-labels.
  - `helix/strategies/`: `ts_momentum.py`, `xs_momentum.py`, `mean_reversion.py`, `pairs_stat_arb.py` (Engle-Granger + Kalman filter), `vol_overlay.py`, `crypto_strategies.py`, `ml_meta.py`, `regime_model.py` (`GaussianMixture`), `ensemble.py`.
  - `helix/ml/`: `meta_model.py` (LightGBM with purged K-fold CV + native exact TreeSHAP), `registry.py`.
  - Broke runtime circular import between `backtest/engine.py` and `strategies/base.py` using `TYPE_CHECKING`.
  - Docs: `docs/STRATEGIES.md` with honest unedited synthetic walk-forward metrics (including losing strategies).
  - Tests: `core/tests/test_strategies_ml.py` (`46 passed`, 87% total branch coverage).

## Next
- **Phase 5 — AI layer** (`phase-5-ai-layer`): BYO-key LLM provider adapters (Anthropic, OpenAI, Gemini, Ollama), daily spending cap, audit logging, 6 structured Pydantic analyst agents, prompt-injection hardening, caching, error fallback to no-signal, LLM training-cutoff contamination flagging.

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull remains pending user `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`.
- `docs/STRATEGIES.md` walk-forward table uses synthetic bars (`seed=2026`); live-data reports require configured broker/data keys.
