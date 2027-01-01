# What good trading interfaces have in common

31 December 2026. 64 products were opened in a real browser at 1380 by 880, photographed, and their computed styles read. 52 answered.
12 showed a bot check or refused (coinbase-adv, coingecko, cryptohopper, danelfin, delta, dexscreener, finviz, fiscal, freqtrade, pionex, tickeron, trading212), and were left alone. Vela's chart app was measured separately, and the App Store pictures of
19 phone apps were looked at, among them four of those that refused (Coinbase, Cryptohopper, Delta and Pionex).

**What this can and cannot say.** For 15 products the page seen is the tool itself. For the rest it is the public page, which shows taste but
not the product behind the login. A figure covers only what was in view. Sizes are weighted by how much text uses them.

## The finding

The professional ones are not more designed. They are more *withheld*.

| | 15 trading tools | The other 37 pages | Skaith before this |
|---|---|---|---|
| Text at 14px or less (median) | 95% | 42% | Not measured |
| Text in bold, 700 or more (median) | 0% | 4% | None, but semibold on most names and titles |
| One typeface for everything | 11 of 15 | 19 of 37 | One, stretched to three widths |
| More than a tenth of the text in capitals | 2 of 15 | 6 of 37 | None |
| Distinct hues in view (median) | 3 | 1 | 4 in the strategy table: green, red, amber, gold |
| Background | Mostly neutral | Mixed | Black tinted green |

## Why they read as professional

1. **Type does one job.** TradingView uses the system face. Hyperliquid sets 97% of its text at 12px. Rank comes from grey against white and from
   position, almost never from weight.
2. **Colour is information.** On Hyperliquid, Kraken Pro and OKX, green and red are prices. The button that matters is white or one
   flat colour. When colour is also decoration, a loss no longer stands out.
3. **Panes, not cards.** One background, hairlines between regions, content to the edge. Rallies' arena, the nearest product to an AI space, is three plain
   columns: who, what they did and why, and what they hold.
4. **The chart is the biggest thing and has the least around it.** Scale on the right, the newest value as a tag on it, ranges under it.
5. **Icons are tools, not ornaments.** Vela and TradingView show many, all in toolbars, one weight, one grey. None sits in a coloured tile beside a heading.
6. **Phones show one number, one line, then a list.** Robinhood, Public, 3Commas, Delta and TradingView all do. Each row is a name on the left and a value over a change on the right.
7. **The machine says what it did in plain words.** Rallies: "Adding 12 shares of ICE", then why. No sparkle, no "AI insight".

## What makes the weak ones look generated

Seen on the bot and AI pages more than anywhere else:

- A gradient across a headline, over a dark page with coloured glows (Intellectia)
- Small capitals in a monospaced face above every heading (Kavout)
- Floating tiles with an icon each (WunderTrading), cartoon robots (Bitsgap, Pionex)
- Star ratings and award laurels beside the product
- A profit figure with no period, benchmark or word about whether it was real

They have to sell before they can show. An app that is already open has nothing to sell.

## What changed in Skaith

| Seen | Done |
|---|---|
| Neutral greys | Every grey lost its green tint |
| One face, one width, two weights | The system face, 400 and 500. Three widths and semibold are gone |
| Colour only for money and harm | Grades, checks and saved settings are grey or white. The primary button is white |
| Scale on the right with a value tag | Every line chart |
| Time is time | Charts were spaced by sample, so five days with the app closed took one step. They are now placed by time, with the gap dotted |
| One background | Toolbars and table headers are no longer bands |
| One number, one line, a list | The phone page |

Kept because nobody else has it: the sealed part of a chart, the evidence bars, and the word "simulated".

**Later.** The same evening the owner picked a full trading screen as the home screen, so the greys became slate and the chart moved to the front. The
rules above still hold. See `docs/UI_UX_PLAN.md` section 3.

## Every product measured

### Charts and data

| Product | Page seen | Main typeface | Commonest sizes | Text at 14px or less | Small icons in view |
|---|---|---|---|---|---|
| [coinglass](https://www.coinglass.com/) | The tool | Own face | 14, 12, 13 | 96% | 25 |
| [geckoterminal](https://www.geckoterminal.com/) | The tool | Geist | 12, 14, 10 | 98% | 46 |
| [koyfin](https://www.koyfin.com/) | Public page | AktivGrotesk | 14, 24, 16 | 43% | 1 |
| [luxalgo](https://www.luxalgo.com/) | Public page | Aeonik | 20, 18.5, 14 | 30% | 34 |
| [openbb](https://openbb.co/) | Public page | Inter | 16, 20, 14 | 20% | 11 |
| [stockanalysis](https://stockanalysis.com/etf/spy/) | The tool | System | 14.5, 14, 16 | 33% | 32 |
| [tradingview](https://www.tradingview.com/chart/?symbol=AMEX%3ASPY) | The tool | System | 12, 13, 14 | 84% | 89 |
| [tradingview-symbol](https://www.tradingview.com/symbols/AMEX-SPY/) | Public page | System | 16, 14, 12 | 21% | 22 |
| [trendspider](https://trendspider.com/) | Public page | Source Sans Pro | 16, 24.5, 14.5 | 7% | 76 |
| [unusualwhales](https://unusualwhales.com/) | Public page | Sen | 10, 24, 13 | 44% | 1 |
| [vela](https://www.luxalgo.com/vela/) | Public page | Aeonik | 14, 19.5, 27.5 | 49% | 33 |
| [yahoo](https://finance.yahoo.com/quote/SPY/) | The tool | GT America | 12, 14, 11 | 94% | 67 |

### Exchanges and markets

| Product | Page seen | Main typeface | Commonest sizes | Text at 14px or less | Small icons in view |
|---|---|---|---|---|---|
| [dydx](https://dydx.trade/) | The tool | Satoshi | 12, 13.5, 15 | 74% | 22 |
| [gmx](https://app.gmx.io/) | The tool | TTHoves | 14, 13, 12 | 98% | 51 |
| [hyperliquid](https://app.hyperliquid.xyz/trade) | The tool | Own face | 12, 13, 14 | 99% | 22 |
| [jupiter](https://jup.ag/) | The tool | Inter | 14, 12, 16 | 95% | 13 |
| [kalshi](https://kalshi.com/) | The tool | Kalshi Sans | 13, 15, 24 | 66% | 18 |
| [krakenpro](https://pro.kraken.com/app/trade/btc-usd) | The tool | Kraken-Product | 12, 14, 10 | 100% | 28 |
| [lighter](https://app.lighter.xyz/trade/BTC) | The tool | Inter | 11, 12, 14 | 100% | 7 |
| [okx](https://www.okx.com/trade-spot/btc-usdt) | The tool | OKXSans | 12, 14, 13 | 99% | 0 |
| [polymarket](https://polymarket.com/) | The tool | Inter | 13, 14, 12 | 86% | 48 |

### Brokers and wealth

| Product | Page seen | Main typeface | Commonest sizes | Text at 14px or less | Small icons in view |
|---|---|---|---|---|---|
| [alpaca](https://alpaca.markets/) | Public page | Geist | 20, 16, 12 | 19% | 2 |
| [betterment](https://www.betterment.com/) | Public page | GT America | 12, 16, 18 | 78% | 6 |
| [etoro](https://www.etoro.com/) | Public page | eToro | 16, 18, 12 | 10% | 6 |
| [ibkr](https://www.interactivebrokers.com/en/home.php) | Public page | Proxima Nova | 16, 24, 14 | 24% | 4 |
| [m1](https://m1.com/) | Public page | Inter | 12, 20, 16 | 45% | 0 |
| [moomoo](https://www.moomoo.com/us) | Public page | MiSans Simple | 14, 10, 16 | 75% | 5 |
| [public](https://public.com/) | Public page | Inter | 12, 14, 16 | 94% | 9 |
| [robinhood](https://robinhood.com/us/en/) | Public page | Phonic | 22, 16, 110 | 0% | 3 |
| [tastytrade](https://tastytrade.com/) | Public page | Inter | 20, 13, 16 | 44% | 3 |
| [wealthfront](https://www.wealthfront.com/) | Public page | Calibre | 18, 14, 24 | 39% | 6 |
| [webull](https://www.webull.com/quote/nysearca-spy) | Public page | Inter | 14, 18, 16 | 53% | 5 |

### Bots and AI

| Product | Page seen | Main typeface | Commonest sizes | Text at 14px or less | Small icons in view |
|---|---|---|---|---|---|
| [3commas](https://3commas.io/) | Public page | manrope | 20, 36, 62 | 0% | 0 |
| [altrady](https://www.altrady.com/) | Public page | Roboto | 13, 15, 14 | 63% | 8 |
| [bitsgap](https://bitsgap.com/) | Public page | Inter | 20, 16, 64 | 0% | 6 |
| [coinrule](https://coinrule.com/) | Public page | Lato | 13, 22, 15 | 47% | 3 |
| [composer](https://www.composer.trade/) | Public page | neue-haas-grotesk-display | 14, 36, 221 | 70% | 2 |
| [hummingbot](https://hummingbot.org/) | Public page | Noto Sans | 14, 20, 18 | 35% | 6 |
| [intellectia](https://intellectia.ai/) | Public page | Plus Jakarta Sans | 18, 14, 80 | 25% | 3 |
| [kavout](https://www.kavout.com/) | Public page | Inter | 13, 16, 14.5 | 38% | 16 |
| [nof1](https://nof1.ai/) | Public page | Signifier | 17, 44, 13 | 7% | 2 |
| [numerai](https://numer.ai/) | Public page | SFMono-Regular | 13, 20, 12 | 64% | 1 |
| [quantconnect](https://www.quantconnect.com/) | Public page | Inter | 14.5, 17, 13.5 | 52% | 21 |
| [rallies](https://rallies.ai/arena) | The tool | Inter | 14.5, 14, 13 | 35% | 41 |
| [tradeideas](https://www.trade-ideas.com/) | Public page | Inter Tight | 17, 14, 18 | 39% | 4 |
| [wundertrading](https://wundertrading.com/en) | Public page | Inter | 16, 14, 12 | 45% | 4 |

### Craft, outside trading

| Product | Page seen | Main typeface | Commonest sizes | Text at 14px or less | Small icons in view |
|---|---|---|---|---|---|
| [copilotmoney](https://www.copilot.money/) | Public page | Matter | 24, 14, 16 | 34% | 1 |
| [linear](https://linear.app/) | Public page | Inter | 15, 11.5, 14.5 | 54% | 36 |
| [mercury](https://mercury.com/) | Public page | arcadia | 12, 21, 14 | 73% | 5 |
| [ramp](https://ramp.com/) | Public page | Lausanne | 7.5, 16, 8 | 64% | 14 |
| [raycast](https://www.raycast.com/) | Public page | Inter | 18, 14, 64 | 42% | 4 |
| [stripe](https://stripe.com/) | Public page | sohne-var | 48, 32, 14 | 15% | 7 |
