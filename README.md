# Helix Quant

A self-hosted AI quant trading system: honest backtesting, paper and live trading, a bring-your-own-key AI layer
(Claude, GPT, Gemini, Ollama), a deterministic risk engine, and a dashboard with live charts.

> **Status: plan only.** Nothing is built yet. The full build plan is in [`PLAN.md`](PLAN.md). Any coding agent
> can carry it out: point it at this repo and tell it to follow [`AGENTS.md`](AGENTS.md).

## What it will do
- **Real backtesting:** event-driven, next-bar fills, fees and slippage, no look-ahead (enforced by tests),
  walk-forward, deflated Sharpe, overfitting checks, and a locked holdout set.
- **Strategies:** trend, momentum, mean reversion, pairs, crypto carry, an ML meta-model and a regime model,
  combined into an ensemble.
- **AI analysts:** news, filings and macro read by the LLM of your choice and turned into features and
  plain-English explanations. The AI never places orders by itself.
- **Trading:** Alpaca (stocks and crypto) and ccxt (crypto exchanges). **Paper by default.**
- **Risk engine:** position and exposure limits, a daily loss stop, a drawdown kill switch.
- **Dashboard:** Vela charts with trades drawn on them, P&L, the AI's reasoning, an audit trail, and a kill
  switch. Opens as its own Chrome app window.
- **No laptop needed:** runs in GitHub Codespaces or on a cheap VPS with Docker Compose.

## Be real about this
No software can promise profits. Most strategies that look amazing in backtests are overfit and lose money live.
This project is built to catch that before it costs you money: it forces at least 30 days of paper trading and a
statistical promotion gate before any real money is used, and live trading starts small. Use trade-only API keys
(no withdrawal permission). This is not financial advice.

## API keys
- LLMs need **API keys** from the provider's developer console. A Claude Pro, ChatGPT Plus or Gemini app
  subscription doesn't include API access. Ollama is free and needs no key.
- Free tier to start: Alpaca paper account, FRED, SEC EDGAR, exchange testnets.

See [`.env.example`](.env.example) for the full list.
