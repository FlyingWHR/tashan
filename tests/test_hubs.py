#!/usr/bin/env python3
"""tashan — the generated content tier: asset versioning, category hubs, skills, llms.txt.

These guard the failure modes that actually happened while building this tier:
  - a ?v= bump missed in one of six places, so browsers served stale JS (this cost a whole debugging
    round; now there is one constant and this asserts every reference agrees with it)
  - capability pages left behind as orphans when a cap dropped out of the export (19 of them, still
    crawlable, in no sitemap, frozen at an old asset version)
  - hub pages generated but not linked from anywhere and not in the sitemap — a content tier that
    exists on disk and is invisible to crawlers
  - a single 375 KB skills page (split into paginated per-repo pages; this keeps it that way)
"""
import collections, json, os, re, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import assets

WEB = os.path.join(ROOT, "web")
ok = fail = 0

def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1; print("  ok  " + name)
    else:
        fail += 1; print("  FAIL " + name + (" — " + detail if detail else ""))

def read(p):
    return open(os.path.join(WEB, p)).read()

print("# asset versioning (one constant, no drift)")
vers = {}
for f in glob.glob(os.path.join(WEB, "*.html")) + glob.glob(os.path.join(WEB, "*", "*.html")):
    for m in re.finditer(r"\?v=(\d+)", open(f).read()):
        vers.setdefault(int(m.group(1)), []).append(os.path.relpath(f, ROOT))
check("every ?v= on disk equals assets.V (%d)" % assets.V, set(vers) in ({assets.V}, set()),
      "found %s" % sorted(vers))

print()
print("# capability pages vs export (no orphans, no missing)")
export = json.load(open(os.path.join(WEB, "data", "capabilities.json")))
slugs = {c["slug"] for c in export["capabilities"] if c.get("slug")}
pages = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(WEB, "capability", "*.html"))}
check("every exported capability has a page", slugs <= pages, "missing %d" % len(slugs - pages))
check("no orphaned capability pages", pages <= slugs, "orphans %d" % len(pages - slugs))

print()
print("# category hubs")
cats = json.load(open(os.path.join(WEB, "data", "categories.json")))["categories"]
by_cat = {}
for c in export["capabilities"]:
    if c.get("category"):
        by_cat.setdefault(c["category"], []).append(c)
check("every capability is categorised",
      all(c.get("category") for c in export["capabilities"]),
      "%d uncategorised" % sum(1 for c in export["capabilities"] if not c.get("category")))
missing_hub = [cid for cid in by_cat if not os.path.exists(os.path.join(WEB, "category", cid + ".html"))]
check("every populated category has a hub page", not missing_hub, str(missing_hub))
bad_cat = [c["id"] for c in cats if c["id"] not in by_cat and
           os.path.exists(os.path.join(WEB, "category", c["id"] + ".html"))]
check("no hub page for an empty category", not bad_cat, str(bad_cat))
if by_cat:
    any_cid = sorted(by_cat)[0]
    hub = read("category/" + any_cid + ".html")
    check("hub carries ItemList JSON-LD", '"@type": "ItemList"' in hub or '"@type":"ItemList"' in hub)
    check("hub links back to the index", 'href="/"' in hub)
    check("hub links to sibling categories", hub.count('href="/category/') >= 5)

print()
print("# capability -> hub link (the flywheel edge)")
# THE POINT OF THIS CHECK IS THAT NO HUB IS AN ORPHAN, not that every dossier carries a link.
# It used to demand 90% of sampled dossiers link out, which was the same thing while every
# capability asserted a category. Now that the classifier abstains — it is right 6 times in 10, so
# a guessed shelf is not worth printing — 30% of dossiers correctly claim none, and demanding the
# link back would mean inventing a category to satisfy a test.
#
# So: a capability that HAS a category must link to its hub (the flywheel edge), and separately
# every published hub must actually be reachable from capabilities. The second is the real
# invariant and was never checked directly.
_cat_of = {c["slug"]: c.get("category")
           for c in export["capabilities"] if c.get("category_basis") and c.get("slug")}
_inbound = collections.Counter()
for _p in sorted(glob.glob(os.path.join(WEB, "capability", "*.html"))):
    for _m in re.findall(r'href="/category/([a-z0-9-]+)', open(_p, encoding="utf-8").read()):
        _inbound[_m] += 1
# Page 1 only. A capability links to /category/design.html; design-2 is reached from design's
# own pagination, so demanding inbound capability links on it flags 74 perfectly healthy pages.
_orphans = [os.path.basename(h)[:-5] for h in glob.glob(os.path.join(WEB, "category", "*.html"))
            if not re.search(r"-\d+$", os.path.basename(h)[:-5])
            and not _inbound[os.path.basename(h)[:-5]]]
check("no category hub is reachable only from the sitemap", not _orphans,
      "%d hub(s) with no inbound capability link: %s" % (len(_orphans), _orphans[:4]))

sample = [p for p in sorted(glob.glob(os.path.join(WEB, "capability", "*.html")))[:120]
          if os.path.basename(p)[:-5] in _cat_of][:40]
linked = sum(1 for p in sample if '/category/' in open(p).read())
check("a capability WITH a category links to its hub", not sample or linked >= len(sample) * 0.9,
      "%d/%d" % (linked, len(sample)))

print()
print("# skills directory")
if os.path.isdir(os.path.join(WEB, "skills")):
    sk = glob.glob(os.path.join(WEB, "skills", "*.html"))
    check("skills index exists", os.path.exists(os.path.join(WEB, "skills", "index.html")))
    big = [os.path.basename(p) for p in sk if os.path.getsize(p) > 120_000]
    check("no skills page over 120 KB (paginated)", not big, str(big))
    idx = read("skills/index.html")
    check("skills index states scores are repo-level, not per-skill",
          "repo" in idx.lower() and ("not" in idx.lower()))
    check("skills index links to per-repo pages", idx.count('href="/skills/') >= 3)

print()
print("# llms.txt (GEO)")
if os.path.exists(os.path.join(WEB, "llms.txt")):
    L = read("llms.txt")
    check("llms.txt starts with an H1", L.startswith("# "))
    check("llms.txt has a blockquote summary", "\n> " in L)
    check("llms.txt explains the score", "tashan score" in L and "Adoption" in L)
    check("llms.txt links absolute URLs", "https://tashan.sh/capability/" in L)
    check("llms.txt names the firewall", "pay" in L.lower())
    check("llms.txt is under 40 KB", len(L.encode()) < 40_000, "%d bytes" % len(L.encode()))

print()
print("# sitemap covers the generated tier")
_sm_raw = read("sitemap.xml")
if "<sitemapindex" in _sm_raw:
    sm = "\n".join(read(loc) for loc in re.findall(r"<loc>https://tashan\.sh/([^<]+)</loc>", _sm_raw))
else:
    sm = _sm_raw
for sub in ("learn", "category", "skills", "task"):
    d = os.path.join(WEB, sub)
    if os.path.isdir(d):
        files = [f for f in os.listdir(d) if f.endswith(".html")]
        # sitemap <loc>s are extensionless; compare on the clean path (index.html -> the directory)
        def _clean(f):
            return "/" + sub + "/" + ("" if f == "index.html" else f.removesuffix(".html"))
        miss = [f for f in files if _clean(f) not in sm]
        check("sitemap lists every /%s/ page" % sub, not miss, "%d missing" % len(miss))
# Sampled from INDEXABLE pages only. 770 thin dossiers carry noindex and are deliberately absent
# from the sitemap, so a blind sample of 50 slugs picks some of them and fails for being right.
_ix = [s for s in list(slugs)[:400]
       if 'name="robots" content="noindex' not in
       open(os.path.join(WEB, "capability", s + ".html"), encoding="utf-8").read()][:50]
check("sitemap has no orphan capability URLs", all(("/capability/" + s) in sm for s in _ix))

print()
print("# robots / AI crawlers")
r = read("robots.txt")
check("robots names the major answer engines",
      all(a in r for a in ("GPTBot", "ClaudeBot", "PerplexityBot", "OAI-SearchBot")))
check("robots points at the sitemap", "Sitemap:" in r)
check("robots mentions llms.txt", "llms.txt" in r)

print()
print("# name-confusion detector (defence-in-depth vs dependency confusion)")
# The self-declared canaries are filtered by description, but a real typosquat won't announce itself.
# This proves the normalised-name comparison still catches that shape, even with nothing live to fire on.
_norm = lambda p: re.sub(r"[^a-z0-9]", "",
                         re.sub(r"\b(mcp|server)\b", "", p.split("/")[-1].lower().replace("-", " ")))
check("unscoped shadow of an official name normalises equal",
      _norm("mcp-server-fetch") == _norm("@modelcontextprotocol/server-fetch") != "")
check("unrelated packages do not collide",
      _norm("tavily-mcp") != _norm("@modelcontextprotocol/server-fetch"))
# NOT "no ranked row carries this flag". That assertion was true only by accident — build.py's own
# comment recorded that similar_official "matches 0 rows today" because the CANARY description filter
# had removed the two known shadows — and it started failing the moment honest third-party servers
# were measured: korotovsky/slack-mcp-server (19,731 downloads/week, its own repo), kristofer84/
# mcp-postgres, Seey215/github-mcp. None is a typosquat. Failing the build over them would have been
# the accusation this project explicitly refuses to make.
#
# What must hold is that the FACT REACHES THE READER. similar_official is CLI-facing by design
# (doctor.mjs and mcp.mjs print "an official package with a similar name exists"), so the real
# invariant is that every flagged row is carried into the export the CLI reads.
_shadowed = [c for c in export["capabilities"] if c.get("similar_official")]
_by_id = {r["id"]: r for r in
          json.load(open(os.path.join(WEB, "data", "lookup.json")))["records"]}
_lost = [c["id"] for c in _shadowed
         if _by_id.get(c["id"], {}).get("similar_official") != c["similar_official"]]
check("every name-confusion note reaches the CLI, which is the surface that shows it",
      not _lost, "%d of %d flagged rows lose the note in lookup.json: %s"
                 % (len(_lost), len(_shadowed), _lost[:3]))
check("a name-confusion note names a DIFFERENT package than the row itself",
      all(c["similar_official"] != (c.get("npm_pkg") or c["id"]) for c in _shadowed))
# Match the PRODUCTION rule (build.py CANARY), not the bare word: "canary" legitimately describes a
# deployment strategy ("merge -> canary -> promote"), and flagging that was a false positive.
_CANARY = re.compile(r"security research canary|\bcanary\b[^.]{0,40}not for production"
                     r"|not for production use|placeholder package|do not (install|use) this package", re.I)
check("no self-declared canary is ranked",
      not [c["id"] for c in export["capabilities"] if _CANARY.search(c.get("description") or "")])

print()
print("# social card")
check("og.png exists", os.path.exists(os.path.join(WEB, "assets", "og.png")))
check("apple-touch-icon exists", os.path.exists(os.path.join(WEB, "assets", "apple-touch-icon.png")))
home = read("index.html")
check("home declares og:image", "og:image" in home)
check("twitter card is large", "summary_large_image" in home)

print()
print("# classifier accuracy (regression guard)")
# The categoriser is a trained model, so it can rot silently when features, priors or the label set
# change. This asserts it still beats a floor measured on the same held-out split — the point is that a
# change which drops accuracy fails here instead of quietly mis-shelving thousands of capabilities.
import subprocess
_r = subprocess.run([sys.executable, os.path.join(ROOT, "pipeline", "classify.py"), "--eval"],
                    capture_output=True, text=True, cwd=ROOT,
                    env={**os.environ, "PYTHONPATH": os.path.join(ROOT, "pipeline")})
# Row shape: "  0.0      50.8%       52.3%   241/248   7"  (margin, accuracy, precision-of-kept, …)
_m = re.search(r"^\s*0\.0\s+([\d.]+)%\s+([\d.]+)%", _r.stdout, re.M)
check("classifier --eval reports an accuracy", bool(_m), _r.stdout[-200:] or _r.stderr[-200:])
if _m:
    _acc, _prec = float(_m.group(1)), float(_m.group(2))
    # RE-BASELINED 14 Aug 2026, AND THE OLD NUMBER IS NOT COMPARABLE. The floor was 55% against a
    # 62.9% measurement taken on a rolling 80/20 split — one that re-drew itself every time the
    # label set changed, which is exactly why it could not answer whether new labels helped. --eval
    # now scores on data/classify/_holdout.json: fixed questions, fixed answers, 248 rows. That is a
    # different and harder exam, and it reads 50.8%. The drop is the ruler changing, not the model.
    # Floor set below the new baseline to allow noise, not decay.
    check(f"classifier accuracy >= 45% on the frozen holdout (is {_acc:.1f}%)", _acc >= 45.0,
          "measured 50.8% when the frozen holdout was introduced")
    # The number that actually governs hub quality: of the rows the model does shelve, how many
    # belong there. Accuracy counts an abstention as a miss and so moves with the margin for
    # reasons that have nothing to do with the model getting better or worse.
    check(f"precision of what it shelves >= 45% at margin 0 (is {_prec:.1f}%)", _prec >= 45.0,
          "measured 52.3% when written")


print()
print("# agent surfaces (the distribution that matters — an endpoint nobody can call is not distribution)")
V1 = os.path.join(WEB, "v0.1")
if os.path.exists(os.path.join(V1, "scores")):
    sc = json.load(open(os.path.join(V1, "scores")))
    check("/v0.1/scores is valid JSON with a scores map", isinstance(sc.get("scores"), dict))
    check("/v0.1/scores states how to read it", "format" in sc.get("metadata", {}))
    # An absent name must mean UNMEASURED. A zero would be read by a machine as "measured, and bad".
    check("no score is null or zero", all(v[0] for v in sc["scores"].values()))
    # The collision bug this caught: rows are sorted score-desc and 144 names repeat, so plain dict
    # assignment resolved chrome-devtools-mcp to 20 instead of 87. Highest score must win.
    bulk = json.load(open(os.path.join(WEB, "data", "capabilities.json")))["capabilities"]
    best = {}
    for c in bulk:
        if c.get("tashan_score") is not None:
            n = c.get("registry_name") or c["name"]
            best[n] = max(best.get(n, 0), c["tashan_score"])
    wrong = [n for n, v in sc["scores"].items() if best.get(n) and v[0] < best[n]]
    check("lookup returns the HIGHEST score for a duplicated name", not wrong,
          f"{len(wrong)} downgraded e.g. {wrong[:3]}")
    srv = json.load(open(os.path.join(V1, "servers")))
    check("/v0.1/servers uses the registry shape", isinstance(srv.get("servers"), list)
          and "server" in srv["servers"][0] and "_meta" in srv["servers"][0])
    check("measurement is namespaced sh.tashan/*",
          "sh.tashan/measurement" in srv["servers"][0]["_meta"])
    check("/v0.1/servers ships its own caveats", "note" in srv.get("metadata", {})
          and "limits" in srv.get("metadata", {}))
if os.path.exists(os.path.join(WEB, "skill", "SKILL.md")):
    sk = read("skill/SKILL.md")
    check("SKILL.md has YAML frontmatter with a description",
          sk.startswith("---") and "description:" in sk[:900])
    check("SKILL.md says a high score is NOT a security audit", "not a security audit" in sk)
    check("SKILL.md says absent means unmeasured", "UNMEASURED" in sk)

print()
print("# our own plugin manifest (how a user installs us with one command)")
# Validated with the SAME parser we point at everyone else's manifest. ingest_plugins.parse() has read
# thousands of real .claude-plugin/marketplace.json files in the wild, so it is the closest thing to a
# spec we have — if our own manifest fails it, `/plugin marketplace add tashan-sh/tashan` fails for a
# user and nothing local would tell us.
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from ingest_plugins import parse as _parse_mkt
_mkt = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
check("marketplace.json exists at the repo root", os.path.exists(_mkt))
_got = _parse_mkt(open(_mkt).read(), "tashan-sh/tashan") if os.path.exists(_mkt) else []
check("our manifest parses with our own ingester", len(_got) == 1)
check("the plugin is named tashan", bool(_got) and _got[0]["name"] == "tashan")
_plug = json.load(open(os.path.join(ROOT, "plugin", ".claude-plugin", "plugin.json")))
_srv = (_plug.get("mcpServers") or {}).get("tashan") or {}
_cli = json.load(open(os.path.join(ROOT, "cli", "package.json")))
_pkg = _cli.get("name")
# npx keys off the PACKAGE name, never a bin. Derive from package.json rather than hardcoding, so
# renaming the package cannot leave the plugin pointing at a name nobody publishes — which is
# exactly what happened when the CLI moved off `tashan` (taken on npm since 2020, ships no bin).
check(f"plugin launches the server via `npx -y {_pkg} mcp`",
      _srv.get("command") == "npx" and _srv.get("args") == ["-y", _pkg, "mcp"])
check("every file the CLI imports is actually published",
      {"tashan.mjs", "doctor.mjs", "mcp.mjs"} <= set(_cli.get("files") or []))
check("the bundled skill ships with the plugin",
      os.path.exists(os.path.join(ROOT, "plugin", "skills", "tashan", "SKILL.md")))


# ---- the markdown tier for hubs -------------------------------------------------------------
# The hubs answer the questions an answer engine is actually asked ("best MCP server for X", "what
# should a data engineer install") and had no machine-readable twin for weeks while every individual
# capability had one. Two ways that breaks, both checked here: a hub with no twin (the tier silently
# stops covering new pages), and a rel=alternate pointing at a twin that was never written — which is
# worse than no declaration, because a crawler follows it into a 404.
print()
_hub_html = sorted(glob.glob(os.path.join(WEB, "category", "*.html"))
                   + glob.glob(os.path.join(WEB, "task", "*.html"))
                   + glob.glob(os.path.join(WEB, "role", "*.html")))
_missing, _dangling, _declared = [], [], 0
for p in _hub_html:
    src = open(p, encoding="utf-8").read()
    m = re.search(r'<link rel="alternate" type="text/markdown" href="([^"]+)"', src)
    # Page 2+ of a paginated category deliberately has no twin: the twin on page 1 carries the top of
    # the whole shelf and says how many rows are below it.
    tail = re.match(r"^[a-z0-9-]+-\d+$", os.path.basename(p)[:-5]) and "/category/" in p
    if m:
        _declared += 1
        if not os.path.exists(os.path.join(WEB, m.group(1).lstrip("/"))):
            _dangling.append(m.group(1))
    elif not tail:
        _missing.append(os.path.relpath(p, WEB))
check(f"every published hub declares a markdown twin ({_declared} of {len(_hub_html)} pages)",
      not _missing, f"{len(_missing)} without one, e.g. {_missing[:3]}")
check("no rel=alternate points at a markdown twin that was never written",
      not _dangling, f"{len(_dangling)} dangling, e.g. {_dangling[:3]}")

_twins = glob.glob(os.path.join(WEB, "category", "*.md")) + \
         glob.glob(os.path.join(WEB, "task", "*.md")) + glob.glob(os.path.join(WEB, "role", "*.md"))
_orphans = [os.path.relpath(t, WEB) for t in _twins if not os.path.exists(t[:-3] + ".html")]
check(f"no orphan twin outlives its page ({len(_twins)} twins)",
      not _orphans, f"e.g. {_orphans[:3]}")
# A twin that shipped without its ranking would be a blank page an answer engine quotes as an answer.
_thin = [os.path.relpath(t, WEB) for t in _twins
         if open(t, encoding="utf-8").read().count("\n| ") < 2]
check("every twin carries at least two ranked rows", not _thin, f"e.g. {_thin[:3]}")
# llms.txt is the one place a crawler learns the convention exists at all.
_llms = open(os.path.join(WEB, "llms.txt"), encoding="utf-8").read()
check("llms.txt announces the hub markdown convention",
      all(s in _llms for s in ("/category/<id>.md", "/task/<slug>.md", "/role/<id>.md")))

print()

# ---- a task hub must not list what an author merely tagged --------------------------------------
# /task/audio-production opened with a Solana transaction tool, because solana-preflight declares
# the npm keyword "podcast". paydirt declares "voice"; airmcp declares "music". Half the hub was
# package.json padding, and a reader looking for a text-to-speech server was shown crypto tooling
# ranked first. Keywords cost an author nothing — the same lesson the board gate learned from
# yahoo-finance2 declaring `mcp`, `agent` AND `skill`. A declared tag now has to survive being
# checked against the capability's own prose, and 1,601 claims did not.
import sqlite3 as _sq
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import tag_capabilities as _tc
_vocab = _tc.task_vocab(json.load(open(os.path.join(WEB, "data", "tasks.json")))["tasks"])
_con = _sq.connect(os.path.join(ROOT, "data", "tashan.db"))
_uncorr = [(cid, tag) for cid, tag, nm, ds in _con.execute(
    "SELECT ct.cap_id, ct.tag, c.name, c.description FROM capability_tags ct "
    "JOIN capabilities c ON c.id = ct.cap_id WHERE ct.basis = 'declared'")
    if not _tc.corroborated(tag, nm, ds, _vocab)]
check("every declared task tag is backed by the capability's own description",
      not _uncorr, "%d unsupported, e.g. %s" % (len(_uncorr), _uncorr[:2]))

print("=" * 46)
print("hubs: %d/%d passed%s" % (ok, ok + fail, " · all green" if not fail else ""))
sys.exit(1 if fail else 0)
