#!/usr/bin/env python3
"""tashan — content engine (framework + exemplars).

Renders SEO/AEO articles to web/learn/<slug>.html with the answer-engine shape that gets cited:
a "Quick Answer" block (40–60 words, the exact command/path first), question-format H2s, and
Article + FAQPage + HowTo JSON-LD. Out-authorities directory sites by backing "best X" lists with
tashan's live tashan score ranking (data-backed = more citable than curated opinion).

This ships the FRAMEWORK + a few exemplar articles in English. The full query-cluster sweep
(where-stored / how-to-install / best-X / is-X-safe × every client × EN/CN) is LLM-in-loop and runs
as a separate pass — this file is the deterministic renderer + template those articles slot into.
Stdlib only.
"""
import json, os, re, html, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets
import chrome
AV = str(assets.V)   # single source of truth for cache-busting
DATA = os.path.join(ROOT, "web", "data", "capabilities.json")
OUT = os.path.join(ROOT, "web", "learn")
BASE = "https://tashan.sh"
os.makedirs(OUT, exist_ok=True)

def esc(s): return html.escape(str(s), quote=True)
def pretty(name):
    return re.sub(r"^mcp-", "", re.sub(r"^mcp-server-", "", re.sub(r"-mcp$", "",
        re.sub(r"^@modelcontextprotocol/server-", "", str(name)))))

NAV = chrome.nav_html()
FOOT = chrome.footer_html()
# The day the measurements behind these articles were taken — read from the same export the ranked
# tables come from, never datetime.now(), so the date on the page is the date of the DATA.
try:
    GEN_DATE = (json.load(open(DATA)).get("generated_at") or "")[:10]
except (OSError, ValueError):
    GEN_DATE = ""

def head(a):
    is_index = a["slug"] == "index"
    url = BASE + chrome.canon("/learn/" + a["slug"] + ".html")
    if is_index:
        lds = [
            {"@context":"https://schema.org","@type":"CollectionPage","name": a["title"],
             "description": a["desc"], "inLanguage": a.get("lang","en"), "url": url,
             "publisher":{"@type":"Organization","name":"tashan","url": BASE + "/"},
             "dateModified": GEN_DATE},
            {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"Home","item": BASE + "/"},
                {"@type":"ListItem","position":2,"name":"Learn","item": url}]},
        ]
        if a.get("guides"):
            lds.append({"@context":"https://schema.org","@type":"ItemList",
                        "numberOfItems": len(a["guides"]),
                        "itemListElement":[
                            {"@type":"ListItem","position": i+1,
                             "url": BASE + "/learn/" + g["slug"], "name": g["title"]}
                            for i, g in enumerate(a["guides"])]})
    else:
        lds = [
            # dateModified, because these articles are NOT static prose: each one is rebuilt from the
            # export every run, and the ranked tables inside them change when the measurements change.
            # An Article with no date is one an answer engine has to treat as undated, which is the
            # opposite of the claim — that the list is current — that makes it worth citing at all.
            # datePublished carries the same value deliberately: the article as published today IS
            # today's data, and inventing an original authoring date would be a fact we do not have.
            {"@context":"https://schema.org","@type":"Article","headline": a["title"],
             "description": a["desc"], "inLanguage": a.get("lang","en"), "author":{"@type":"Organization","name":"tashan"},
             "publisher":{"@type":"Organization","name":"tashan"}, "mainEntityOfPage": url,
             "datePublished": a.get("date", GEN_DATE), "dateModified": a.get("date", GEN_DATE),
             "isBasedOn": a.get("source", BASE + "/methodology")},
            {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":"Learn","item": BASE + "/learn/"},
                {"@type":"ListItem","position":2,"name": a["title"], "item": url}]},
        ]
    if a.get("faq"):
        lds.append({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[
            {"@type":"Question","name": q, "acceptedAnswer":{"@type":"Answer","text": ans}} for q, ans in a["faq"]]})
    if a.get("howto"):
        lds.append({"@context":"https://schema.org","@type":"HowTo","name": a["title"],
            "step":[{"@type":"HowToStep","position": i+1, "text": s} for i, s in enumerate(a["howto"])]})
    if a.get("itemlist"):   # numbers-in-schema — the data-backed ranking as an ItemList of rated apps (Agensi omits this)
        lds.append({"@context":"https://schema.org","@type":"ItemList","itemListOrder":"https://schema.org/ItemListOrderDescending",
            "numberOfItems": len(a["itemlist"]), "itemListElement":[
            # A Review, NOT an aggregateRating — the third place this had to be fixed. An
            # aggregateRating with ratingCount:1 asserts the mean of a crowd of reviewers that does
            # not exist; it was removed from 6,586 capability pages as the self-serving-rating
            # pattern Google's policy rejects, and survived here and on the Index. The tashan score
            # is ONE named party's measurement, so it is modelled as one named party's review.
            {"@type":"ListItem","position": i+1, "item":{"@type":"SoftwareApplication","name": it["name"], "url": it["url"],
             "applicationCategory":"DeveloperApplication",
             "review":{"@type":"Review",
                       "author":{"@type":"Organization","name":"tashan","url": BASE + "/"},
                       "reviewRating":{"@type":"Rating","ratingValue": it["tashan_score"],
                                       "bestRating": 100, "worstRating": 0},
                       "reviewAspect":"tashan score — upkeep and freshness, gated by adoption",
                       "datePublished": GEN_DATE}}}
            for i, it in enumerate(a["itemlist"])]})
    ld = "\n".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False) + "</script>" for x in lds)
    alt_md = ("" if is_index else
              '<link rel="alternate" type="text/markdown" href="/learn/' + esc(a["slug"]) + '.md" title="Plain-markdown version">\n')
    og_type = "website" if is_index else "article"
    return ("<!doctype html>\n<html lang=\"" + a.get("lang","en") + "\">\n<head>\n"
        '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>" + esc(a["title"]) + " · tashan</title>\n"
        '<meta name="description" content="' + esc(a["desc"]) + '">\n'
        '<meta name="theme-color" content="#0b0b0a">\n<link rel="canonical" href="' + url + '">\n'
        + alt_md +
        '<meta property="og:type" content="' + og_type + '">\n<meta property="og:title" content="' + esc(a["title"]) + '">\n'
        '<meta property="og:description" content="' + esc(a["desc"]) + '">\n<meta property="og:url" content="' + url + '">\n'
        '<meta property="og:image" content="https://tashan.sh/assets/og.png">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        '<meta name="twitter:image" content="https://tashan.sh/assets/og.png">\n'
        '<link rel="icon" href="/assets/favicon.svg">\n'
        '<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">\n'
        '<link rel="preload" as="font" type="font/woff2" href="/assets/fonts/Geist-Variable.woff2" crossorigin>\n'
        '<link rel="preload" as="font" type="font/woff2" href="/assets/fonts/GeistMono-Variable.woff2" crossorigin>\n'
        '<link rel="stylesheet" href="/css/site.css?v=' + AV + '">\n' + ld + "\n</head>\n<body>\n" + NAV)

def article_html(a):
    secs = ""
    for s in a["sections"]:
        secs += "<h2>" + esc(s["q"]) + "</h2>\n" + s["body"] + "\n"
    faq = ""
    if a.get("faq"):
        faq = '<h2>FAQ</h2>\n' + "".join("<h3>" + esc(q) + "</h3><p>" + esc(ans) + "</p>\n" for q, ans in a["faq"])
    return (head(a) + '<main class="wrap" id="main"><article class="prose">\n'
        '<p class="kicker"><a class="link" href="/learn/">Learn</a></p>\n'
        "<h1>" + esc(a["title"]) + "</h1>\n"
        '<div class="callout"><b>Quick answer.</b> ' + a["quick"] + '</div>\n'
        + secs + faq +
        '<p class="mt-12"><a class="btn btn--ghost" href="/">See the ranked Index &rsaquo;</a></p>\n'
        # THE ORGANIC FRONT DOOR, AND IT ENDED AT A LINK TO THE BOARD. These are the pages a
        # stranger reaches from a search — the highest-intent arrival on the site — and not one of
        # the seven said what the product does. Same line as everywhere else: the article is free,
        # the Index is free, and the thing neither can do is know what is in your config.
        + chrome.pro_panel(
            "This article and every score it links to are free, no account. "
            '<a class="link" href="/audit.html">Check your own config</a> free too. Pro adds '
            "the series behind each row, and names a replacement when one is dying.",
            "pro-learn")
        +
        "</article></main>\n" + FOOT +
        '<script src="/js/terminal.js?v=' + AV + '" defer></script>\n<script src="/js/site.js?v=' + AV + '" defer></script>\n</body>\n</html>\n')

def top_table(caps, kind_filter=None, n=10):
    rows = [c for c in caps if c.get("tashan_score") is not None and (kind_filter is None or kind_filter(c))][:n]
    body = ['<div class="board"><div class="board__scroll"><table class="board__t"><thead><tr>'
            '<th class="rank" scope="col">#</th><th scope="col">Capability</th><th class="num" scope="col">tashan score</th><th scope="col">Verdict</th><th class="num" scope="col">Adoption</th></tr></thead><tbody>']
    for i, c in enumerate(rows):
        href = "/capability/" + c["slug"] + ".html" if c.get("slug") else "#"
        vd = chrome.verdict_chip(c.get("expertise_verdict")) or "—"
        dl = c.get("npm_downloads")
        adopt = ((("%.1fM" % (dl/1e6)) if dl >= 1e6 else ("%.0fk" % (dl/1e3)) if dl >= 1e3 else str(dl)) + "/wk") if dl else "—"
        body.append('<tr data-href="' + href + '"><td class="rank">' + str(i+1) + '</td>'
                    '<td><a href="' + href + '">' + esc(pretty(c["name"])) + '</a></td>'
                    '<td class="num">' + str(c.get("tashan_score")) + '</td><td>' + vd + '</td>'
                    '<td class="num">' + adopt + '</td></tr>')
    body.append("</tbody></table></div></div>")
    return "".join(body)

def official_deprecated(caps):
    """The reference servers an agent will reach for from memory, and which of them are dead.

    THE SHARPEST DEMONSTRATION THIS PROJECT HAS. Every model's training data is full of
    `@modelcontextprotocol/server-github` and `server-postgres` — they were THE examples for two
    years — and npm now marks them "Package no longer supported". An agent answering "add GitHub
    access" from memory installs a deprecated package and has no way to know. That is not a
    hypothetical failure of unmeasured recommendation; it is the most common one, and it is
    checkable in one request.

    BUILT FROM THE EXPORT, NEVER HARDCODED. A fixed list of dead packages is a claim with an expiry
    date: the day one is revived or another is retired, the page is publishing something false about
    named software. This reads `npm_deprecated` on the rows we measure nightly, so the article is
    true by construction or it does not render at all.
    """
    off = [c for c in caps if (c.get("npm_pkg") or "").startswith("@modelcontextprotocol/server-")]
    dead = sorted((c for c in off if c.get("npm_deprecated")), key=lambda c: c["npm_pkg"])
    live = sorted((c for c in off if not c.get("npm_deprecated")), key=lambda c: c["npm_pkg"])
    return dead, live


def deprecated_article(caps):
    dead, live = official_deprecated(caps)
    # Fewer than two is not a story worth a page, and a page that renders with an empty table is
    # worse than no page. Return None and the article simply is not published that day.
    if len(dead) < 2:
        return None
    names = ", ".join("<code>" + esc(c["npm_pkg"]) + "</code>" for c in dead[:6])
    rows = "".join(
        "<tr><td><code>" + esc(c["npm_pkg"]) + "</code></td><td class=\"mono\">"
        + (esc(c.get("npm_latest_version") or "—")) + "</td><td>"
        + ('<a class="link" href="/capability/' + esc(c["slug"]) + '.html">measurement</a>'
           if c.get("slug") else "&mdash;")
        + "</td></tr>" for c in dead)
    live_line = (", ".join("<code>" + esc(c["npm_pkg"]) + "</code>" for c in live)
                 if live else "none of them")
    return {
        "slug": "official-mcp-servers-deprecated", "lang": "en",
        "title": "Which official MCP reference servers are deprecated?",
        "desc": ("npm marks " + str(len(dead)) + " of the @modelcontextprotocol reference servers "
                 "'no longer supported'. Which ones, what still ships, and how to check before you "
                 "install — measured nightly, every number linked to its source."),
        "quick": ("npm currently marks <b>" + str(len(dead)) + "</b> of the "
                  "<code>@modelcontextprotocol/server-*</code> reference servers as "
                  "<b>deprecated &mdash; &ldquo;Package no longer supported&rdquo;</b>: " + names
                  + ". Still published without a deprecation notice: " + live_line + ". "
                  "These were the canonical examples for two years, so they are what an assistant "
                  "recommends from memory."),
        "sections": [
            {"q": "Which ones does npm mark as no longer supported?",
             "body": '<div class="tablewrap"><table class="tbl"><thead><tr><th>package</th>'
                     "<th>latest</th><th>evidence</th></tr></thead><tbody>" + rows
                     + "</tbody></table></div>"},
            {"q": "Why does an AI assistant still recommend them?",
             "body": "<p>Because they were the reference implementation when its training data was "
                     "collected. A model has no way to observe a deprecation flag published "
                     "afterwards, and npm will install a deprecated package without failing &mdash; "
                     "it prints a warning most agents never surface.</p>"},
            {"q": "How do I check before installing?",
             "body": "<p>One request, no account:</p>"
                     "<pre class=\"snip\"><code>curl -s 'https://tashan.sh/v0.1/lookup?name=@modelcontextprotocol/server-github'</code></pre>"
                     "<p>Or hand over a whole config and get every risk back at once with "
                     "<code>POST /v0.1/audit</code>. Both are free and need no account.</p>"},
            {"q": "What should be used instead?",
             "body": "<p>tashan does not pick a favourite by hand. The task hubs rank what is "
                     "measured and maintained for each job &mdash; and the ranking excludes anything "
                     "carrying a live advisory or a deprecation notice, which is exactly how these "
                     "packages drop out of it.</p>"},
        ],
        "howto": ["Look up the package before installing it.",
                  "Check for a deprecation notice and for advisories at the version you would get.",
                  "If it is deprecated, pick a replacement from the ranked list for that job.",
                  "Pin the version you verified, so a later release cannot change under you."],
        "faq": [("Does deprecated mean unsafe?",
                 "No. It means the author has said they are no longer supporting it, so bugs and "
                 "vulnerabilities will not be fixed. Deprecation and a security advisory are "
                 "separate facts and tashan reports them separately."),
                ("Is this list current?",
                 "It is regenerated from npm every night. The page only renders the packages "
                 "carrying a deprecation notice at the time of the last run.")],
    }


X402_PAT = re.compile(r"\bx402\b", re.I)
PAYCALL_PAT = re.compile(r"pay[- ]per[- ](?:call|request|tool|use)|\bUSDC(?:\.e)?\b|micro[- ]?payment", re.I)


def agent_payment(caps):
    """Capabilities that ADVERTISE taking payment from an agent, counted rather than guessed at.

    This is a measurement only this corpus can make, on the thing the whole agent-payment thesis
    turns on: is anyone actually doing it. Nobody else holds 12,000 MCP servers with their npm
    descriptions attached.

    SELF-DECLARED, AND SAID SO EVERY TIME. A description mentioning x402 is the author's claim, not
    a verified integration — exactly the lesson build.py's junk() learned when yahoo-finance2 turned
    out to declare the `mcp` keyword. We can honestly report "N say they do"; we cannot report "N
    do", and the page must never blur the two.
    """
    x, pay = [], []
    for c in caps:
        blob = (c.get("description") or "") + " " + (c.get("label") or "")
        if X402_PAT.search(blob):
            x.append(c)
        elif PAYCALL_PAT.search(blob):
            pay.append(c)
    key = lambda c: -(c.get("npm_downloads") or 0)
    return sorted(x, key=key), sorted(pay, key=key)


def x402_article(caps):
    x, pay = agent_payment(caps)
    # Below this it is a handful of packages, not a trend, and publishing a table of six would be
    # dressing up noise as a finding.
    if len(x) < 25:
        return None
    total = len(x) + len(pay)
    rows = "".join(
        "<tr><td><code>" + esc(c.get("npm_pkg") or c["id"]) + "</code></td>"
        "<td class=\"mono\">" + (f"{c['npm_downloads']:,}" if c.get("npm_downloads") else "&mdash;") + "</td>"
        '<td data-source="publisher">' + esc((c.get("description") or "")[:90]) + "</td>"
        "<td>" + ('<a class="link" href="/capability/' + esc(c["slug"]) + '.html">measured</a>'
                  if c.get("slug") else "&mdash;") + "</td></tr>"
        for c in x[:15])
    return {
        "slug": "mcp-servers-that-charge-agents", "lang": "en",
        "title": "How many MCP servers charge agents per call?",
        "desc": (f"{len(x)} of the {len(caps):,} capabilities tashan measures name x402 in their own "
                 "description, and " + str(total) + " advertise per-call payment of some kind. The "
                 "list, the caveat, and how to check one before your agent pays it."),
        "quick": (f"<b>{len(x)}</b> of the <b>{len(caps):,}</b> capabilities tashan tracks mention "
                  f"<b>x402</b> in their own npm description, and <b>{total}</b> advertise per-call "
                  "payment in some form &mdash; USDC, micropayments, or pay-per-tool-call. That is "
                  "what the authors <i>say</i>, counted from the text they published. It is not a "
                  "verified integration, and this page does not claim it is."),
        "sections": [
            {"q": "Which ones, by adoption?",
             "body": '<div class="tablewrap"><table class="tbl"><thead><tr><th>package</th>'
                     "<th>weekly</th><th>what it says</th><th>evidence</th></tr></thead><tbody>"
                     + rows + "</tbody></table></div>"},
            {"q": "Why does the distinction between 'says' and 'does' matter here?",
             "body": "<p>Because money is involved. A keyword in a description costs an author "
                     "nothing &mdash; this index already had to stop trusting npm keywords when a "
                     "Yahoo Finance client turned out to declare <code>mcp</code>, "
                     "<code>agent</code> and <code>skill</code>. tashan can tell you how many "
                     "packages make the claim, and what their upkeep, advisories and provenance "
                     "look like. It cannot tell you a payment endpoint honours what it charges "
                     "for.</p>"},
            {"q": "Is anyone worried about this already?",
             "body": "<p>Yes, and it is in the corpus: at least one server exists purely to "
                     "&ldquo;verify x402 payment endpoints before an AI agent pays&rdquo;, with "
                     "scam scoring. A market that has grown its own fraud-checking layer is a "
                     "market with fraud in it.</p>"},
            {"q": "How do I check one before my agent pays it?",
             "body": "<pre class=\"snip\"><code>curl -s 'https://tashan.sh/v0.1/lookup?name=&lt;package&gt;'</code></pre>"
                     "<p>Free, no account. You get the score, the advisories at the version you "
                     "would install, whether it was built in CI with attestation, and what it "
                     "declares it can reach. None of that is a guarantee about a payment endpoint "
                     "&mdash; it is the public evidence about the package serving it.</p>"},
        ],
        "howto": ["Look the package up before wiring a wallet to it.",
                  "Check advisories at the version you would actually install.",
                  "Prefer packages with build provenance — published from CI, not a laptop.",
                  "Treat the payment claim as the author's, until you have tested it yourself."],
        "faq": [("Does tashan take agent payments?",
                 "Request a paid operation to get its current HTTP 402 quote. When settlement is available, "
                 "the response includes the accepted network, asset and amount. Lookups are free."),
                ("Is this list current?",
                 "It is recounted from npm descriptions every night, and the page does not render "
                 "at all below 25 — a table of six would be noise dressed as a trend.")],
    }


def supply_chain_watch(caps):
    """Live supply-chain metrics over every security-scanned capability in capabilities.json.

    BUILT FROM THE EXPORT EVERY NIGHT, NEVER HARDCODED. Provenance adoption, install-time lifecycle
    scripts, remote-content reach and declared permissions shift as packages publish new versions.
    """
    scanned = [c for c in caps if c.get("sec_scanned_at") or c.get("sec_advisory_count") is not None]
    no_prov = [c for c in scanned if not c.get("sec_provenance")]
    install = sorted(
        (c for c in scanned if c.get("sec_install_script")),
        key=lambda c: -(c.get("npm_downloads") or 0),
    )
    remote = [c for c in scanned if c.get("sec_remote_content")]
    advisories = sorted(
        (c for c in scanned if (c.get("sec_advisory_count") or 0) > 0),
        key=lambda c: -(c.get("npm_downloads") or 0),
    )
    perms = {}
    for c in scanned:
        raw = c.get("sec_permissions")
        if not raw:
            continue
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except ValueError:
                parsed = []
        elif isinstance(raw, list):
            parsed = raw
        else:
            parsed = []
        for p in parsed:
            k = str(p).strip().lower()
            if k:
                perms[k] = perms.get(k, 0) + 1
    perm_rows = sorted(perms.items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "total": len(caps),
        "scanned": scanned,
        "no_prov": no_prov,
        "with_prov": len(scanned) - len(no_prov),
        "install": install,
        "remote": remote,
        "advisories": advisories,
        "perms": perm_rows,
    }


def supply_chain_article(caps):
    m = supply_chain_watch(caps)
    n_scan = len(m["scanned"])
    if n_scan < 100:
        return None
    n_no_prov = len(m["no_prov"])
    pct_no_prov = 100.0 * n_no_prov / n_scan
    pct_prov = 100.0 * m["with_prov"] / n_scan
    n_install = len(m["install"])
    pct_install = 100.0 * n_install / n_scan
    n_remote = len(m["remote"])
    pct_remote = 100.0 * n_remote / n_scan
    n_adv = len(m["advisories"])

    summary_rows = "".join([
        f'<tr><td>Security-scanned npm packages</td><td class="num">{n_scan:,}</td><td class="num">of {m["total"]:,}</td></tr>',
        f'<tr><td>No CI build provenance (<code>dist.attestations</code>)</td><td class="num">{n_no_prov:,}</td><td class="num">{pct_no_prov:.1f}%</td></tr>',
        f'<tr><td>Published with CI build provenance</td><td class="num">{m["with_prov"]:,}</td><td class="num">{pct_prov:.1f}%</td></tr>',
        f'<tr><td>Run an install-time script (<code>postinstall</code> / <code>preinstall</code>)</td><td class="num">{n_install:,}</td><td class="num">{pct_install:.1f}%</td></tr>',
        f'<tr><td>Fetch or serve remote content</td><td class="num">{n_remote:,}</td><td class="num">{pct_remote:.1f}%</td></tr>',
        f'<tr><td>Known OSV advisories at latest release</td><td class="num">{n_adv:,}</td><td class="num">latest</td></tr>',
    ])

    install_rows = ""
    for c in m["install"][:15]:
        pkg = c.get("npm_pkg") or c.get("id") or ""
        dl = f"{c['npm_downloads']:,}" if c.get("npm_downloads") else "&mdash;"
        cmd = str(c.get("sec_install_script") or "")
        if len(cmd) > 56:
            cmd = cmd[:53] + "..."
        ev = ('<a class="link" href="/capability/' + esc(c["slug"]) + '.html">dossier</a>'
              if c.get("slug") else "&mdash;")
        install_rows += (
            f'<tr><td><code>{esc(pkg)}</code></td>'
            f'<td class="num">{dl}</td>'
            f'<td><code>{esc(cmd)}</code></td>'
            f'<td>{ev}</td></tr>'
        )

    perm_rows = "".join(
        f'<tr><td><code>{esc(k)}</code></td><td class="num">{v:,}</td>'
        f'<td class="num">{100.0 * v / n_scan:.1f}%</td></tr>'
        for k, v in m["perms"][:10]
    )

    return {
        "slug": "mcp-supply-chain-watch",
        "lang": "en",
        "title": "MCP supply-chain watch: provenance & scripts",
        "desc": (f"Nightly scan of {n_scan:,} MCP packages: {pct_no_prov:.1f}% lack CI provenance, "
                 f"{n_install:,} run install scripts, and {n_remote:,} fetch remote content."),
        "quick": (f"Across <b>{n_scan:,}</b> security-scanned MCP packages in tashan&rsquo;s nightly index, "
                  f"<b>{n_no_prov:,} ({pct_no_prov:.1f}%)</b> publish without npm CI build provenance, "
                  f"<b>{n_install:,} ({pct_install:.1f}%)</b> execute a lifecycle script during "
                  f"<code>npm install</code>, and <b>{n_remote:,}</b> reach remote content. "
                  f"Every count below is derived nightly from public npm and OSV metadata."),
        "sections": [
            {"q": "What does the latest nightly scan show?",
             "body": '<div class="board"><div class="board__scroll"><table class="board__t"><thead><tr>'
                     '<th scope="col">Signal</th><th class="num" scope="col">Packages</th>'
                     '<th class="num" scope="col">Share</th></tr></thead><tbody>'
                     + summary_rows + '</tbody></table></div></div>'
                     '<p>An install script or missing attestation is not proof of malice. '
                     'It marks where code runs automatically or lacks a verifiable link to source.</p>'},
            {"q": "Which widely used packages run install-time scripts?",
             "body": '<p>Running <code>npx -y &lt;pkg&gt;</code> executes lifecycle hooks before the server starts. '
                     'These are the highest-adoption scanned packages carrying an install script today:</p>'
                     '<div class="board"><div class="board__scroll"><table class="board__t"><thead><tr>'
                     '<th scope="col">Package</th><th class="num" scope="col">Weekly</th>'
                     '<th scope="col">Lifecycle script</th><th scope="col">Evidence</th></tr></thead><tbody>'
                     + install_rows + '</tbody></table></div></div>'
                     '<p>Many hooks are benign, such as setting executable bits or downloading platform binaries. '
                     'Inspect the exact command in each dossier before approving it on a developer laptop.</p>'},
            {"q": "What permissions do scanned MCP servers declare?",
             "body": '<p>tashan extracts declared capability reach from package metadata and tool schemas. '
                     'High-privilege surfaces are common across developer tools:</p>'
                     '<div class="board"><div class="board__scroll"><table class="board__t"><thead><tr>'
                     '<th scope="col">Surface</th><th class="num" scope="col">Packages</th>'
                     '<th class="num" scope="col">Share</th></tr></thead><tbody>'
                     + perm_rows + '</tbody></table></div></div>'},
            {"q": "How can I audit my config locally or in pull requests?",
             "body": '<p>Check every local client config without uploading anything:</p>'
                     '<pre class="snip"><code>npx tashan-cli doctor</code></pre>'
                     '<p>Or drop the GitHub Action into CI to check <code>.mcp.json</code>, '
                     '<code>.cursor/mcp.json</code> and <code>.claude/skills</code> on every pull request:</p>'
                     '<pre class="snip"><code>- uses: SerotoLabs/tashan@main\n'
                     '  with:\n'
                     '    fail-on: alert\n'
                     '    comment: true</code></pre>'
                     '<p>See <a class="link" href="/start.html#ci">CI setup instructions</a> or '
                     '<a class="link" href="/audit.html">paste a config in the browser</a>.</p>'},
        ],
        "howto": [
            "Run npx tashan-cli doctor to inspect installed MCP servers locally without uploading configs.",
            "Review any package with a postinstall or preinstall script before using npx -y.",
            "Prefer packages with CI build provenance (dist.attestations) and pinned versions.",
            "Add SerotoLabs/tashan@main to GitHub Actions to flag risky config edits in pull requests.",
        ],
        "faq": [
            ("Does missing CI provenance mean a package is malicious?",
             "No. Most npm packages are still published without Sigstore attestations. "
             "Provenance proves a tarball came from a specific CI workflow rather than an untraceable local publish."),
            ("Does a postinstall script mean a server is unsafe?",
             "No. Legitimate servers use install scripts to set file permissions or fetch binaries. "
             "Because the script runs immediately on install, tashan surfaces the exact command so you can verify it."),
            ("How often are these numbers updated?",
             "Every night from live npm registry metadata, GitHub repository state, OSV advisories and the MCP registry."),
        ],
    }


def tool_cost_article():
    from decimal import Decimal, ROUND_CEILING
    with open(os.path.join(ROOT, "web/assets/mcp-cost-study.json")) as f:
        study = json.load(f)
    cases = study["cases"]
    cost = lambda run: Decimal(run["usd_at_list_rates"])
    largest = cases[-1]
    saving = cost(largest["original"]) - cost(largest["tashan"])
    over_minified = cost(largest["minified"]) - cost(largest["tashan"])
    def break_even(delta):
        return f"{(Decimal(6) / delta).to_integral_value(rounding=ROUND_CEILING):,}"
    table = ['<table><caption>Cost of one completed lookup in USD at standard API rates</caption>'
             '<thead><tr><th>Records</th><th>Tool result</th><th>Input tokens</th><th>Output tokens</th>'
             '<th>Cost (USD)</th><th>Exact answer</th></tr></thead><tbody>']
    for case in cases:
        for key, label in [("original", case["original_layout"].capitalize() + " JSON"),
                           ("minified", "Whitespace removed"), ("tashan", "Tashan table option")]:
            if key in case:
                r = case[key]
                table.append(f'<tr><td>{case["records"]}</td><td>{label}</td><td>{r["input_tokens"]:,}</td>'
                             f'<td>{r["output_tokens"]}</td><td>{cost(r):.7f}</td>'
                             f'<td>{"Yes" if r["correct"] else "No"}</td></tr>')
    table.append("</tbody></table>")
    with open(os.path.join(ROOT, "web/assets/mcp-agent-cost-study.json")) as f:
        agent = json.load(f)["variants"]
    original, minified, packed = [cost(agent[k]) for k in ("original", "minified", "tashan")]
    delta = original - packed
    return {
        "slug": "reduce-mcp-tool-output-cost", "date": study["observed_at"][:10],
        "source": [BASE + "/assets/mcp-agent-cost-study.json", BASE + "/assets/mcp-cost-study.json"],
        "title": "Does compressing MCP tool results save money?",
        "desc": "Compare metered GPT-4.1 mini costs for a Git task using original JSON, whitespace removal and Tashan. Includes results, code and the $6 subscription break-even.",
        "quick": f'In a two-tool Git task, Tashan cut GPT-4.1 mini API cost by {100 * delta / original:.1f}% '
                 f'at standard rates, from ${original} to ${packed}. With simple JSON minification the task cost ${minified}. '
                 'All three runs returned the correct commit and every changed file.',
        "sections": [
            {"q": "What did the whole agent task cost?", "body":
             "<p>On 29 November 2026 we asked the model to find a commit by subject and list every changed file. "
             "It called the Git history tool, read the matching commit’s changed paths and returned its answer.</p>"
             "<p>Each run took three model requests and two tool calls. All three included cache hits. "
             "The totals include cached input, fresh input and output across the complete run.</p>"
             f"<p>At this workload and rate, {break_even(delta)} comparable tasks per month cover the $6 fee. "
             f"If you already minify JSON, the added saving was ${minified - packed} per task, "
             f"so break-even rises to {break_even(minified - packed)} tasks. "
             '<a href="/assets/mcp-agent-cost-study.json">Per-request usage</a>.</p>'
             "<p>This was one run per format on public repository data. It measures one workflow and does not establish a typical customer saving.</p>"},
            {"q": "What did each lookup cost?", "body": "<p>Tashan ran this experiment on " + study["observed_at"][:10]
             + ". Each request asked for the exact date and subject of one commit in a public Git history. "
             "</p><p>The same prompt, records, model snapshot and grading rule were used within each group. All seven answers matched both fields.</p>"
             + "".join(table)},
            {"q": "How much can one tool response save?", "body":
             f"<p>At ${saving} saved per 60-record lookup, {break_even(saving)} similar lookups in a month cover $6. "
             f"</p><p>If your tool already removes JSON whitespace, Tashan saved ${over_minified} more per lookup. "
             f"That takes {break_even(over_minified)} such lookups to cover $6. A single-record lookup yielded no savings.</p>"
             "<p>For your own workflow, compare the total API cost of completing the same task with and without compression. "
             "Count cached input, output, extra calls and retries, check the final answer, then subtract the subscription fee. "
             "</p><p>With a fixed-price plan, fewer tokens can extend your usage allowance while the monthly bill stays the same.</p>"},
            {"q": "How can I reproduce the comparison?", "body":
             "<p>These were single-completion lookups with a supplied tool result. The first two inputs were already minified. "
             "</p><p>The largest was indented and also tested with whitespace removed. The opt-in Tashan format stores repeated column names once. "
             "Use your own model and workflow to check the result.</p>"
             "<p>The seven single-lookup requests had zero cached tokens. The agent task above used cached input. "
             "We priced those counts at $0.40, $0.10 and $1.60 per million respectively.</p><p>"
             '<a href="https://developers.openai.com/api/docs/models/gpt-4.1-mini">OpenAI model rates</a> · '
             '<a href="/assets/mcp-cost-study.json">Download the measurements</a> · '
             '<a href="https://github.com/SerotoLabs/tashan/blob/main/tools/benchmark-mcp-cost.py">Run the benchmark</a>.</p>'
             '<p>To check one of your own JSON results locally, <a href="/pricing.html#tokens">try the token counter</a>.</p>'},
        ],
    }


def claude_token_article():
    """High-intent token-saving guide backed by the repo's reproducible JSON studies."""
    with open(os.path.join(ROOT, "web/assets/mcp-prune-study.json")) as f:
        prune = json.load(f)
    with open(os.path.join(ROOT, "web/assets/mcp-agent-cost-study.json")) as f:
        agent = json.load(f)
    cases = {c["name"]: c for c in prune["cases"]}
    ind20 = cases["tool-results-20-indented"]
    min20 = cases["tool-results-20-minified"]
    cap20 = cases["capabilities-20-indented"]
    cap60 = cases["capabilities-60-minified"]
    rows = "".join([
        f'<tr><td>20 search results (indented)</td><td class="num">{ind20["original_tokens"]:,}</td>'
        f'<td class="num">{ind20["prune_table"]["tokens"]:,}</td><td class="num">-{ind20["prune_table"]["reduction_pct"]:.1f}%</td></tr>',
        f'<tr><td>20 search results (minified)</td><td class="num">{min20["original_tokens"]:,}</td>'
        f'<td class="num">{min20["prune_table"]["tokens"]:,}</td><td class="num">-{min20["prune_table"]["reduction_pct"]:.1f}%</td></tr>',
        f'<tr><td>20 full dossiers (indented, nulls)</td><td class="num">{cap20["original_tokens"]:,}</td>'
        f'<td class="num">{cap20["prune"]["tokens"]:,}</td><td class="num">-{cap20["prune"]["reduction_pct"]:.1f}%</td></tr>',
        f'<tr><td>60 full dossiers (minified, nulls)</td><td class="num">{cap60["original_tokens"]:,}</td>'
        f'<td class="num">{cap60["prune"]["tokens"]:,}</td><td class="num">-{cap60["prune"]["reduction_pct"]:.1f}%</td></tr>',
    ])
    return {
        "slug": "reduce-claude-code-mcp-token-usage",
        "lang": "en",
        "date": prune["observed_at"][:10],
        "source": [BASE + "/assets/mcp-prune-study.json", BASE + "/assets/mcp-agent-cost-study.json"],
        "title": "Cut MCP token usage in Claude Code and Cursor",
        "desc": ("Cut MCP token bloat in Claude Code, Cursor and Codex: disable idle servers, "
                 "compact JSON outputs locally with tashan guard, and track daily savings."),
        "quick": ("MCP token waste comes from two places: <b>tool schemas</b> loaded upfront and <b>verbose JSON tool results</b> "
                  "returned on every call. Defer or disable unused servers in your host, then wrap local stdio MCP servers with "
                  "<code>npx tashan-cli guard --apply</code> to shrink JSON responses locally before they enter model context."),
        "sections": [
            {"q": "Where do MCP tokens actually go in a coding session?",
             "body": "<p>Every connected MCP server adds tool definitions to your prompt, and every tool call writes its raw "
                     "JSON payload back into conversation history where later turns re-read it.</p>"
                     "<p>Host features like deferred tool search reduce schema overhead, but they do not shrink the megabytes of "
                     "pretty-printed JSON, null fields and repeated keys returned by search, git, database or issue tools.</p>"},
            {"q": "How much can local JSON compaction and pruning remove?",
             "body": "<p>Measured locally in <code>o200k_base</code> across public repository JSON payloads "
                     '(<a class="link" href="/assets/mcp-prune-study.json">raw JSON</a>):</p>'
                     '<div class="board"><div class="board__scroll"><table class="board__t"><thead><tr>'
                     '<th scope="col">Payload</th><th class="num" scope="col">Original</th>'
                     '<th class="num" scope="col">Compacted</th><th class="num" scope="col">Saved</th>'
                     '</tr></thead><tbody>' + rows + '</tbody></table></div></div>'
                     '<p>In a metered 3-turn GPT-4.1 mini Git task, table compaction cut end-to-end API spend by '
                     '23.6% with identical answers. See the <a class="link" href="/learn/reduce-mcp-tool-output-cost.html">full cost study</a>.</p>'},
            {"q": "How do I wrap my local MCP servers in one command?",
             "body": "<p>Preview which configs across Claude Code, Cursor, VS Code and Windsurf will be wrapped:</p>"
                     '<pre class="snip"><code>npx tashan-cli guard</code></pre>'
                     "<p>Apply the wrapper (saves automatic <code>*.tashan.bak</code> backups, reversible anytime):</p>"
                     '<pre class="snip"><code>npx tashan-cli guard --apply\n'
                     'npx tashan-cli daily</code></pre>'
                     '<p>Undo everything with <code>npx tashan-cli guard --restore --apply</code>. '
                     'Or test one JSON file locally first with <code>npx tashan-cli tokens results.json --prune --table</code>.</p>'},
            {"q": "When does response compaction NOT help?",
             "body": "<p>Single-record objects and already-minified non-tabular JSON without null fields save zero tokens. "
                     "Free mode measures removable tokens on your real traffic first so you can verify break-even before subscribing.</p>"
                     "<p>For oversized dumps that still flood context, add <code>--spill</code> to write large responses to a local "
                     "temp file and pass a compact preview back to the agent.</p>"},
        ],
        "howto": [
            "Disable MCP servers you rarely call in your host settings so their schemas stay out of context.",
            "Run npx tashan-cli guard to preview which local stdio MCP servers can be wrapped.",
            "Run npx tashan-cli guard --apply to enable local token measurement, pruning and free secret redaction.",
            "Run npx tashan-cli daily after a work session to inspect o200k_base tokens removed per server.",
        ],
        "faq": [
            ("Does tashan upload my tool outputs or prompts?",
             "No. Wrapping, token counting, pruning, table encoding, spilling and secret redaction all run locally on your machine."),
            ("Can I test savings before paying for Pro?",
             "Yes. Free mode counts removable tokens in o200k_base and scrubs leaked secrets locally; Pro emits the compacted payload live."),
            ("Is guard --apply reversible?",
             "Yes. Every modified config file gets a *.tashan.bak backup, and npx tashan-cli guard --restore --apply reverts it."),
        ],
    }


def secret_redaction_ci_article(caps):
    """High-intent MCP security & hygiene guide backed by live scan counts and shipped 0.4.0 commands."""
    m = supply_chain_watch(caps)
    n_scan = len(m["scanned"])
    n_install = len(m["install"])
    pct_no_prov = (100.0 * len(m["no_prov"]) / n_scan) if n_scan else 0.0
    return {
        "slug": "stop-mcp-secret-leaks-and-audit-ci",
        "lang": "en",
        "title": "Stop MCP secret leaks and audit mcp.json in CI",
        "desc": ("Scrub leaked API keys from MCP tool outputs locally for free (--redact) and audit "
                 ".mcp.json, Cursor configs and Claude skills on every GitHub pull request."),
        "quick": ("Guard local MCP traffic against accidental secret leaks and supply-chain risks in two free steps: "
                  "run <code>npx tashan-cli guard --apply</code> to scrub high-confidence API keys and private keys locally "
                  "(<code>--redact</code> is always free), and add <code>SerotoLabs/tashan@main</code> to GitHub Actions to audit "
                  "<code>.mcp.json</code> and skills on every pull request."),
        "sections": [
            {"q": "Why do MCP servers leak secrets or pull in supply-chain risk?",
             "body": "<p>Local MCP servers read files, environment dumps, logs and shell output, then return raw text straight "
                     "into your LLM context window — where API tokens and private keys become part of provider logs.</p>"
                     f"<p>On the install side, across {n_scan:,} scanned npm MCP packages in tashan&rsquo;s nightly index, "
                     f"{pct_no_prov:.1f}% publish without CI provenance and {n_install:,} execute install-time scripts. "
                     'See the <a class="link" href="/learn/mcp-supply-chain-watch.html">nightly census</a>.</p>'},
            {"q": "How do I scrub secrets from MCP tool output locally?",
             "body": "<p>Wrap your local stdio MCP servers with tashan&rsquo;s local proxy:</p>"
                     '<pre class="snip"><code>npx tashan-cli guard --apply</code></pre>'
                     "<p><code>guard</code> turns on <code>--redact</code> by default. Before tool output reaches your agent, "
                     "high-confidence credentials (OpenAI, Anthropic, AWS, GitHub, Stripe, Slack keys and PEM private keys) are "
                     "replaced locally with redacted placeholders. Secret redaction is always free.</p>"},
            {"q": "How do I audit local configs and block risky PRs in GitHub Actions?",
             "body": "<p>Audit Claude Code, Cursor, VS Code, Windsurf and Claude skills locally without uploading configs:</p>"
                     '<pre class="snip"><code>npx tashan-cli doctor</code></pre>'
                     "<p>Add five lines to a workflow to post a pull-request audit summary and optionally fail on alerts:</p>"
                     '<pre class="snip"><code>- uses: SerotoLabs/tashan@main\n'
                     '  with:\n'
                     '    fail-on: alert\n'
                     '    comment: true</code></pre>'
                     '<p>You can also <a class="link" href="/audit.html">paste a config in the browser</a> or read '
                     '<a class="link" href="/start.html#ci">full CI setup options</a>.</p>'},
            {"q": "What are the honest limits of these checks?",
             "body": "<p>Pattern-based redaction catches known high-confidence key formats, not arbitrary custom passwords or "
                     "PII. Always scope MCP file permissions tightly in addition to redacting output.</p>"
                     "<p>OSV advisory checks match the server&rsquo;s own npm package at its current version, not transitive "
                     "dependencies, and tashan does not execute servers or perform manual source audits.</p>"},
        ],
        "howto": [
            "Run npx tashan-cli doctor locally to flag OSV advisories, deprecated servers and install scripts.",
            "Run npx tashan-cli guard --apply to enable always-free local --redact secret scrubbing on stdio MCP servers.",
            "Add SerotoLabs/tashan@main to GitHub Actions to audit .mcp.json, .cursor/mcp.json and .claude/skills in PRs.",
            "Set fail-on: alert in CI if you want pull requests adding risky packages to block merge.",
        ],
        "faq": [
            ("Is secret redaction (--redact) free?",
             "Yes. Local secret redaction and all security checks (doctor, /audit, GitHub Action, OSV findings) are always free."),
            ("Does tashan doctor or the GitHub Action upload my secrets?",
             "No. Only package identifiers (such as npm package names) are looked up against the public index; env vars and secrets stay local."),
            ("Which clients does guard --apply support?",
             "Claude Code, Cursor, VS Code and Windsurf stdio MCP configurations, with automatic *.tashan.bak backups."),
        ],
    }


def _html_to_md(fragment):
    """Convert our small deterministic article HTML subset into clean plain markdown."""
    s = fragment
    # Fenced code blocks first
    s = re.sub(
        r'<pre[^>]*>\s*<code[^>]*>(.*?)</code>\s*</pre>',
        lambda m: "\n\n```\n" + html.unescape(m.group(1)).strip("\n") + "\n```\n\n",
        s, flags=re.S,
    )
    # Tables -> pipe markdown tables
    def _tbl(m):
        body = m.group(0)
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', body, flags=re.S)
        out = []
        for idx, r in enumerate(rows):
            cells = re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, flags=re.S)
            clean = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', c))).strip().replace('|', '\\|')
                     for c in cells]
            if not clean:
                continue
            out.append("| " + " | ".join(clean) + " |")
            if idx == 0:
                out.append("| " + " | ".join("---" for _ in clean) + " |")
        return "\n\n" + "\n".join(out) + "\n\n" if out else ""
    s = re.sub(r'<table[^>]*>.*?</table>', _tbl, s, flags=re.S)
    # Inline links, code, bold, italic
    s = re.sub(
        r'<a\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
        lambda m: f"[{re.sub(r'<[^>]+>', '', m.group(2))}]({BASE + chrome.canon(m.group(1)) if m.group(1).startswith('/') else m.group(1)})",
        s, flags=re.S,
    )
    s = re.sub(r'<code>(.*?)</code>', lambda m: "`" + html.unescape(m.group(1)) + "`", s, flags=re.S)
    s = re.sub(r'<b[^>]*>(.*?)</b>', r'**\1**', s, flags=re.S)
    s = re.sub(r'<i[^>]*>(.*?)</i>', r'*\1*', s, flags=re.S)
    s = re.sub(r'</p>\s*<p[^>]*>', '\n\n', s, flags=re.S)
    s = re.sub(r'<p[^>]*>|</p>|<div[^>]*>|</div>', '\n\n', s, flags=re.S)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s)
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()


def article_md(a):
    url = BASE + chrome.canon("/learn/" + a["slug"] + ".html")
    lines = [
        "# " + a["title"],
        "",
        "Canonical: " + url,
        "Measured: " + a.get("date", GEN_DATE),
        "Source: tashan (https://tashan.sh)",
        "",
        "> **Quick answer.** " + _html_to_md(a["quick"]),
        "",
    ]
    for sec in a["sections"]:
        lines += ["## " + sec["q"], "", _html_to_md(sec["body"]), ""]
    if a.get("faq"):
        lines += ["## FAQ", ""]
        for q, ans in a["faq"]:
            lines += ["### " + q, "", ans, ""]
    return "\n".join(lines).rstrip() + "\n"


def build_articles(caps):
    A = [tool_cost_article(), claude_token_article()]
    scw = supply_chain_article(caps)
    if scw:
        A.append(scw)
    A.append(secret_redaction_ci_article(caps))
    dep = deprecated_article(caps)
    if dep:
        A.append(dep)
    x4 = x402_article(caps)
    if x4:
        A.append(x4)
    # 1. config-location cluster (EN) — HowTo + FAQ, exact path first
    A.append({
        "slug": "where-are-claude-skills-stored", "lang": "en",
        "title": "Where are Claude skills stored?",
        "desc": "Claude Code loads skills from ~/.claude/skills (user) and .claude/skills (project). Exact paths for macOS, Linux, and Windows, plus how to verify a skill is found.",
        "quick": "Claude Code reads agent <b>skills</b> from <code>~/.claude/skills/</code> (user scope) and <code>.claude/skills/</code> in the project root (project scope). Each skill is a folder containing a <code>SKILL.md</code>. Drop the folder in, restart the session, and the skill is auto-discovered.",
        "sections": [
            {"q": "Where does Claude Code store skills on macOS and Linux?",
             "body": "<p>User-scoped skills live in <code>~/.claude/skills/&lt;skill-name&gt;/SKILL.md</code>. Project-scoped skills live in <code>.claude/skills/</code> at the repository root — those are shared with anyone who clones the repo.</p>"},
            {"q": "Where are Claude skills stored on Windows?",
             "body": "<p>Use <code>%USERPROFILE%\\.claude\\skills\\</code> for user scope, or <code>.claude\\skills\\</code> in the project.</p>"},
            {"q": "How do I check a skill is being loaded?",
             "body": "<p>Start a session in the project and confirm the skill's <code>name</code> (from its <code>SKILL.md</code> frontmatter) appears in the available skills. If not, check the folder contains a <code>SKILL.md</code> with valid frontmatter and restart.</p>"},
        ],
        "howto": ["Create ~/.claude/skills/ if it does not exist.",
                  "Put the skill folder (containing SKILL.md) inside it.",
                  "Restart the Claude Code session.",
                  "Confirm the skill's name appears as available."],
        "faq": [("Can I share a skill with my team?", "Yes — put it in .claude/skills/ inside the repo; it's committed and shared with everyone who clones it."),
                ("What format is a skill?", "A folder with a SKILL.md whose YAML frontmatter has a name and description. See tashan's tracked skills for real examples.")],
    })
    # 2. best-X cluster (EN) — DATA-BACKED ranked table (the differentiator)
    # Wording: "most trustworthy" / "most trusted" used to head this page and its H2. methodology.html
    # explicitly refuses that word — the score is upkeep + freshness gated by adoption; there is no CVE
    # scan, no prompt-injection review, no reading of the code. The overclaim was worst exactly here,
    # because these are the pages written to be found by search and quoted verbatim by answer engines.
    # Name the evidence instead: adopted + maintained, which is what the arithmetic actually supports.
    A.append({
        "slug": "best-mcp-servers-for-claude-code", "lang": "en",
        "title": "Best MCP servers for Claude Code (2026)",
        "desc": "The top MCP servers for Claude Code, ranked by tashan's measured score — real adoption and upkeep, not stars or opinion. Auto-updated from public evidence.",
        "quick": "The most widely adopted and actively maintained MCP servers for Claude Code right now, by measured tashan score (upkeep + freshness, gated by real adoption): <b>context7</b>, <b>chrome-devtools</b>, and <b>filesystem</b> lead. The full ranked list below updates from public evidence — not stars, not sponsorships.",
        "sections": [
            {"q": "Which MCP servers are most widely adopted and actively maintained for Claude Code?",
             "body": "<p>Ranked by tashan's tashan score — computed from npm downloads, release cadence, and repository health. Open any row for the full dossier.</p>" + top_table(caps, lambda c: c.get("kind") in ("npm","pkg"), 12)},
            {"q": "Why rank by tashan score instead of GitHub stars?",
             "body": "<p>Stars measure visibility, not fitness. A server can be starred and abandoned. tashan's tashan score blends how actively a server is <b>maintained</b> and how <b>fresh</b> it is, gated by real <b>adoption</b> — and flags single-maintainer and archived risks. See the <a class='link' href='/methodology.html'>methodology</a>.</p>"},
        ],
        "faq": [("How do I install one of these?", "Open its page and copy the per-client snippet — Claude Code, Cursor, Claude Desktop, or Codex. Most are `claude mcp add <name> -- npx -y <pkg>`."),
                ("Is this list sponsored?", "No. The order is computed from public signal — downloads, release cadence and repository health — and there is no paid placement in it.")],
        "itemlist": [{"name": pretty(c["name"]), "url": BASE + "/capability/" + c["slug"], "tashan_score": c["tashan_score"]}
                     for c in [x for x in caps if x.get("tashan_score") is not None and x.get("kind") in ("npm", "pkg")][:12]],
    })
    # Keep the established URL for existing bookmarks.
    A.append({
        "slug": "mcp-fuwuqi-tuijian", "lang": "en",
        "title": "How to compare MCP server upkeep and adoption",
        "desc": "Check release activity, observed adoption and the source repository before installing an MCP server.",
        "quick": "Start with the work you need to do. Compare the candidate servers’ recent releases, measured use and known advisories, then inspect the installation instructions for your host.",
        "sections": [
            {"q": "Which packages can I compare?", "body": top_table(caps, lambda c: c.get("kind") in ("npm", "pkg"), 12)},
            {"q": "What should I verify before installation?", "body": "<p>Open the package dossier. Check its source, supported client, release date and advisory evidence for the version you plan to install.</p>"},
        ],
        "faq": [("How are packages ordered?", "The Tashan score uses public evidence about upkeep, freshness and adoption. The methodology documents its inputs.")],
    })
    # 4. how-to-install cluster (EN) — Cursor, HowTo schema, exact path first
    A.append({
        "slug": "how-to-install-mcp-server-in-cursor", "lang": "en",
        "title": "How to install an MCP server in Cursor",
        "desc": "Add an MCP server to Cursor by editing ~/.cursor/mcp.json (global) or .cursor/mcp.json (project), then enabling it in Settings → MCP. Exact steps and the common failure points.",
        "quick": "In Cursor, add the server to <code>~/.cursor/mcp.json</code> (global) or <code>.cursor/mcp.json</code> (project root), using an <code>mcpServers</code> block with the server's <code>command</code> and <code>args</code>. Open <b>Settings → MCP</b>, toggle it on, and confirm its tools load. Use absolute paths — Cursor does not inherit your shell's working directory.",
        "sections": [
            {"q": "Where does Cursor read MCP config from?",
             "body": "<p>Global: <code>~/.cursor/mcp.json</code>. Per-project: <code>.cursor/mcp.json</code> at the repo root (committed and shared). Both use the same <code>{\"mcpServers\": { \"name\": { \"command\": …, \"args\": [ … ] } }}</code> shape.</p>"},
            {"q": "Why isn't my MCP server showing up in Cursor?",
             "body": "<p>The three usual causes: (1) the <b>Enable MCP Servers</b> toggle in Settings → MCP is off; (2) a <b>relative path</b> in <code>args</code> — Cursor doesn't inherit your shell cwd, so use absolute paths; (3) a Node/<code>npx</code>/<code>uvx</code> prerequisite is missing. Restart Cursor after editing the file.</p>"},
        ],
        "howto": ["Open or create ~/.cursor/mcp.json (or .cursor/mcp.json in your project).",
                  "Add an mcpServers entry with the server's command and args (absolute paths).",
                  "Open Settings → MCP and toggle the server on.",
                  "Confirm the server's tools appear; restart Cursor if they don't."],
        "faq": [("Can I scope an MCP server to one project in Cursor?", "Yes — put it in .cursor/mcp.json at the project root; it's committed and shared with the repo."),
                ("Which MCP servers are worth installing in Cursor?", "See tashan's tashan score-ranked Index — every server is scored on measured adoption and upkeep, not stars.")],
    })
    # 5. is-X-safe cluster (EN) — the trust wedge
    A.append({
        "slug": "how-to-tell-if-an-mcp-server-is-safe", "lang": "en",
        "title": "How to tell if an MCP server is safe",
        "desc": "MCP servers run with your agent's permissions. Judge safety by maintainer count, upkeep recency, permission surface (file/shell/network), and whether it's official — not by GitHub stars.",
        "quick": "An MCP server runs tools your agent invokes, so treat it like installing a CLI. Check five things: a <b>named, active maintainer</b> (not a single anonymous one), <b>recent upkeep</b>, a clear <b>permission surface</b> (does it read/write files, run shells, or reach the network?), <b>no unpatched advisories</b>, and whether it's <b>official</b> from a model company. tashan surfaces these per server so you don't have to dig.",
        "sections": [
            {"q": "What are the real security risks of an MCP server?",
             "body": "<p>The named ones: <b>tool-poisoning / prompt-injection</b> via tool descriptions the model sees but you don't; <b>rug-pulls</b> (a server silently changing tool behavior after you approve it); <b>single-maintainer / supply-chain</b> risk; and <b>typosquats</b> (near-identical names). None of these show up in a star count.</p>"},
            {"q": "How does tashan help judge MCP safety?",
             "body": "<p>Every capability page shows the <b>bus factor</b> (real contributor count), an <b>archived/deprecated</b> flag, the <b>maintainer</b> and license, and a plain-language read. It's a maintenance/adoption read, not a full audit — but it's the fast first filter a store's install counter can't give you. Read the <a class='link' href='/methodology.html'>methodology</a>.</p>"},
        ],
        "faq": [("Are MCP servers safe to run?", "They're as safe as any tool you install — judge the maintainer, recency, and permission surface. Prefer official or well-maintained servers; be cautious with single-maintainer, archived, or typosquat-looking ones."),
                ("Can an MCP server steal my data?", "A malicious one with file/network access could, which is why the permission surface and maintainer trust matter. tashan flags single-maintainer and archived servers as elevated risk.")],
    })
    # 6. comparison cluster (EN)
    A.append({
        "slug": "mcp-vs-agent-skills-vs-cli", "lang": "en",
        "title": "MCP vs agent skills vs CLI: which should you use?",
        "desc": "MCP servers expose live tools over a protocol; agent skills are on-demand instruction folders (SKILL.md); CLIs are scripts the agent shells out to. When to reach for each, and the trade-offs.",
        "quick": "Use an <b>MCP server</b> when the agent needs live, structured tools (a database, a browser, an API). Use an <b>agent skill</b> when you're adding know-how/instructions the agent loads on demand (a SKILL.md folder) — lighter on the context window. Use a <b>CLI</b> when a plain command does the job and you want zero protocol overhead. tashan tracks and scores MCP servers and skills in one place.",
        "sections": [
            {"q": "What's the difference between an MCP server and an agent skill?",
             "body": "<p>An <b>MCP server</b> runs a process that exposes tools to the agent over the Model Context Protocol — good for live, stateful capabilities. An <b>agent skill</b> is a folder with a <code>SKILL.md</code> the agent reads when relevant — good for expertise/instructions, and it doesn't hold a tool connection open in the context window.</p>"},
            {"q": "Is MCP dead now that skills and CLIs exist?",
             "body": "<p>No — they're complementary units of capability. MCP wins for live tools; skills win for on-demand knowledge; CLIs win for simple deterministic commands. The real question per capability is fitness, not format — which is what tashan measures across all of them.</p>"},
        ],
        # "…which comparable capabilities are trusted" was the same overclaim in miniature: the score
        # ranks upkeep and adoption, so say that. Nothing here audits a capability's trustworthiness.
        "faq": [("Should I build an MCP server or a skill?", "A skill if you're packaging instructions/know-how; an MCP server if you need to expose live tools or state. tashan scores both so you can see which comparable capabilities are actively maintained and genuinely used."),
                ("Do skills use less context than MCP?", "Generally yes — skills load on demand and don't hold an open tool connection, which is why some teams prefer them for knowledge-heavy tasks.")],
    })
    return A

def index_page(A):
    cards = ""
    for a in A:
        cards += ('<a class="card card--link" href="/learn/' + a["slug"] + '.html">'
                  '<h3 class="card__h">' + esc(a["title"]) + '</h3>'
                  '<p class="card__desc">' + esc(a["desc"][:120]) + '…</p></a>')
    body = ('<main class="wrap" id="main"><article class="prose"><h1>Learn</h1>'
            '<p class="lede">Evidence-backed guides to cutting MCP token waste, guarding configs against supply-chain '
            'and secret-leak risks, and choosing maintained MCP servers and agent skills.</p>'
            '<div class="tashan_score mt-8">' + cards + '</div>'
            # The /learn/ index was the only one of the eight with no offer at all.
            + chrome.pro_panel(
                "Every guide here, and every score they link to, is free and needs no "
                "account. Pro is for after you have chosen: live JSON token compaction, "
                "score history, and named replacements when a server is dying.",
                "pro-learn-index")
            + '</article></main>')
    a0 = {"slug": "index", "lang": "en", "title": "Learn — MCP token saving, security & guides",
          "desc": "Evidence-backed guides to reducing MCP token usage, scrubbing leaked secrets, auditing mcp.json in CI, and choosing maintained MCP servers.",
          "guides": A}
    return head(a0) + body + FOOT + '<script src="/js/terminal.js?v=' + AV + '" defer></script>\n<script src="/js/site.js?v=' + AV + '" defer></script>\n</body>\n</html>\n'

def main():
    caps = json.load(open(DATA))["capabilities"]
    for c in caps: c.setdefault("slug", re.sub(r"[^a-z0-9]+", "-", c["id"].lower()).strip("-"))
    A = build_articles(caps)
    for a in A:
        open(os.path.join(OUT, a["slug"] + ".html"), "w").write(article_html(a))
        open(os.path.join(OUT, a["slug"] + ".md"), "w").write(article_md(a))
    open(os.path.join(OUT, "index.html"), "w").write(index_page(A))
    print("generated %d articles (+ .md twins) + index -> %s" % (len(A), OUT))
    for a in A: print("  /learn/%s.html  (%s)" % (a["slug"], a.get("lang")))

if __name__ == "__main__":
    main()
