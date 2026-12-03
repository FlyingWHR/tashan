# Cut MCP token usage in Claude Code and Cursor

Canonical: https://tashan.sh/learn/reduce-claude-code-mcp-token-usage
Measured: 2026-12-02
Source: tashan (https://tashan.sh)

> **Quick answer.** MCP token waste comes from two places: **tool schemas** loaded upfront and **verbose JSON tool results** returned on every call. Defer or disable unused servers in your host, then wrap local stdio MCP servers with `npx tashan-cli guard --apply` to shrink JSON responses locally before they enter model context.

## Where do MCP tokens actually go in a coding session?

Every connected MCP server adds tool definitions to your prompt, and every tool call writes its raw JSON payload back into conversation history where later turns re-read it.

Host features like deferred tool search reduce schema overhead, but they do not shrink the megabytes of pretty-printed JSON, null fields and repeated keys returned by search, git, database or issue tools.

## How much can local JSON compaction and pruning remove?

Measured locally in `o200k_base` across public repository JSON payloads ([raw JSON](https://tashan.sh/assets/mcp-prune-study.json)):

| Payload | Original | Compacted | Saved |
| --- | --- | --- | --- |
| 20 search results (indented) | 676 | 270 | -60.1% |
| 20 search results (minified) | 431 | 270 | -37.4% |
| 20 full dossiers (indented, nulls) | 21,393 | 15,615 | -27.0% |
| 60 full dossiers (minified, nulls) | 44,256 | 43,639 | -1.4% |

In a metered 3-turn GPT-4.1 mini Git task, table compaction cut end-to-end API spend by 23.6% with identical answers. See the [full cost study](https://tashan.sh/learn/reduce-mcp-tool-output-cost).

## How do I wrap my local MCP servers in one command?

Preview which configs across Claude Code, Cursor, VS Code and Windsurf will be wrapped:

```
npx tashan-cli guard
```

Apply the wrapper (saves automatic `*.tashan.bak` backups, reversible anytime):

```
npx tashan-cli guard --apply
npx tashan-cli daily
```

Undo everything with `npx tashan-cli guard --restore --apply`. Or test one JSON file locally first with `npx tashan-cli tokens results.json --prune --table`.

## When does response compaction NOT help?

Single-record objects and already-minified non-tabular JSON without null fields save zero tokens. Free mode measures removable tokens on your real traffic first so you can verify break-even before subscribing.

For oversized dumps that still flood context, add `--spill` to write large responses to a local temp file and pass a compact preview back to the agent.

## FAQ

### Does tashan upload my tool outputs or prompts?

No. Wrapping, token counting, pruning, table encoding, spilling and secret redaction all run locally on your machine.

### Can I test savings before paying for Pro?

Yes. Free mode counts removable tokens in o200k_base and scrubs leaked secrets locally; Pro emits the compacted payload live.

### Is guard --apply reversible?

Yes. Every modified config file gets a *.tashan.bak backup, and npx tashan-cli guard --restore --apply reverts it.
