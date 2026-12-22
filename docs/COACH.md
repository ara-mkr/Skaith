# Trading by hand, with a coach

The Trade page is the opposite of an AI space: a person trades simulated money, and the AI watches, warns, explains and
draws. No real money and no broker account can be reached from it.

## The account (`core/helix/hand/book.py`)
- One account, long only, no borrowing. It uses the desk's price feed, bookkeeping (`spaces/booking.py`), costs and
  `RiskEngine`, with limits that only forbid borrowing. Losing the practice money never trips the desk's kill switch.
- An order fills only at a price struck after it was sent, while the market is open. The kill switch stops buying, never selling.
- Stops and targets are checked about every eight seconds while the app is open. A stop sells at the price seen, which can be below
  the stop. A target never pays more than was asked. Nothing is checked while the app is closed.

## Warnings (`rules.py`)
Fixed arithmetic, the same with or without an AI. The engine refuses an order until every current warning has been shown, and
then lets the person go ahead.

| Warning | When | Serious when |
|---|---|---|
| A lot in one trade | over 25% of the account in one symbol | over 50% |
| No stop | no stop on the position | always |
| A big loss if the stop is hit | over 2% of the account | over 5% |
| Risking more than you could make | the target is closer than the stop | |
| The stop is very close | under half of a normal day's range | |
| Adding to a losing trade | the position is down more than 0.5% | always |
| Trading a lot | 5 orders in an hour or 12 in a day | |
| Straight after a loss | within 30 minutes of a losing trade | |
| Not much trading | order over 1% of a normal day, or under $2 million a day | over 5% |
| Probably a wide spread | estimated at over 0.75% | over 2% |
| These move together | 3 positions, or 60% of the account, with daily moves correlated at 0.7 or more | over 60% |
| Taking away or widening a stop | on an open position | always |

The spread is an estimate from daily highs and lows (Corwin and Schultz, 2012), because the free price feed has no bid or ask. The
screen says so. On real data it gave about 0% for SPY and Bitcoin and 1 to 2% for thinly traded shares.

## Feedback (`feedback.py`)
Built from finished trades, with all costs counted. It judges the decision: a loss inside the plan is good, a win without a stop is
not. Habits need at least five trades, and three on each side of any comparison.

## The coach (`coach.py`)
- It is given copies of the account and has no reference to the code that accepts orders. It can fill in the ticket; only a click sends it.
- Its answer is checked data: words, up to eight shapes, and ticket numbers. Figures that are not in the facts, claims to have
  traded, and promises are sent back. After three tries, or 150 seconds (45 when spoken), the fixed rules answer instead and the
  screen says so.
- Asking a question, or closing a trade, sends the question, the practice account, the last trades and recent prices to the model
  chosen in Settings, as the copilot does. With the built-in assistant nothing is sent.
- Shapes (`drawings.py`): level, zone, trend line, risk and reward, marker, note. Anything else is refused, times are moved onto real bars, and
  prices far off the chart are dropped. Each shape is also written out in words.

## Voice (`core/helix/voice/`, `web/lib/voice/`)
- **Start:** the button or Ctrl/⌘+J, or, once "Listen for" is ticked, two claps or "Hey <name>". Listening for those is off every
  time the page opens. A red light shows while the microphone is open, and clicking it closes the microphone.
- **Stop:** speak up, press Escape, or press Stop.
- **Private:** the page finds claps and speech itself and hands each spoken piece to the engine on the same computer. Sound is
  held in memory and never written down. The engine refuses voice requests from any other computer.
- **Files:** 160 MB, fetched once after the person agrees, from pinned versions, each checked against a SHA-256.
- **Speaking:** Kokoro-82M with one voice, George (`bm_george`). **Listening:** Moonshine base. Both run on the processor.
- **No espeak-ng:** it is GPL. Pronunciation comes from misaki's British dictionaries (Apache-2.0), rules for endings, numbers and
  tickers, and letter-to-sound rules for words in no dictionary. Unusual names can be said oddly.
- **The name** (`ai/names.py`) follows the model until the person picks their own in Settings.

## Tests
`core`: `test_hand.py`, `test_hand_coach.py`, `test_voice.py`, `test_ai_names.py`. `web`: `npm test`. To check the real voice files as well:
`HELIX_VOICE_DIR=<data folder> uv run pytest tests/test_voice.py`.
