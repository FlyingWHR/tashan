// tashan doctor — audit the agent config you actually have.
//
//   npx tashan-cli doctor            what's installed, what's dead, what's risky
//   npx tashan-cli doctor --json     machine-readable
//
// WHY THIS EXISTS, AND WHY IT IS NOT A REVIEW SITE
// Every other index in this field measures the artifact: is it well-built, well-described, hosted,
// popular on their platform. Nobody answers the question a developer actually has at 2am — *is anything
// in MY stack dead, deprecated, or impersonating something official?* That question needs no traffic, no
// liquidity, and no reviews to be worth answering, which is why it is the right first tool for us and a
// review platform is not: reviews need a crowd we do not have and produce opinion, which is the one
// thing we do not sell.
//
// PRIVACY IS THE PRODUCT, NOT A SETTING. This reads local files and compares them against a public JSON
// index. Nothing is uploaded. There is no account, no key, no beacon, and no opt-out to find — because
// there is nothing to opt out of. If aggregate contribution is ever added it will be a separate, explicit
// command, and the rule in docs/PRIVACY-RULE (below) applies.
//
// THE RULE, if telemetry ever feeds a score: it must be published. The moment tashan scores on data
// only tashan can see, tashan becomes Smithery — a first party asking to be trusted about numbers nobody
// can audit. Public inputs or it does not count toward a score.

import { readFileSync, readdirSync, existsSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve as resolvePath } from "node:path";
import { unwrapEntry } from "./guard.mjs";

function dedupeByPath(items, field) {
  const seen = new Set();
  const out = [];
  for (const it of items) {
    const k = resolvePath(it[field]);
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(it);
  }
  return out;
}

// Where the clients actually keep their config. Order matters only for reporting.
export function configLocations(home = homedir(), cwd = process.cwd()) {
  return dedupeByPath([
    { client: "Claude Code",    path: join(home, ".claude.json"),        key: "mcpServers" },
    { client: "Claude Code",    path: join(cwd, ".mcp.json"),            key: "mcpServers", scope: "project" },
    { client: "Claude Desktop", path: join(home, "Library", "Application Support", "Claude", "claude_desktop_config.json"), key: "mcpServers" },
    { client: "Claude Desktop", path: join(home, ".config", "Claude", "claude_desktop_config.json"), key: "mcpServers" },
    { client: "Cursor",         path: join(home, ".cursor", "mcp.json"), key: "mcpServers" },
    { client: "Cursor",         path: join(cwd, ".cursor", "mcp.json"),  key: "mcpServers", scope: "project" },
    { client: "VS Code",        path: join(cwd, ".vscode", "mcp.json"),  key: "servers", scope: "project" },
    { client: "Windsurf",       path: join(home, ".codeium", "windsurf", "mcp_config.json"), key: "mcpServers" },
  ], "path");
}

export function skillLocations(home = homedir(), cwd = process.cwd()) {
  return dedupeByPath([
    { scope: "user",    dir: join(home, ".claude", "skills") },
    { scope: "project", dir: join(cwd, ".claude", "skills") },
  ], "dir");
}

/** Drop a trailing @version/@tag from an npm specifier.
 *  Must not eat the leading @ of a scoped package: "@playwright/mcp@latest" -> "@playwright/mcp",
 *  "chrome-devtools-mcp@latest" -> "chrome-devtools-mcp", "@upstash/context7-mcp" -> unchanged.
 *  (A numeric-only regex missed "@latest" and silently made every pinned server unmatchable.) */
export function stripVersion(spec) {
  const at = spec.lastIndexOf("@");
  return at > 0 ? spec.slice(0, at) : spec;
}

/** The pin the user actually wrote, if any: "tavily-mcp@1.2.3" -> "1.2.3", "@scope/x" -> null.
 *  stripVersion() still discards it for MATCHING; this keeps it for comparison. Both are needed and
 *  only the first existed, which is why nothing could answer "am I on an old version". */
export function versionOf(spec) {
  const at = String(spec || "").lastIndexOf("@");
  if (at <= 0) return null;
  const v = spec.slice(at + 1);
  return v && v !== "latest" ? v : null;      // "@latest" is a tag, not a pin — nothing to compare
}

/** Pull the npm package (or command identity) out of one MCP server config block. */
export function identify(entry) {
  if (!entry || typeof entry !== "object") return null;
  if (entry.url) {                                   // remote / streamable-http server
    try { return { kind: "remote", id: new URL(entry.url).host }; } catch { return { kind: "remote", id: entry.url }; }
  }
  const unwrapped = unwrapEntry(entry);
  const args = unwrapped.wrapped ? unwrapped.args : (Array.isArray(entry.args) ? entry.args : []);
  const cmd = unwrapped.wrapped ? unwrapped.command : String(entry.command || "");
  const extra = unwrapped.wrapped ? { wrapped: true } : {};
  // npx -y <pkg>  |  npx <pkg>  — the overwhelmingly common shape
  if (/npx$/.test(cmd)) {
    const pkg = args.find((x) => typeof x === "string" && !x.startsWith("-"));
    if (pkg) return { kind: "npm", id: stripVersion(String(pkg)), version: versionOf(String(pkg)), ...extra };
  }
  if (/^(uvx|uv)$/.test(cmd)) {
    const pkg = args.find((x) => typeof x === "string" && !x.startsWith("-"));
    if (pkg) return { kind: "python", id: pkg, ...extra };
  }
  if (/docker$/.test(cmd)) {
    const img = args.find((x) => typeof x === "string" && !x.startsWith("-") && x !== "run");
    if (img) return { kind: "docker", id: img, ...extra };
  }
  return cmd ? { kind: "local", id: cmd, ...extra } : null;
}

/** Read every config we can find. Never throws on a malformed or unreadable file — a broken config is
 *  itself worth reporting, and a crash here would make the tool useless exactly when it is needed. */
export function collect(locations, skillDirs, read = readFileSync, exists = existsSync, list = readdirSync) {
  const found = [], problems = [];
  for (const loc of locations) {
    if (!exists(loc.path)) continue;
    let json;
    try { json = JSON.parse(read(loc.path, "utf8")); }
    catch (e) { problems.push({ path: loc.path, error: "unreadable or invalid JSON" }); continue; }
    const block = json[loc.key] || {};
    for (const [name, entry] of Object.entries(block)) {
      const ident = identify(entry);
      found.push({ type: "server", client: loc.client, scope: loc.scope || "user", name, path: loc.path, ...(ident || {}) });
    }
  }
  for (const s of skillDirs) {
    if (!exists(s.dir)) continue;
    let names = [];
    try { names = list(s.dir); } catch { continue; }
    for (const n of names) {
      if (n.startsWith(".")) continue;
      found.push({ type: "skill", client: "Claude", scope: s.scope, name: n, id: n, kind: "skill", path: join(s.dir, n) });
    }
  }
  return { found, problems };
}

/** Match one installed item against the tashan index. */
export function match(item, rows) {
  const idl = String(item.id || item.name || "").toLowerCase();
  if (!idl) return null;
  if (item.kind === "npm") {
    const hit = rows.find((r) => (r.npm_pkg || "").toLowerCase() === idl);
    if (hit) return hit;
  }
  if (item.kind === "skill") {
    const hit = rows.find((r) => r.kind === "skill" && String(r.name || "").toLowerCase() === idl);
    if (hit) return hit;
  }
  const bare = idl.replace(/^@[^/]+\//, "");
  return rows.find((r) => {
    const n = String(r.name || "").toLowerCase();
    return n === idl || n === bare || (r.npm_pkg || "").toLowerCase() === idl;
  }) || null;
}

/** Resolve a config entry against the LOOKUP table (web/data/lookup.json).
 *
 *  match() above searches the ranked board, which is why doctor only ever recognised npm and skills:
 *  the board carries no remote, docker or python rows at all, and only 522 of 1,380 measured npm
 *  packages. It answered "not in the tashan index — unmeasured" for things we had scored, which reads
 *  as reassurance and is the worst way to be wrong.
 *
 *  The lookup is keyed by every identity a config can produce — npm package, python package, docker
 *  image, capability id, and the id with its `kind:` prefix stripped — so one indexed hit replaces the
 *  scan. Pure: the caller supplies the parsed lookup, nothing fetches here.
 */
export function resolve(item, lookup) {
  if (!item || !lookup || !lookup.keys) return null;
  const rec = (k) => {
    if (!k) return null;
    const i = lookup.keys[String(k).toLowerCase()];
    return i === undefined ? null : lookup.records[i];
  };
  // A PLUGIN RESOLVES BY ITS HOME ID OR NOT AT ALL. By name alone `vercel-plugin` lands on a third
  // party's fork and `frontend-design` on one of three rows — the GENERIC defect below, one level up.
  // inventory.pluginId() reads the real home off the marketplace manifest; no id means unknown.
  if (item.kind === "plugin") return rec(item.id);
  // A LOCAL SKILL FOLDER MUST ONLY MATCH A SKILL RECORD. A bare folder name like `pdf` or `docs`
  // otherwise collides with an unrelated npm package (e.g. `yaktool-pdf-mcp`), attributing that
  // package's score and risks to the user's own SKILL.md.
  if (item.kind === "skill") {
    const id = item.id || item.name || "";
    const byKind = rec(`skill:${id}`);
    if (byKind && byKind.kind === "skill") return byKind;
    const byName = rec(id);
    return (byName && byName.kind === "skill") ? byName : null;
  }
  const id = item.id || item.name || "";
  const bare = String(id).replace(/^@[^/]+\//, "");
  // NEVER STRIP A SCOPE DOWN TO A GENERIC LEAF. `@playwright/mcp` — Microsoft's official server —
  // stripped to `mcp` and matched `@rendobar/mcp`, a different package that IS deleted from the
  // registry. Every user with Playwright configured was told their install had been REMOVED for
  // spam, malware or illegal content: the most serious claim this tool can make, about the wrong
  // package, on the strength of a shared last path segment. Same defect as the slug collision that
  // sent @stripe/mcp to a third-party stripe-mcp's page — a scoped name's identity is the WHOLE
  // name, and its leaf is frequently a word like `mcp`, `server` or `cli` that dozens share.
  //
  // The fallback still exists, because a package genuinely is configured both ways — but only when
  // the leaf is distinctive enough to be an identity on its own.
  const GENERIC = new Set(["mcp", "server", "cli", "core", "client", "sdk", "api", "app", "tools",
                           "mcp-server", "server-mcp", "index", "main", "lib"]);
  const leafOk = bare !== id && bare.length >= 4 && !GENERIC.has(bare.toLowerCase());
  return rec(id)
      // a scoped package may be configured bare, and vice versa — but see GENERIC above
      || (leafOk ? rec(bare) : null)
      // docker images and remote hosts arrive without the `kind:` prefix the id carries
      || rec(`${item.kind}:${id}`)
      || null;
}

/** The verdicts. Deliberately conservative: we flag what the evidence supports and say "unknown"
 *  rather than guessing. An audit tool that cries wolf gets uninstalled. */
export function assess(item, row) {
  const notes = [];
  if (!row) return { level: "unknown", notes: ["not in the tashan index — unmeasured, not necessarily bad"] };
  if (row.gh_archived) notes.push({ level: "alert", text: "source repository is archived" });
  if (row.npm_deprecated) notes.push({ level: "alert", text: "npm package is marked deprecated" });
  if (row.registry_status === "deprecated") notes.push({ level: "alert", text: "deprecated in the MCP registry" });
  // The registry's moderation policy says `deleted` typically means spam, malware or illegal content.
  // It is the single most serious thing we can tell a user about something they are already running,
  // and it is free, permanently.
  if (row.registry_status === "deleted") notes.push({ level: "alert",
    text: "REMOVED from the MCP registry — its policy lists spam, malware or illegal content as the usual reasons. Stop using it and verify the source." });
  if (row.vitality === "abandoned") notes.push({ level: "warn", text: "no recent activity — looks abandoned" });
  if (row.similar_official) notes.push({ level: "alert", text: `an official package with a similar name exists: ${row.similar_official}` });
  // ---- the security audit ----------------------------------------------------------------------
  // Free and permanent, all of it. A user running something with a known advisory learns that here,
  // with no key, because a warning withheld until payment is not a warning. What a licence adds is
  // WHICH advisory and the version that fixes it — the part you act on.
  if (row.sec_max_severity === "MALICIOUS") notes.push({ level: "alert",
    text: "listed in OSV's malicious-packages database — this package IS the attack. Remove it and rotate anything it could read." });
  else if (row.sec_advisory_count) {
    const sev = (row.sec_max_severity || "unrated").toLowerCase();
    notes.push({ level: sev === "critical" || sev === "high" ? "alert" : "warn",
      text: `${row.sec_advisory_count} known advisor${row.sec_advisory_count === 1 ? "y" : "ies"} against the installed release (${sev})` });
  }
  if (row.sec_install_script) notes.push({ level: "warn",
    text: "runs a script at install time — arbitrary code on npm install" });
  if (row.sec_permissions) {
    try {
      const perms = JSON.parse(row.sec_permissions);
      if (perms.length) notes.push({ level: "note", text: `can reach: ${perms.join(", ")}` });
    } catch { /* a malformed field must never take the audit down */ }
  }
  if (row.single_maintainer) notes.push({ level: "note", text: "single primary maintainer (bus-factor risk)" });
  // Behind on a pinned version. A NOTE, not a warning: being pinned is often deliberate, and crying
  // wolf about every minor release is how an audit tool gets uninstalled. We say the fact and stop.
  if (item && item.version && row.npm_latest_version && item.version !== row.npm_latest_version) {
    notes.push({ level: "note", text: `pinned at ${item.version}; ${row.npm_latest_version} is published` });
  }
  if (row.rated === false) notes.push({ level: "note", text: "catalogued but not rated — no per-item evidence yet" });
  // "rated:false" must not render as a green tick. We know the item exists and know nothing about its
  // quality — that is its own state, distinct from both "fine" and "never heard of it".
  const level = notes.some((n) => n.level === "alert") ? "alert"
    : notes.some((n) => n.level === "warn") ? "warn"
    : row.rated === false ? "unrated" : "ok";
  return { level, notes };
}

export function summarize(results) {
  const s = { total: results.length, servers: 0, plugins: 0, skills: 0, alert: 0, warn: 0, ok: 0, unknown: 0 };
  for (const r of results) {
    if (r.item.type === "skill") s.skills++; else if (r.item.type === "plugin") s.plugins++; else s.servers++;
    s[r.assessment.level] = (s[r.assessment.level] || 0) + 1;
  }
  return s;
}

// ---------------------------------------------------------------------------------------------
// TREND — the paid half of doctor, and the reason history is worth $6.
//
// Free doctor answers "is anything in my stack dead RIGHT NOW". That question is answerable from
// today's export, so it stays free. It is also the wrong question to ask on the day it matters,
// because by the time a capability is archived or deprecated you have already been depending on it
// for months. The question worth paying for is the one nobody else can answer: "is anything in my
// stack DYING" — which needs the series, and the series cannot be backfilled by anyone, us included.
//
// Pure function on purpose: no fetch, no clock, no filesystem. The caller supplies the series it got
// from /api/history, so this is fully testable and the network stays at the edge of the program.
// series shape: { tashan_score: { "2026-07-23": 61, ... }, adoption: { ... } }

export function trend(series, scorers = null, minDays = 3) {
  let entries = Object.entries((series && series.tashan_score) || {});
  // ONLY COMPARE WITHIN ONE SCORER VERSION. The scorer was rewritten four times inside the first week
  // of history, so pkg:3dstreet-mcp reads 43,43,43,43,42,40 with every step caused by us, not by the
  // capability. Trending across that bills a customer to be told our own recalibration was decline.
  // Keep the newest version's points and drop the rest; if that leaves too few, say so rather than
  // reaching back across the boundary.
  if (scorers && Object.keys(scorers).length) {
    const dates = entries.map(([d]) => d).sort();
    const newest = scorers[dates[dates.length - 1]];
    if (newest) entries = entries.filter(([d]) => scorers[d] === newest);
  }
  const points = entries.sort((a, b) => (a[0] < b[0] ? -1 : 1));
  // The comparable points themselves ride along, so the renderer can draw the series it is selling
  // instead of only describing it — and draws exactly the points the verdict was computed from.
  const values = points.map((p) => p[1]);
  if (points.length < minDays) {
    return { level: "note", direction: "new", days: points.length, values,
             text: `only ${points.length} day(s) of comparable history — not enough to call a trend yet` };
  }
  const first = points[0][1], last = points[points.length - 1][1];
  const delta = Math.round(last - first);
  const days = points.length;
  const lo = Math.min(...values);
  const off = Math.round(last - lo);

  // A DROP IS NOT THE SAME AS A LOW SCORE, and only the drop is news. A capability that has sat at
  // 32 for a month is already visible on the free board; one that fell from 58 to 41 this week is
  // the thing you would never notice by looking at it today.
  if (delta <= -10) {
    return { level: "alert", direction: "falling", days, delta, values,
             text: `fell ${Math.abs(delta)} points over ${days} days (${first} → ${last})` };
  }
  if (delta <= -4) {
    return { level: "warn", direction: "slipping", days, delta, values,
             text: `down ${Math.abs(delta)} points over ${days} days (${first} → ${last})` };
  }
  if (delta >= 6 && off >= 4) {
    return { level: "note", direction: "recovering", days, delta, values,
             text: `recovering — up ${delta} points over ${days} days (${first} → ${last})` };
  }
  return { level: "ok", direction: "steady", days, delta, values, text: `steady over ${days} days (${last})` };
}

// Fold trends into the free assessment. Escalates a level but never de-escalates one: a falling score
// can make a clean row worth looking at, but a rising score must never quiet an archived repository.
export function withTrend(assessment, tr) {
  if (!tr) return assessment;
  const notes = assessment.notes.concat([{ level: tr.level, text: tr.text, trend: true }]);
  const rank = { ok: 0, unrated: 1, note: 1, warn: 2, alert: 3 };
  const level = (rank[tr.level] || 0) > (rank[assessment.level] || 0) ? tr.level : assessment.level;
  return { ...assessment, level, notes, trend: tr };
}

// ---------------------------------------------------------------------------------------------
// SUGGEST — what to switch to. The paid half's actual value, and the reason history alone was not
// enough to sell.
//
// Category is useless as a partition here: 67% of scored capabilities sit in `productivity` or
// `devtools`, and ranking by score inside a category proposed a Lark comms server be replaced by an
// SEO plugin. Co-use is populated on 1% of rows and none of the skills or plugins. Task tags cover
// none of the npm/remote servers that actually appear in configs.
//
// What does work is a SHARED LOW-FREQUENCY TOKEN. If a dead capability and a live one both contain a
// word that few other capabilities contain — `cloudflare`, `sqlite`, `gmail` — they are almost always
// the same integration. Measured on the real export, 109 of 267 dead capabilities get a confident
// suggestion this way, and the ones it declines to answer are better left unanswered: "no confident
// alternative" is a real answer and the honest default.
//
// Pure: the caller supplies the candidate pool. No fetch, no clock.
const STOPWORDS = new Set(["mcp", "server", "servers", "cli", "api", "tool", "tools", "app", "agent",
  "plugin", "skill", "skills", "claude", "ai", "the", "for", "and", "with", "sdk", "js", "ts", "node",
  "python", "py", "lib", "core", "client", "service", "integration", "official", "open", "source"]);

export function tokensOf(cap) {
  const src = `${cap.npm_pkg || ""} ${cap.name || ""} ${cap.id || ""}`.toLowerCase();
  return new Set(src.split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !STOPWORDS.has(w)));
}

/** How many capabilities in the pool contain each token — a token in half the corpus says nothing. */
export function tokenFrequency(pool) {
  const df = new Map();
  for (const c of pool) for (const t of tokensOf(c)) df.set(t, (df.get(t) || 0) + 1);
  return df;
}

export function isDying(c) {
  return Boolean(c && (c.gh_archived || c.npm_deprecated
    || c.registry_status === "deprecated" || c.registry_status === "deleted"
    || c.vitality === "abandoned"));
}

/** Alternatives to `cap`, best first. Empty when nothing is confidently comparable.
 *
 * COVERAGE IS 45.2% OF DYING ROWS (208 of 460, measured 15 Aug 2026) AND THAT IS THE CEILING OF
 * WHAT THIS EVIDENCE SUPPORTS. The other 55% get no name, which is why pricing.html says "where a
 * measured one exists" rather than promising a replacement every time.
 *
 * MEASURED AND REJECTED: matching on descriptions as well as names. lookup.json already ships a
 * `terms` bag per record — the same one find_capability searches — so widening tokensOf() to
 * include it is a two-line change and lifts coverage to 74.8%, or 71.3% with the spurious matches
 * anchored out by requiring a shared token to appear in one of the NAMES.
 *
 * I hand-checked 16 of the 127 rows that gain a suggestion. Three were right, four arguable, NINE
 * were wrong:
 *
 *     german-law-mcp   -> @gmo-internet/conoha-vps-mcp   (shared: "internet")
 *     i-ching          -> the-h-ai-k-u-method            (shared: "method")
 *     402proof         -> gst-invoice-generator-india    (shared: "invoice")
 *     ui-mcp           -> claude-forge                   (shared: "forge")
 *     marketintell     -> @quick-desk/mcp                (shared: "desk")
 *
 * A word two descriptions happen to share is a coincidence, not a relationship — the same finding
 * as the task tagger's description pass (~38% precision, see pipeline/tag_capabilities.py), reached
 * independently on different data. And the cost is asymmetric here: this output tells somebody what
 * to install INSTEAD of the thing they are already running, so a wrong name is worse than no name.
 * Names stay the only evidence. If you are tempted to widen it, re-run the sample first.
 */
export function suggest(cap, pool, df = null, opts = {}) {
  if (!cap) return [];
  const maxDf = opts.maxDf || 60;      // a token shared by more than this is a category word, not an integration
  const limit = opts.limit || 2;
  const freq = df || tokenFrequency(pool);
  const mine = tokensOf(cap);
  const out = [];
  for (const p of pool) {
    if (!p || p.id === cap.id || p.tashan_score == null) continue;
    if (isDying(p)) continue;                                  // never replace a dead thing with a dead thing
    if (p.tashan_score <= (cap.tashan_score || 0)) continue;   // and never with a worse-measured one
    const shared = [...mine].filter((t) => tokensOf(p).has(t) && (freq.get(t) || 0) <= maxDf);
    if (shared.length) out.push({ cap: p, shared, score: p.tashan_score });
  }
  out.sort((a, b) => (b.shared.length - a.shared.length) || (b.score - a.score));
  return out.slice(0, limit);
}
