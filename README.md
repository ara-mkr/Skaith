<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="desktop/brand/wordmark-dark.svg">
  <img src="desktop/brand/wordmark-light.svg" width="300" alt="Skaith">
</picture>

### Give an AI a little money and one job: grow it.

It writes trading strategies, tests them on decades of real prices and trades only the ones that hold up.<br>
If it loses the money, it is shut down for good.

**[skaith.dev](https://skaith.dev)** &nbsp;·&nbsp; [Download](#download) &nbsp;·&nbsp; [How to use it](#how-to-use-it) &nbsp;·&nbsp; [Features](#features)

Open source &nbsp;·&nbsp; Runs on your computer &nbsp;·&nbsp; Real prices, simulated money &nbsp;·&nbsp; No account needed

<img src="docs/images/report.jpg" width="900" alt="A strategy report: it passes every check, is compared with holding the market, and the newest data is still sealed">

</div>

Most strategies that look good in a backtest are luck. Skaith spends its effort trying to prove a strategy wrong, and says
so plainly when it succeeds. When nothing is good enough, the money stays in cash.

## Download

Get the newest version from **[Releases](https://github.com/ara-mkr/Skaith/releases/latest)**.

| System | File | Install |
|---|---|---|
| Mac (Apple silicon) | `.dmg` | Open it and drag the app to Applications. |
| Windows 10 and 11 (x64) | `-setup.exe` | Run it. It installs for you alone and needs no administrator. |
| Ubuntu, Debian and relatives (x64) | `.deb` | `sudo apt install ./Skaith-linux-x86_64.deb` |
| Other Linux (x64) | `.tar.gz` | Unpack it and start `Skaith/Skaith`. |

Version 1.1.0 was built before the rename, so its files are still called `quAIntitative`, and it has no Windows file.

**First start on a Mac.** The app is not signed with an Apple developer certificate, so macOS stops it once. Try to open it,
then go to **System Settings → Privacy & Security** and press **Open Anyway**.

**First start on Windows.** The installer is not signed either, so Windows may say it protected your PC. Press **More info**, then
**Run anyway**.

Everything it stores is in one folder: `~/Library/Application Support/Skaith` on a Mac, `%LOCALAPPDATA%\Skaith` on Windows and
`~/.local/share/Skaith` on Linux. Uninstalling leaves that folder in place.

## How to use it

**1. Test a strategy.** Open **Research** and press **Test** on one of the published strategies. No account or API key is
needed. You get a report that says whether it holds up, and why.

**2. Give it money.** On a report that you like, press **Start a space**. It now trades that simulated money on real prices,
inside a loss limit you choose.

**3. Connect an AI.** In **Settings**, add a model: Claude, OpenAI, Gemini or OpenRouter with a key, a Claude or ChatGPT
subscription through the company's own app, or a free local model through Ollama.

**4. Start an AI space.** Give it $50 or more of simulated money, pick who runs it, and watch what it does with it.

Spaces trade only while the app is open. For round-the-clock running, use the [server setup](docs/RUNBOOK.md).

## Features

<img src="docs/images/research.jpg" width="900" alt="The Research screen with eight published strategies, each graded from Strong to Does not hold up">

### AI spaces

- The models read the markets, their own past results and the lessons from earlier losses, then write strategies as exact rules.
- Their ideas compete against published and generated ones, on the earlier part of history only.
- A model may veto a strategy that passed. It cannot let through one that failed.
- Survivors share the money by risk. With none, it stays in cash.
- You see the simulated odds of being shut down, losing and doubling.
- It never borrows. At its floor, 10% of the start unless you change it, everything is sold and it cannot be restarted.
- Connect two models and each writes its own strategies.

### Research

- Eight published strategies with textbook settings, plus an editor for your own.
- An automatic search that charges itself for every idea it tries.
- Dividend-adjusted daily prices going back as far as 1993, with fees, spread and market impact.
- Up to thirteen checks: beating the market, surviving double costs, a day's delay, changed settings, random timing and more.
- **The seal.** The newest fifth of history is locked away. You can open it once per strategy.

### Spaces

<img src="docs/images/space.jpg" width="900" alt="A space trading simulated money, with its loss limits, holdings, rules and log">

- One strategy, its own money, its own loss limit.
- You are told when it gains or loses. At its limit it sells everything and stops.
- A review then works out what went wrong and tests fixes. It cannot restart before that.

### Also in the app

- **Copilot.** Describe an idea in plain words. It becomes exact rules and gets tested. Figures that are not in a test result are flagged.
- **Charts** with moving averages, Bollinger bands, VWAP, RSI and MACD.
- **Activity log** of what happened and why.
- **Search or ask** from anywhere with ⌘K, or Ctrl K on Windows and Linux.
- **Stop trading**, one button, always on screen.
- **Your broker.** Single-strategy spaces can trade in your own Alpaca paper account.

## Real money

Off by default, and never for an AI space as a whole. To open a real-money space, all of this must be true, checked from
recorded facts:

- The strategy passed on the sealed data with a Sharpe of at least 1.0, and is not explained by luck or by trying many ideas.
- It ran for 30 trading days on paper, inside the range its backtest predicted, without hitting its loss limit.
- `HELIX_MODE=live` is set, separate real-money keys are saved and a passcode is set.
- You type the confirmation sentence and the passcode.

It starts with at most a tenth of the account, never uses leverage, never restarts itself, and supports only stocks and ETFs.
Your money stays at the broker. Create keys that can trade but cannot withdraw.

> [!WARNING]
> No software can promise profits, and this one does not. You can lose money, including with a strategy that passes every
> check. This is research software, not financial advice, and its authors are not investment advisers.

## Build from source

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
git clone https://github.com/ara-mkr/Skaith.git && cd Skaith
(cd core && uv sync) && (cd web && npm ci)
```

Run the engine and the interface in two terminals, then open `http://localhost:3000`:

```bash
uv run --project core uvicorn helix.api.main:app --app-dir core --port 8000
```

```bash
npm --prefix web run dev
```

`docker compose up --build` runs everything as a server, and `./desktop/build.sh` builds the desktop app.
On Windows, run that from Git Bash with [Inno Setup](https://jrsoftware.org/isinfo.php) installed.
`helix` is the project's first name and still the name of the Python package.

| Folder | What is in it |
|---|---|
| `core/` | The engine and API (Python) |
| `web/` | The interface (Next.js) |
| `desktop/` | The Mac, Windows and Linux app, and the brand files |
| `deploy/` | Server setup |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [strategy results](docs/STRATEGIES.md), [security](docs/SECURITY.md) and more |

## Free, and staying free

The whole app is open source under the [MIT license](LICENSE). A paid cloud version that runs your spaces around the clock is
[planned](docs/PRICING.md). It will not take anything away from this one.

Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md). Found a security problem? See [SECURITY.md](SECURITY.md).
Skaith is not affiliated with any exchange, broker, data source or AI company it connects to.
