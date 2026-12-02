#!/usr/bin/env node
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { COMMENT_MARKER, countsOf, formatReport, shouldFail, runCli } from "./action_report.mjs";

const sample = {
  index: { records: 12973, date: "2026-12-02" },
  summary: { total: 3, servers: 3, plugins: 0, skills: 0, alert: 1, warn: 1, ok: 1, unknown: 0 },
  problems: [],
  results: [
    {
      item: { type: "server", client: "Cursor", name: "fs", id: "@modelcontextprotocol/server-filesystem" },
      row: { slug: "pkg-modelcontextprotocol-server-filesystem", tashan_score: 97, sec_provenance: true, vitality: "active" },
      assessment: { level: "ok", notes: [{ level: "note", text: "can reach: filesystem" }] },
    },
    {
      item: { type: "server", client: "Claude Code", name: "dc", id: "@wonderwhy-er/desktop-commander" },
      row: { slug: "pkg-wonderwhy-er-desktop-commander", tashan_score: 82 },
      assessment: {
        level: "warn",
        notes: [
          { level: "warn", text: "runs a script at install time — arbitrary code on npm install" },
          { level: "note", text: "can reach: shell, filesystem" },
        ],
      },
    },
    {
      item: { type: "server", client: "Claude Code", name: "gh", id: "@modelcontextprotocol/server-github" },
      row: { slug: "pkg-modelcontextprotocol-server-github", tashan_score: null },
      assessment: {
        level: "alert",
        notes: [{ level: "alert", text: "npm package is marked deprecated" }],
      },
    },
  ],
};

// 1. Counts and policy evaluation
assert.deepEqual(countsOf(sample), { total: 3, alerts: 1, warnings: 1, ok: 1, problems: 0 });
assert.equal(shouldFail(sample, "none"), false);
assert.equal(shouldFail(sample, "alert"), true);
assert.equal(shouldFail(sample, "warn"), true);
assert.throws(() => shouldFail(sample, "critical"), /Invalid fail-on/);

const warnOnly = { ...sample, summary: { total: 1, alert: 0, warn: 1, ok: 0 }, results: [sample.results[1]] };
assert.equal(shouldFail(warnOnly, "alert"), false);
assert.equal(shouldFail(warnOnly, "warn"), true);

const brokenJson = { summary: { total: 0, alert: 0, warn: 0, ok: 0 }, problems: [{ path: ".mcp.json", error: "unreadable or invalid JSON" }], results: [] };
assert.equal(shouldFail(brokenJson, "alert"), true);
assert.equal(shouldFail(brokenJson, "none"), false);

// 2. Markdown formatting, ordering (alert -> warn -> ok), links and marker
const md = formatReport(sample);
assert.ok(md.startsWith(COMMENT_MARKER));
assert.ok(md.includes("12,973 capabilities measured 2026-12-02"));
assert.ok(md.includes("3 checked · 1 alert · 1 warn · 1 ok"));
assert.ok(md.includes("https://tashan.sh/capability/pkg-modelcontextprotocol-server-github"));
assert.ok(md.includes("npm package is marked deprecated"));
assert.ok(md.includes("runs a script at install time"));
assert.ok(md.includes("can reach: filesystem"));
assert.ok(md.indexOf("server-github") < md.indexOf("desktop-commander"), "alerts sort before warnings");
assert.ok(md.indexOf("desktop-commander") < md.indexOf("server-filesystem"), "warnings sort before ok");

const cleanOk = formatReport({
  summary: { total: 1, alert: 0, warn: 0, ok: 1 },
  problems: [],
  results: [{
    item: { type: "server", client: "Cursor", name: "ctx", id: "@upstash/context7-mcp" },
    row: { slug: "pkg-upstash-context7-mcp", tashan_score: 97, sec_provenance: true, vitality: "active" },
    assessment: { level: "ok", notes: [] },
  }],
});
assert.ok(cleanOk.includes("CI provenance · active"));

// 3. String notes (unknown items) + pipe escaping
const unknownSample = {
  summary: { total: 1, alert: 0, warn: 0, ok: 0, unknown: 1 },
  problems: [],
  results: [{
    item: { type: "server", client: "VS Code", name: "custom|tool", id: "local|cmd" },
    row: null,
    assessment: { level: "unknown", notes: ["not in the tashan index — unmeasured, not necessarily bad"] },
  }],
};
const umd = formatReport(unknownSample);
assert.ok(umd.includes("local\\|cmd"));
assert.ok(umd.includes("not in the tashan index"));

// 4. Empty directory message + parse errors
const emptyMd = formatReport(brokenJson);
assert.ok(emptyMd.includes("Config parse errors"));
assert.ok(emptyMd.includes("No project MCP configs"));

// 5. CLI integration with --out, --summary, --github-output
const dir = mkdtempSync(join(tmpdir(), "tashan-action-"));
try {
  const j = join(dir, "doctor.json");
  const out = join(dir, "report.md");
  const sum = join(dir, "summary.md");
  const ghOut = join(dir, "gh.out");
  writeFileSync(j, JSON.stringify(sample));
  const code = runCli([j, "--fail-on", "alert", "--out", out, "--summary", sum, "--github-output", ghOut]);
  assert.equal(code, 2);
  assert.ok(readFileSync(out, "utf8").includes("server-github"));
  assert.ok(readFileSync(sum, "utf8").includes("tashan · MCP & skill audit"));
  const kv = readFileSync(ghOut, "utf8");
  assert.ok(kv.includes("total=3"));
  assert.ok(kv.includes("alerts=1"));
  assert.ok(kv.includes("warnings=1"));
  assert.ok(kv.includes(`markdown_path=${out}`));
} finally {
  rmSync(dir, { recursive: true, force: true });
}

console.log("action_report.test.mjs: ALL PASS");
