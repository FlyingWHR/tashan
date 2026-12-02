import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { redactSecrets, unwrapEntry, wrapEntry, restoreEntry, planGuard, applyGuard } from "./guard.mjs";
import { compareJson, pruneValue, spillText } from "./tokens.mjs";
import { measure, dailyText } from "./savings.mjs";
import { identify } from "./doctor.mjs";

// 1. Local secret redaction — catches real credentials, ignores normal code/JSON.
{
  const ghp = "ghp_" + "A".repeat(36);
  const ant = "sk-ant-" + "api03-" + "B".repeat(30);
  const aws = "AKIA" + "1234567890ABCDEF";
  const cf = "cfut_" + "C".repeat(32);
  const pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEF\n-----END PRIVATE KEY-----";
  const sample = JSON.stringify({ ghp, ant, aws, cf, pem, ok: "normal_value_12345" });
  const r = redactSecrets(sample);
  assert.equal(r.count, 5);
  assert(!r.text.includes(ghp) && r.text.includes("[REDACTED:GITHUB_TOKEN]"));
  assert(!r.text.includes(ant) && r.text.includes("[REDACTED:ANTHROPIC_KEY]"));
  assert(!r.text.includes(aws) && r.text.includes("[REDACTED:AWS_ACCESS_KEY]"));
  assert(!r.text.includes(cf) && r.text.includes("[REDACTED:CLOUDFLARE_TOKEN]"));
  assert(!r.text.includes("MIIEvQIBADANBgkqhkiG9w0BAQEF") && r.text.includes("[REDACTED:PRIVATE_KEY]"));
  assert(r.text.includes("normal_value_12345"));

  const clean = redactSecrets('{"score":98,"active":true,"repo":"SerotoLabs/tashan"}');
  assert.equal(clean.count, 0);
  assert.deepEqual(clean.types, []);
}

// 2. Structural JSON pruning (--prune + --table) cuts bloated MCP payloads >50% while preserving false/0.
{
  const bigImg = "data:image/png;base64," + "A".repeat(400);
  const issues = Array.from({ length: 25 }, (_, i) => ({
    id: i,
    title: `Fix issue ${i}`,
    closed: false,
    comments: 0,
    assignee: null,
    milestone: null,
    draft_note: "",
    labels: [],
    reactions: {},
    avatar_preview: bigImg,
  }));
  const raw = JSON.stringify(issues, null, 2);
  const pruned = compareJson(raw, { prune: true, table: true });
  assert.equal(pruned.report.format, "pruned-table");
  const pct = pruned.report.saved / pruned.report.before;
  assert(pct > 0.65, `expected >65% token reduction on bloated JSON, got ${(pct * 100).toFixed(1)}%`);
  const parsed = JSON.parse(pruned.output);
  assert.deepEqual(parsed.columns, ["id", "title", "closed", "comments", "avatar_preview"]);
  assert.equal(parsed.rows[0][0], 0);
  assert.equal(parsed.rows[0][2], false);
  assert.equal(parsed.rows[0][3], 0);
  assert(parsed.rows[0][4].startsWith("[omitted base64:"));
  assert.deepEqual(pruneValue({ a: false, b: 0, c: null, d: "", e: [], f: { g: null } }), { a: false, b: 0 });
}

// 3. Oversized payload spill-to-file preview + local recovery file.
{
  const dir = mkdtempSync(join(tmpdir(), "tashan-spill-"));
  try {
    const huge = Array.from({ length: 600 }, (_, i) => `row-${i}: ${"token ".repeat(15)}`).join("\n");
    const sp = spillText(huge, join(dir, "out.txt"), 500);
    assert.equal(sp.spilled, true);
    assert(sp.report.saved > sp.report.before * 0.7);
    assert(sp.output.includes("saved locally:"));

    // Wire-level measure(): Pro writes spill file and returns preview; Free only measures available.
    const envMsg = { jsonrpc: "2.0", id: 7, result: { content: [{ type: "text", text: huge }] } };
    const line = JSON.stringify(envMsg);

    const freeRes = measure(line, JSON.parse(line), false, { spill: true, spillDir: dir, spillThreshold: 500 });
    assert.equal(freeRes.output, line, "free mode must not alter non-secret payload");
    assert(freeRes.possible > 500);

    const proRes = measure(line, JSON.parse(line), true, { spill: true, spillDir: dir, spillThreshold: 500 });
    assert.equal(proRes.possible, 0);
    assert(proRes.after < proRes.before);
    const outText = JSON.parse(proRes.output).result.content[0].text;
    const match = outText.match(/saved locally: "([^"]+)"/);
    assert(match && existsSync(match[1]), "Pro spill must persist local recovery file");
    assert.equal(readFileSync(match[1], "utf8"), huge);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

// 4. Security is ALWAYS free: redactSecrets runs on wire even when pro=false.
{
  const secret = "ghp_" + "Z".repeat(36);
  const payload = JSON.stringify({ token: secret, empty: null, pad: "   " }, null, 2);
  const msg = { jsonrpc: "2.0", id: 2, result: { content: [{ type: "text", text: payload }] } };
  const line = JSON.stringify(msg);
  const res = measure(line, JSON.parse(line), false, { prune: true, redact: true });
  assert.equal(res.secrets, 1);
  assert(!res.output.includes(secret), "free mode must still redact secrets on the wire");
  assert(res.output.includes("[REDACTED:GITHUB_TOKEN]"));
  assert(res.possible > 0, "free mode still reports removable token savings");
}

// 5. One-command guard / unwrap / identify / restore lifecycle (plus backup & idempotency).
{
  const dir = mkdtempSync(join(tmpdir(), "tashan-guard-"));
  try {
    const cfgPath = join(dir, "mcp.json");
    const original = {
      mcpServers: {
        context7: { command: "npx", args: ["-y", "@upstash/context7-mcp@1.0.0"] },
        remoteDocs: { url: "https://mcp.example.com/sse" },
        tashan: { command: "npx", args: ["-y", "tashan-cli", "mcp"] },
      },
    };
    writeFileSync(cfgPath, JSON.stringify(original, null, 2) + "\n");

    const cli = fileURLToPath(new URL("./tashan.mjs", import.meta.url));
    // Dry run does not modify file
    const dry = spawnSync(process.execPath, [cli, "guard", "--config", cfgPath, "--json"], { encoding: "utf8" });
    assert.equal(dry.status, 0, dry.stderr);
    const dryJson = JSON.parse(dry.stdout);
    assert.equal(dryJson.applied, false);
    assert.deepEqual(JSON.parse(readFileSync(cfgPath, "utf8")), original);

    // Apply wraps only local non-tashan stdio server and writes .tashan.bak
    const applied = spawnSync(process.execPath, [cli, "guard", "--config", cfgPath, "--apply", "--json"], { encoding: "utf8" });
    assert.equal(applied.status, 0, applied.stderr);
    assert(existsSync(cfgPath + ".tashan.bak"), "backup must exist before write");
    const bakBefore = readFileSync(cfgPath + ".tashan.bak", "utf8");
    const guarded = JSON.parse(readFileSync(cfgPath, "utf8"));
    const unwrapped = unwrapEntry(guarded.mcpServers.context7);
    assert.equal(unwrapped.wrapped, true, "context7 must be wrapped cleanly");
    assert.equal(unwrapped.command, "npx");
    assert.deepEqual(unwrapped.args, ["-y", "@upstash/context7-mcp@1.0.0"]);
    assert.deepEqual(guarded.mcpServers.remoteDocs, original.mcpServers.remoteDocs);
    assert.deepEqual(guarded.mcpServers.tashan, original.mcpServers.tashan);

    // doctor.mjs::identify() still resolves wrapped server accurately and marks wrapped: true
    const ident = identify(guarded.mcpServers.context7);
    assert.deepEqual(ident, { kind: "npm", id: "@upstash/context7-mcp", version: "1.0.0", wrapped: true });

    // Second apply with different flags updates entry WITHOUT clobbering original .tashan.bak
    const updated = spawnSync(process.execPath, [cli, "guard", "--config", cfgPath, "--table", "--apply", "--json"], { encoding: "utf8" });
    assert.equal(updated.status, 0, updated.stderr);
    assert.equal(readFileSync(cfgPath + ".tashan.bak", "utf8"), bakBefore, "original .tashan.bak must never be overwritten");

    // Restore unwraps cleanly back to exact original command/args
    const restored = spawnSync(process.execPath, [cli, "guard", "--config", cfgPath, "--restore", "--apply", "--json"], { encoding: "utf8" });
    assert.equal(restored.status, 0, restored.stderr);
    assert.deepEqual(JSON.parse(readFileSync(cfgPath, "utf8")), original);

    // Direct helper sanity: both `tashan wrap` and `npx -y tashan-cli wrap` runners
    const { resolveGuardRunner, isSelfEntry } = await import("./guard.mjs");
    assert.deepEqual(resolveGuardRunner("/no/such/bin", () => false), { command: "npx", prefix: ["-y", "tashan-cli"] });
    assert.deepEqual(resolveGuardRunner("/usr/local/bin", (p) => p.endsWith("/tashan")), { command: "tashan", prefix: [] });
    const npxWrapped = wrapEntry({ command: "node", args: ["s.js"] }, ["--prune", "--redact"], { command: "npx", prefix: ["-y", "tashan-cli"] });
    assert.equal(npxWrapped.entry.command, "npx");
    assert.equal(isSelfEntry(npxWrapped.entry), false, "npx tashan-cli wrap must not be misclassified as self MCP server");
    assert.equal(isSelfEntry({ command: "npx", args: ["-y", "tashan-cli", "mcp"] }), true);
    assert.equal(unwrapEntry(npxWrapped.entry).wrapped, true);
    assert.deepEqual(restoreEntry(npxWrapped.entry), { command: "node", args: ["s.js"] });
    assert.equal(unwrapEntry({ command: "npx", args: ["-y", "foo"] }).wrapped, false);
    assert.equal(restoreEntry({ command: "npx", args: ["-y", "foo"] }), null);
    assert(wrapEntry({ command: "node", args: ["s.js"] }).entry.command === "tashan");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

// 6. dailyText formats Secrets column and honest list-rate USD reference (including sub-cent).
{
  const txt = dailyText([{ date: "2026-12-01", calls: 12, original: 50000, returned: 15000, removed: 35000, available: 0, secrets: 2 }]);
  assert(txt.includes("Secrets") && txt.includes("35,000") && txt.includes("$3/M") && txt.includes("$15/M"));
  const small = dailyText([{ date: "2026-12-02", calls: 1, original: 867, returned: 867, removed: 0, available: 626, secrets: 1 }]);
  assert(small.includes("<$0.01"), "small positive savings should format as <$0.01 instead of ~$0.00");
}

console.log("ok — guard (secret redaction, --prune, --spill, one-command wrap/restore, doctor unwrap)");
