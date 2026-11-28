#!/usr/bin/env python3
"""Measure indexed activity at receiver addresses published in Coinbase x402 Bazaar.

Discovery lists payment offers and resource-level activity. The primary settlement index
aggregates events per address. Catalog associations require a unique homepage host.

    python3 pipeline/paid_demand.py              # query, store, export
    python3 pipeline/paid_demand.py --selftest   # no network, no credentials
"""
import json, os, sys, urllib.error, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECEIVERS = os.path.join(ROOT, "subgraph", "receivers.json")
OUT = os.path.join(ROOT, "data", "paid_demand.json")
SITE = os.path.join(ROOT, "web", "data", "demand.json")

# Set once the subgraph is published. Until then this stage is a no-op that says so rather than
# inventing numbers — an empty file is honest, a fabricated one is not.
ENDPOINT = os.environ.get("TASHAN_SUBGRAPH_URL", "")
# Printed as the source when nothing has been read yet, so the file never claims a source.
SSE_NOTE = "not read yet — set GRAPH_API_KEY to read via The Graph's Subgraph MCP"

# THE X402 INDEX WE READ, and why it is not ours. `../subgraph` indexes USDC transfers to the payTo
# addresses we harvested; this one indexes the x402 settlement events themselves (EIP-3009
# AuthorizationUsed and Permit2), which is the better index of the two — it separates batch
# settlements from single payments and escrow legs from direct ones, and it is already published on
# The Graph Network where anyone can re-run our queries. Using it instead of waiting for ours is not
# a shortcut: the whole argument for publishing measurements over a standard interface is that you
# can then READ over one, and a second independent index of the same economy is a cross-check rather
# than a duplicate. Ours stays, and disagreement between them is a finding, not an error.
X402_SUBGRAPH = os.environ.get("X402_SUBGRAPH_ID", "Cb56epg3EvQ6JRpPfknbkM54QxpzTvLa7mwKNQQfUyoj")
BATCH = 150               # addresses per query; the gateway is fine with more, this keeps URLs sane

USDC = 10 ** 6          # 6 decimals, so atomic units are not dollars and must never be printed raw

QUERY = """
{
  receivers(first: 1000, orderBy: totalPaid, orderDirection: desc) {
    id totalPaid payments payers firstPaymentAt lastPaymentAt
  }
  economy(id: "x402") { totalPaid payments receiversPaid lastBlock }
}
"""


def query(endpoint, body=QUERY, timeout=30, headers=None):
    """Ask the subgraph. Raises on transport failure; the caller decides whether that is fatal."""
    req = urllib.request.Request(
        endpoint,
        data=json.dumps({"query": body}).encode(),
        headers={"content-type": "application/json", "user-agent": "tashan/paid-demand (+https://tashan.sh)", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        doc = json.load(r)
    if doc.get("errors"):
        raise RuntimeError(f"subgraph: {doc['errors'][0].get('message', 'query failed')}")
    return doc.get("data") or {}


def fetch():
    """Read the subgraph, preferring The Graph's own Subgraph MCP server over a bespoke HTTP call.

    TWO GRAPH PRODUCTS, COMPOSED — and the reason is not the prize. Published to Subgraph Studio and
    served by The Graph Network, then READ through https://subgraphs.mcp.thegraph.com/sse with the
    same tool call any agent would make. A number about payments that anyone can re-fetch over the
    public standard interface is worth more than the same number from our private exporter, and the
    site says which path produced it.

    Returns (data, via). `via` is published, so a reader is never left guessing whether the figure
    came over the composed path or the fallback.
    """
    if os.environ.get("GRAPH_API_KEY") and os.environ.get("TASHAN_SUBGRAPH_ID"):
        import subgraph_mcp
        return subgraph_mcp.query(QUERY), "subgraph-mcp"
    if ENDPOINT:
        return query(ENDPOINT), "gateway"
    return None, None


def receipts(addrs, subgraph_id=X402_SUBGRAPH):
    """Settled x402 payments for exactly the addresses we asked about, through Subgraph MCP.

    ASKED BY ADDRESS, NOT BY LEADERBOARD. Ordering by volume and taking the top 1,000 answers "who
    earns most", which is a different question and the one that flatters the economy: it cannot tell
    you that 592 of the services a directory lists have earned under a dollar, because those are
    exactly the rows a top-N query drops. Every listed receiver is asked about, in batches, and a
    receiver the chain does not know is reported as never paid rather than omitted.
    """
    import subgraph_mcp
    with subgraph_mcp.Session() as session:
        def get(graphql):
            result = session.call_tool("execute_query_by_subgraph_id", {"subgraph_id": subgraph_id, "query": graphql})
            if not isinstance(result, dict) or result.get("errors"):
                raise ValueError("Missing or invalid subgraph response")
            return result.get("data", result)
        return read_cohort(addrs, get)


def read_cohort(addresses, get, transfers=False):
    meta = get("{ _meta { hasIndexingErrors block { number timestamp } } }")["_meta"]
    if meta.get("hasIndexingErrors") is not False:
        raise ValueError("Subgraph reports indexing errors")
    try:
        block = int(meta["block"]["number"])
        stamp = int(meta["block"]["timestamp"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Missing or invalid indexed block metadata") from error
    if block <= 0 or stamp <= 0 or stamp > datetime.now(timezone.utc).timestamp() + 600:
        raise ValueError("Invalid indexed block")
    found = {}
    for start in range(0, len(addresses), BATCH):
        batch = addresses[start:start+BATCH]
        values = json.dumps(batch)
        args = f"first: 1000, block: {{ number: {block} }}"
        if transfers:
            query_text = f"{{ receivers({args}, where: {{id_in: {values}}}) {{ address:id totalVolume:totalPaid totalPayments:payments firstPaymentTimestamp:firstPaymentAt lastPaymentTimestamp:lastPaymentAt }} }}"
            field = "receivers"
        else:
            query_text = f"{{ x402AddressSummaries({args}, where: {{role: RECIPIENT, address_in: {values}}}) {{ address totalPayments totalVolume firstPaymentTimestamp lastPaymentTimestamp }} }}"
            field = "x402AddressSummaries"
        rows = get(query_text)[field]
        if not isinstance(rows, list):
            raise ValueError("Missing recipient results")
        for row in rows:
            address = row['address'].lower()
            if address not in batch or address in found or any(int(row[k]) < 0 for k in ('totalPayments', 'totalVolume', 'firstPaymentTimestamp','lastPaymentTimestamp')):
                raise ValueError("Unexpected recipient result")
            found[address] = row
    return found, {"number": block, "timestamp": datetime.fromtimestamp(stamp, timezone.utc).isoformat()}


def distribution(paid_usd):
    """Summarize all sampled addresses, including those with no indexed event."""
    v = sorted(x for x in paid_usd if x is not None)
    total = round(sum(v), 6)
    if not v:
        return {"total_usd": 0.0, "receivers": 0}
    mid = len(v) // 2
    median = v[mid] if len(v) % 2 else round((v[mid - 1] + v[mid]) / 2, 7)
    return {
        "total_usd": total,
        "receivers": len(v),
        "median_usd": median,
        "top1_share": round(v[-1] / total, 4) if total else 0.0,
        "top5_share": round(sum(v[-5:]) / total, 4) if total else 0.0,
        "under_1_usd": sum(1 for x in v if x < 1),
        "under_10_usd": sum(1 for x in v if x < 10),
        "over_1000_usd": sum(1 for x in v if x >= 1000),
    }


def attributable(record):
    """Whether this receiver's money may be printed against a capability.

    THE ONE RULE THAT KEEPS THIS HONEST. Volume is a property of an ADDRESS. An address that
    published one host belongs to one service and the money is that service's; an address shared by
    several hosts cannot be split by anything on chain, so attaching its total to one capability
    would invent a number. blockrun.ai is the real case both ways: one address publishing only
    blockrun.ai has settled $166,658 across 8.7M calls, and a SECOND address publishing both
    blockrun.ai and api.aidress.ai has settled $130 that belongs to neither in particular.
    Shared receivers are still published — as an address-level fact, with the sharing stated.
    """
    return bool(record.get("capabilities")) and not record.get("shared")


def charging(addr_hosts, host_to_cap):
    """Which capabilities PUBLISH a price, before anyone has been paid — the half that needs no chain.

    Charging is not being paid and must never be printed as if it were, but it is a fact about the
    field that nothing else publishes: of 1,079 x402 receiver addresses harvested from the Bazaar,
    these are the ones whose host we already hold as a capability's own homepage or repository. It
    comes from a file in the repo and the database, so it is publishable tonight, with the payment
    columns explicitly unmeasured rather than zero — a zero here would read as "nobody has ever paid
    for this", which is a claim about the world and not about our coverage.
    """
    out = []
    for addr, hosts in sorted(addr_hosts.items()):
        caps = sorted({host_to_cap[h] for h in hosts if h in host_to_cap})
        if not caps:
            continue
        out.append({"address": addr, "hosts": hosts, "capabilities": caps,
                    "shared": len(hosts) > 1, "paid_measured": False,
                    "paid_usd": None, "calls": None, "payers": None, "first": None, "last": None})
    return out


def usd(atomic):
    """Atomic USDC to dollars. Kept in one place so no caller ever prints 6-decimal units as money."""
    try:
        return int(atomic) / USDC
    except (TypeError, ValueError):
        return 0.0


def hosts_for(receivers_file=RECEIVERS):
    """address -> the hosts that published it as their payTo."""
    try:
        with open(receivers_file) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return {}
    return {a.lower(): (v.get("hosts") or []) for a, v in (doc.get("receivers") or {}).items()}


def join(rows, addr_hosts, host_to_cap):
    """Attach a capability to a receiver only when a host it published is one we already hold.

    Returns (records, matched, unmatched). A receiver with several hosts attaches to each capability
    it can be proven to belong to; money is never split or guessed, it is reported per receiver and
    the reader is told how many services share the address.
    """
    out, matched, unmatched = [], 0, 0
    for r in rows:
        addr = str(r.get("id", "")).lower()
        hosts = addr_hosts.get(addr, [])
        caps = sorted({host_to_cap[h] for h in hosts if h in host_to_cap})
        if caps:
            matched += 1
        else:
            unmatched += 1
        out.append({
            "address": addr,
            "hosts": hosts,
            "capabilities": caps,
            "shared": len(hosts) > 1,
            "paid_usd": usd(r.get("totalPaid", 0)),
            "calls": int(r.get("payments", 0) or 0),
            "payers": int(r.get("payers", 0) or 0),
            "first": int(r.get("firstPaymentAt", 0) or 0),
            "last": int(r.get("lastPaymentAt", 0) or 0),
        })
    out.sort(key=lambda x: (-x["paid_usd"], -x["calls"], x["address"]))
    return out, matched, unmatched


def hostname(url):
    """The host of a URL, lowercased, with one leading www. removed.

    NOT `.lstrip("www.")`: lstrip takes a SET of characters, so it eats every leading w, dot and
    space it finds — "wwe.tv" becomes "e.tv" and "wow.dev" becomes "dev". A stripped host that is
    still a valid-looking host is the worst kind of wrong here, because it silently joins one
    project's money to another project's page.
    """
    host = str(url).split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
    return host[4:] if host.startswith("www.") else host


def host_index(con):
    """Map each exact homepage host to a capability only if the match is unique."""
    idx = {}
    cur = con.execute("SELECT id, homepage, gh_homepage FROM capabilities WHERE homepage IS NOT NULL OR gh_homepage IS NOT NULL")
    for cap_id, homepage, gh_homepage in cur:
        for url in (homepage, gh_homepage):
            if not url or "://" not in str(url):
                continue
            host = hostname(url)
            if host and host not in ("github.com", "gitlab.com", "npmjs.com", "pypi.org"):
                idx.setdefault(host, set()).add(cap_id)
    return {host: next(iter(ids)) for host, ids in idx.items() if len(ids) == 1}


def build_records(addr_hosts, host_to_cap, found):
    """One row per LISTED receiver — paid or not. The unpaid rows are the finding.

    A directory of 14,536 x402 services publishes no evidence about any of them. The interesting
    output of asking the chain about every one is not the leaderboard; it is that 82 of the 1,079 we
    could check have never been paid at all and 592 of the rest have earned under a dollar. Dropping
    those rows would turn a measurement into an advertisement.
    """
    out = []
    for addr in sorted(addr_hosts):
        hosts = addr_hosts[addr]
        caps = sorted({host_to_cap[h] for h in hosts if h in host_to_cap})
        r = found.get(addr)
        rec = {
            "address": addr,
            "hosts": hosts,
            "capabilities": caps,
            "shared": len(hosts) > 1,
            "paid_measured": True,
            "paid_usd": usd(r["totalVolume"]) if r else 0.0,
            "calls": int(r["totalPayments"]) if r else 0,
            "payers": None,          # the settlement index aggregates by recipient, not by payer
            "first": int(r["firstPaymentTimestamp"]) if r else None,
            "last": int(r["lastPaymentTimestamp"]) if r else None,
        }
        rec["attributable"] = attributable(rec)
        out.append(rec)
    out.sort(key=lambda x: (-x["paid_usd"], -x["calls"], x["address"]))
    return out


def per_capability(records):
    """Sum a capability's attributable addresses. A project may publish more than one payTo.

    Three of ours do. Writing one row per address made the same capability appear twice with
    different numbers and its real total appear nowhere — the "one thing ranked twice at two
    different numbers" defect this repo already has a test for, arriving through a new door. Money
    adds, the first payment is the earliest and the last is the latest, and every address is kept so
    the page can say how many there were rather than implying a single one.
    """
    agg = {}
    for r in records:
        if not r.get("attributable"):
            continue
        for cap in r["capabilities"]:
            a = agg.setdefault(cap, {"paid_usd": 0.0, "calls": 0, "addresses": [],
                                     "first": None, "last": None})
            a["paid_usd"] = round(a["paid_usd"] + (r["paid_usd"] or 0.0), 6)
            a["calls"] += r["calls"] or 0
            a["addresses"].append(r["address"])
            for k, pick in (("first", min), ("last", max)):
                if r.get(k) is not None:
                    a[k] = r[k] if a[k] is None else pick(a[k], r[k])
    for a in agg.values():
        a["addresses"].sort()
    return agg


def store(records, measured_at):
    """Write the per-capability money facts to the DB, so every surface reads one source.

    Only attributable rows, by construction — see attributable(). The columns live beside every other
    signal because that is how the export, the dossiers, the hubs, the badges and the CLI all pick a
    field up for free; a JSON file read by one page would have been a second source of truth, and
    this repo has paid for that mistake before.
    """
    import build
    # Replaying retained evidence must preserve its chain observation time.
    seen_at = datetime.fromisoformat(measured_at).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    con = build.db()
    n = 0
    con.execute("UPDATE capabilities SET paid_usd=NULL, paid_calls=NULL, paid_address=NULL, paid_first=NULL, paid_last=NULL, paid_seen_at=NULL WHERE paid_seen_at IS NOT NULL")
    for cap, a in per_capability(records).items():
        cur = con.execute(
            "UPDATE capabilities SET paid_usd=?, paid_calls=?, paid_address=?, "
            "paid_first=?, paid_last=?, paid_seen_at=? WHERE id=?",
            (a["paid_usd"], a["calls"], ",".join(a["addresses"]), a["first"], a["last"], seen_at, cap))
        n += cur.rowcount or 0      # rowcount, not total_changes: the latter is cumulative
    con.commit()
    con.close()
    return n


# ---- the market series, which is the part that cannot be recomputed ------------------------------
def bank(eco, path=None):
    """Append today's market aggregate, once per day, write-once.

    WHY A FILE AND NOT A COLUMN. store() above records per-CAPABILITY receipts, and 58 capabilities
    carry one — but the finding people actually want is about the whole economy: 1,079 listed
    receivers, 998 of them ever paid, a median of 51 cents. Those are properties of the market, not
    of any row in our catalogue, so they had nowhere to live and were overwritten nightly. We were
    re-reading the chain every night and keeping only the latest answer.

    The level is not the asset. Anyone can recompute today's total with the query /paid.html prints.
    What nobody can recompute is last month's, and two days of it recovered by accident from git
    already showed a service taking its first payment ever — 997 paid receivers becoming 998. That
    is the only kind of statement about the agent economy nobody else is in a position to make.

    One line of JSON per day, ~200 bytes, same write-once discipline as data/history/*.csv.gz: a day
    already banked is never rewritten, so a second run cannot revise history and a crash cannot cost
    a day that was already recorded.
    """
    path = path or os.path.join(ROOT, "data", "demand_history.jsonl")
    if not eco:
        return False
    day = datetime.now(timezone.utc).date().isoformat()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("{") and json.loads(line).get("day") == day:
                    return False        # already banked today
    row = {"day": day}
    for k in ("paid_usd", "calls", "receivers", "receivers_paid", "receivers_never_paid",
              "median_usd", "mean_payment_usd", "top1_share", "top5_share",
              "under_1_usd", "under_10_usd", "over_1000_usd"):
        if eco.get(k) is not None:
            row[k] = eco[k]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, separators=(",", ":")) + "\n")
    return True


def main():
    if "--restore-snapshot" in sys.argv:
        with open(SITE) as src:
            saved = json.load(src)
        if not saved.get("paid_measured"):
            raise ValueError("The saved snapshot contains no settlement measurement")
        count = store(saved["records"], saved["measured_at"])
        print(f"Restored payment facts for {count} capabilities from {saved['measured_at']}")
        return 0
    with open(RECEIVERS) as f:
        cohort = json.load(f)
    addr_hosts = hosts_for()
    if not addr_hosts:
        raise ValueError("Missing receiver cohort")
    import build
    host_to_cap = host_index(build.db())
    charges = charging(addr_hosts, host_to_cap)
    found, via, head = {}, None, None
    if os.environ.get("GRAPH_API_KEY"):
        try:
            found, head = receipts(sorted(addr_hosts))
            via = "subgraph-mcp"
        except Exception as e:
            print(f"Subgraph MCP unavailable ({type(e).__name__}). Retrying the same index via The Graph gateway.")
            try:
                url = "https://gateway.thegraph.com/api/subgraphs/id/" + X402_SUBGRAPH
                auth = {"Authorization": "Bearer " + os.environ["GRAPH_API_KEY"]}
                found, head = read_cohort(sorted(addr_hosts), lambda q: query(url, q, headers=auth))
                via = "graph-gateway"
            except (KeyError, ValueError, RuntimeError, OSError) as error:
                # Errors from the public GraphQL schema help diagnose an index change; never log a credentialed endpoint.
                reason = str(error)[:240] if isinstance(error, (KeyError, ValueError, RuntimeError)) else type(error).__name__
                print(f"::warning::Graph settlement index unavailable ({reason}). Keeping the previous chain read.")
    elif ENDPOINT:
        try:
            found, head = read_cohort(sorted(addr_hosts), lambda q: query(ENDPOINT, q), transfers=True)
            via = "gateway"
        except Exception as e:
            print(f"::warning::Gateway refresh unavailable ({type(e).__name__}). Keeping the previous chain read.")

    measured_at = datetime.now(timezone.utc).isoformat() if via else None
    if via:
        records = build_records(addr_hosts, host_to_cap, found)
        dist = distribution([r["paid_usd"] for r in records])
        paid_rows = [r for r in records if r["paid_usd"] or r["calls"]]
        economy = {
            "paid_usd": dist["total_usd"],
            "calls": sum(r["calls"] for r in records),
            "receivers_paid": len(paid_rows),
            "receivers_never_paid": len(records) - len(paid_rows),
            "mean_payment_usd": round(dist["total_usd"] / max(sum(r["calls"] for r in records), 1), 6),
            **{k: v for k, v in dist.items() if k != "total_usd"},
        }
        stored = store(records, measured_at)
    else:
        records, economy, stored = charges, None, 0

    attributed = [r for r in records if r.get("attributable")]
    doc = {
        "source": (f"subgraph {X402_SUBGRAPH} via subgraphs.mcp.thegraph.com" if via == "subgraph-mcp"
                   else f"subgraph {X402_SUBGRAPH} via gateway.thegraph.com" if via == "graph-gateway"
                   else "configured Base USDC transfers subgraph" if via else SSE_NOTE),
        "via": via,
        "cohort_date": cohort["harvested"],
        "last_refresh_attempt": {"at": datetime.now(timezone.utc).isoformat(), "status": "updated" if via else "unavailable"},
        "directory": dict(cohort.get("coverage", {}), harvested=cohort["harvested"], source=cohort["source"]),
        "providers": cohort.get("providers", {}),
        "indexed_block": head,
        "distribution_basis": "all sampled receiver addresses",
        "measured_at": measured_at,
        "paid_measured": bool(via),
        "economy": economy,
        "receivers_indexed": len(addr_hosts),
        "receivers_paid": economy["receivers_paid"] if economy else 0,
        "charging_capabilities": len({c for r in charges for c in r["capabilities"]}),
        "paid_capabilities": len({c for r in attributed for c in r["capabilities"]}),
        "matched_to_capability": len([r for r in records if r["capabilities"]]),
        "unmatched": len([r for r in records if not r["capabilities"]]),
        "records": records,
    }
    # NEVER REPLACE A CHAIN READ WITH A GUESS. Without a gateway key this stage can still publish
    # who CHARGES, and that is worth publishing — but it is strictly less than what is already on
    # disk if a previous run read the chain. A nightly running without the key would otherwise
    # silently blank every settled figure on /paid.html and leave the page saying nobody has been
    # paid, which is a claim about the world made out of a missing environment variable.
    if not via and os.path.exists(SITE):
        try:
            with open(SITE) as f:
                prev = json.load(f)
        except (OSError, ValueError):
            prev = {}
        if prev.get("paid_measured"):
            store(prev["records"], prev["measured_at"])
            print("  paid-demand: refresh unavailable — KEEPING the last chain read "
                  f"({prev.get('receivers_paid', 0)} paid receivers, source: {prev.get('source')}). "
                  "Set GRAPH_API_KEY to refresh it.")
            prev["providers"] = doc["providers"]
            prev["directory"] = doc["directory"]
            prev["last_refresh_attempt"] = dict(doc["last_refresh_attempt"], status="retained")
            for path in (OUT, SITE):
                with open(path, "w") as f:
                    json.dump(prev, f, indent=2 if path == OUT else None)
                    f.write("\n")
            return 1 if "--require-fresh" in sys.argv else 0

    for path in (OUT, SITE):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(doc, f, indent=2 if path == OUT else None)
            f.write("\n")
    banked = bank(economy) if economy else False
    if economy:
        print(f"  paid-demand: via {via} · {economy['receivers_paid']} of {len(addr_hosts)} listed "
              f"receivers have been paid, {economy['receivers_never_paid']} never · "
              f"${economy['paid_usd']:,.2f} across {economy['calls']:,} payments · median receiver "
              f"${economy.get('median_usd', 0):,.2f} · top receiver {economy.get('top1_share', 0):.0%} "
              f"of all volume · {doc['paid_capabilities']} capabilities attributable ({stored} stored)"
              + ("" if banked else " · market series already banked today"))
    else:
        print(f"  paid-demand: no chain read (set GRAPH_API_KEY) — published "
              f"{doc['charging_capabilities']} capabilities that CHARGE, of {len(addr_hosts)} "
              f"listed receivers, with payment columns unmeasured")
    return 1 if "--require-fresh" in sys.argv and not via else 0


def _selftest():
    import build, tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp, patch.object(build, "DB", os.path.join(tmp, "test.db")):
        con = build.db()
        con.executemany("INSERT INTO capabilities (id, paid_usd, paid_seen_at) VALUES (?, 99, '2026-11-27')",
                        [("pkg:test",), ("pkg:old",)])
        con.commit()
        con.close()
        record = {"attributable": True, "capabilities": ["pkg:test"], "paid_usd": 2.5,
                  "calls": 3, "address": "0xa"}
        assert store([record], "2026-11-24T04:57:00+00:00") == 1
        con = build.db()
        assert con.execute("SELECT paid_usd, paid_seen_at FROM capabilities ORDER BY id").fetchall() == [
            (None, None), (2.5, "2026-11-24 04:57:00")]
        con.close()
    # ---- the market series is write-once, and that is the whole guarantee ----------------------
    # A second run on the same day must not revise a day already recorded: the value of this file is
    # that it says what we believed on the morning we believed it. If a re-run could rewrite today,
    # a bad chain read would quietly overwrite a good one and nothing would show it.
    with tempfile.TemporaryDirectory() as td:
        hp = os.path.join(td, "demand_history.jsonl")
        eco = {"paid_usd": 247353.28, "calls": 10418946, "receivers_paid": 998,
               "receivers_never_paid": 81, "median_usd": 0.5125, "top1_share": 0.674}
        assert bank(eco, hp) is True, "first write of the day must land"
        assert bank(dict(eco, paid_usd=1.0), hp) is False, "a second run must not revise today"
        rows = [json.loads(l) for l in open(hp, encoding="utf-8") if l.strip()]
        assert len(rows) == 1, rows
        assert rows[0]["paid_usd"] == 247353.28 and rows[0]["receivers_paid"] == 998
        assert rows[0]["day"] == datetime.now(timezone.utc).date().isoformat()
        # A missing figure is omitted, never written as zero — the same rule the rest of the
        # product follows, because a zero here would read as "nobody was paid".
        assert bank({"paid_usd": 5.0}, os.path.join(td, "b.jsonl")) is True
        only = json.loads(open(os.path.join(td, "b.jsonl"), encoding="utf-8").read())
        assert "receivers_paid" not in only, only
        assert bank({}, os.path.join(td, "c.jsonl")) is False, "nothing to bank is not a write"
    print("ok — market series: write-once per day, absent figures omitted not zeroed")

    queries = []
    def fixed_block(q):
        queries.append(q)
        if "_meta" in q:
            return {"_meta": {"hasIndexingErrors": False, "block": {"number": 42, "timestamp": 1700000000}}}
        return {"x402AddressSummaries": []}
    sample = [f"0x{i:040x}" for i in range(BATCH + 1)]
    try:
        read_cohort(sample, lambda _: {"_meta": {"hasIndexingErrors": False, "block": {"number": 1, "timestamp": None}}})
    except ValueError:
        pass
    else:
        raise AssertionError("A missing indexed timestamp must use the unavailable-source fallback")
    found, block = read_cohort(sample, fixed_block)
    assert not found and block["number"] == 42 and len(queries) == 3
    assert all("block: { number: 42 }" in q for q in queries[1:])
    assert distribution([0, 0.000001])["median_usd"] == 0.0000005

    assert usd(10000) == 0.01, "a cent must not print as 10000"
    assert usd(1_000_000) == 1.0
    assert usd(None) == 0.0 and usd("x") == 0.0, "a missing amount is zero, never a crash"

    addr_hosts = {"0xaaa": ["api.example.com", "alt.example.com"], "0xbbb": ["nobody.example"]}
    host_to_cap = {"api.example.com": "pkg:example-mcp"}
    rows = [
        {"id": "0xAAA", "totalPaid": "2500000", "payments": "12", "payers": "5", "firstPaymentAt": "1", "lastPaymentAt": "9"},
        {"id": "0xbbb", "totalPaid": "10000", "payments": "1", "payers": "1", "firstPaymentAt": "2", "lastPaymentAt": "2"},
        {"id": "0xccc", "totalPaid": "0", "payments": "0", "payers": "0"},
    ]
    recs, matched, unmatched = join(rows, addr_hosts, host_to_cap)

    # The address is the identity; its spelling is not.
    assert recs[0]["address"] == "0xaaa", "a checksummed address must join to its lowercase record"
    assert recs[0]["paid_usd"] == 2.5 and recs[0]["calls"] == 12
    assert recs[0]["capabilities"] == ["pkg:example-mcp"], "an exact host match must attach"
    assert recs[0]["shared"] is True, "an address behind two hosts must say so before money is read off it"

    # THE ERROR THIS PRODUCT CANNOT MAKE: attaching real money to the wrong project.
    b = next(r for r in recs if r["address"] == "0xbbb")
    assert b["capabilities"] == [], "an unknown host must attach to nothing, not to a near match"
    assert matched == 1 and unmatched == 2, f"join accounting is wrong: {matched}/{unmatched}"

    # Biggest first, and a receiver with no payments is still listed rather than silently dropped.
    assert [r["address"] for r in recs][0] == "0xaaa"
    assert any(r["address"] == "0xccc" and r["paid_usd"] == 0.0 for r in recs), \
        "a listed service that has never been paid is the finding, not an omission"

    assert hosts_for("/nonexistent/receivers.json") == {}, "a missing harvest is empty, not fatal"

    # The prefix strip that is not a character strip.
    assert hostname("https://www.example.com/x") == "example.com"
    assert hostname("https://wwe.tv") == "wwe.tv", "lstrip('www.') would have left 'e.tv'"
    assert hostname("https://wow.dev/a") == "wow.dev", "and 'dev'"
    assert hostname("http://api.example.com:8080/p") == "api.example.com"
    print("ok   atomic USDC is never printed as dollars")
    print("ok   money attaches only to a host we already hold, never to a near match")
    print("ok   a service that has never been paid is reported, not hidden")
    print("ok   www. is removed as a prefix, not as a set of characters")
    return 0


if __name__ == "__main__":
    sys.exit(_selftest() if "--selftest" in sys.argv else main())
