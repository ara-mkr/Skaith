<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="desktop/brand/wordmark-dark.svg">
  <img src="desktop/brand/wordmark-light.svg" width="300" alt="Skaith">
</picture>

### AI trading strategies, tested on real prices

An AI writes trading strategies, tests them on decades of real prices and trades the ones that pass its checks.<br>
Every space has a loss limit, and stops when it is reached.

[Does it work?](#does-it-work) &nbsp;·&nbsp; [Download](#download) &nbsp;·&nbsp; [How to use it](#how-to-use-it) &nbsp;·&nbsp; [Features](#features)

Open source &nbsp;·&nbsp; Runs on your computer &nbsp;·&nbsp; Real prices, simulated money &nbsp;·&nbsp; No account needed

<img src="docs/images/report.jpg" width="900" alt="A strategy report: it passes every check, is compared with holding the market, and the newest data is still sealed">

</div>

Most strategies that look good in a backtest are luck. Skaith puts each one through up to thirteen checks before it gets any
money, and shows you which ones it failed. Money that no strategy uses follows one simple rule for holding US stocks or bonds.

## Does it work?

**No, not so far.** The first version did clearly worse than just holding the market, and AI did not change that. The second did better in a replay up
to 2018, but the rule that held most of its money then **failed its final test** on the years from 2019 on. That rule is gone: unused money now simply
holds US stocks, and a strategy must add to that to get any.

### Now: unused money holds the market

Since 24 December 2026, money that no strategy uses in a new AI space is in a US stock fund (SPY). It earns what the market earns and falls as far, 55%
at worst from 2007 to 2009. Whatever an AI space does better or worse than SPY then comes from its strategies. None has been shown to do better.
Version 1.2.0 and spaces that were started with it still use the old rule.

### The final test of the old rule, 2019 to 2026

Unused money used to be in US stocks while they were above their 200-day average, and in US government bonds while they were not. The app checked
that once a month. We kept the prices from 2019 on sealed, fixed the pass marks, and ran the rule on them once, in December 2026.

| | The old rule | Holding a US stock fund (SPY) |
|---|---|---|
| Growth a year | 5.5% | 16.1% |
| Worst fall | 34% | 34% |
| $1,000 became | $1,530 | $3,270 |

- **It earned far less and did not protect.** In 2022 stocks and bonds fell together, and it lost more than the fund.
- **It hung on single days.** In a second calculation, which checked one trading day earlier each month, it grew 8.6% a year. That is still far behind.
- **It was replaced, not repaired,** because a rule repaired on these years would prove nothing. See [the final test](studies/final_test/README.md).

### The second version, up to 2018

In the first version, most of the money sat in cash and earned nothing. In the second, money that no strategy used followed that rule. A strategy only
got money if its past showed that it added to it. We replayed 19 simulated $1,000 spaces without AI, two years each, with prices up to 2018.

| | Second version | First version | Holding a US stock fund (SPY) |
|---|---|---|---|
| Growth a year | 10.6% | 3.1% | 8.6% |
| Worst fall, all spaces averaged | 18% | 9% | 55% |

- **The lead over the fund comes from 2008 alone.** Without that year it grew 10.2% a year and the fund 13.0%. It protects in a long
  fall and lags in a long rise. Over their own two years, 8 of the 19 spaces beat the fund.
- **It could be luck.** The 95% range of the lead runs from 5 points a year worse to 10 points better.
- **The rule and these dates overlap.** The rule was picked on US prices from the same years. On 17 other countries it had never been
  tried on, it had a much smaller worst fall than holding their stocks. More growth was not proven there either.
- **The strategies still cost a little.** The rule alone would have grown 11.0% a year.
- **On older prices the rule is mixed.** On US stocks from 1928 to 1992 it grew 8.7% a year and the market 9.5%, with Treasury bills in place of bonds.
  In 21 other countries from 1976 to 1995, with bonds, it grew 18.6% and their markets 15.9%. Both gaps could be luck. See the
  [second](studies/picking/README.md) and [third study](studies/core_rule/README.md).

A live test with pretend money started on 24 December 2026. The rules, every
result and the first failed attempt are in [the study](studies/idle_money/README.md).

### The first version, without AI

We ran 60 simulated $1,000 spaces through the past. They started between 2004 and 2024 and ran for up to two years each, so these
figures cover other dates than the table above. The rules for judging them were set before we saw a result.

| | Skaith without AI | Holding a US stock fund (SPY) |
|---|---|---|
| Growth a year | 3.6% | 10.3% |
| Worst fall, all spaces averaged | 16% | 55% |

- **It rarely won.** 44 of the 60 made money, but only 8 beat the fund.
- **The smaller falls came mostly from sitting in cash,** typically with 78% of the money. A plain mix of 30% stock fund and 70%
  US Treasury bills had the same daily risk and grew 4.6% a year. The worst single space fell 20%.
- **Random picks did as well.** On 30 of those start dates, choosing strategies at random did no worse than the checks did.
- **Passing the checks predicted little.** Over the next year, 20% of the strategies that passed beat the market, and so did 22% of
  those that failed.

Two flaws in the test itself: it used the app from before the bugs it uncovered were fixed, and in seven of the 60 spaces one part of
the books went below zero by up to half a cent, a rounding error that is fixed now. Without those seven the answer is the same.

### The first version, with AI

We asked AI models for strategies as if it were the end of 2012, 2016, 2019 and 2022, with names and dates hidden. Then we followed
each idea for a year.

| Who wrote the ideas | Ideas | Beat holding the market |
|---|---|---|
| The app, without AI | 279 | 7% |
| ChatGPT, cheaper model | 136 | 18% |
| ChatGPT, stronger model | 124 | 13% |
| Qwen 4B, free on your own computer | 22 | 55% |

- **By the rule we set beforehand, the cheaper ChatGPT and Qwen did better than no AI.** But they also kept more of the money
  invested, in four years that were all good for shares.
- **Allowing for that, ChatGPT was no better.** We added this check after seeing the scores. Qwen's ideas were all "hold
  everything", and none passed the app's checks.
- **The checks didn't pick the winners here either.** Of the 63 ChatGPT ideas that passed, one beat the market.

Then we let the cheaper ChatGPT run whole spaces for five separate years, each next to the same space without AI:

| Average of the five years | Growth |
|---|---|
| Run by ChatGPT | 1.2% |
| Without AI | 2.6% |
| Holding the market | 11.1% |

ChatGPT did better in one year, worse in two and the same in two. Five years is far too few to say that it hurts, but nothing here
suggests that it helps. Later versions have not been replayed with AI yet. One of the six accounts in the
live test is run by ChatGPT.

## Download

Get the newest version from **[Releases](https://github.com/ara-mkr/Skaith/releases/latest)**.

| System | File | Install |
|---|---|---|
| Mac (Apple silicon) | `.dmg` | Open it and drag the app to Applications. |
| Windows 10 and 11 (x64) | `-setup.exe` | Run it. It installs for you alone and needs no administrator. |
| Ubuntu, Debian and relatives (x64) | `.deb` | `sudo apt install ./Skaith-linux-x86_64.deb` |
| Other Linux (x64) | `.tar.gz` | Unpack it and start `Skaith/Skaith`. |

The files of version 1.1.0 and older are called `quAIntitative`, from before the rename, and there is none for Windows.

**First start on a Mac.** The app is not signed with an Apple developer certificate, so macOS stops it once. Try to open it,
then go to **System Settings → Privacy & Security** and press **Open Anyway**.

**First start on Windows.** The installer is not signed either, so Windows may say it protected your PC. Press **More info**, then
**Run anyway**.

Everything it stores is in one folder: `~/Library/Application Support/Skaith` on a Mac, `%LOCALAPPDATA%\Skaith` on Windows and
`~/.local/share/Skaith` on Linux. Uninstalling leaves that folder in place.

## How to use it

**1. Test a strategy.** Open **Research** and press **Test** on one of the published strategies. No account or API key is
needed. You get a report that shows which checks it passed, which it failed, and why.

**2. Give it money.** On a report that you like, press **Start a space**. It now trades that simulated money on real prices,
inside a loss limit you choose.

**3. Connect an AI.** In **Settings**, add a model: Claude, OpenAI, Gemini or OpenRouter with a key, a Claude or ChatGPT
subscription through the company's own app, or a free local model through Ollama.

**4. Start an AI space.** Give it $50 to $250,000 of simulated money, pick who runs it, and watch what it does with it.

Spaces trade only while the app is open. For round-the-clock running, use the [server setup](docs/RUNBOOK.md).

## Features

<img src="docs/images/research.jpg" width="900" alt="The Research screen with eight published strategies, each graded from Strong to Does not hold up">

### AI spaces

- The models read the markets, their own past results and the lessons from earlier losses, then write strategies as exact rules.
- Their ideas compete against published and generated ones, on the earlier part of history only.
- A model may veto a strategy that passed. It cannot let through one that failed.
- A strategy also has to have added something, beyond luck, to simply holding US stocks.
- Survivors share the money by risk. Whatever they do not use is in US stocks. You can keep it in cash instead.
- A strategy that loses too much on its own trades is sold. A fall of the whole market does not count against it.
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

### Trade by hand

- Buy and sell simulated money yourself, at real prices. You are warned before a risky order.
- You get feedback on each closed trade and on your habits.
- A coach can answer, draw the important lines on the chart and talk with you. It cannot send an order. See [the coach](docs/COACH.md).

### Also in the app

- **Skaithbot.** Describe an idea in plain words. It becomes exact rules and gets tested. Figures that are not in a test result are flagged.
- **Charts** with moving averages, Bollinger bands, VWAP, RSI and MACD.
- **Activity log** of what happened and why.
- **Search or ask** from anywhere with ⌘K, or Ctrl K on Windows and Linux.
- **Stop trading**, one button, always on screen.
- **Your broker.** Single-strategy spaces can trade in your own Alpaca paper account. Connect it with keys, or sign in on Alpaca's own page.

## Real money

Off by default, and never for an AI space as a whole. To open a real-money space, all of this must be true, checked from
recorded facts:

- The strategy passed on the sealed data with a Sharpe of at least 1.0, and is not explained by luck or by trying many ideas.
- It ran for 30 trading days on paper, inside the range its backtest predicted, without hitting its loss limit.
- `HELIX_MODE=live` is set, the real-money account is connected separately and a passcode is set.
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
