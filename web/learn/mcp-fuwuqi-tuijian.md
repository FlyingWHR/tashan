# How to compare MCP server upkeep and adoption

Canonical: https://tashan.sh/learn/mcp-fuwuqi-tuijian
Measured: 2026-12-02
Source: tashan (https://tashan.sh)

> **Quick answer.** Start with the work you need to do. Compare the candidate servers’ recent releases, measured use and known advisories, then inspect the installation instructions for your host.

## Which packages can I compare?

| # | Capability | tashan score | Verdict | Adoption |
| --- | --- | --- | --- | --- |
| 1 | memory | 98.0 | — | 212k/wk |
| 2 | @supabase/mcp-server-supabase | 98.0 | solid | 239k/wk |
| 3 | filesystem | 97.0 | thin | 1.3M/wk |
| 4 | @upstash/context7 | 97.0 | deep | 895k/wk |
| 5 | sequential-thinking | 93.0 | — | 273k/wk |
| 6 | firecrawl | 92.0 | solid | 112k/wk |
| 7 | hostinger-api | 91.0 | deep | 214k/wk |
| 8 | exa-mcp-server | 87.0 | deep | 46k/wk |
| 9 | kubernetes-mcp-server | 86.0 | solid | 52k/wk |
| 10 | kubernetes | 86.0 | solid | 41k/wk |
| 11 | figma-console | 86.0 | deep | 27k/wk |
| 12 | @azure-devops/mcp | 86.0 | — | 213k/wk |

## What should I verify before installation?

Open the package dossier. Check its source, supported client, release date and advisory evidence for the version you plan to install.

## FAQ

### How are packages ordered?

The Tashan score uses public evidence about upkeep, freshness and adoption. The methodology documents its inputs.
