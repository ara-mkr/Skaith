# Security & Firewall Architecture — Helix Quant

Helix Quant controls trading workflows and API credentials. Treat any exposed instance as a production financial system.

## Defense-in-Depth Layers
1. **Zero-Custody Funding:** Helix never collects credit card details, ACH credentials, or customer deposits. Fund accounts directly inside regulated brokerages (Alpaca, Interactive Brokers, Kraken, Coinbase) and connect **trade-only** API keys with withdrawals **disabled**.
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
