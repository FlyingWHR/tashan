#!/usr/bin/env node
// Format `tashan doctor --json` output into a concise GitHub Actions job summary / PR comment.
// Pure ESM, zero runtime dependencies.

import { readFileSync, writeFileSync, appendFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const COMMENT_MARKER = "<!-- tashan-audit-report -->";
const SITE = "https://tashan.sh";

const LEVEL_RANK = { alert: 0, warn: 1, unrated: 2, unknown: 3, ok: 4 };
const LEVEL_LABEL = {
  alert: "**ALERT**",
  warn: "WARN",
  unrated: "unrated",
  unknown: "unknown",
  ok: "ok",
};

function escCell(value) {
  return String(value ?? "")
    .replace(/\|/g, "\\|")
    .replace(/\r?\n/g, " ")
    .trim();
}

function noteText(note) {
  if (typeof note === "string") return note;
  if (note && typeof note === "object" && typeof note.text === "string") return note.text;
  return "";
}

function summarizeFindings(assessment, row) {
  const notes = Array.isArray(assessment?.notes) ? assessment.notes : [];
  const items = [];
  for (const n of notes) {
    const t = noteText(n);
    if (!t) continue;
    // Skip low-signal note when alerts/warnings already carry the headline
    if (typeof n === "object" && n.level === "note" && (assessment.level === "alert" || assessment.level === "warn")) {
      continue;
    }
    items.push(t);
  }
  if (!items.length && assessment?.level === "ok") {
    const parts = [];
    if (row?.sec_provenance) parts.push("CI provenance");
    if (row?.vitality) parts.push(row.vitality);
    return parts.length ? parts.join(" · ") : "no findings";
  }
  return items.slice(0, 3).join("; ") || "—";
}

function itemLink(item, row) {
  const label = escCell(item?.id || item?.name || "unnamed");
  const slug = row?.slug;
  if (slug) return `[\`${label}\`](${SITE}/capability/${encodeURIComponent(slug)})`;
  return `\`${label}\``;
}

export function countsOf(data) {
  const s = data?.summary || {};
  const results = Array.isArray(data?.results) ? data.results : [];
  const problems = Array.isArray(data?.problems) ? data.problems : [];
  return {
    total: Number.isFinite(s.total) ? s.total : results.length,
    alerts: Number.isFinite(s.alert) ? s.alert : results.filter(r => r?.assessment?.level === "alert").length,
    warnings: Number.isFinite(s.warn) ? s.warn : results.filter(r => r?.assessment?.level === "warn").length,
    ok: Number.isFinite(s.ok) ? s.ok : results.filter(r => r?.assessment?.level === "ok").length,
    problems: problems.length,
  };
}

export function shouldFail(data, failOn = "none") {
  const policy = String(failOn || "none").toLowerCase();
  const c = countsOf(data);
  if (policy === "none") return false;
  if (policy === "alert") return c.alerts > 0 || c.problems > 0;
  if (policy === "warn") return c.alerts > 0 || c.warnings > 0 || c.problems > 0;
  throw new Error(`Invalid fail-on value "${failOn}" (expected none, alert, or warn)`);
}

export function formatReport(data) {
  const c = countsOf(data);
  const results = Array.isArray(data?.results) ? data.results : [];
  const problems = Array.isArray(data?.problems) ? data.problems : [];
  const index = data?.index;

  const lines = [COMMENT_MARKER, "### tashan · MCP & skill audit", ""];
  const meta = [];
  if (index?.records && index?.date) {
    meta.push(`${Number(index.records).toLocaleString("en-US")} capabilities measured ${index.date}`);
  }
  meta.push(`${c.total} checked · ${c.alerts} alert · ${c.warnings} warn · ${c.ok} ok`);
  lines.push(meta.join(" · "), "");

  if (problems.length) {
    lines.push("**Config parse errors**", "");
    for (const p of problems) {
      lines.push(`- \`${escCell(p.path || "config")}\`: ${escCell(p.error || "unreadable")}`);
    }
    lines.push("");
  }

  if (!results.length) {
    lines.push(
      "No project MCP configs (`.mcp.json`, `.cursor/mcp.json`, `.vscode/mcp.json`) or `.claude/skills` were found in this directory.",
      ""
    );
  } else {
    const sorted = [...results].sort((a, b) => {
      const la = LEVEL_RANK[a?.assessment?.level] ?? 9;
      const lb = LEVEL_RANK[b?.assessment?.level] ?? 9;
      if (la !== lb) return la - lb;
      return String(a?.item?.id || a?.item?.name || "").localeCompare(String(b?.item?.id || b?.item?.name || ""));
    });

    lines.push("| Status | Capability | Client | Score | Findings |");
    lines.push("| :--- | :--- | :--- | ---: | :--- |");
    for (const r of sorted) {
      const level = r?.assessment?.level || "unknown";
      const status = LEVEL_LABEL[level] || escCell(level);
      const cap = itemLink(r.item, r.row);
      const client = escCell(r?.item?.client || "—");
      const score = r?.row?.tashan_score != null ? String(r.row.tashan_score) : "—";
      const findings = escCell(summarizeFindings(r.assessment, r.row));
      lines.push(`| ${status} | ${cap} | ${client} | ${score} | ${findings} |`);
    }
    lines.push("");
  }

  lines.push(
    `_Checked locally against public npm, GitHub, OSV and MCP registry evidence · nothing uploaded · [tashan.sh](${SITE}/) · [Supply-Chain Watch](${SITE}/learn/mcp-supply-chain-watch)_`,
    ""
  );
  return lines.join("\n");
}

function parseCli(argv) {
  const opts = { file: null, failOn: "none", out: null, summary: null, githubOutput: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--fail-on") opts.failOn = argv[++i] || "none";
    else if (a === "--out") opts.out = argv[++i] || null;
    else if (a === "--summary") opts.summary = argv[++i] || null;
    else if (a === "--github-output") opts.githubOutput = argv[++i] || null;
    else if (!opts.file) opts.file = a;
  }
  return opts;
}

export function runCli(argv) {
  const opts = parseCli(argv);
  if (!opts.file) {
    process.stderr.write("Usage: node tools/action_report.mjs <doctor.json> [--fail-on none|alert|warn] [--out file.md] [--summary file] [--github-output file]\n");
    return 1;
  }
  const data = JSON.parse(readFileSync(opts.file, "utf8"));
  const md = formatReport(data);
  const c = countsOf(data);
  if (opts.out) writeFileSync(opts.out, md, "utf8");
  else process.stdout.write(md);
  if (opts.summary) appendFileSync(opts.summary, md + "\n", "utf8");
  if (opts.githubOutput) {
    const outLines = [
      `total=${c.total}`,
      `alerts=${c.alerts}`,
      `warnings=${c.warnings}`,
      ...(opts.out ? [`markdown_path=${opts.out}`] : []),
    ];
    appendFileSync(opts.githubOutput, outLines.join("\n") + "\n", "utf8");
  }
  return shouldFail(data, opts.failOn) ? 2 : 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  try {
    process.exitCode = runCli(process.argv.slice(2));
  } catch (err) {
    process.stderr.write((err?.message || String(err)) + "\n");
    process.exitCode = 1;
  }
}
