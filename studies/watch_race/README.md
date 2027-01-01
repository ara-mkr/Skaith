# The watcher's race

Can an AI that reads public news make simulated money that just holding SPY would not? Written on 1 January 2027, before the first call.

## How it runs
- `trials/watch_race.py`. Every headline is read once and handed to all. They differ in the model only.
- Five models: ChatGPT (`gpt-6.2-sol`) and Claude Sonnet through the owner's plans, Nemotron Ultra and Particle 1 free from OpenRouter, and Qwen 4B on this
  Mac. None is paid for. Flint was tried in the rehearsal and left out before the start: one answer took it eight minutes. GLM, Gemma and Intellect refused
  to answer that day because too many people were asking.
- **The coin:** three large US stocks an hour, picked by chance, 70% up, 1 to 10 days. Same account, same rules, no news.
- Each has $10,000 of simulated money. It never bets on a fall with money: a call that something will fall is scored, and only makes it sell. It starts level with SPY and trades by the watcher's own fixed rules. Costs are counted.
- A model thinks once an hour while the US market is open and every four hours otherwise.

## Fixed before the start
0. **The start** is the opening of the US market on Monday 4 January 2027. The race runs from 1 January to warm up. Until Monday two things may still be added:
   the SEC's contact address and the sign-in for Claude. Whatever is missing by then stays as it is and is reported. Calls that got
   their first price before the start, which can only be Bitcoin, do not count.
   Both were added on 1 January, before the start. Claude was given the opening batch of news that it had missed while signed out.
1. **Length:** the verdict is given on 2 July 2027, six months after the start. Looks before that are reported as looks, never as results.
2. **A model works** if all of these hold that day:
   - at least 100 scored calls, with an average result above zero after costs and t of 2.6 or more. That is stricter than 2, because five models are tried and
     one could get there by luck;
   - its account is ahead of just holding SPY;
   - its average result is better than the coin's.
3. **It is not known** if it has fewer than 100 scored calls. Overlapping calls are not independent, so t flatters. It is shown next to a t computed from weekly
   averages, and when the two disagree the lower one counts.
4. **Nothing is changed on the way:** no model, rule, size or source in the running copy. A better version is a new race with its own start.
5. **Every model stays in the report**, also those that failed, stopped or were never signed in. Hours when a model gave no answer are counted and told.
6. **No real money**, whatever the result. A pass is a reason for a second race, on news that no one has seen yet.

## Known limits
- Free models are sometimes switched off or slow. They miss hours that the others do not.
- The Mac has to be awake. Closing the lid stops the race until it is opened.
- All read the same news and trade the same months, so a good or bad half year for one is partly the same for all.
