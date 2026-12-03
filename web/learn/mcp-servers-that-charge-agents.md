# How many MCP servers charge agents per call?

Canonical: https://tashan.sh/learn/mcp-servers-that-charge-agents
Measured: 2026-12-03
Source: tashan (https://tashan.sh)

> **Quick answer.** **222** of the **12,991** capabilities tashan tracks mention **x402** in their own npm description, and **263** advertise per-call payment in some form — USDC, micropayments, or pay-per-tool-call. That is what the authors *say*, counted from the text they published. It is not a verified integration, and this page does not claim it is.

## Which ones, by adoption?

| package | weekly | what it says | evidence |
| --- | --- | --- | --- |
| shinjuku-shielded | 3,433 | Private x402 payments on Solana: shield, pay, and unshield USDC under caps you set. | measured |
| run402-mcp | 3,068 | x402 pay-per-call infra for agents: $0.03 image generation, Postgres, auth, storage, funct | measured |
| @paystage/preflight | 2,868 | x402 payment safety: agent spend policy enforced before the wallet signs. | measured |
| agentcash | 1,864 | Generic MCP server for calling x402-protected APIs with automatic payment handling | measured |
| asrai-mcp | 1,230 | Crypto signals, screeners, TA, sentiment & AI insights for 5,000 coins. Pay per call via x | measured |
| x402-domain-trust-mcp | 1,135 | Verify domain trust, DNS posture, and HTTP redirect chains with x402 USDC micropayments. | measured |
| presign-guard-wallet-mcp | 1,117 | Agent wallet with limits: pays x402/MPP on Base, Tempo, XRP Ledger and Algorand; phone app | measured |
| onchain-signals-mcp | 982 | Pay-per-call Polymarket intelligence for AI agents: MCP server + x402 (USDC) API | measured |
| @agent402-dev/pay-mcp | 918 | Pay x402 APIs (USDC, PREQ) and run Agent402 Bond deals from your own wallet. Refuses by de | measured |
| nirium-mcp | 837 | Verifiable receipts for AI agent payments on Stellar: anchor, verify, x402 paid endpoints | measured |
| @adrien1212balitrand/auros-mcp | 793 | AUROS Protocol — RWA storefronts + market-watch + unfused desk. Prepaid or x402. Indicativ | measured |
| cbp-guard | 779 | Check an x402 payTo for scam/phishing and address-poisoning lookalikes before paying. $0.0 | measured |
| minia2a-mcp | 759 | minia2a.uk — x402 pay-per-call APIs for AI agents, USDC on Base, 5 free trials per wallet. | measured |
| ephemeral-cloud-mcp | 745 | Temporary webhooks, URL watches and delayed callbacks for AI agents. Pay per use in USDC ( | measured |
| genesis402-mcp | 721 | Counterparty checks, sanctions screening, company lookup and 360 pay-per-call APIs over x4 | measured |

## Why does the distinction between 'says' and 'does' matter here?

Because money is involved. A keyword in a description costs an author nothing — this index already had to stop trusting npm keywords when a Yahoo Finance client turned out to declare `mcp`, `agent` and `skill`. tashan can tell you how many packages make the claim, and what their upkeep, advisories and provenance look like. It cannot tell you a payment endpoint honours what it charges for.

## Is anyone worried about this already?

Yes, and it is in the corpus: at least one server exists purely to “verify x402 payment endpoints before an AI agent pays”, with scam scoring. A market that has grown its own fraud-checking layer is a market with fraud in it.

## How do I check one before my agent pays it?

```
curl -s 'https://tashan.sh/v0.1/lookup?name=

'
```

Free, no account. You get the score, the advisories at the version you would install, whether it was built in CI with attestation, and what it declares it can reach. None of that is a guarantee about a payment endpoint — it is the public evidence about the package serving it.

## FAQ

### Does tashan take agent payments?

Request a paid operation to get its current HTTP 402 quote. When settlement is available, the response includes the accepted network, asset and amount. Lookups are free.

### Is this list current?

It is recounted from npm descriptions every night, and the page does not render at all below 25 — a table of six would be noise dressed as a trend.
