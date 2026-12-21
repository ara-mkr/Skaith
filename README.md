<img src="desktop/brand/app-icon.png" width="112" alt="">

# Helix

Test trading strategies honestly, then run them inside hard limits. Helix runs on your own computer, uses real
market prices and needs no account to start.

Most strategies that look good in a backtest are luck. Helix is built around that fact: it spends its effort trying to
prove a strategy wrong, and says so plainly when it succeeds.

![The report page](docs/images/report.jpg)

## Get the Mac app

```bash
./desktop/build.sh
```

This makes `desktop/dist/Helix.dmg`. Open it and drag Helix to Applications. The app is not signed with an Apple
developer certificate, so the first time you open it, right-click it and choose Open. Everything it stores is in
`~/Library/Application Support/Helix`.

Spaces trade only while the app is open. For round-the-clock running, use the server setup in
[docs/RUNBOOK.md](docs/RUNBOOK.md).

## What it does

**Research.** Eight published strategies with textbook settings, an editor for your own, and an automatic search. Every
test runs on dividend-adjusted daily prices going back as far as 1993, with fees, spread and market impact, and produces
a report with up to thirteen checks: is it better than just holding the market, does it survive double costs, does it survive
trading a day late, does it survive small changes to its settings, does the timing beat random timing, and so on.

**The seal.** The newest fifth of history is locked away the first time you study a set of symbols. No report, search or
AI answer can read it. You can open it once per strategy, which is the closest thing to a fair test of the future.

**Copilot.** Describe an idea in plain words. It becomes exact rules, gets tested, and you get the answer. Works with Claude,
OpenAI, Gemini, or a free model on your own computer through Ollama, and with a simpler built-in assistant when nothing is
connected. It can only do research. Any figure it states that is not in a test result is flagged.

**Spaces.** Give a strategy its own money and a loss limit, and it runs forward on real prices. You are told when it gains or
loses. When it hits its limit it sells everything and stops. A review then works out what went wrong, whether the loss was
normal for that strategy, and tests possible fixes. It cannot restart before that review is done.

**Your broker.** Spaces can trade in your own Alpaca paper account, and with real money after passing every condition below.

## Real money

Off by default. To open one real-money space, all of this must be true, checked from recorded facts:

- It passed on the sealed data with a Sharpe of at least 1.0, and is not explained by luck or by trying many ideas.
- It ran for 30 trading days on paper, inside the range its backtest predicted, without ever hitting its loss limit.
- `HELIX_MODE=live` is set in the settings file, separate real-money keys are saved, and a passcode is set.
- You type the confirmation sentence and the passcode.

It starts with at most a tenth of the account, never uses leverage, never restarts itself, and only stocks and ETFs are
supported. Your money stays at the broker. Create keys that can trade but cannot withdraw.

**No software can promise profits, and this one does not.** You can lose money, including with a strategy that passes every
check. None of this is financial advice.

## Develop

```bash
cd core && uv sync && uv run pytest -n auto      # engine and API
cd web && npm ci && npm run dev                  # interface on :3000
uv run --project core uvicorn helix.api.main:app --app-dir core --port 8000
docker compose up --build                        # everything, as a server
```

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how it fits together, [docs/STRATEGIES.md](docs/STRATEGIES.md) for
current results, [docs/SECURITY.md](docs/SECURITY.md) for the protections, and [AGENTS.md](AGENTS.md) for the rules every
change must follow.
