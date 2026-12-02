#!/usr/bin/env python3
"""Regression guard for pipeline/ingest_skills.py::scan_repo.

A single mega-repo containing 33,559 unusable SKILL.md stubs hung the nightly
workflow for 83+ minutes because CAP only checked usable skills (`taken`), not
inspected files (`examined`). This test proves barren dumps stop early, mixed
repos stay strictly bounded by CAP, and unusable bodies do not bloat the cache.
"""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import ingest_skills as mod


def _good(i):
    return f"---\nname: skill-{i}\ndescription: Automates workflow step {i} cleanly and reliably.\n---\n# Skill {i}\n"


def _thin(i):
    return f"---\nname: stub-{i}\ndescription: short\n---\n" + ("x" * 2048)


def test_barren_mega_repo_stops_at_empty_cutoff():
    paths = [(f"s{i}", f"s{i}/SKILL.md", f"sha-{i}") for i in range(1000)]
    calls = []
    cache = {}
    records, taken, thin, examined, stopped = mod.scan_repo(
        "majiayu000/claude-skill-registry", False, paths, cache,
        fetch=lambda r, p: (calls.append(p), _thin(len(calls)))[1],
        cap=400, empty_cutoff=50,
    )
    assert taken == 0 and records == [], (taken, len(records))
    assert examined == 50 and len(calls) == 50, (examined, len(calls))
    assert thin == 50 and stopped and "unusable" in stopped, (thin, stopped)
    # Unusable blobs are cached as empty sentinel strings rather than 2 KB bodies.
    assert all(v == "" for v in cache.values()), "unusable stubs must not bloat skills_cache.json"
    print("  ok   barren mega-repo stops at empty_cutoff (50) with compact cache sentinels")


def test_mixed_repo_caps_total_examined_paths():
    # First skill is valid (so empty_cutoff does not fire), followed by 999 stubs.
    paths = [(f"s{i}", f"s{i}/SKILL.md", f"sha-{i}") for i in range(1000)]
    calls = []
    cache = {}

    def fetch(_r, p):
        idx = int(p.split("/")[0][1:])
        calls.append(idx)
        return _good(idx) if idx == 0 else _thin(idx)

    records, taken, thin, examined, stopped = mod.scan_repo(
        "mixed/repo", False, paths, cache, fetch=fetch, cap=100, empty_cutoff=50,
    )
    assert taken == 1 and len(records) == 1
    assert examined == 100 and len(calls) == 100, (examined, len(calls))
    assert thin == 99 and stopped and "capped at 100 examined" in stopped, (thin, stopped)
    assert cache["sha-0"].startswith("---") and cache["sha-1"] == ""
    print("  ok   mixed repo caps total examined paths at CAP (100)")


def test_cached_sentinels_avoid_refetch():
    paths = [(f"s{i}", f"s{i}/SKILL.md", f"sha-{i}") for i in range(5)]
    cache = {f"sha-{i}": "" for i in range(5)}
    calls = []
    records, taken, thin, examined, _ = mod.scan_repo(
        "cached/repo", False, paths, cache,
        fetch=lambda r, p: (calls.append(p), _thin(0))[1],
        cap=100, empty_cutoff=50,
    )
    assert calls == [] and taken == 0 and examined == 5 and thin == 5
    print("  ok   cached empty sentinels skip network refetches")


if __name__ == "__main__":
    test_barren_mega_repo_stops_at_empty_cutoff()
    test_mixed_repo_caps_total_examined_paths()
    test_cached_sentinels_avoid_refetch()
    print("ok — ingest_skills repo bounds")
