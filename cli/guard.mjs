// tashan guard — one-command local steward for MCP configs + runtime secret redaction.
//
// Security is always free (never paywalled). This module:
//  1. Wraps/restores local stdio MCP server entries across Claude Code, Claude Desktop,
//     Cursor, VS Code and Windsurf with one command (`tashan guard --apply` / `--restore`),
//     always saving a `.tashan.bak` backup before mutating any config file.
//  2. Redacts high-confidence credentials/private keys locally before tool text enters
//     model context (`redactSecrets`), recording only the count in the local daily ledger.
//
// Pure functions accept injected fs helpers so tests never touch a real home directory.

import { copyFileSync, existsSync, readFileSync, writeFileSync } from "node:fs";
import { basename, delimiter, join } from "node:path";

const TASHAN_BIN = /^(?:tashan(?:-cli)?)(?:\.(?:cmd|exe|mjs))?$/i;
const NPX_BIN = /^npx(?:\.(?:cmd|exe))?$/i;

// High-confidence credential patterns only — tuned for near-zero false positives on code/logs.
const SECRET_RULES = [
  { name: "PRIVATE_KEY",     re: /-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z0-9 ]*PRIVATE KEY-----/g },
  { name: "ANTHROPIC_KEY",   re: /\bsk-ant-[A-Za-z0-9_-]{20,}\b/g },
  { name: "OPENAI_KEY",      re: /\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{32,}\b/g },
  { name: "GITHUB_TOKEN",    re: /\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b/g },
  { name: "GITHUB_PAT",      re: /\bgithub_pat_[A-Za-z0-9_]{30,}\b/g },
  { name: "AWS_ACCESS_KEY",  re: /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g },
  { name: "STRIPE_KEY",      re: /\b(?:sk|rk)_live_[A-Za-z0-9]{20,}\b/g },
  { name: "SLACK_TOKEN",     re: /\bxox[baprs]-[0-9A-Za-z-]{20,}\b/g },
  { name: "CLOUDFLARE_TOKEN",re: /\bcfut_[A-Za-z0-9_-]{24,}\b/g },
];

/** Scrub high-confidence secrets locally. Never logs or returns the original secret value. */
export function redactSecrets(input) {
  if (typeof input !== "string" || !input) return { text: input, count: 0, types: [] };
  let text = input;
  let count = 0;
  const types = new Set();
  for (const rule of SECRET_RULES) {
    text = text.replace(rule.re, () => {
      count += 1;
      types.add(rule.name);
      return `[REDACTED:${rule.name}]`;
    });
  }
  return { text, count, types: [...types] };
}

/** Pick the safest runnable wrapper command for the user's machine:
 *  use `tashan` directly when globally installed on PATH (zero npx overhead),
 *  otherwise fall back to `npx -y tashan-cli` so configs never fail with ENOENT. */
export function resolveGuardRunner(envPath = process.env.PATH || "", exists = existsSync, platform = process.platform) {
  const bins = platform === "win32" ? ["tashan.cmd", "tashan.exe", "tashan"] : ["tashan"];
  for (const dir of String(envPath).split(delimiter).filter(Boolean)) {
    for (const b of bins) {
      if (exists(join(dir, b))) return { command: "tashan", prefix: [] };
    }
  }
  return { command: "npx", prefix: ["-y", "tashan-cli"] };
}

/** Detect whether an MCP config entry is already wrapped with either
 *  `tashan wrap ... -- <cmd>` or `npx -y tashan-cli wrap ... -- <cmd>`. */
export function unwrapEntry(entry) {
  if (!entry || typeof entry !== "object" || typeof entry.command !== "string") {
    return { wrapped: false };
  }
  const cmdBase = basename(entry.command);
  const args = Array.isArray(entry.args) ? entry.args.map(String) : [];
  let wrapIdx = -1;
  if (TASHAN_BIN.test(cmdBase) && args[0] === "wrap") {
    wrapIdx = 0;
  } else if (NPX_BIN.test(cmdBase)) {
    const pkgIdx = args.findIndex(a => !a.startsWith("-"));
    if (pkgIdx >= 0 && /^tashan-cli(?:@|$)/.test(args[pkgIdx]) && args[pkgIdx + 1] === "wrap") {
      wrapIdx = pkgIdx + 1;
    }
  }
  if (wrapIdx < 0) return { wrapped: false };
  const split = args.indexOf("--", wrapIdx + 1);
  if (split < wrapIdx + 1 || !args[split + 1]) return { wrapped: false };
  return {
    wrapped: true,
    flags: args.slice(wrapIdx + 1, split),
    command: String(args[split + 1]),
    args: args.slice(split + 2).map(String),
  };
}

/** True when an entry is Tashan's own MCP server (never wrap ourselves recursively). */
export function isSelfEntry(entry) {
  if (!entry || typeof entry !== "object" || typeof entry.command !== "string") return false;
  if (unwrapEntry(entry).wrapped) return false;
  const cmdBase = basename(entry.command);
  const args = Array.isArray(entry.args) ? entry.args : [];
  if (/^tashan-mcp(?:\.(?:cmd|exe|mjs))?$/i.test(cmdBase)) return true;
  if (TASHAN_BIN.test(cmdBase) && args[0] === "mcp") return true;
  if (NPX_BIN.test(cmdBase) && args.some(a => /^tashan-cli(?:@|$)/.test(String(a)))) return true;
  return false;
}

/** Wrap a local stdio MCP server entry with `tashan wrap [flags...] -- <cmd> [args...]`
 *  or `npx -y tashan-cli wrap [flags...] -- <cmd> [args...]`. */
export function wrapEntry(entry, flags = ["--prune", "--redact"], binOrRunner = "tashan") {
  if (!entry || typeof entry !== "object" || entry.url || !entry.command) return null;
  if (isSelfEntry(entry)) return null;
  const runner = typeof binOrRunner === "string"
    ? { command: binOrRunner, prefix: [] }
    : { command: binOrRunner?.command || "tashan", prefix: Array.isArray(binOrRunner?.prefix) ? binOrRunner.prefix : [] };
  const existing = unwrapEntry(entry);
  const origCmd = existing.wrapped ? existing.command : String(entry.command);
  const origArgs = existing.wrapped ? existing.args : (Array.isArray(entry.args) ? entry.args.map(String) : []);
  const nextArgs = [...runner.prefix, "wrap", ...flags, "--", origCmd, ...origArgs];
  const next = { ...entry, command: runner.command, args: nextArgs };
  const unchanged = existing.wrapped && entry.command === runner.command &&
    JSON.stringify(entry.args) === JSON.stringify(nextArgs);
  return { entry: next, unchanged, wasWrapped: existing.wrapped };
}

/** Restore a wrapped entry back to its original `{ command, args }`. */
export function restoreEntry(entry) {
  const u = unwrapEntry(entry);
  if (!u.wrapped) return null;
  return { ...entry, command: u.command, args: u.args };
}

/** Inspect local config files and plan guard (wrap) or restore actions without writing disk. */
export function planGuard(locations, opts = {}, deps = {}) {
  const exists = deps.exists || existsSync;
  const read = deps.read || readFileSync;
  const mode = opts.restore ? "restore" : "wrap";
  const flags = opts.flags || ["--prune", "--redact"];
  const runner = opts.runner || opts.bin || "tashan";
  const files = [];
  const problems = [];

  for (const loc of locations) {
    if (!exists(loc.path)) continue;
    let json;
    try { json = JSON.parse(read(loc.path, "utf8")); }
    catch { problems.push({ path: loc.path, error: "unreadable or invalid JSON" }); continue; }

    const block = json[loc.key];
    if (!block || typeof block !== "object") continue;

    const actions = [];
    const nextBlock = { ...block };
    let changed = false;

    for (const [name, entry] of Object.entries(block)) {
      if (!entry || typeof entry !== "object") continue;
      if (mode === "restore") {
        const restored = restoreEntry(entry);
        if (restored) {
          nextBlock[name] = restored;
          actions.push({ name, status: "restore", command: restored.command });
          changed = true;
        } else {
          actions.push({ name, status: "unwrapped" });
        }
        continue;
      }
      if (entry.url) {
        actions.push({ name, status: "skip-remote" });
        continue;
      }
      if (isSelfEntry(entry)) {
        actions.push({ name, status: "skip-self" });
        continue;
      }
      const wrapped = wrapEntry(entry, flags, runner);
      if (!wrapped) {
        actions.push({ name, status: "skip-unknown" });
        continue;
      }
      if (wrapped.unchanged) {
        actions.push({ name, status: "already-guarded" });
      } else {
        nextBlock[name] = wrapped.entry;
        actions.push({ name, status: wrapped.wasWrapped ? "update" : "wrap", command: entry.command });
        changed = true;
      }
    }

    if (actions.length) {
      files.push({
        client: loc.client,
        scope: loc.scope || "user",
        path: loc.path,
        key: loc.key,
        changed,
        actions,
        nextJson: changed ? { ...json, [loc.key]: nextBlock } : json,
      });
    }
  }
  return { mode, flags, files, problems };
}

/** Apply a guard/restore plan to disk, preserving the original `.tashan.bak` backup. */
export function applyGuard(plan, deps = {}) {
  const copy = deps.copy || copyFileSync;
  const write = deps.write || writeFileSync;
  const exists = deps.exists || existsSync;
  const written = [];
  for (const f of plan.files) {
    if (!f.changed) continue;
    const backup = f.path + ".tashan.bak";
    if (!exists(backup)) copy(f.path, backup);
    write(f.path, JSON.stringify(f.nextJson, null, 2) + "\n", "utf8");
    written.push({ path: f.path, backup });
  }
  return written;
}

/** Render a crisp terminal summary in tashan's Bloomberg-terminal voice. */
export function formatGuardPlan(plan, applied = false) {
  const lines = [];
  const totalReady = plan.files.reduce((n, f) =>
    n + f.actions.filter(a => a.status === "wrap" || a.status === "update" || a.status === "restore").length, 0);
  const totalAlready = plan.files.reduce((n, f) =>
    n + f.actions.filter(a => a.status === "already-guarded").length, 0);

  if (!plan.files.length) {
    return "No local MCP config files with stdio servers found.\n";
  }

  for (const f of plan.files) {
    lines.push(`${f.client} (${f.scope}) · ${f.path}`);
    for (const a of f.actions) {
      const label =
        a.status === "wrap" ? (applied ? "guarded" : "ready to guard") :
        a.status === "update" ? (applied ? "updated" : "ready to update") :
        a.status === "restore" ? (applied ? "restored" : "ready to restore") :
        a.status === "already-guarded" ? "already guarded" :
        a.status === "skip-remote" ? "remote (skipped)" :
        a.status === "skip-self" ? "tashan (skipped)" :
        a.status;
      lines.push(`  ${a.name.padEnd(28)} ${label}`);
    }
  }

  if (plan.problems.length) {
    for (const p of plan.problems) lines.push(`  ! ${p.path}: ${p.error}`);
  }

  if (plan.mode === "restore") {
    lines.push(applied
      ? `\nRestored ${totalReady} server(s). Reconnect your client to apply.`
      : `\nDry run · ${totalReady} wrapped server(s) can be restored. Run \`tashan guard --restore --apply\` to write changes.`);
  } else {
    lines.push(applied
      ? `\nGuarded ${totalReady} server(s) (${totalAlready} already guarded) with flags: ${plan.flags.join(" ")}.\nBackups saved as *.tashan.bak. Reconnect your client, then run \`tashan daily\`.`
      : `\nDry run · ${totalReady} server(s) ready to guard, ${totalAlready} already guarded (flags: ${plan.flags.join(" ")}).\nRun \`tashan guard --apply\` to write changes (saves *.tashan.bak backups).`);
  }
  return lines.join("\n") + "\n";
}
