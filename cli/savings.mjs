// Local daily totals for tool text returned by connected stdio MCP tools.
import { appendFileSync, mkdirSync, createReadStream, writeFileSync } from "node:fs";
import { once } from "node:events";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { dirname, join } from "node:path";
import { randomBytes } from "node:crypto";
import { compareJson, spillText } from "./tokens.mjs";
import { redactSecrets } from "./guard.mjs";

function appendReceipt(path, before, after, possible, secrets = 0) {
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  const date = new Date().toLocaleDateString("en-CA");
  const rec = { date, before, after, possible };
  if (secrets) rec.secrets = secrets;
  appendFileSync(path, JSON.stringify(rec) + "\n", { mode: 0o600 });
}

export async function dailySavings(path) {
  const days = new Map();
  try {
    for await (const line of createInterface({ input: createReadStream(path), crlfDelay: Infinity })) {
      if (!line.trim()) continue;
      const { date, before, after, possible, secrets = 0 } = JSON.parse(line);
      const row = days.get(date) || { date, calls: 0, original: 0, returned: 0, removed: 0, available: 0, secrets: 0 };
      row.calls++;
      row.original += before;
      row.returned += after;
      row.removed += before - after;
      row.available += possible;
      row.secrets += secrets;
      days.set(date, row);
    }
  } catch (err) {
    if (err.code !== "ENOENT") throw err;
  }
  return [...days.values()].sort((a, b) => b.date.localeCompare(a.date));
}

export function dailyText(days) {
  if (!days.length) return "No tool results measured yet. Connect a local MCP server with `tashan guard --apply` or `tashan wrap`.\n";
  const hasSecrets = days.some(r => r.secrets > 0);
  const columns = hasSecrets
    ? ["Date", "Calls", "Original", "Returned", "Removed", "Available", "Secrets"]
    : ["Date", "Calls", "Original", "Returned", "Removed", "Available"];
  const rows = days.map(r => {
    const base = [r.date, r.calls, r.original, r.returned, r.removed, r.available];
    if (hasSecrets) base.push(r.secrets);
    return base.map(String);
  });
  const widths = columns.map((name, i) => Math.max(name.length, ...rows.map(row => row[i].length)));
  const totalRemoved = days.reduce((n, r) => n + r.removed, 0);
  const totalAvail = days.reduce((n, r) => n + r.available, 0);
  const refTok = totalRemoved || totalAvail;
  const fmtUsd = (rate) => {
    const v = refTok * rate / 1e6;
    return v > 0 && v < 0.005 ? "<$0.01" : `~$${v.toFixed(2)}`;
  };
  const usdLine = refTok > 0
    ? `\nList-rate reference (${totalRemoved ? "removed" : "available"} ${refTok.toLocaleString()} tok): ${fmtUsd(3)} at $3/M · ${fmtUsd(15)} at $15/M.`
    : "";
  return [columns, ...rows].map(row => row.map((value, i) => value.padStart(widths[i])).join("  ")).join("\n")
    + "\nTool text · o200k_base · Available = additional tokens removable in preview mode." + usdLine + "\n";
}

const parse = line => { try { return JSON.parse(line); } catch { return null; } };

/** Measure (and when permitted, transform) one JSON-RPC MCP tool response line.
 *  Security (secret redaction) ALWAYS applies on the wire even in free mode; token reduction
 *  applies live with Pro and records `possible` savings in free mode. */
export function measure(line, msg, pro, optsOrTable = false) {
  const opts = typeof optsOrTable === "boolean" ? { table: optsOrTable } : (optsOrTable || {});
  const table = Boolean(opts.table);
  const prune = Boolean(opts.prune);
  const redact = Boolean(opts.redact);
  const spill = Boolean(opts.spill);
  const spillDir = opts.spillDir || null;
  const spillThreshold = opts.spillThreshold || 4000;

  if (msg.error || msg.result?.isError || !Array.isArray(msg.result?.content)) return null;
  let before = 0, delta = 0, matched = false, secrets = 0, mutated = false;

  for (const block of msg.result.content) {
    if (block?.type !== "text" || typeof block.text !== "string") continue;
    let text = block.text;

    // 1. Security first — always free, never paywalled.
    if (redact) {
      const scrubbed = redactSecrets(text);
      if (scrubbed.count > 0) {
        secrets += scrubbed.count;
        text = scrubbed.text;
        block.text = text;
        mutated = true;
      }
    }

    // 2. JSON compression (compact, --table, --prune).
    let blockBefore = null;
    let candidate = text;
    if (/^\s*(?:\[|\{)/.test(text)) {
      try {
        const value = compareJson(text, { table, prune });
        matched = true;
        blockBefore = value.report.before;
        candidate = value.output;
      } catch { /* non-JSON text falls through to spill check */ }
    }

    // 3. Oversized payload spill-to-file pointer (optional --spill).
    if (spill) {
      const id = Date.now().toString(36) + "-" + randomBytes(4).toString("hex");
      const targetPath = spillDir ? join(spillDir, `${id}.txt`) : `/tmp/tashan-spill-${id}.txt`;
      const sp = spillText(candidate, targetPath, spillThreshold);
      if (blockBefore === null && sp.spilled) blockBefore = sp.report.before;
      if (sp.spilled) {
        matched = true;
        if (pro && spillDir) {
          mkdirSync(spillDir, { recursive: true, mode: 0o700 });
          writeFileSync(targetPath, candidate, { mode: 0o600 });
        }
        candidate = sp.output;
      }
    }

    if (blockBefore !== null) {
      const saved = candidate === text ? 0 : Math.max(0, blockBefore - spillText(candidate, "", Number.MAX_SAFE_INTEGER).report.before);
      before += blockBefore;
      delta += saved;
      if (pro && candidate !== text && saved > 0) {
        block.text = candidate;
        mutated = true;
      }
    }
  }

  if (!matched && !secrets) return null;
  let output = line;
  if (mutated) {
    if (!redact && !prune && !spill && delta) {
      // Exact-JSON pass-through check when neither redaction nor lossy pruning is active.
      const compactEnvelope = line.replace(/"(?:\\[\s\S]|[^"\\])*"|[ \t\r\n]+/g, m => m.startsWith('"') ? m : "");
      if (JSON.stringify(JSON.parse(line)) !== compactEnvelope) return null;
    }
    output = JSON.stringify(msg);
  }
  return { output, before, after: pro ? before - delta : before, possible: pro ? 0 : delta, secrets };
}

function writeLine(stream, line) {
  return new Promise((resolve, reject) => {
    stream.write(line + "\n", err => err ? reject(err) : resolve());
  });
}

export async function wrapServer(command, args, { path, table, prune = false, redact = false, spill = false, spillDir, getPro }) {
  const env = { ...process.env };
  delete env.TASHAN_KEY;
  const child = spawn(command, args, { stdio: ["pipe", "pipe", "inherit"], env });
  const pending = new Set();
  const onSignal = () => child.kill("SIGTERM");
  process.once("SIGTERM", onSignal);
  process.once("SIGINT", onSignal);
  const incoming = createInterface({ input: process.stdin, crlfDelay: Infinity });
  const outgoing = createInterface({ input: child.stdout, crlfDelay: Infinity });
  const forward = async () => {
    for await (const line of incoming) {
      const msg = parse(line);
      if (msg?.method === "tools/call" && msg.id != null) pending.add(msg.id);
      await writeLine(child.stdin, line);
    }
    child.stdin.end();
  };
  const send = async () => {
    for await (const line of outgoing) {
      const msg = parse(line);
      const result = msg && !msg.method && pending.delete(msg.id)
        ? measure(line, msg, await getPro(), { table, prune, redact, spill, spillDir }) : null;
      await writeLine(process.stdout, result ? result.output : line);
      if (result) {
        try { appendReceipt(path, result.before, result.after, result.possible, result.secrets); }
        catch (err) { process.stderr.write("Could not record daily usage: " + err.message + "\n"); }
      }
    }
  };
  const closed = once(child, "close");
  child.stdin.on("error", () => {}); // A child can exit before consuming its input.
  try {
    const writing = forward().catch(err => {
      if (err.code !== "EPIPE" && err.code !== "ERR_STREAM_DESTROYED") throw err;
    });
    const result = await Promise.all([closed.then(status => {
      incoming.close();
      process.stdin.pause();
      return status;
    }), writing, send()]);
    return result[0][0] ?? 1;
  } finally {
    incoming.close();
    outgoing.close();
    process.stdin.pause();
    process.removeListener("SIGTERM", onSignal);
    process.removeListener("SIGINT", onSignal);
    if (child.exitCode === null && child.signalCode === null) child.kill();
  }
}
