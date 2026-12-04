# Stop MCP secret leaks and audit mcp.json in CI

Canonical: https://tashan.sh/learn/stop-mcp-secret-leaks-and-audit-ci
Measured: 2026-12-04
Source: tashan (https://tashan.sh)

> **Quick answer.** Guard local MCP traffic against accidental secret leaks and supply-chain risks in two free steps: run `npx tashan-cli guard --apply` to scrub high-confidence API keys and private keys locally (`--redact` is always free), and add `SerotoLabs/tashan@main` to GitHub Actions to audit `.mcp.json` and skills on every pull request.

## Why do MCP servers leak secrets or pull in supply-chain risk?

Local MCP servers read files, environment dumps, logs and shell output, then return raw text straight into your LLM context window — where API tokens and private keys become part of provider logs.

On the install side, across 6,434 scanned npm MCP packages in tashan’s nightly index, 62.1% publish without CI provenance and 321 execute install-time scripts. See the [nightly census](https://tashan.sh/learn/mcp-supply-chain-watch).

## How do I scrub secrets from MCP tool output locally?

Wrap your local stdio MCP servers with tashan’s local proxy:

```
npx tashan-cli guard --apply
```

`guard` turns on `--redact` by default. Before tool output reaches your agent, high-confidence credentials (OpenAI, Anthropic, AWS, GitHub, Stripe, Slack keys and PEM private keys) are replaced locally with redacted placeholders. Secret redaction is always free.

## How do I audit local configs and block risky PRs in GitHub Actions?

Audit Claude Code, Cursor, VS Code, Windsurf and Claude skills locally without uploading configs:

```
npx tashan-cli doctor
```

Add five lines to a workflow to post a pull-request audit summary and optionally fail on alerts:

```
- uses: SerotoLabs/tashan@main
  with:
    fail-on: alert
    comment: true
```

You can also [paste a config in the browser](https://tashan.sh/audit) or read [full CI setup options](https://tashan.sh/start.html#ci).

## What are the honest limits of these checks?

Pattern-based redaction catches known high-confidence key formats, not arbitrary custom passwords or PII. Always scope MCP file permissions tightly in addition to redacting output.

OSV advisory checks match the server’s own npm package at its current version, not transitive dependencies, and tashan does not execute servers or perform manual source audits.

## FAQ

### Is secret redaction (--redact) free?

Yes. Local secret redaction and all security checks (doctor, /audit, GitHub Action, OSV findings) are always free.

### Does tashan doctor or the GitHub Action upload my secrets?

No. Only package identifiers (such as npm package names) are looked up against the public index; env vars and secrets stay local.

### Which clients does guard --apply support?

Claude Code, Cursor, VS Code and Windsurf stdio MCP configurations, with automatic *.tashan.bak backups.
