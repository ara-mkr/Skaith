# Helix Quant Build Progress

- **Current phase:** Phase 5 — AI layer
- **Branch:** `phase-5-ai-layer` (stacked on `phase-4-strategies-ml` PR #6)

## Done
- **Phase 0 — Scaffolding** (PR #2 — all 4 CI checks green)
- **Phase 1 — Data layer** (PR #3 — all 4 CI checks green)
- **Phase 2 — Backtesting engine** (PR #4 — all 4 CI checks green; 100% branch coverage on `fills.py`)
- **Phase 3 — Validation and anti-overfitting** (PR #5 — all 4 CI checks green)
- **Phase 4 — Strategy library and ML** (PR #6 — all 4 CI checks green)
- **Phase 5 — AI layer**
  - `helix/audit/log.py`: append-only JSONL audit log (`llm`, `risk`, `order`, `kill_switch`, `promotion`, `reconciliation`) with SHA-256 prompt hashing.
  - `helix/ai/providers/`: single `LLMProvider` protocol with `httpx` REST adapters for Anthropic (`claude-sonnet-5-5`), OpenAI (`gpt-6.2-sol`), Google Gemini (`gemini-4-hydrogen`), and Ollama (`llama3.2`).
  - `helix/ai/budget.py`: daily UTC spending cap (`LLM_DAILY_BUDGET_USD`), per-provider cost estimator and breakdown (Ollama free).
  - `helix/ai/guardrails.py`: XML-delimiter untrusted framing, prompt-injection detection, content-hash cache, rate limiter, training-cutoff contamination flagging.
  - `helix/ai/router.py`: live per-role provider/model hot-swapping without restart, strict JSON validation, error fallback to `None` (no signal — never `"buy"`).
  - `helix/ai/agents.py`: all 6 strict `extra="forbid"` agents (`NewsAnalyst`, `FilingsAnalyst`, `MacroAnalyst`, `TradeExplainer`, `ResearchAssistant`, `DailyBriefingAgent`).
  - Tests: `core/tests/test_ai.py` covering all 4 REST providers, hot-swapping, caching, budget cap, audit log, injection rejection, and all 6 agents.

## Next
- **Phase 6 — Portfolio and risk engine** (`phase-6-portfolio-risk`): vol targeting, risk parity, fractional Kelly cap (<= 0.25), asset/sector caps, rebalance bands, deterministic risk engine (**100% branch coverage** + Hypothesis fuzzing), and persistent kill switch (`helix kill` + API).

## Known Issues / Notes
- Live 10y daily / 2y 1m Alpaca pull remains pending user `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`.
- `docs/STRATEGIES.md` walk-forward table uses synthetic bars (`seed=2026`).
