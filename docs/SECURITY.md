# Security

## What changed on 21 December 2026

These were real gaps, found by testing and closed with a test for each (`core/tests/test_regressions.py`):

- **Forged client address.** `X-Forwarded-For` was trusted from anyone, which bypassed the IP allowlist and rate limits. It
  now counts only when it comes from an address in `HELIX_TRUSTED_PROXIES`, read from the right.
- **Cross-site writes.** Any web page could post to an API on localhost. Writes with a foreign `Origin` are refused.
- **DNS rebinding.** `HELIX_ALLOWED_HOSTS` pins the host name. The desktop app always sets it.
- **Forgeable sessions.** With no secret key set, sessions were signed with a fixed string. A random key is now created.
- **Key in a URL.** The Gemini key was sent as a query parameter. It is now a header.
- **Risk limits that never fired.** Daily loss and drawdown compared equity with itself.

## Real money

- Real-money keys are stored apart from paper keys. The live endpoint cannot be constructed with paper keys or without the gate.
- A passcode (Argon2id) is needed to save those keys, open or restart a real-money space, and loosen limits. Five wrong tries
  lock it for 15 minutes, and restarting the app does not reset that.
- Orders are recorded before they are sent and carry a fixed id, so a crash or lost reply cannot send one twice.
- If the broker's positions differ from the app's records, all trading stops.
- There is no code that withdraws or transfers money.
- Signing in at Alpaca happens on Alpaca's page, in the browser. The app asks for trading in one account, keeps the token
  encrypted, and never shows any part of it. The page Alpaca returns to needs no session, because it only accepts a random
  value that works once and for ten minutes. A real-money sign-in needs the passcode and opens none of the checks.

## The desktop app

It listens on 127.0.0.1 only, on one port, for one host name, and its pages may talk only to it. Saved API keys are
encrypted, with the key in an owner-only file beside them. That protects against a leaked backup of one file, **not** against
someone who can already read your user account.

## The copilot

It chooses from six research actions, and no action touches orders, spaces, limits or keys. Strategies are validated data, so
a bad or manipulated answer can at worst fail validation.

---

# Server deployments

Skaith controls trading workflows and API credentials. Treat any exposed instance as a production financial system.

## Defense-in-Depth Layers
1. **Zero-Custody Funding:** Skaith never collects credit card details, ACH credentials, or customer deposits. Fund accounts directly inside regulated brokerages (Alpaca, Interactive Brokers, Kraken, Coinbase) and connect **trade-only** API keys with withdrawals **disabled**.
2. **Hardcoded Live Lock:** Real-money trading requires all three gates simultaneously: `HELIX_MODE=live`, a passed Phase 9 promotion report, and the exact confirmation phrase `"I UNDERSTAND THIS USES REAL MONEY"`.
3. **API Firewall Middleware (`core/helix/api/security.py`):**
   - Optional CIDR IP allowlist (`HELIX_ALLOWED_IPS="100.64.0.0/10,127.0.0.1/32"` — ideal for Tailscale).
   - Strict security headers (`nosniff`, `DENY` framing, `no-referrer`, `Permissions-Policy`, `COOP`, HSTS over HTTPS).
   - Per-IP sliding-window rate limits (`10 req/min` on `/api/v1/auth/login`, `240 req/min` on API routes).
   - `2 MB` request payload cap (`413 Payload Too Large`).
   - Session auth guard (`HELIX_REQUIRE_AUTH=true`) requiring Argon2id + optional TOTP-issued HMAC bearer tokens on `/api/v1/*`.
   - Every blocked IP, rate limit, oversized body, and auth denial logs to the append-only audit trail.
4. **Encrypted Secrets:** API keys submitted in Settings are encrypted at rest with Fernet (`HELIX_SECRET_KEY`, ≥ 32 chars) and never returned to the browser.
5. **Host Firewall & TLS:**
   - Run `sudo bash deploy/firewall-ufw.sh` on your VPS to close all ports except rate-limited SSH (`22`), HTTP (`80`), and HTTPS (`443`).
   - Postgres (`5432`), API (`8000`), and Web (`3000`) stay private inside Docker.
   - Install `deploy/fail2ban-helix.conf` to ban repeat brute-force or rate-limit abusers.
   - `deploy/Caddyfile` enforces automatic TLS, HSTS preload, `2MB` body limit, stripped `Server` header, and strict security headers.
6. **LLM Prompt-Injection Isolation:** External news and filings are wrapped in untrusted data delimiters with **zero tool access**. LLMs never place orders, and invalid JSON is dropped to no-signal.

## Key Rotation Checklist
- Rotate broker, LLM, and `HELIX_SECRET_KEY` credentials every 90 days (or immediately after any suspected exposure).
- Restrict broker API keys to your VPS static IP wherever supported.
- Never commit `.env` (verified by `gitleaks` CI on every PR).

## AI models

- Models cannot place, size or cancel an order. They return JSON that is validated, and the worst a bad answer can do is be refused.
- Subscription apps start in an empty temporary folder with their tools switched off. They receive a short list of environment
  variables, none of which holds a broker key or this app's secret.
- What is sent to a hosted model: your question or the pot's figures, market prices, strategy rules and test results. Never keys,
  account numbers or your name.

## Microphone
The app's own page may ask for the microphone, and the browser still asks the person. Voice endpoints answer only requests from the same
computer, not through a proxy. `deploy/Caddyfile` keeps the microphone off for hosted copies. Sound is never written to disk or logged.
