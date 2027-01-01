# Skaith app: UI and UX plan

This is the spec for making the app in `web/` and `desktop/` look and behave like a serious desktop trading tool.
The website is already good. The app should take its confidence, type and colour from the website, not its spectacle.

- [0. Rules for whoever builds this](#0-rules-for-whoever-builds-this)
- [1. Why the app looks vibe coded today](#1-why-the-app-looks-vibe-coded-today)
- [2. Direction](#2-direction)
- [3. Design tokens](#3-design-tokens)
- [4. The shell](#4-the-shell)
- [5. Screens](#5-screens)
- [6. Components](#6-components)
- [7. Cursors and pointer behaviour](#7-cursors-and-pointer-behaviour)
- [8. Keyboard, menus and small features](#8-keyboard-menus-and-small-features)
- [9. Icons](#9-icons)
- [10. Motion](#10-motion)
- [11. Words](#11-words)
- [12. Accessibility](#12-accessibility)
- [13. Banned: the AI slop catalogue](#13-banned-the-ai-slop-catalogue)
- [14. Overcorrection traps](#14-overcorrection-traps)
- [15. Build order and definition of done](#15-build-order-and-definition-of-done)
- [16. References](#16-references)

---

## 0. Rules for whoever builds this

1. Read sections 1, 2 and 13 before touching any UI file.
2. **Nothing in section 13 may appear in the app.** Not as a placeholder, not "for now". If a design seems to need one, the design is wrong.
3. Use only the tokens in section 3. No new hex value, font size, radius or spacing step without adding it to section 3 first.
4. Build the shell (section 4) before polishing screens. Layout is most of the problem.
5. Every screen is checked by screenshot at 1380×880 (the window's default size) and 900×600 (its minimum) before it is called done.
6. Real data only in every screenshot and state. No invented numbers, names or testimonials. `AGENTS.md` still applies.
7. References are for studying structure and behaviour. Never copy another product's assets, icons, logo or exact look.

---

## 1. Why the app looks vibe coded today

Audited on 22 December 2026, at 1440×900, on branch `rename-skaith`.

The app is not the worst kind of slop: there are no purple gradients, no emoji and no glow, and numbers already use tabular figures.
The problem is the second kind: **everything is a default, and nothing has rank.**

| # | What is on screen | Where | Why it reads as generated |
|---|---|---|---|
| 1 | A labelled sidebar of seven stock Lucide icons (`LayoutDashboard`, `FlaskConical`, `Layers`, `ScrollText`, `Settings`) | `web/components/AppShell.tsx` | The exact set and layout every generated dashboard ships with |
| 2 | Pages follow one recipe: huge `h1`, buttons top right, a paragraph explaining the page, then bordered rounded boxes | `web/components/ui/page.tsx` | A web page template. Desktop tools do not introduce themselves on every screen |
| 3 | Chart, tables and empty states each sit in their own bordered rounded box, floating in a wide margin | Desk, Spaces, Space, Research | "Card kit". The boxes add edges, not structure |
| 4 | Type sizes of 12, 12.5, 13, 13.5 and 14px used side by side (`text-[13px]` 47 times, `text-[13.5px]` 34 times) | all of `web/` | No scale. Sizes that nearly match look like accidents |
| 5 | Two almost identical greens: brand `#12b374` and gain `#2fae8f` | `web/app/globals.css` | Reads as a mistake, and the colour has no single meaning |
| 6 | The primary button is white, while the website's is green | `button.tsx` vs `site/style.css` | App and website look like two products |
| 7 | `Pause`, `Sell everything` and `Real money` are three identical outlined buttons | Space page | The most destructive action has the same weight as the mildest |
| 8 | The activity log prints raw records: `name Trend and momentum, symbol DBC, side buy, quantity 175.4039, price 28.81, cost 0.2527, reason ...`, with a separate `Approve symbol DBC` row for each | Activity | Debug output shipped as UI |
| 9 | Ten native `<select>` elements with the operating system's chevrons | Settings, chart, editor, dialogs | The fastest "unstyled web form" tell there is |
| 10 | Copilot opens as a centred slogan over four full-width suggested prompts | Copilot | The standard AI chat empty state |
| 11 | Settings is one narrow column using about half the window | Settings | A web form, not a preferences window |
| 12 | The same day change appears three times: top bar, hero figure, sentence under it | Desk | Filler. Repeating a number does not add weight |
| 13 | `cursor: pointer` on every button | `globals.css` | Browser behaviour inside a desktop app |
| 14 | Eight research cards of paragraph text, each repeating `Test` and `Edit a copy` | Research | A marketing grid where a sortable table belongs |
| 15 | On the chart, the `2022` year label is cut to `022`, fill labels collide with the price scale and watchlist names truncate | Chart | Unfinished detail on the most important screen |
| 16 | While loading, the chart and report show one line of grey text on an empty page | Chart, Report | No skeleton. It looks broken before it looks busy |
| 17 | A native title bar sits above a web page | `desktop/helix_app.py` | "Website in a window" |

What is already good and must survive: the sealed-data hatch on the report chart, the evidence strength bars, tabular figures,
honest empty results ("Nothing good enough"), the `⌘K` palette, the always-visible stop button, signed numbers that do not
depend on colour, and reduced-motion support.

---

## 2. Direction

**Skaith is an instrument, not a dashboard.** A person leaves it open all day and glances at it. The model is a trading
terminal crossed with a modern desktop agent app:

| Borrow from | What exactly |
|---|---|
| TradingView desktop | One window of docked panes split by hairlines, a thin toolbar over the chart, a right watchlist rail, range buttons along the bottom, a status line |
| Koyfin | Density, many small titled panels, an icon rail, the AI as a right-hand panel beside the data |
| Linear | A sidebar dimmer than the content, fewer and smaller icons, keyboard first, borders you feel rather than see |
| Claude and Codex desktop apps | The sidebar lists your live objects (sessions there, spaces here); a side panel holds the artefact under discussion |
| Meta Muse | When an agent wants to spend or send, it shows one clear approval card with the facts and two buttons |
| MausBot | Agents shown as named things with a visible state, and a list of routines with last and next run |
| macOS Human Interface Guidelines | Window chrome, menus, shortcuts, arrow cursor, System Settings layout |

Three rules decide every argument:

1. **One thing per screen is loudest.** On Desk it is total equity; on Report it is the verdict; on Chart it is the chart.
2. **Chrome recedes.** Navigation, toolbars and labels are quieter than data.
3. **A sentence in the interface has to earn its place.** If the layout can say it, delete the sentence.

The one signature: **the seal**. Locked, unseen data drawn as a hatched region with a lock is something only Skaith has.
Keep it, and use it wherever sealed data exists (report chart, strategy rows, research table). Do not add a second gimmick.

---

## 3. Design tokens

Put these in `web/app/globals.css`, replacing the current `:root`.

> **The desk is a trading screen, since the evening of 31 December 2026.** The owner compared three directions and picked it. One top bar replaced the
> sidebar. `/` and `/chart` are the same screen: candles, the watchlist beside them, and the account under them in tabs (Strategies, Holdings,
> Latest trades, Total, Log). This replaces sections 4.1, 4.2 and 5.1 and the desk part of 5.6. Rows are 28px, table text 12px, candles are filled.

> **Changed on 31 December 2026**, after measuring 52 products (`docs/UI_STUDY.md`). Sections 3.1 and 3.2 below are the new values.
> Where an older line elsewhere in this plan disagrees (Archivo and its widths, a green primary button, green-tinted greys, a gold
> seal), this section wins.

### 3.1 Colour

| Token | Value | Used for | Contrast on `--ground` |
|---|---|---|---|
| `--sidebar` | `#0d1117` | Top bar and status bar |  |
| `--ground` | `#0d1117` | Everything else: content, toolbar, table headers |  |
| `--panel` | `#131a24` | Notes |  |
| `--raised` | `#1b2332` | Hovered row, selected segment, input fill |  |
| `--overlay` | `#182030` | Menus, popovers, dialogs |  |
| `--line` | `#1f2835` | Hairlines |  |
| `--line-strong` | `#354153` | Input and secondary button borders |  |
| `--ink` | `#eef1f6` | Primary text, the primary button, your own line on a chart | 16.7:1 |
| `--soft` | `#b6bfcc` | Secondary text | 10.2:1 |
| `--muted` | `#818c9c` | Labels, axes, times, benchmarks | 5.6:1 |
| `--brand` | `#12b374` | Logo, and the dot of something that runs | 7.0:1 |
| `--up` | `#1ac98a` | Gains, buys, rising candles | 8.8:1 |
| `--down` | `#f6505f` | Losses, stops, destructive actions | 5.6:1 |
| `--warn` | `#e5ab3f` | Needs attention, real money | 9.2:1 |
| `--seal` | `#a3aab5` | Sealed data, with the hatch and a lock | 8.1:1 |
| `--focus` | `#7f9cf5` | Keyboard focus ring only | 7.2:1 |

Rules:

- **Greys are slate**, a cool dark blue-grey. The owner chose this over pure grey and over two other directions on 31 December 2026.
- **Green and red are about money**, and red also about harm. A grade, a passed check or a saved setting is grey or ink.
- The primary button is ink on ground. At most one on a screen.
- Panes share one background and are split by hairlines. A toolbar or table header is not a band of its own.
- Status is a 6px dot plus a word in `--soft`.
- No gradients. `--line-strong` is not enough where a border is the only sign of a control; use `--muted`.
- The blue and orange palette in Settings swaps `--up` and `--down`. Signs stay in every mode.

### 3.2 Type

The system's own face: San Francisco on a Mac and iPhone, Segoe UI on Windows. One width. Two weights: 400 and 500.

| Token | Size / line | Used for |
|---|---|---|
| `text-axis` | 11 / 14 | Chart axes, status bar only |
| `text-meta` | 12 / 16 | Table headers, times, hints |
| `text-body` | 13 / 20 | Everything by default, screen titles included |
| `text-section` | 15 / 20 | Headings inside a long screen |
| `text-figure` | 24 / 28 | A space's value, a report's verdict |
| `text-hero` | 32 / 40 | Total equity on Desk |

Weight 500 is for names and the one value a row is about. Nothing is heavier. Sentence case, never all caps. Tabular figures everywhere.

### 3.2b Line charts

- Placed by time, never by sample. Days without readings are dotted.
- The scale is on the right, with the newest value of each line as a tag on it.
- Ticks fall on round moments: midnight, the first of a month, January.

### 3.3 Space, size, shape

- Spacing steps: `2, 4, 8, 12, 16, 24, 32, 48`. Nothing else.
- Control heights: `24` (in tables), `28` (default), `32` (dialog and primary actions).
- Row heights: compact `28`, default `32`, comfortable `36`, as a setting.
- Toolbar `44`, status bar `24`, sidebar `216` (collapsed `52`), right inspector `300`.
- Radius: `4` chips, `6` controls, `8` menus and dialogs, `0` for panes. Never a pill except the Paper / Real money badge.
- Shadow: only on things that float (menu, popover, dialog, toast): `0 8px 24px rgb(0 0 0 / .45), 0 0 0 1px var(--line-strong)`. Panes never have shadows.

---

## 4. The shell

### 4.1 Layout

```
┌──────────────┬──────────────────────────────────────────────────────────────┐
│ ● ● ●        │ Desk        [1D 1W 1M All]      $44,935  Paper  ⌘K  ◔  Stop  │ toolbar 44
│              ├─────────────────────────────────────────┬────────────────────┤
│ Desk      ⌘1 │                                         │                    │
│ Copilot   ⌘2 │  main pane                              │  inspector  (⌘I)   │
│ Research  ⌘3 │  (chart, table or report)               │  limits, stats,    │
│ Chart     ⌘4 │                                         │  holdings          │
│ Activity  ⌘5 ├─────────────────────────────────────────┤                    │
│              │  lower pane, resizable                  │                    │
│ Spaces     + │  (holdings, fills, log)                 │                    │
│ ● Balanced  −0.2%                                      │                    │
│ ● Trend     −0.2%                                      │                    │
│ ● Crypto     0.0%                                      │                    │
│ Settings  ⌘, │                                         │                    │
├──────────────┴─────────────────────────────────────────┴────────────────────┤
│ Paper   Prices 12 s ago   US market closes in 2h 14m   Engine: trading  1.1 │ status 24
└─────────────────────────────────────────────────────────────────────────────┘
```

Rules:

- Panes touch. They are separated by a 1px `--line`, never by gaps and rounded boxes.
- No page scrolls as a whole on Desk, Space or Chart. Panes scroll on their own.
- Pane sizes are draggable and remembered.
- Delete the large page `h1` and the explanatory paragraph under it. The toolbar shows the title at `t-section`.
- **Spaces live in the sidebar** with a status dot and today's change, like sessions in an agent app. The Spaces page becomes the list you get by clicking the `Spaces` heading.
- Below 1100px wide the inspector becomes a drawer. At 900px the sidebar collapses to the rail.

### 4.2 Sidebar

- Background `--sidebar`, text `--soft`, active item `--raised` with `--ink`. No green icon on the active item.
- Item height 28, 8px side padding, shortcut shown on hover in `--muted`.
- The wordmark is small (18px high) under the traffic lights, or left out: the Dock already says which app this is.
- `⌘\` collapses it to a 52px rail.
- The engine status text at the bottom moves to the status bar.

### 4.3 Toolbar

Left: view title, or breadcrumb (`Research / Sector rotation`). Middle: view switchers. Right, in a fixed order that never
changes between screens: view actions, account value, Paper or Real money badge, search, notifications, Stop.

`Stop` stays where it is today on every screen. It is the only red thing in the toolbar.

### 4.4 Status bar

Left to right: money mode, price freshness (turns `--warn` when stale), market session with countdown, engine state, model
in use, app version. Each item is clickable and opens the matching setting or log. This is one of the cheapest ways to
look like a real tool.

### 4.5 Native window

- macOS: content runs under a transparent title bar with the traffic lights inside the sidebar. Done in
  `desktop/mac_window.py` and checked with a real pointer: dragging, double-click to zoom and full screen all work. The web
  view gets every click, so the page has to say when an empty part of the toolbar is pressed.
- Linux: keep the system frame.
- A real menu bar: Skaith, File, Edit, View, Go, Trading, Window, Help. Every shortcut in section 8 appears in a menu.
- Restore window size, position, pane sizes and the last screen on launch.
- Dock badge for unread notices; optional menu bar item showing today's change and a `Stop trading` entry.

---

## 5. Screens

### 5.1 Desk

```
 toolbar: Desk   [1D 1W 1M All]
┌─────────────────────────────────────────────────────┬───────────────────┐
│ $44,935                                             │ Allocation        │
│ −$65.28 (−0.14%) today     89% invested             │ IEF   23%  ████   │
│                                                     │ TLT   13%  ██     │
│  equity chart: you (ink) vs benchmark (muted),      │ Cash  11%  ██     │
│  labels at the line ends, no box                    ├───────────────────┤
├─────────────────────────────────────────────────────┤ Recent            │
│ Space   Status   Value   Today   Since start  Limit │ fills, grouped    │
└─────────────────────────────────────────────────────┴───────────────────┘
```

- Equity at `t-hero`, once. Delete the sentence under it. The toolbar hides its account value on this screen.
- Hovering the chart changes the hero figure to that moment's value; leaving restores it.
- The legend is replaced by labels at the end of each line.
- "Below peak" becomes a small bar showing distance to the loss limit: that is the number that matters.
- Columns sort on click. Rows open on click and have a context menu.

### 5.2 A space

- Toolbar: `Pause` (secondary), and a `⋯` menu holding `Sell everything…` and `Real money…`. The two dangerous actions are
  never one click from a resting mouse.
- `Sell everything…` opens a dialog with the count and value: "Sell 5 holdings worth $24,963?" and a red `Sell everything`.
- Right inspector: loss limits as bars, evidence strength, start date and amount, the strategy's rules.
- Lower pane tabs: `Holdings`, `Fills`, `Log`, `Review`.
- The gain column also shows percent. A total row is pinned at the bottom.

### 5.3 AI space

- The header reads like an agent, not an account: name, model, state ("Writing strategies", "Testing 12 of 40", "Holding cash").
- A visible **life line**: money left above the floor, as a single horizontal bar with the floor marked. This is the product's drama; give it the top of the screen.
- A timeline of what it did, in plain sentences, newest first, with the evidence one click away.
- When it needs a decision, use an approval card: what, how much, why, `Deny` and `Approve`. Never a toast.

### 5.4 Research

- One table for the built-in strategies, not eight cards: Strategy, Idea (one line, truncated), Evidence, Sharpe, Return, Worst fall, Sealed, sparkline.
- Selecting a row fills the inspector with the full description and citation. `Enter` tests it. `⌘D` edits a copy.
- Tabs in the toolbar: `Strategies`, `Reports`, `Searches`.
- Toolbar actions: `Search for a strategy` (secondary), `Build a strategy` (primary).
- Sparklines share a time range and show the benchmark as a faint second line. A line with no scale is decoration.

### 5.5 Report

- Verdict first and largest: strength bars, word, and a **checklist** of the checks with pass or fail marks. Replace the "Failing: a, b, c. Do not put money..." paragraph with that list plus one line of advice.
- Rules in their own inspector section, one per line, not mixed into body text.
- The stats table gets a third column: difference from the benchmark.
- The growth chart is the widest thing on the screen and keeps the seal. Drawdown goes below it on the same time axis, not behind a toggle.
- A sticky header keeps the name, verdict and `Start a space` visible while scrolling.

### 5.6 Chart

- Keep TradingView Lightweight Charts and its attribution.
- One toolbar: symbol button (opens search, `/`), timeframe segmented control, chart type menu, `Indicators` menu, `Compare` menu (replaces the native select), then icon buttons with tooltips on the right.
- Range buttons (`3M 1Y 3Y All`, `Log`) move to the bottom edge of the chart, as TradingView does.
- A thin left rail for the drawing tools that exist (level, magnet), so the active mode is visible.
- Watchlist: symbol and short name, last price, change percent. Drop the sparkline below 260px wide. Resizable, sortable, drag to reorder.
- Fix the clipped year label and the fill labels that collide with the price scale.
- Loading: draw the grid and a skeleton watchlist at once; request 500 bars first and backfill the rest (the screen asks for 5000 today).

### 5.7 Copilot

- Left: conversation list with titles and dates, `⌘N` for new.
- Empty state: the composer in the middle of the pane with three short starters as small buttons below it, drawn from the
  person's own context ("Test a dip buy on QQQ", "Why did Sector rotation fail?"). No slogan, no paragraph.
- The limit ("research only, cannot place orders") becomes a short line under the composer.
- Answers that contain a strategy or a result render a **report card** that opens in a right panel, so the chat and the evidence sit side by side.
- While working, show the step: "Reading 8 years of QQQ", "Running 13 checks (6 done)". Never three bouncing dots.
- `Enter` sends, `⇧Enter` adds a line, `Esc` stops the run, `↑` edits the last message.

### 5.8 Activity

One row per event, in columns, grouped under day headings:

| Time | Event | Space | Symbol | Quantity | Price | Why |
|---|---|---|---|---|---|---|
| 09:33 | Bought | Trend and momentum | DBC | 175.40 | 28.81 | Ranked 1 of 8 (+7.4%) |

- The risk approval is folded into its fill (a check mark, with detail on hover).
- Refusals and stops stand out with `--warn` or `--down` on the event word only.
- Filter chips, text search, date jump, `Export CSV`. Clicking a row opens the raw record in the inspector, so nothing is hidden.

### 5.9 Settings

- Two panes like macOS System Settings: categories on the left (`Models`, `Broker`, `Data`, `Notifications`, `Appearance`, `Security`, `About`), one pane on the right, at most 640px wide.
- Each model or key is a row: name, state dot, `Connect` or `Replace…`. No wall of empty inputs and dead `Save` buttons.
- Keys save on submit, show the last four characters only, and offer `Test connection` with a real result.
- Appearance: density, colour-blind palette, reduce motion, hide balances.

### 5.10 First run, empty, error

- First run: three steps in one panel (test a strategy, connect a model, give it money), each ticking when done. It disappears for good afterwards.
- Every empty state: one line saying what will be here, one button. No illustration, no card around it.
- Every error: what failed, why, what to do, and a `Retry`. Keep the last good data on screen and mark it stale.
- Engine down: a bar across the top of the content, not a page of spinners.

---

## 6. Components

### 6.1 Buttons

| Kind | Looks like | Use for | Limit |
|---|---|---|---|
| Primary | Green fill, `--on-brand` text | The one thing this screen is for | One per screen |
| Secondary | 1px `--line-strong`, transparent | Most actions | |
| Ghost | No border; `--raised` on hover | Toolbar and row actions | |
| Destructive | Red text; red fill only inside the confirm dialog | Sell, delete, stop | Never primary at rest |
| Icon | 28×28 ghost, always with a tooltip and `aria-label` | Toolbar tools | Only for icons people already know |
| Segmented control | Joined options, selected is `--raised` | Timeframe, filters, 2 to 6 choices | One line, never wraps |
| Toggle button | Ghost that stays `--raised` when on | Log scale, magnet | |
| Menu button | Label plus small chevron | Indicators, chart type, compare | |
| Split button | Action plus chevron | `Test`, with `Test with double costs` behind the chevron | Rare |
| Text link | Underlined on hover, pointer cursor | Goes to another place | Never for actions |

Every button has every state:

| State | Treatment |
|---|---|
| Rest | As above |
| Hover | Background one step lighter, 0ms in, 100ms out |
| Pressed | One step darker, no scale animation in the app |
| Focus visible | 2px `--brand` ring, 2px offset, keyboard only |
| Disabled | 45% opacity, and a tooltip saying why |
| Busy | Spinner replaces the icon, label stays, width does not change |
| Done | For copy and save: label says `Copied` or `Saved` for 1.5s |

Labels are a verb and an object ("Start a space", "Build a strategy"). Add `…` when the button opens something that asks
for more. No icons on text buttons unless the icon replaces a word.

### 6.2 Inputs and pickers

- Replace all ten native `<select>`s with one listbox component: typeahead, arrow keys, check mark on the current value.
- Inputs: `--raised` fill, 1px `--line-strong`, label above, help below, error replaces help and names the fix.
- Money fields: currency inside the field, tabular, select all on focus, `↑`/`↓` to step, `⇧` for ten steps.
- Never block paste. Never clear a form after an error.

### 6.3 Tables

- Header 28px in `--panel`, sticky, `t-meta`, with a sort arrow only on the sorted column.
- Numbers right-aligned, text left-aligned, headers aligned with their column.
- Same decimals down a column.
- Row hover `--raised`; the selected row has a 1px inset outline. **No coloured left bar.**
- Row actions appear on hover and are also in the context menu.
- Columns can be resized, hidden and reordered, and the choice is remembered.

### 6.4 Charts

- No box. The grid is faint horizontal lines only.
- Price scale on the right, crosshair with value and time tags on the axes, legend values that follow the crosshair.
- Your series in `--ink`, benchmark in `--muted`. Green and red only for gain and loss.
- Drag to zoom, double-click to reset, scroll to pan.

### 6.5 Overlays

- **Tooltip:** 500ms before the first, none between neighbours, shows the shortcut.
- **Menu and context menu:** 28px rows, shortcut right-aligned, destructive items last after a divider, type to jump.
- **Popover:** for quick settings. Closes on outside click and `Esc`.
- **Dialog:** only for decisions and short forms. Focus is trapped and returns where it came from, `Esc` cancels, `Enter` does not trigger a destructive button.
- **Toast:** bottom right, above the status bar, 5s, pauses on hover, has `Undo` where undo is real. Errors do not dismiss themselves.

### 6.6 Waiting

- Show nothing for 200ms. Then a skeleton shaped like the result. Once shown, keep it at least 300ms.
- Long jobs (a search, a test) show a step name and a count, can be cancelled, and survive leaving the screen.
- A spinner only inside a button or a small row.

---

## 7. Cursors and pointer behaviour

This is a desktop app, so it behaves like one. Delete the `button:not(:disabled), summary { cursor: pointer; }` rule in `globals.css`.

| Where | Cursor |
|---|---|
| Buttons, tabs, nav items, menu items, table rows, toggles | `default` (arrow) |
| Text links and anything that leaves the app | `pointer` |
| Text fields, and prose a person might copy | `text` |
| Chart plot area | `crosshair` |
| Chart panning | `grabbing` while dragging |
| Draggable rows and tabs | `grab`, then `grabbing` |
| Pane dividers | `col-resize` / `row-resize`, with a 6px hit area on a 1px line |
| Price scale | `ns-resize` |
| Time scale | `ew-resize` |
| Disabled controls | `default`, with a tooltip. Not `not-allowed` |

Also:

- `user-select: none` on the sidebar, toolbar, tabs and buttons. Numbers, messages, logs and rules stay selectable.
- Hit targets at least 28×28 with no dead gaps between rows.
- Hover may reveal extra actions but is never the only way to reach them.
- `overscroll-behavior: none` stays.

---

## 8. Keyboard, menus and small features

### 8.1 Shortcuts

| Keys | Does |
|---|---|
| `⌘K` | Palette: go, run an action, or ask |
| `⌘1` to `⌘5` | Desk, Copilot, Research, Chart, Activity |
| `⌘,` | Settings |
| `⌘N` | New space, strategy or conversation, by screen |
| `⌘\` | Show or hide the sidebar |
| `⌘I` | Show or hide the inspector |
| `⌘[` `⌘]` | Back and forward |
| `⌘F` | Filter the table in view |
| `⌘R` | Refresh data |
| `J` `K` or arrows | Move through rows; `Enter` opens; `Space` previews |
| `/` | Symbol search on the chart |
| `1` to `6` | Timeframe on the chart |
| `⌘⇧.` | Open the Stop dialog (never stops without confirming) |
| `?` | Shortcut sheet |
| `Esc` | Close, then deselect |

Single keys do nothing while a text field has focus.

### 8.2 The palette

It runs actions, not only navigation: `Pause Balanced core`, `Test Sector rotation`, `Compare SPY with QQQ`,
`Hide balances`. Group results (Actions, Spaces, Reports, Symbols, Ask), show each shortcut, rank recent choices first,
and open with **no animation**.

### 8.3 Context menus

- Space: Open, Open chart, Pause, Rename…, Copy value, Sell everything…
- Holding: Open chart, Copy symbol, Show fills
- Report: Start a space, Duplicate strategy, Export PDF, Copy link
- Chart: Add level here, Reset view, Copy price, Export CSV

### 8.4 Small things that separate a tool from a demo

1. A price change flashes its cell background for 600ms, once.
2. Click a number to copy it, with a `Copied` tooltip.
3. "Hide balances" replaces money with `••••` for screen sharing.
4. Every timestamp shows the exact time and zone on hover.
5. Relative times update while the app is open.
6. Stale data is marked, never silently shown as current.
7. Market open or closed, with a countdown.
8. Each screen remembers sort, filter, range and scroll.
9. After sleep, refresh quietly and summarise what happened while you were away.
10. The window title shows the screen and symbol.
11. A "What changed" note after an update, shown once, dismissible.
12. Log file and data folder reachable from the Help menu.
13. `Report a problem…` in Help, which opens the GitHub issue form.
14. Optional notification sounds, off by default.
15. Undo for anything that can be undone; a real confirmation for anything that cannot.

---

## 9. Icons

The stock set is one of the loudest tells. In order of preference:

1. **Text first.** The sidebar works with labels and shortcuts alone. Space items use a status dot.
2. If nav icons stay, **draw five** that share the logo's candle geometry: 16px grid, 1.5px stroke, square ends.
3. For universal actions (search, close, chevron, bell, download) keep one library. Lucide is fine for these and only these.

Rules: 16px in toolbars, 14px in rows. One stroke weight. No icons in coloured tiles or circles. No icon beside every
heading. No sparkle, wand, rocket, brain, robot, flask or lightning bolt. An AI is indicated by the model's name.

---

## 10. Motion

| What | Time | Easing |
|---|---|---|
| Anything started by a keyboard shortcut, including the palette | 0 | |
| Hover in / out | 0 / 100ms | ease-out |
| Menu, popover | 120ms, from its trigger | `cubic-bezier(.16, 1, .3, 1)` |
| Dialog | 140ms fade and 4px rise | same |
| Inspector or sidebar open | 180ms | same |
| Number changing | 600ms background flash | ease-out |
| The seal opening | 900ms, as today | keep |

- Never `ease-in` on something appearing. Nothing over 300ms except the unseal and the price flash.
- No page transitions, no staggered entrance of rows or cards, no counting-up numbers, no hover lift, no pulsing dots.
- `prefers-reduced-motion` turns movement off.

---

## 11. Words

- Name things by what they are. Sentence case. No exclamation marks.
- Delete the intro paragraphs on Spaces, Research, Activity and Copilot. Move anything essential into the first-run panel or a `?` popover beside the title.
- A button says what happens; the toast repeats the same verb ("Pause", then "Paused Balanced core").
- Errors: "Yahoo did not answer. Showing prices from 14:02." Not "Oops! Something went wrong".
- Numbers carry units and sign. Do not join facts with `·` chains; use columns or separate lines.
- Never claim what was not measured. Simulated money is called simulated.

Banned words in the UI: unlock, unleash, seamless, effortless, supercharge, elevate, empower, revolutionise, powerful,
smart, magic, journey, insights (as a noun on its own), delve, robust, cutting-edge, "Welcome back", "Let's get started",
"Ask me anything", "It's not just X, it's Y".

---

## 12. Accessibility

- Text 4.5:1 or better; graphics and needed control borders 3:1.
- Never colour alone: keep signs, words and bars.
- Every control reachable and visibly focused by keyboard. Tables are arrow-navigable.
- Real elements (`button`, `a`, `table`); no clickable `div`.
- Live values are announced politely and not on every tick.
- Respect text zoom and reduced motion.

---

## 13. Banned: the AI slop catalogue

**None of this goes into the app.** A ● marks the ones found in Skaith today. One tell proves nothing; several together
are what people recognise.

### Colour

1. Purple, indigo or blue-to-pink gradients
2. Gradient text
3. Neon on near-black, several accents competing
4. Coloured glows and coloured shadows
5. Aurora, blob, mesh or orb backgrounds
6. A new grey for every element
7. ● Two nearly identical accent colours
8. ● One colour meaning several things (brand, gain, active, status)
9. Pale grey text that fails contrast
10. The newer "tasteful default": cream background, serif headline, terracotta accent
11. Decorative dot grids or graph-paper backgrounds

### Type

12. Inter, or Space Grotesk plus Instrument Serif plus Geist, picked by default
13. ● Sizes one pixel apart with no scale
14. One italic or coloured word in a headline
15. All-caps, letter-spaced eyebrow labels
16. A label above every heading
17. Monospace for small data labels to look technical
18. Light weights for body text
19. Everything the same weight, so nothing leads

### Layout

20. ● Everything in a bordered rounded card
21. Cards inside cards
22. ● Identical card grids (title, two lines, buttons, repeated)
23. A bento grid for its own sake
24. A row of four stat tiles with huge numbers and tiny captions
25. A centred hero headline with a badge above it
26. ● A centred slogan as an app screen
27. ● A giant page title plus explanation on every screen
28. ● One narrow column in a wide window
29. ● Web-page margins and whole-page scrolling in a desktop app
30. Numbered 01 / 02 / 03 markers on things that are not a sequence
31. Spacing tuned by eye
32. ● A marketing layout where a table belongs
33. A dashboard of charts nobody asked for

### Components

34. Untouched shadcn or Tailwind defaults
35. Glassmorphism and frosted cards
36. Pill-shaped everything
37. One large radius on every element
38. The same soft grey shadow on every box
39. A coloured left or top border on a card or alert
40. ● Native `<select>` and other unstyled form controls
41. ● Destructive and safe actions styled the same
42. Several filled buttons competing
43. A "New ✨" badge
44. A floating chat bubble in the corner
45. Breadcrumbs where there is nothing to go back through

### Icons and imagery

46. Emoji as icons, bullets or section markers
47. Sparkles for AI (Nielsen Norman Group found the icon ambiguous)
48. ● The stock Lucide dashboard set as the whole identity
49. An icon in a tinted rounded square above every feature
50. Rocket, lightning, shield, brain, robot
51. Stock 3D blobs and generic illustrations in empty states
52. Fake avatars and testimonials
53. A default framework favicon or tab title
54. Screenshots in fake browser frames inside the product

### Motion

55. Fade-and-slide-up on every section
56. Hover lift and scale on every card
57. Animated counting numbers
58. Pulsing "live" dots not tied to live data
59. A shimmer that never resolves
60. Typewriter text pretending to think
61. Animating things used hundreds of times a day
62. Bounce and elastic easing in a finance tool

### Copy

63. Marketing voice inside the product
64. "Unlock", "seamless", "supercharge" and the rest of the list in section 11
65. ● Paragraphs explaining an obvious screen
66. ● Slogan-style two or three beat headlines
67. Em-dash chains and "not X but Y" sentences
68. Exclamation marks and cheerleading in empty states
69. "Oops! Something went wrong"
70. Vague buttons: "Get started", "Learn more", "Submit"
71. ● Raw keys and database words shown to people
72. Arrows stuck on the end of button labels
73. Placeholder text used as the only label

### Behaviour

74. Buttons, tabs or toggles that do nothing
75. Missing hover, pressed, focus or disabled states
76. ● No loading skeleton; a blank page with one grey line
77. No empty or error state
78. Spinners on a timer with nothing behind them
79. Toasts for things that need a decision
80. A modal on top of a modal
81. Onboarding tooltip tours
82. Forms that lose what you typed after an error
83. Confirm dialogs for harmless actions, none for harmful ones
84. ● A pointer cursor on every control in a desktop app
85. Dragging that selects the chrome's text
86. Scroll position lost on going back
87. Layout that jumps as data arrives
88. Broken or clipped text at the minimum window size
89. ● Labels colliding or cut off on charts

### Data and trading

90. ● The same number shown several times on one screen
91. Sparklines with no shared scale or baseline, used as ornament
92. Pie or donut charts for allocation with many slices
93. Smoothed curves on price data (it invents prices)
94. A truncated y-axis that exaggerates a move, with no baseline marked
95. Mixed decimals in one column; proportional digits in tables
96. Colour as the only sign of gain or loss
97. A return with no benchmark, period or "simulated" label
98. Fake live tickers and random jitter
99. Profit celebrations: confetti, streaks, badges

### AI features

100. A chat box bolted onto every screen as the main feature
101. "Ask me anything" with generic starters
102. "Thinking…" with no steps and no cancel
103. Answers as walls of bullets and bold text
104. Claims with no link to the test or data behind them
105. An agent acting with money and no approval, record or stop
106. Sycophantic replies
107. A purple "AI" colour separate from the rest of the app

### The one to watch in our own palette

Anthropic's frontend design skill lists "a near-black background with a single bright acid-green or vermilion accent" as a
current AI default. Skaith's emerald on near-black is a deliberate brand choice and stays. It only reads as a choice if the
green is rare (section 3.1), the neutrals do the work, and the layout is specific to the product.

---

## 14. Overcorrection traps

- Do not copy TradingView's blue, toolbar icons or layout pixel for pixel.
- Do not bring the website's particle art, floating pill nav or 80px headlines into the app.
- Do not cram. Dense means aligned and ordered, not small: 12px is the floor outside chart axes and the status bar.
- Do not remove labels to look minimal. Unlabelled icons are worse than words.
- Do not add a light theme until every dark screen passes section 15.
- Do not hide evidence, losses or the word "simulated" to make a screen cleaner.

---

## 15. Build order and definition of done

### Phase 1: remove the tells (no layout change)

- [x] One green; new tokens in `globals.css`; green primary button
- [x] Type scale applied; no other sizes left
- [x] Arrow cursor rule; `user-select: none` on chrome
- [x] Activity log as sentences and columns, approvals folded in
- [x] Destructive actions behind a menu and a confirm dialog
- [x] A listbox replaces every native `<select>`
- [x] Skeletons for chart, report, desk and tables
- [x] Chart label clipping and collisions fixed

### Phase 2: the shell

- [x] New sidebar with spaces listed, collapsible
- [x] Toolbar replaces page headers; intro paragraphs removed
- [x] Status bar
- [x] Resizable panes and inspector, remembered
- [x] Native menu bar, shortcuts, window state
- [x] Unified title bar on macOS, if it passes its checks

### Phase 3: screens

One branch and pull request each.

- [x] Desk
- [x] Space
- [x] AI space
- [x] Research
- [x] Report
- [x] Chart
- [x] Copilot
- [x] Activity
- [x] Settings
- [x] First run

### Phase 4: finish

- [x] Context menus, palette actions, shortcut sheet
- [x] Price flash, copy on click, hide balances, density, colour-blind palette
- [x] Custom nav icons, or none (done with the shell: words in the sidebar, drawn icons in the rail)

### Every pull request shows

- [ ] Before and after screenshots at 1380×880 and 900×600
- [ ] Loading, empty, error and full-of-data states
- [ ] A keyboard-only walkthrough that works
- [ ] `npm --prefix web run lint`, `typecheck` and `build` pass (stop the dev server before `build`)
- [ ] Nothing from section 13 present

After phase 1, these two checks should print nothing:

```bash
grep -rnE "<select|bg-gradient|uppercase|tracking-wide|Sparkles|Wand" web/app web/components
```

```bash
grep -rnE "text-\[(12\.5|13\.5|14|26|28|30|34)px\]|rounded-(xl|2xl|3xl)" web/app web/components
```

Then squint at the screenshot. If you cannot tell in one second what the screen is for, it is not done. If it could be any
SaaS product with the logo swapped, it is not done.

---

## 16. References

Images load from the vendors' own servers, so they need a connection and may move when a vendor updates a listing.
Most are store marketing shots: study the screen inside the frame, ignore the headline and backdrop around it.

### 16.1 Desktop, the closest match

#### TradingView desktop

Tabs in the title bar, drawing tools on a left rail, one thin toolbar, range buttons and panel tabs along the bottom, almost no padding.

<a href="https://static.tradingview.com/static/bundles/app-view.cb6d45c43bcf89257771.png"><img src="https://static.tradingview.com/static/bundles/app-view.cb6d45c43bcf89257771.png" alt="TradingView desktop app window" width="760"></a>

[Desktop app page](https://www.tradingview.com/desktop/) · [Charting library: UI elements](https://www.tradingview.com/charting-library-docs/latest/ui_elements/) · [Supercharts guide](https://www.tradingview.com/support/solutions/43000746464-getting-started-with-supercharts/)

#### Koyfin

Many small titled panels separated by hairlines, an icon rail, and an AI panel docked at the right beside the data it talks about.

<a href="https://www.koyfin.com/wp-content/uploads/2022/10/Screenshot-2022-10-04-at-19.21.14.png"><img src="https://www.koyfin.com/wp-content/uploads/2022/10/Screenshot-2022-10-04-at-19.21.14.png" alt="Koyfin market dashboard" width="760"></a>

[Koyfin](https://www.koyfin.com/)

### 16.2 Trading apps

#### TradingView (iPad)

Watchlist and chart side by side; symbol, price and change are the only large things; green and red are reserved for price.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/ac/8f/f0/ac8ff0af-e0bc-0adc-faa5-8464f89e6005/en_iPad_01.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/ac/8f/f0/ac8ff0af-e0bc-0adc-faa5-8464f89e6005/en_iPad_01.png/900x1600bb.jpg" alt="TradingView (iPad) screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/71/b0/71/71b071f0-5060-e60a-b747-f7db3a2fe893/en_iPad_02.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/71/b0/71/71b071f0-5060-e60a-b747-f7db3a2fe893/en_iPad_02.png/900x1600bb.jpg" alt="TradingView (iPad) screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/da/f9/fb/daf9fb63-9008-8365-c376-9cb8a4d909e9/en_iPad_03.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/da/f9/fb/daf9fb63-9008-8365-c376-9cb8a4d909e9/en_iPad_03.png/900x1600bb.jpg" alt="TradingView (iPad) screenshot 3" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/33/a5/c0/33a5c0ad-1f39-c868-4e32-c6e961008c08/en_iPad_04.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/33/a5/c0/33a5c0ad-1f39-c868-4e32-c6e961008c08/en_iPad_04.png/900x1600bb.jpg" alt="TradingView (iPad) screenshot 4" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/80/7c/1a/807c1a63-e049-110c-724b-05053f9b7e54/en_iPad_05.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/80/7c/1a/807c1a63-e049-110c-724b-05053f9b7e54/en_iPad_05.png/900x1600bb.jpg" alt="TradingView (iPad) screenshot 5" width="240"></a>

[App Store page](https://apps.apple.com/us/app/tradingview-track-all-markets/id1205990992)

#### Webull tablet

Order ticket docked beside the chart, buy and sell as separate full buttons, indicator picker as a compact popover.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource116/v4/1a/18/08/1a1808a7-2d16-7f42-6dab-09e42feec26a/bbc65907-b7b7-4823-b601-d1e1841c4000_1@2x.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource116/v4/1a/18/08/1a1808a7-2d16-7f42-6dab-09e42feec26a/bbc65907-b7b7-4823-b601-d1e1841c4000_1@2x.png/900x1600bb.jpg" alt="Webull tablet screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource116/v4/67/63/7d/67637d6c-5875-5096-0dbe-38aa78714c90/60ae028c-60fd-4ac8-94f6-b85e555c29b6_2@2x.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource116/v4/67/63/7d/67637d6c-5875-5096-0dbe-38aa78714c90/60ae028c-60fd-4ac8-94f6-b85e555c29b6_2@2x.png/900x1600bb.jpg" alt="Webull tablet screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource126/v4/fc/3a/8b/fc3a8b5d-38c4-31ed-7bb4-fbedd57a6896/010e3e35-271d-4115-b4ea-0e250f3ba65e_3@2x.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource126/v4/fc/3a/8b/fc3a8b5d-38c4-31ed-7bb4-fbedd57a6896/010e3e35-271d-4115-b4ea-0e250f3ba65e_3@2x.png/900x1600bb.jpg" alt="Webull tablet screenshot 3" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource126/v4/c6/be/71/c6be7150-368a-50c8-4f0b-e44722390579/ffb54303-8729-4a2a-aea7-a2819a64e96e_4@2x.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource126/v4/c6/be/71/c6be7150-368a-50c8-4f0b-e44722390579/ffb54303-8729-4a2a-aea7-a2819a64e96e_4@2x.png/900x1600bb.jpg" alt="Webull tablet screenshot 4" width="240"></a>

[App Store page](https://apps.apple.com/us/app/webull-tablet-advanced-trading/id6449725458)

#### Koyfin (iPad)

Light theme, but the lesson is the table: one row per instrument, aligned numbers, small change chips, no cards.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource122/v4/30/14/59/30145991-369b-16de-c011-58c101cf3107/4b8b092c-33c9-4368-8c28-a831a51f469d_1._Today_s_Markets.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource122/v4/30/14/59/30145991-369b-16de-c011-58c101cf3107/4b8b092c-33c9-4368-8c28-a831a51f469d_1._Today_s_Markets.png/900x1600bb.jpg" alt="Koyfin (iPad) screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource112/v4/51/d1/a9/51d1a9ec-ec68-d4df-7cfc-605630a9d1d3/953e5ce9-3d61-4a19-a4f2-6b73263dd3c9_2._Custom_Watchlists.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource112/v4/51/d1/a9/51d1a9ec-ec68-d4df-7cfc-605630a9d1d3/953e5ce9-3d61-4a19-a4f2-6b73263dd3c9_2._Custom_Watchlists.png/900x1600bb.jpg" alt="Koyfin (iPad) screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource112/v4/36/15/01/361501c6-0ec3-cfda-03a2-3e9af8ca326d/90056a55-fde1-4d23-9a95-d9098c9aab80_3._Financial_Charts.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource112/v4/36/15/01/361501c6-0ec3-cfda-03a2-3e9af8ca326d/90056a55-fde1-4d23-9a95-d9098c9aab80_3._Financial_Charts.png/900x1600bb.jpg" alt="Koyfin (iPad) screenshot 3" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource122/v4/50/af/44/50af44a6-143a-8c73-9463-c4806d5ee8da/7fc71489-209a-4a41-beab-36368fa3973a_4._Breaking_News.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource122/v4/50/af/44/50af44a6-143a-8c73-9463-c4806d5ee8da/7fc71489-209a-4a41-beab-36368fa3973a_4._Breaking_News.png/900x1600bb.jpg" alt="Koyfin (iPad) screenshot 4" width="240"></a>

[App Store page](https://apps.apple.com/us/app/koyfin-market-data-analysis/id1616697676)

#### thinkorswim

How far density can go and stay readable. Borrow the pane discipline, not the colour load.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/a9/b1/b3/a9b1b3d0-4a1e-51a1-c14d-40fd9797b6fb/369fbfaa-4b32-4faa-9f2f-182a3fd2cc91_iPad-01.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/a9/b1/b3/a9b1b3d0-4a1e-51a1-c14d-40fd9797b6fb/369fbfaa-4b32-4faa-9f2f-182a3fd2cc91_iPad-01.png/900x1600bb.jpg" alt="thinkorswim screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/d9/d2/69/d9d269ad-69e8-584f-f305-b4aeb7160f4c/097d62c5-5dc0-47a4-b1f1-3c02ee2ba427_iPad-02.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/d9/d2/69/d9d269ad-69e8-584f-f305-b4aeb7160f4c/097d62c5-5dc0-47a4-b1f1-3c02ee2ba427_iPad-02.png/900x1600bb.jpg" alt="thinkorswim screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/49/4f/d2/494fd252-9730-d02d-bcf6-4b62e87764d7/d9b55a37-7343-4b17-9a16-0aa02af1a5e4_iPad-03.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/49/4f/d2/494fd252-9730-d02d-bcf6-4b62e87764d7/d9b55a37-7343-4b17-9a16-0aa02af1a5e4_iPad-03.png/900x1600bb.jpg" alt="thinkorswim screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/thinkorswim-trade-invest/id299366785)

#### moomoo

Market tiles and depth tables. Note how tiles carry data, not icons.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/80/fa/48/80fa48ca-f62c-98bc-afdd-b8d6625c153e/US_AP_2248_2732_01.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/80/fa/48/80fa48ca-f62c-98bc-afdd-b8d6625c153e/US_AP_2248_2732_01.jpg/900x1600bb.jpg" alt="moomoo screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a5/c7/eb/a5c7eb69-6aaf-5c90-d0b7-2df856ff240f/US_AP_2248_2732_03.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a5/c7/eb/a5c7eb69-6aaf-5c90-d0b7-2df856ff240f/US_AP_2248_2732_03.jpg/900x1600bb.jpg" alt="moomoo screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/d6/0e/50/d60e502f-c789-5218-5fb5-ffa29fd03641/US_AP_2248_2732_04.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/d6/0e/50/d60e502f-c789-5218-5fb5-ffa29fd03641/US_AP_2248_2732_04.jpg/900x1600bb.jpg" alt="moomoo screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/moomoo-investing-trading/id1440255819)

#### Bloomberg Professional

One recognisable text colour, black ground, chart and news in fixed places. Identity from restraint.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c4/04/93/c4049310-b648-3eb8-996e-55f98b30e037/en-US_01_13_10_2026.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c4/04/93/c4049310-b648-3eb8-996e-55f98b30e037/en-US_01_13_10_2026.png/900x1600bb.jpg" alt="Bloomberg Professional screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/91/f7/86/91f78608-3166-4d52-77ac-40f9c4c55625/en-US_02_13_10_2026.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/91/f7/86/91f78608-3166-4d52-77ac-40f9c4c55625/en-US_02_13_10_2026.png/900x1600bb.jpg" alt="Bloomberg Professional screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c1/55/d0/c155d084-3fcf-3ac1-91d4-704555fcb0b6/en-US_03_13_10_2026.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c1/55/d0/c155d084-3fcf-3ac1-91d4-704555fcb0b6/en-US_03_13_10_2026.png/900x1600bb.jpg" alt="Bloomberg Professional screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/bloomberg-professional/id407761767)

#### Kraken Pro

Chart, book and ticket stacked in one column; segmented controls for timeframes.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/52/79/b0/5279b0b6-be5e-3ae2-ca1b-627f2f019d2e/USA_Pro_App_Store_1242x2208_0.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/52/79/b0/5279b0b6-be5e-3ae2-ca1b-627f2f019d2e/USA_Pro_App_Store_1242x2208_0.jpg/900x1600bb.jpg" alt="Kraken Pro screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/f5/97/d3/f597d302-7a9f-be33-0e63-ea4e26303ea3/USA_Pro_App_Store_1242x2208_1.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/f5/97/d3/f597d302-7a9f-be33-0e63-ea4e26303ea3/USA_Pro_App_Store_1242x2208_1.jpg/900x1600bb.jpg" alt="Kraken Pro screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/3d/ca/31/3dca31a1-a51a-bd41-15a1-df3ea558c729/USA_Pro_App_Store_1242x2208_2.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/3d/ca/31/3dca31a1-a51a-bd41-15a1-df3ea558c729/USA_Pro_App_Store_1242x2208_2.jpg/900x1600bb.jpg" alt="Kraken Pro screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/kraken-pro-advanced-trading/id1473024338)

#### Interactive Brokers

Dense watchlist columns and a dark ground with very few accents.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e7/b8/5d/e7b85d67-02ee-93dc-014b-602be04b8f64/1_IBKR_6.3in.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e7/b8/5d/e7b85d67-02ee-93dc-014b-602be04b8f64/1_IBKR_6.3in.jpg/900x1600bb.jpg" alt="Interactive Brokers screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/87/46/16/8746169b-24d4-2bd3-ab7f-da6b163c104e/2_IBKR_6.3in.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/87/46/16/8746169b-24d4-2bd3-ab7f-da6b163c104e/2_IBKR_6.3in.jpg/900x1600bb.jpg" alt="Interactive Brokers screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a8/79/92/a87992ff-6d54-d138-04a6-11db4cfe352f/3_IBKR_6.3in.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a8/79/92/a87992ff-6d54-d138-04a6-11db4cfe352f/3_IBKR_6.3in.jpg/900x1600bb.jpg" alt="Interactive Brokers screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/ibkr-mobile-invest-worldwide/id454558592)

#### Robinhood

One accent colour, one hero number, one line. The calm end of the range.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a6/f1/ea/a6f1ea30-efc1-a060-6c50-6f6be4be842e/iPad_13in_-_2064x2752.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a6/f1/ea/a6f1ea30-efc1-a060-6c50-6f6be4be842e/iPad_13in_-_2064x2752.png/900x1600bb.jpg" alt="Robinhood screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/36/21/3a/36213a85-5ee8-c418-0eb6-7815d85ff079/iPad_13in_-_2064x2752__U00282_U0029.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/36/21/3a/36213a85-5ee8-c418-0eb6-7815d85ff079/iPad_13in_-_2064x2752__U00282_U0029.png/900x1600bb.jpg" alt="Robinhood screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/7f/87/04/7f870479-2ba8-1019-4505-5ca037051d72/iPad_13in_-_2064x2752__U00283_U0029.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/7f/87/04/7f870479-2ba8-1019-4505-5ca037051d72/iPad_13in_-_2064x2752__U00283_U0029.png/900x1600bb.jpg" alt="Robinhood screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/robinhood-trading-investing/id938003185)

#### Coinbase

Clear success state after an action: what happened, amount, fee.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/a6/dc/d2/a6dcd294-d2be-964c-03d5-6095e4c99cd0/5cbddf4e-d6fb-45fe-84d6-1fec258d1e83_ASO-5.5_-SCREEN1.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/a6/dc/d2/a6dcd294-d2be-964c-03d5-6095e4c99cd0/5cbddf4e-d6fb-45fe-84d6-1fec258d1e83_ASO-5.5_-SCREEN1.png/900x1600bb.jpg" alt="Coinbase screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/bb/ae/77/bbae77ea-65d4-326a-9e31-b8779e483bfd/da4bf06c-f8e4-40ee-9537-14146a8fe328_ASO-5.5_-SCREEN2.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/bb/ae/77/bbae77ea-65d4-326a-9e31-b8779e483bfd/da4bf06c-f8e4-40ee-9537-14146a8fe328_ASO-5.5_-SCREEN2.png/900x1600bb.jpg" alt="Coinbase screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/62/4c/f3/624cf303-6c34-9a0d-af43-b8dc80931a45/b67f1c60-0052-4fec-b8bf-d8ebb996dfc0_ASO-5.5_-SCREEN3_-_Varaint_1.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/62/4c/f3/624cf303-6c34-9a0d-af43-b8dc80931a45/b67f1c60-0052-4fec-b8bf-d8ebb996dfc0_ASO-5.5_-SCREEN3_-_Varaint_1.png/900x1600bb.jpg" alt="Coinbase screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/coinbase-buy-crypto-stocks/id886427730)

#### Delta

Portfolio value, then holdings; account connections as plain rows with state.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/fa/11/da/fa11da2f-2b28-e088-6c4d-bda7a8ee613d/e3d5832b-3af2-4a97-922b-99950eca3080_Delta-Investment-Tracker-202212-EN-Tablet-02.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/fa/11/da/fa11da2f-2b28-e088-6c4d-bda7a8ee613d/e3d5832b-3af2-4a97-922b-99950eca3080_Delta-Investment-Tracker-202212-EN-Tablet-02.png/900x1600bb.jpg" alt="Delta screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/75/ac/74/75ac74ac-5d07-4a11-c11a-8f926fa96c20/f8239750-db40-4b67-8d98-58319f232e80_Delta-Investment-Tracker-202212-EN-Tablet-03.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/75/ac/74/75ac74ac-5d07-4a11-c11a-8f926fa96c20/f8239750-db40-4b67-8d98-58319f232e80_Delta-Investment-Tracker-202212-EN-Tablet-03.png/900x1600bb.jpg" alt="Delta screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/6c/8e/fc/6c8efc4e-e9cb-03bf-0cac-b38c67cdceaf/f59ec8b4-5a87-4742-b0f6-d6904478e88b_Delta-Investment-Tracker-202212-EN-Tablet-04.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/6c/8e/fc/6c8efc4e-e9cb-03bf-0cac-b38c67cdceaf/f59ec8b4-5a87-4742-b0f6-d6904478e88b_Delta-Investment-Tracker-202212-EN-Tablet-04.png/900x1600bb.jpg" alt="Delta screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/delta-by-etoro/id1288676542)

#### Public

Stock page with chart first and the action fixed at the bottom. The app store headline serif is marketing, not UI.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/3d/42/6f/3d426f1b-385a-508f-afb6-e1c0c133dd5b/iPhoneX_01.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/3d/42/6f/3d426f1b-385a-508f-afb6-e1c0c133dd5b/iPhoneX_01.jpg/900x1600bb.jpg" alt="Public screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/55/77/6c/55776c63-2762-785c-7b10-7c7ef79affb9/iPhoneX_02.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/55/77/6c/55776c63-2762-785c-7b10-7c7ef79affb9/iPhoneX_02.jpg/900x1600bb.jpg" alt="Public screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/65/1f/ec/651fec85-1e92-e830-cde3-56cf1b30d8e5/iPhoneX_03.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/65/1f/ec/651fec85-1e92-e830-cde3-56cf1b30d8e5/iPhoneX_03.jpg/900x1600bb.jpg" alt="Public screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/public-invest-trade/id1204112719)

### 16.3 AI and agent apps

#### Meta Muse

The second shot is the pattern to copy for AI spaces: an approval card with the facts and the amount, then Deny and Allow. Sidebar holds sections and named side chats.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/84/7a/3a/847a3a58-7cd3-d0e2-ce97-9df5394b7842/1_3.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/84/7a/3a/847a3a58-7cd3-d0e2-ce97-9df5394b7842/1_3.png/900x1600bb.jpg" alt="Meta Muse screenshot 1" width="300"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/81/18/fd/8118fd5f-05c7-9ed0-700d-701bf9ca51ed/2.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/81/18/fd/8118fd5f-05c7-9ed0-700d-701bf9ca51ed/2.png/900x1600bb.jpg" alt="Meta Muse screenshot 2" width="300"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e6/57/f5/e657f509-fa5b-00a2-a55e-e91856c62619/3.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e6/57/f5/e657f509-fa5b-00a2-a55e-e91856c62619/3.png/900x1600bb.jpg" alt="Meta Muse screenshot 3" width="300"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/1f/e1/4e/1fe14e03-2c6a-b133-482e-a1a22d7a7fda/4.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/1f/e1/4e/1fe14e03-2c6a-b133-482e-a1a22d7a7fda/4.png/900x1600bb.jpg" alt="Meta Muse screenshot 4" width="300"></a>

[App Store page](https://apps.apple.com/us/app/muse-from-meta/id6760173601)

#### MausBot

Updates split into what needs you and what is working; routines listed with state. The multicolour tile grid is the part not to copy.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/0c/84/55/0c8455cc-b21e-0ca0-6b41-6c20daf9070f/1-home.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/0c/84/55/0c8455cc-b21e-0ca0-6b41-6c20daf9070f/1-home.png/900x1600bb.jpg" alt="MausBot screenshot 1" width="300"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/d6/92/c8/d692c8ef-342c-a32a-6732-bcb8576e96f2/2-updates.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/d6/92/c8/d692c8ef-342c-a32a-6732-bcb8576e96f2/2-updates.png/900x1600bb.jpg" alt="MausBot screenshot 2" width="300"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/67/79/e5/6779e5a1-e355-36ea-da02-e2e07fd6fea7/3-routines.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/67/79/e5/6779e5a1-e355-36ea-da02-e2e07fd6fea7/3-routines.png/900x1600bb.jpg" alt="MausBot screenshot 3" width="300"></a>

[App Store page](https://apps.apple.com/us/app/mausbot-private-ai-agents/id6803387923)

#### Claude

Answers render a rich object (a map here) inline with the text; the composer stays quiet.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/35/86/f5/3586f50e-3c3e-e88a-b300-b5037f60abd1/Useful_answers.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/35/86/f5/3586f50e-3c3e-e88a-b300-b5037f60abd1/Useful_answers.png/900x1600bb.jpg" alt="Claude screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/54/1c/e6/541ce613-a6f6-bbde-00d4-5f570751fbb2/Voice_Mode.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/54/1c/e6/541ce613-a6f6-bbde-00d4-5f570751fbb2/Voice_Mode.png/900x1600bb.jpg" alt="Claude screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/41/20/a9/4120a97e-4368-f45c-a2c3-a39979200ff1/Tools.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/41/20/a9/4120a97e-4368-f45c-a2c3-a39979200ff1/Tools.png/900x1600bb.jpg" alt="Claude screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/claude-by-anthropic/id6473753684)

#### ChatGPT

Empty space around the thread, one composer, almost no chrome.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/fd/51/f9/fd51f997-7962-2767-5f59-8cad31e4cd49/1_iPad.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/fd/51/f9/fd51f997-7962-2767-5f59-8cad31e4cd49/1_iPad.jpg/900x1600bb.jpg" alt="ChatGPT screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/f4/5e/f2/f45ef24e-1c13-b6ff-89fb-c4dd0c953b78/2_iPad.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/f4/5e/f2/f45ef24e-1c13-b6ff-89fb-c4dd0c953b78/2_iPad.jpg/900x1600bb.jpg" alt="ChatGPT screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/77/22/05/772205c5-63a3-8ce9-712a-2cc9bc194a79/3_iPad.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/77/22/05/772205c5-63a3-8ce9-712a-2cc9bc194a79/3_iPad.jpg/900x1600bb.jpg" alt="ChatGPT screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/chatgpt/id6448311069)

#### Codex and Claude Code desktop

No freely linkable screenshot of the window was found, so read the pages: a sidebar of threads grouped by project, one active
thread, and a review pane beside it.

- [Codex app features](https://developers.openai.com/codex/app/features)
- [Introducing the Codex app](https://openai.com/index/introducing-the-codex-app/)
- [Claude Code desktop redesign](https://claude.com/blog/claude-code-desktop-redesign)

### 16.4 Craft references outside trading

#### Linear

Small status glyphs, tight rows, grey that does the work and colour only for state.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/48/51/85/48518554-130d-d9f9-4de1-367dc530f6a0/initiatives.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/48/51/85/48518554-130d-d9f9-4de1-367dc530f6a0/initiatives.png/900x1600bb.jpg" alt="Linear screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/7f/ee/d8/7feed884-5d24-9a29-4850-a1301f0f761a/inbox.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/7f/ee/d8/7feed884-5d24-9a29-4850-a1301f0f761a/inbox.png/900x1600bb.jpg" alt="Linear screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a8/f6/5e/a8f65e4f-b0e7-c142-cd2e-38d4b295391f/agent.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/a8/f6/5e/a8f65e4f-b0e7-c142-cd2e-38d4b295391f/agent.png/900x1600bb.jpg" alt="Linear screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/linear-mobile/id1645587184)

#### Things

What a calm sidebar and generous but consistent rows feel like. Hierarchy from weight and space alone.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e6/3c/75/e63c7591-5dd8-4fd7-e9cf-367ab3b455f1/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_1.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/e6/3c/75/e63c7591-5dd8-4fd7-e9cf-367ab3b455f1/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_1.png/900x1600bb.jpg" alt="Things screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/e8/aa/52/e8aa5275-6080-82df-0b60-eab5611d160a/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_2.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/e8/aa/52/e8aa5275-6080-82df-0b60-eab5611d160a/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_2.png/900x1600bb.jpg" alt="Things screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/d3/5d/83/d35d83de-9964-2f99-fb71-742910af8b80/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_3.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/d3/5d/83/d35d83de-9964-2f99-fb71-742910af8b80/iPad_Pro__U002812.9-inch_U0029__U00283rd_generation_U0029_-_3.png/900x1600bb.jpg" alt="Things screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/things-3-for-ipad/id904244226)

#### Copilot Money

Dark finance panels with a sidebar. The rainbow backdrop behind the device is marketing.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/34/f4/c2/34f4c2cf-899c-1c12-e038-66c4be7824b9/AppStoreArt_iPadOS_1.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/34/f4/c2/34f4c2cf-899c-1c12-e038-66c4be7824b9/AppStoreArt_iPadOS_1.png/900x1600bb.jpg" alt="Copilot Money screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/22/79/33/22793351-3c10-4d26-71d6-448e240f8982/AppStoreArt_iPadOS_2.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/22/79/33/22793351-3c10-4d26-71d6-448e240f8982/AppStoreArt_iPadOS_2.png/900x1600bb.jpg" alt="Copilot Money screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/44/4e/64/444e64f6-912f-c254-0b6c-517a5de36129/AppStoreArt_iPadOS_3.png/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/44/4e/64/444e64f6-912f-c254-0b6c-517a5de36129/AppStoreArt_iPadOS_3.png/900x1600bb.jpg" alt="Copilot Money screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/copilot-track-budget-money/id1447330651)

#### Raycast

Keyboard-first: every action shows its shortcut.

<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c0/dc/64/c0dc641f-d5c8-9946-5265-4400ebac27ab/iphone-screenshot-1.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource221/v4/c0/dc/64/c0dc641f-d5c8-9946-5265-4400ebac27ab/iphone-screenshot-1.jpg/900x1600bb.jpg" alt="Raycast screenshot 1" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/94/64/de/9464de21-b45e-0a72-2bc7-47957a05a051/iphone-screenshot-2.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/94/64/de/9464de21-b45e-0a72-2bc7-47957a05a051/iphone-screenshot-2.jpg/900x1600bb.jpg" alt="Raycast screenshot 2" width="240"></a>
<a href="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/07/6b/3c/076b3cbe-5c26-573d-097c-3d8da42e7950/iphone-screenshot-3.jpg/900x1600bb.jpg"><img src="https://is1-ssl.mzstatic.com/image/thumb/PurpleSource211/v4/07/6b/3c/076b3cbe-5c26-573d-097c-3d8da42e7950/iphone-screenshot-3.jpg/900x1600bb.jpg" alt="Raycast screenshot 3" width="240"></a>

[App Store page](https://apps.apple.com/us/app/raycast-keyboard-ai-and-more/id6503428327)

[Linear: a calmer interface for a product in motion](https://linear.app/now/behind-the-latest-design-refresh) · [Linear](https://linear.app/) · [Raycast](https://www.raycast.com/)

### 16.5 Galleries for more screens

- [Mobbin: web financial dashboards](https://mobbin.com/explore/web/app-categories/financial-dashboard)
- [Mobbin: web portfolio dashboards](https://mobbin.com/explore/web/screens/portfolio-dashboard)
- [Mobbin: mobile dashboards](https://mobbin.com/explore/mobile/screens/dashboard)

Mobbin may ask for an account to show everything. Avoid Dribbble concept shots as a guide: they are drawn to be looked at, not used.

### 16.6 Sources on AI slop

- [vibecoded-design-tells](https://github.com/JCarterJohnson/vibecoded-design-tells): Reddit-mined ranking; untouched shadcn or Tailwind defaults and "AI purple" lead
- [Adrian Krebs: scoring Show HN pages for AI design patterns](https://www.adriankrebs.ch/blog/design-slop/): 16 patterns, 1,590 pages
- [StrictThemes: the tells and how to check them](https://strictthemes.com/guides/ai-slop-ui-tells/)
- [Developers Digest: 16 patterns](https://www.developersdigest.tech/blog/ai-design-slop-and-how-to-spot-it)
- [Fountain Institute: 7 signs a UI has been vibe coded](https://www.thefountaininstitute.com/blog/signs-vibe-coded-ui)
- [77Labs: 50+ signs](https://www.77labs.in/learn/how-to-tell-if-a-website-is-vibe-coded)
- [unslop](https://github.com/byabdullahkhan/unslop): a fix checklist
- [Anthropic: frontend-design skill](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md)
- [Anthropic: improving frontend design through skills](https://claude.com/blog/improving-frontend-design-through-skills)
- [Nielsen Norman Group: the AI sparkles icon problem](https://www.nngroup.com/articles/ai-sparkles-icon-problem/)

These are practitioner opinion and community data, not controlled research.

### 16.7 Interaction and platform guidance

- Apple HIG: [pointing devices](https://developer.apple.com/design/human-interface-guidelines/pointing-devices), [buttons](https://developer.apple.com/design/human-interface-guidelines/buttons), [segmented controls](https://developer.apple.com/design/human-interface-guidelines/segmented-controls), [sidebars](https://developer.apple.com/design/human-interface-guidelines/sidebars), [toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars), [windows](https://developer.apple.com/design/human-interface-guidelines/windows), [color](https://developer.apple.com/design/human-interface-guidelines/color), [typography](https://developer.apple.com/design/human-interface-guidelines/typography)
- [Vercel: web interface guidelines](https://github.com/vercel-labs/web-interface-guidelines)
- [Evil Martians: making an app look like a macOS app](https://evilmartians.com/chronicles/how-to-make-absolutely-any-app-look-like-a-macos-app)
- [Rauno Freiberg: invisible details of interaction design](https://rauno.me/craft/interaction-design)
- [Emil Kowalski: 7 practical animation tips](https://emilkowal.ski/ui/7-practical-animation-tips)
- [Bloomberg: how Terminal designers conceal complexity](https://www.bloomberg.com/company/stories/how-bloomberg-terminal-ux-designers-conceal-complexity) (open in a browser; it blocks automated checks)
- [Hedge UI: density, typography and colour for trading](https://www.hedgeui.com/blog/trading-platform-ui-design-density-typography-colour)
- [Smashing Magazine: designing for colour blindness](https://www.smashingmagazine.com/2024/02/designing-for-colorblindness/)
