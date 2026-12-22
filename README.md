<picture>
  <source media="(prefers-color-scheme: dark)" srcset="desktop/brand/wordmark-dark.svg">
  <img src="desktop/brand/wordmark-light.svg" width="260" alt="Skaith">
</picture>

Give an AI a little money and one job: grow it. It writes trading strategies, tests them on decades of real prices and
trades the ones that hold up. If it loses the money, it is shut down for good. It runs on your own computer, uses real
market prices and needs no account to start.

Most strategies that look good in a backtest are luck. The app spends its effort trying to prove a strategy wrong, and
says so plainly when it succeeds. An AI that finds nothing good enough keeps its money in cash.

![One round of an AI space: what the model expected, which strategy passed, and every idea it was tested against](docs/images/ai-space.jpg)

## Get it

Download the newest version from [Releases](https://github.com/ara-mkr/Skaith/releases/latest).

**Mac (Apple silicon).** Open the `.dmg` and drag Skaith to Applications. The app is not signed with an Apple developer
certificate, so macOS stops it the first time. Try to open it once, then go to System Settings, Privacy & Security, and press
Open Anyway.

**Windows 10 and 11 (x64).** Run `Skaith-windows-x86_64-setup.exe`. It installs for you alone, so it needs no administrator. The
installer is not signed, so Windows may say it protected your PC. Press More info, then Run anyway.

**Ubuntu, Debian and relatives (x64).** Download the `.deb`, then:

```bash
sudo apt install ./Skaith-linux-x86_64.deb
```

**Other Linux (x64).** Unpack the `.tar.gz` and start `Skaith/Skaith`.

Everything it stores is in one folder: `~/Library/Application Support/Skaith` on a Mac, `%LOCALAPPDATA%\Skaith` on Windows and
`~/.local/share/Skaith` on Linux. Uninstalling leaves that folder in place. If you used it under an earlier name, Helix or quAIntitative, it keeps using that folder.

Spaces trade only while the app is open. For round-the-clock running, use the server setup in
[docs/RUNBOOK.md](docs/RUNBOOK.md). To build the app yourself, run `./desktop/build.sh`. On
Windows, run it from Git Bash with Inno Setup installed.

## What it does

**AI spaces.** Start one with $50 or more of simulated money and choose who runs it. Every round works like this:

1. The models read the markets, their own past results and the lessons from earlier losses, and write strategies as
   exact rules.
2. In each market those compete with published strategies and generated ones, on the earlier part of history only.
3. First place gets a full report. If it fails, up to three reasoned runners-up get one too. The models may veto a
   strategy that passed. They cannot let through one that failed.
4. Survivors share the money by risk. With none, the money stays in cash. You see the simulated odds of being shut down,
   losing and doubling, with half of the past gain taken off.
5. A strategy that hits its loss limit is sold, reviewed and never used in that space again.

It never borrows, so the worst case is losing the money it was given. At its floor (10% of the start unless you change
it) everything is sold and it cannot be restarted. Run several with different models to compare them.

**Any model, or two at once.** Claude, OpenAI, Gemini, OpenRouter, a Claude or ChatGPT subscription through the
company's own app, or a free model on your computer through Ollama. Connect a second one and both answer every question
separately before the lead merges the answers. In an AI space each writes its own strategies.

**Research.** Eight published strategies with textbook settings, an editor for your own, and an automatic search. Every
test runs on dividend-adjusted daily prices going back as far as 1993, with fees, spread and market impact, and produces
a report with up to thirteen checks: is it better than just holding the market, does it survive double costs, does it survive
trading a day late, does it survive small changes to its settings, does the timing beat random timing, and so on.

**The seal.** The newest fifth of history is locked away the first time you study a set of symbols. No report, search or
AI answer can read it. You can open it once per strategy, which is the closest thing to a fair test of the future.

**Copilot.** Describe an idea in plain words. It becomes exact rules, gets tested, and you get the answer. A simpler built-in
assistant takes over when no model is connected. It can only do research. Any figure it states that is not in a test result is flagged.

**Single-strategy spaces.** Give one strategy its own money and a loss limit, and it runs forward on real prices. You are told when it gains or
loses. When it hits its limit it sells everything and stops. A review then works out what went wrong, whether the loss was
normal for that strategy, and tests possible fixes. It cannot restart before that review is done.

**Your broker.** Single-strategy spaces can trade in your own Alpaca paper account, and with real money after passing every condition below.

## Real money

Off by default, and never for an AI space as a whole. A strategy that proved itself inside one can take the same route as
any other. To open one real-money space, all of this must be true, checked from recorded facts:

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

## Free, and staying free

The whole app is open source under the [MIT license](LICENSE). A paid cloud version that runs your spaces around the clock is
[planned](docs/PRICING.md). It will not take anything away from this one.

Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md). Found a security problem? See [SECURITY.md](SECURITY.md).

This is research software, not financial advice, and its authors are not investment advisers. It is not affiliated with any exchange,
broker, data source or AI company it connects to.
