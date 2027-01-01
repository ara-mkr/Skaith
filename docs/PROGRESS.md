# Skaith Build Progress

All **10 phases (0 → 9)** and everything after them are merged into `main`.

| Phase | Branch | PR | Status |
|---|---|---|---|
| 0 — Scaffolding | `phase-0-scaffolding` | #2 | Done (4/4 CI green) |
| 1 — Data layer | `phase-1-data-layer` | #3 | Done (4/4 CI green; live `ccxt` Kraken smoke test passed) |
| 2 — Backtesting engine | `phase-2-backtest-engine` | #4 | Done (4/4 CI green; **100% branch coverage on `fills.py`**) |
| 3 — Validation & anti-overfitting | `phase-3-validation` | #5 | Done (4/4 CI green) |
| 4 — Strategy library & ML | `phase-4-strategies-ml` | #6 | Done (4/4 CI green; honest WF report in `docs/STRATEGIES.md`) |
| 5 — AI layer | `phase-5-ai-layer` | #7 | Done (4/4 CI green) |
| 6 — Portfolio & risk engine | `phase-6-portfolio-risk` | #8 | Done (4/4 CI green; **100% branch coverage on `helix/risk/`**) |
| 7 — Execution & live loop | `phase-7-execution-live` | #9 | Done (4/4 CI green) |
| 8 — Dashboard | `phase-8-dashboard` | #10 | Done (4/4 CI green; `lightweight-charts` v5 + 7 routes + PWA) |
| 9 — Promotion gate & deployment | `phase-9-promotion-deploy` | #11 | Done (4/4 CI green) |
| UI Redesign — Trading Terminal (Loop 1) | `ui-redesign-terminal` | #12 | Done (4/4 CI green; flat TradingView/Vela workbench) |
| UI Polish — Multi-Chart & Power Tools (Loop 2) | `ui-terminal-v2` | #13 | Done (4/4 CI green; split grid, MACD, compare, CSV, resize, shortcuts, toasts) |
| Quant Spaces — Paper Sleeves & Auto-Cooldown | `feat-quant-spaces` | #14 | Done (4/4 CI green; + `127.0.0.1` CORS fix) |
| Production Hardening — Free Feeds, Firewall, Funding, Playbook, PWA | `feat-production-hardening` | #15 | Done (4/4 CI green) |
| AI Multi-Model Router — Ensemble, Local Discovery & Subscriptions | `feat-ai-router-ensemble` | — | Done; included in the next row |
| Real data, evidence engine, copilot, spaces, reviews, broker route, new interface, Mac app | `feat-pro-terminal` | See GitHub | Done; see the open items below |
| AI spaces, model pairs, subscriptions, OpenRouter, new name | `feat-ai-spaces` | See GitHub | Done; see the open items below |
| Trading by hand, coach and voice | `claude/voice-coach-dd6c71` | See GitHub | Done; see `docs/COACH.md` and the open items below |

## Merged together on 2026-12-22
The rename, the Windows app, the website, trading by hand, the trial results and the app redesign (phases 1, 2, and Research and
Settings from phase 3) were combined and merged into `main`. They were checked on a Mac only: GitHub Actions was not starting jobs
because of an account billing problem, so the Linux and Windows builds have not run on the combined code.

- `skaith.dev` is still not bought, so the README does not link to it.
- The README's screenshots are from before the redesign.

## Open after trading by hand
- Claps, "Hey <name>" and interrupting were tested in Chrome with a recorded microphone, not with a person in a room.
- The microphone inside the Mac and Linux apps has not been tried with a real voice.
- Stops are not checked while the app is closed.

## Open after `feat-ai-spaces`
- AI spaces have run real rounds with real models and prices, but no space has yet lived through weeks of trading. The
  first honest measure of any model is its forward result, and that takes time.
- The Claude subscription route is tested against recorded answers. The sign-in on the development computer had expired,
  so no live answer has come through it. The ChatGPT route has answered live.
- OpenRouter is tested against recorded answers, and its public model list was read live. No key was available.
- AI spaces use simulated money only.

## Open after `feat-pro-terminal`
- The broker route has only been tested against a fake broker. It needs an Alpaca paper key and a few days of running before anyone relies on it.
- Spaces have not yet run through a live market session.
- The Mac app is not signed or notarised, which needs a paid Apple developer account.
- Linux is built and tested by GitHub on Ubuntu 22.04 only, and Windows on Windows Server 2025 only. Nobody has used the Windows app
  on an ordinary Windows 10 or 11 computer yet.
- The Windows installer is not signed, so Windows warns about it.
- In a trial of 60 replayed spaces without AI, the first version grew 3.6% a year against 10.3% for holding SPY. AI did not change that.
  With unused money at work and a higher bar for strategies, 19 replayed spaces grew 10.6% a year against 8.6%, but the lead comes from
  2008 alone and is not proven. A live paper test of that version started on 24 December 2026, to be read on 23 January and 24 March
  2027. The README reports all of this under "Does it work?" and must be updated with that result.
- **What gets money, tested on 1926 to 1992** (`studies/picking/README.md`): choosing by the past record against the core works, funding everything
  does not. The bar now also asks that the edge has lasted, which changed nothing in the 19 replayed spaces. No new kind of strategy earned a place: what worked on old prices has faded since 1999.
  The core rule itself did not beat the market in those years. The live test of 24 December runs on frozen code from before this bar.
- **Making the core rule lag less** (`studies/core_rule/README.md`): the best of five changes looked good on old US prices and failed its one test on 21
  countries. The rule is unchanged. It did well there itself, but is still unproven.
- **The core rule failed its final test** (`studies/final_test/README.md`): 5.5% a year from 2019 to 2026 against 16.1% for SPY, with the same worst fall.
  The user opened the sealed prices on 24 December 2026. The user then chose to hold US stocks instead,
  which is the default for new AI spaces. A strategy must add to SPY to get money. Older spaces keep the rule.
- No other sealed data has been opened. That is the user's decision, once per strategy.

## External / User-Action Items Remaining
These items require user API keys, a live VPS, Chromium, or elapsed calendar trading days:
1. Live 10y daily / 2y 1m **Alpaca** data pull (`ALPACA_API_KEY` / `ALPACA_SECRET_KEY`).
2. 5 trading days unattended **Alpaca paper** soak (and ≥ 30 days paper trading before any live promotion).
3. Headless Chromium Playwright execution and Lighthouse ≥ 90 check against a running stack.
4. Fresh VPS provisioning test (< 15 min) + live `pg_dump` / restore verification following `docs/RUNBOOK.md`.
5. Opening the repo in a live GitHub Codespace.

## Layout tidy-up and new README
The largest Python modules are now packages and the largest web components are folders; imports from outside are unchanged.
Docstrings that only repeated a name were removed. `spaces/desk.py`, `api/main.py`, `api/services.py`, `web/lib/api.ts` and
the chart components are still large: open pull requests change them, so split them after those merge.

## App redesign, phase 1 of 4
The spec is `docs/UI_UX_PLAN.md`; its section 15 has the build order. Phase 1 (`ui/phase-1`) removes the generated look without
moving anything: one green, one type scale, an arrow cursor, a listbox and a menu of our own in place of native selects,
destructive actions behind a menu and a confirmation, the activity log in columns, loading skeletons, and a chart whose labels no
longer collide. It is based on `rename-skaith`.

- A skeleton waits 200 ms before it shows, but is not yet held for the 300 ms minimum in section 6.6.
- Disabled buttons do not yet say why (section 6.1).

### Phase 2, the shell
`ui/phase-2` is stacked on `ui/phase-1`. Every screen now sits in one frame: a sidebar that lists your spaces, a toolbar with the
screen's title and actions, panes that touch and scroll on their own, and a status bar. `web/components/ui/page.tsx` lays out a
screen, `web/components/shell/` holds the frame, and `web/lib/commands.ts` names everything a button, shortcut or menu can do.
On the Mac the app has a full menu bar and shares its title bar with the toolbar. It opens where it was left; Linux
remembers the size and the screen, not the position.

- From section 4.5, not done yet: the Dock badge and the optional menu bar item.
- The Linux menus are built from the same list but have not been opened on Linux.

### Phase 3, the screens
One branch for each screen, all starting from `ui/phase-2`.

- **Research** (`ui/phase-3-research`): one sortable table in place of the eight cards, with strategies, reports and searches as
  views in the toolbar. The chosen strategy is explained in the inspector. `Enter` tests it and `⌘D` edits a copy. Each row's line
  shares one time axis, shows the benchmark behind it, and hatches the data that is still sealed. A test that is running is picked
  up again when you come back to the screen. `web/components/ui/sort.tsx` sorts any table and remembers the order.

### Phase 3, Report
The verdict comes first and largest, with one line of advice and then every check, the failures first. The drawdown sits under the
growth chart on the same dates, with one crosshair for both. The figures show how far the strategy is from its benchmark. The toolbar
takes over the verdict once it has scrolled away.

### Phase 3, Chart
One toolbar with a symbol search (`/`) and menus for the chart type, indicators and comparison, a rail for the drawing tools, and a
watchlist that sorts and can be put in any order. The latest 500 bars show first and the rest load behind them without moving the
view. RSI and MACD have a pane and a scale of their own. `/trade` uses the same chart, so check both after changing `ChartPane`.

- Price levels are still forgotten when the symbol changes.

### Phase 3, Desk and first run
The total follows the crosshair, the lines are named at their ends, and a range switch sits in the toolbar. The table sorts and shows
how much of its loss limit each space has used. An empty desk shows three steps that tick themselves off. When the engine stops
answering, a bar says so on every screen and the last figures stay, with their time.

### Phase 3, Space
Holdings show the gain in money and percent with a total pinned below, and sort. The chart has the same ranges as the desk
(`components/useCurve.tsx`) and its figure follows the crosshair. The loss review is a tab, and a stopped space opens on it. Selling
everything asks with the number of holdings and what they are worth.

### Phase 3, AI space and Spaces
An AI space has three views in the toolbar. Overview has the bar of money left above the floor, the value, the strategies it runs and a
timeline of what it did, each line linked to its report or research round. Research shows a round and every idea in it. Outlook shows
the simulated outcomes. The parts are in `components/ai-spaces/`. Spaces is one table of every space, with who runs it.

- Section 5.3 asks for an approval card. Nothing in the engine waits for a decision from the user, so there is none.

### Phase 3, Copilot and Activity
The copilot starts with the message box and three questions taken from your own reports and spaces. A result opens beside the talk. An
answer can be stopped at once with `Esc`: the talk is let go and a late reply is dropped. `↑` in an empty box edits the last question,
which replaces it and its answer. Activity filters by text (`⌘F`), kind and day, exports what is on show as CSV, and shows the full
record in the inspector. It reads the latest 2,000 entries.

### Phase 3, Settings
`ui/phase-3-settings`: categories on the left and one pane on the right, each with its own address (`/settings?pane=broker`), so the
status bar opens the setting it talks about. Every model and the broker is a row with its state. A key field is only there while a
key is being typed, and saving one tests it at once. Appearance has row height, a blue and orange palette, and reduced motion.

- Desk limits have a category of their own, which section 5.9 does not list.

## App redesign, phase 4 of 4
The second mouse button, or the menu key, opens a menu on spaces, holdings, strategies, reports and the chart (`showMenu` in
`components/ui/context-menu.tsx`). Anything that sells only opens the space, which asks there. The palette runs actions as well as
going places, and puts recent choices first. `?` lists every shortcut. Prices light up once when they change, pressing a total copies
it, and relative times keep up and show the exact time on hover.

Hide balances is in Settings and the palette. `money()` in `lib/format.ts` is for the person's own money and follows it, and `held()`
does the same for share counts. `dollars()` is for amounts that say nothing about the person, such as a backtest's.

The toolbar's tabs and button labels follow the toolbar's own width (the container `bar` in `AppShell.tsx`), not the window's, since
the sidebar takes a share of it. Use `Views` and `ActionLabel` from `components/ui/toolbar.tsx` for new ones.

The coach no longer scrolls the Trade page down past its chart on load. In a narrow window the page still follows a new reply.

Built after phase 4, on `feat/redesign-leftovers`:
- Lists share `components/ui/data-table.tsx`. A right-click on a heading moves, hides or resets columns, headings can be dragged, and
  their right edge resizes. The choice is kept per list. `Space` previews a row, with the columns that do not fit.
- Spaces and AI spaces can be renamed (`PUT /spaces/{id}/name`, `/missions/{id}/name`). A job now carries the id of what it works
  on in `subject`, because a name can change while a round is running.
- A message can offer `Undo`: after a rename and after a pause. Real money never restarts from a message. Errors stay until dismissed.
- "Hide balances" also covers the notifications window, messages, and the computer's own notices. The engine writes those, so the
  page tells it (`hide_amounts`). Telegram alerts keep their amounts.
- Reports print on white with their rules and figures, and the Mac's print dialog saves a PDF. The Linux app cannot print, so it does
  not offer it.
- Mac only: a badge on the Dock icon, and an optional menu bar item with today's change in percent. Sounds are optional everywhere.
- After ten minutes or more without the clock being looked at, the app fetches everything again and says what happened meanwhile.
- `web/lib/changes.ts` holds a few lines for each version, shown once after an update. A test fails when
  the version being built has none. Someone counts as updating when the app already holds work, since 1.1.0 left nothing behind to
  compare with. `docs/releases/` holds the longer notes for the release page.

Still not built:
- `Undo` for anything beyond renaming and pausing. Selling, closing and removing ask first instead.
- The badge and a menu bar item on Windows and Linux.

## Signing in at Alpaca
Settings, Broker can sign in at Alpaca and shows what is in the account. See `docs/DECISIONS.md`, 31 December 2026.

- Never completed with a real Alpaca app: it was tested against recorded answers, and with an invented token that Alpaca's paper server refused.
- Alpaca's documentation does not say whether it accepts a return address on 127.0.0.1. Check this when registering the app.
- The return address holds the port. If port 47615 is taken, the desktop app uses another one and Alpaca refuses the sign-in.
- All six live paper tests stopped when the Mac shut down on 25 December 2026 at 19:52 New York time. Four (`~/skaith-forward-trial-chatgpt`,
  `-free`, `-core` and `-stocks`) were resumed on 31 December at 14:13, and each logged the gap of 8,301 minutes in its `outages.jsonl`. Their reviews
  have to count it. The weekly rounds that fell due in the gap ran late, on the day of the restart.
- The other two are held back on purpose. A round was already due in both, and without its models a space thinks by rules alone, which spoils it:
  `-claude` because Claude Code is signed out, and the first test because `qwen3.5:4b` and `qwen3.5:2b` are no longer in Ollama.
- Nothing restarts a live test after the computer restarts.
- The arena (`~/skaith-arena`) stopped on 24 December, 12 minutes after it started, for a reason that is not known.

## The look, the phone page and always-on (`ui/quiet-instrument`)
- Colour and type follow `docs/UI_STUDY.md`; the values are in `docs/UI_UX_PLAN.md` section 3.
- Settings, Phone switches on a read-only page for a phone. Checked in Chrome at a phone's size, not yet on a real phone.
- `helix always-on` and `trials/forward.sh keep` hand paper trading to macOS. Checked with a dummy job that was killed and came back. No live test has
  been handed over yet: that is the user's decision, and the gap since 31 December 16:20 has to be counted in their reviews.
- On Linux and Windows the phone page works, but always-on is for the Mac only.
- The desk and the chart are one screen (`components/chart/TradingChart.tsx` with `components/desk/DeskPanel.tsx` under it). `components/shell/TopBar.tsx`
  replaced the sidebar, and `⌘\` no longer does anything. The Mac window's buttons now sit over the top bar, which has not been seen in the built app yet.

## The watcher (`feat/watcher`)
`core/helix/eye/` reads, judges and scores; `web/app/watcher` shows it. It runs in a thread of its own on the computer that trades. Not yet done: an
account that trades on proven sources.

## More sources for the watcher (`claude/watcher-more-sources-c4d040`, built on `feat/watcher`)
`core/helix/eye/more.py` holds them and joins them to the watcher. Settings, News sources has the SEC's contact address and the podcasts switch, and `/listen`
turns a shared browser tab into text. `docs/DECISIONS.md` says which sources may not be used and why.
- SEC filings were read for real on 1 January 2027. They start once an address is saved in Settings, News sources.
- Listening to a tab was tested in Chrome with a page that speaks known sentences, not yet with a live stream.
- The Watcher screen has no link to `/listen` yet. It is reached from Settings.
- **Running:** five models and a coin race on the same news with simulated money (`trials/watch_race.sh`, rules in `studies/watch_race/README.md`). It counts from
  4 January 2027 and is judged on 2 July 2027. `trials/watch_race.sh status` shows where it stands.
- **Running:** the fast lane (`trials/fast_lane.sh`, rules in `studies/fast_lane/README.md`). It reads company filings a minute or so after the SEC shows them, and the
  same calls are made again an hour later, to see whether being quick pays. Same start and same day of judgement as the race.
