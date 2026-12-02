#!/usr/bin/env node
// Reproducible o200k_base token-reduction benchmark for compact, --table, --prune, and --prune --table
// using real public JSON payloads from this repository (web/assets/tool-results.json and web/data/capabilities.json).
//
// Run: node tools/benchmark-mcp-prune.mjs

import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { compareJson } from "../cli/tokens.mjs";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const OUT = join(ROOT, "web", "assets", "mcp-prune-study.json");

function measurePayload(name, description, rawJson) {
  const compact = compareJson(rawJson, { table: false, prune: false }).report;
  const table = compareJson(rawJson, { table: true, prune: false }).report;
  const prune = compareJson(rawJson, { table: false, prune: true }).report;
  const pruneTable = compareJson(rawJson, { table: true, prune: true }).report;
  const pct = (before, after) => Number(((100 * (before - after)) / before).toFixed(1));
  return {
    name,
    description,
    bytes: Buffer.byteLength(rawJson, "utf8"),
    encoding: compact.encoding,
    original_tokens: compact.before,
    compact_json: {
      tokens: compact.after,
      saved: compact.saved,
      reduction_pct: pct(compact.before, compact.after),
      format: compact.format,
    },
    table: {
      tokens: table.after,
      saved: table.saved,
      reduction_pct: pct(table.before, table.after),
      format: table.format,
    },
    prune: {
      tokens: prune.after,
      saved: prune.saved,
      reduction_pct: pct(prune.before, prune.after),
      format: prune.format,
    },
    prune_table: {
      tokens: pruneTable.after,
      saved: pruneTable.saved,
      reduction_pct: pct(pruneTable.before, pruneTable.after),
      format: pruneTable.format,
    },
  };
}

const toolResults = readFileSync(join(ROOT, "web", "assets", "tool-results.json"), "utf8").trim();
const toolResultsPretty = JSON.stringify(JSON.parse(toolResults), null, 2);

const capsExport = JSON.parse(readFileSync(join(ROOT, "web", "data", "capabilities.json"), "utf8"));
const top20Pretty = JSON.stringify(capsExport.capabilities.slice(0, 20), null, 2);
const top60Minified = JSON.stringify(capsExport.capabilities.slice(0, 60));

const study = {
  observed_at: capsExport.generated_at || new Date().toISOString(),
  encoding: "o200k_base",
  tool: "cli/tokens.mjs::compareJson",
  note: "Measured locally with gpt-tokenizer (o200k_base) on public repository JSON payloads. Prune removes null, empty string, empty array and empty object fields while preserving false, 0 and non-empty values.",
  cases: [
    measurePayload(
      "tool-results-20-minified",
      "20 measured MCP server records (web/assets/tool-results.json, already minified, no null fields)",
      toolResults
    ),
    measurePayload(
      "tool-results-20-indented",
      "20 measured MCP server records (web/assets/tool-results.json, 2-space indented)",
      toolResultsPretty
    ),
    measurePayload(
      "capabilities-20-indented",
      "First 20 full capability dossiers from web/data/capabilities.json (2-space indented, real nullable fields)",
      top20Pretty
    ),
    measurePayload(
      "capabilities-60-minified",
      "First 60 full capability dossiers from web/data/capabilities.json (already minified, real nullable fields)",
      top60Minified
    ),
  ],
};

writeFileSync(OUT, JSON.stringify(study, null, 2) + "\n", "utf8");
for (const c of study.cases) {
  console.log(
    `${c.name}: ${c.original_tokens} -> compact ${c.compact_json.tokens} (-${c.compact_json.reduction_pct}%)` +
    ` | table ${c.table.tokens} (-${c.table.reduction_pct}%)` +
    ` | prune ${c.prune.tokens} (-${c.prune.reduction_pct}%)` +
    ` | prune+table ${c.prune_table.tokens} (-${c.prune_table.reduction_pct}%)`
  );
}
