# Pricing plan

A proposal. Nothing is for sale yet, and the prices are a starting point.

## The idea

The app is free and MIT-licensed, all of it. What people pay for is not having to run it themselves. That is how Hermes Agent works:
the agent is free and MIT, and paid plans ([Plus, Super and Ultra at $20, $100 and $200](https://alphasignal.ai/news/nous-research-rebuilds-hermes-agent-pricing-around-always-on-cloud-hosting))
include an always-on cloud agent and AI usage. LuxAlgo is similar: [Vela's charting core is Apache-2.0](https://vela.dev/pricing/) and the
company charges for AI usage and licenses.

It fits this app unusually well, because an AI space only trades while the app is open. "It keeps running when your laptop is shut" is
worth money and takes nothing away from the free version.

| | Free | Plus | Pro | Max | Team | Quant |
|---|---|---|---|---|---|---|
| Price | $0 | $20 a month | $50 a month | $200 a month | $60 a person a month, from 3 | Custom |
| AI spaces in the cloud | | 3 | 15 | 50 | Shared pool | Agreed |
| AI | Your own keys, subscriptions or local models | Included | Larger allowance | Largest allowance | Pooled | Theirs or ours |
| Runs around the clock | On your own server | Yes | Yes | Yes | Yes | Private cloud or their servers |
| Alerts by phone and email | Telegram, set up yourself | Yes | Yes | Yes | Yes | Yes |
| Extra | | | Two AIs on every space | First in line for help | Shared spaces, roles | Own data and markets, audit export, single sign-on |

Max, Team and Quant were added on 22 December 2026. The owner agreed the prices the same day: Max at $200 a month and Team at $60 a person a month, from 3 people. Quant stays custom. For Quant, [Vela](https://vela.dev/pricing/) is a guide:
its business licence is $20,000 a year and its enterprise price is not published. Quant sells to professionals, so the lawyer in step 1 below
matters most there.

**Promises that keep the open-source part honest**

- No feature is ever removed from the free version to sell a plan.
- Anyone can run the cloud version themselves.
- No share of profits, ever. It would reward risk, and it brings its own rules.
- Leaving is one click: all records can be downloaded and opened in the free app.

## Does it add up?

Rough figures, to be measured before launch:

- **AI.** One round is two short calls for each model. In our test rounds a model wrote about 1,500 tokens. With several thousand read,
  that is roughly $0.05 to $0.10 a round on a top model at the prices in `core/helix/ai/budget.py`, or well under $1 a month for one
  space thinking weekly. Hidden reasoning tokens can multiply that, so an allowance is still needed.
- **Hosting.** One small always-on container for each customer is typically a few dollars a month.
- **Cards.** About 3% plus 30 cents.

That leaves room at $20. The risk is the copilot, which one person can use all day, so it needs a daily limit.

## What has to happen before charging anyone

1. **A securities lawyer.** Software that picks trades for paying customers may count as investment advice in the US, even with simulated
   money next to it. There is an [exclusion for publishers](https://natlawreview.com/article/navigating-publishers-exclusion-under-advisers-act), but
   auto-trading is where it gets contested. Starting with simulated money only is the safer first product. Ask before the first sale.
2. **Licensed prices.** The free price source is Yahoo, whose [terms bar commercial use](https://legal.yahoo.com/us/en/frontier/terms/otos/index.html)
   without written permission. A paid cloud needs a data vendor whose license allows showing prices to customers. This could be the largest cost.
3. **AI through business accounts.** The cloud must pay for models with its own API accounts. A customer's Claude or ChatGPT subscription
   can only be used by the app on their own computer.
4. **Accounts, billing and separation.** Sign-up, a payment provider such as Stripe, and one isolated engine per customer. The engine
   assumes a single owner today, so one container each is the honest route.
5. **Signing.** An Apple Developer account ($99 a year) removes the warning Mac users see.
6. **Terms, privacy policy, refunds,** and a check that the name is free to use as a trademark.

## Suggested order

1. Go public with the free app. Learn whether people keep their spaces running.
2. Open a waiting list for the cloud and see whether anyone joins it.
3. Talk to the lawyer and the data vendor. Their answers can change the plan.
4. Build the cloud for ten people, simulated money only. Then charge.
