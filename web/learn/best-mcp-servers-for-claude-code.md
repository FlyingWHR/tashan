# Best MCP servers for Claude Code (2026)

Canonical: https://tashan.sh/learn/best-mcp-servers-for-claude-code
Measured: 2026-12-03
Source: tashan (https://tashan.sh)

> **Quick answer.** The most widely adopted and actively maintained MCP servers for Claude Code right now, by measured tashan score (upkeep + freshness, gated by real adoption): **context7**, **chrome-devtools**, and **filesystem** lead. The full ranked list below updates from public evidence — not stars, not sponsorships.

## Which MCP servers are most widely adopted and actively maintained for Claude Code?

Ranked by tashan's tashan score — computed from npm downloads, release cadence, and repository health. Open any row for the full dossier.

| # | Capability | tashan score | Verdict | Adoption |
| --- | --- | --- | --- | --- |
| 1 | memory | 98.0 | — | 212k/wk |
| 2 | filesystem | 97.0 | thin | 1.3M/wk |
| 3 | @supabase/mcp-server-supabase | 97.0 | solid | 239k/wk |
| 4 | @upstash/context7 | 97.0 | deep | 895k/wk |
| 5 | sequential-thinking | 93.0 | — | 273k/wk |
| 6 | firecrawl | 92.0 | solid | 112k/wk |
| 7 | hostinger-api | 91.0 | deep | 214k/wk |
| 8 | figma-console | 89.0 | deep | 77k/wk |
| 9 | @notionhq/notion-mcp-server | 88.0 | deep | 279k/wk |
| 10 | exa-mcp-server | 87.0 | deep | 46k/wk |
| 11 | @swmansion/argent | 87.0 | — | 264k/wk |
| 12 | @mastra/mcp-docs-server | 87.0 | — | 97k/wk |

## Why rank by tashan score instead of GitHub stars?

Stars measure visibility, not fitness. A server can be starred and abandoned. tashan's tashan score blends how actively a server is **maintained** and how **fresh** it is, gated by real **adoption** — and flags single-maintainer and archived risks. See the methodology.

## FAQ

### How do I install one of these?

Open its page and copy the per-client snippet — Claude Code, Cursor, Claude Desktop, or Codex. Most are `claude mcp add <name> -- npx -y <pkg>`.

### Is this list sponsored?

No. The order is computed from public signal — downloads, release cadence and repository health — and there is no paid placement in it.
