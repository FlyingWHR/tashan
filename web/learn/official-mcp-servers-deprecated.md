# Which official MCP reference servers are deprecated?

Canonical: https://tashan.sh/learn/official-mcp-servers-deprecated
Measured: 2026-12-04
Source: tashan (https://tashan.sh)

> **Quick answer.** npm currently marks **5** of the `@modelcontextprotocol/server-*` reference servers as **deprecated — “Package no longer supported”**: `@modelcontextprotocol/server-brave-search`, `@modelcontextprotocol/server-gdrive`, `@modelcontextprotocol/server-github`, `@modelcontextprotocol/server-postgres`, `@modelcontextprotocol/server-puppeteer`. Still published without a deprecation notice: `@modelcontextprotocol/server-basic-preact`, `@modelcontextprotocol/server-basic-react`, `@modelcontextprotocol/server-basic-solid`, `@modelcontextprotocol/server-basic-svelte`, `@modelcontextprotocol/server-basic-vanillajs`, `@modelcontextprotocol/server-basic-vue`, `@modelcontextprotocol/server-budget-allocator`, `@modelcontextprotocol/server-cohort-heatmap`, `@modelcontextprotocol/server-customer-segmentation`, `@modelcontextprotocol/server-debug`, `@modelcontextprotocol/server-everything`, `@modelcontextprotocol/server-filesystem`, `@modelcontextprotocol/server-lazy-auth`, `@modelcontextprotocol/server-map`, `@modelcontextprotocol/server-memory`, `@modelcontextprotocol/server-pdf`, `@modelcontextprotocol/server-scenario-modeler`, `@modelcontextprotocol/server-sequential-thinking`, `@modelcontextprotocol/server-shadertoy`, `@modelcontextprotocol/server-sheet-music`, `@modelcontextprotocol/server-system-monitor`, `@modelcontextprotocol/server-threejs`, `@modelcontextprotocol/server-transcript`, `@modelcontextprotocol/server-video-resource`, `@modelcontextprotocol/server-wiki-explorer`. These were the canonical examples for two years, so they are what an assistant recommends from memory.

## Which ones does npm mark as no longer supported?

| package | latest | evidence |
| --- | --- | --- |
| @modelcontextprotocol/server-brave-search | 0.6.2 | measurement |
| @modelcontextprotocol/server-gdrive | 2025.1.14 | measurement |
| @modelcontextprotocol/server-github | 2025.4.8 | measurement |
| @modelcontextprotocol/server-postgres | 0.6.2 | measurement |
| @modelcontextprotocol/server-puppeteer | 2025.5.12 | measurement |

## Why does an AI assistant still recommend them?

Because they were the reference implementation when its training data was collected. A model has no way to observe a deprecation flag published afterwards, and npm will install a deprecated package without failing — it prints a warning most agents never surface.

## How do I check before installing?

One request, no account:

```
curl -s 'https://tashan.sh/v0.1/lookup?name=@modelcontextprotocol/server-github'
```

Or hand over a whole config and get every risk back at once with `POST /v0.1/audit`. Both are free and need no account.

## What should be used instead?

tashan does not pick a favourite by hand. The task hubs rank what is measured and maintained for each job — and the ranking excludes anything carrying a live advisory or a deprecation notice, which is exactly how these packages drop out of it.

## FAQ

### Does deprecated mean unsafe?

No. It means the author has said they are no longer supporting it, so bugs and vulnerabilities will not be fixed. Deprecation and a security advisory are separate facts and tashan reports them separately.

### Is this list current?

It is regenerated from npm every night. The page only renders the packages carrying a deprecation notice at the time of the last run.
