"""Compare actual API usage for a fixed public git-history tool result.

Run from a Tashan checkout with cli dependencies installed. The default prints the
three workloads without calling a provider. --live makes seven metered requests,
without retries, and writes the results as JSON to stdout.
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "b780aeb54ce2a2465e41196b0e8964c46d321e76"
MODEL = "gpt-4.1-mini-2025-04-14"
RATES = {"input": "0.40", "cached_input": "0.10", "output": "1.60"}  # USD / million
CASES = [(1, False), (20, False), (60, True)]


def history(count):
    raw = subprocess.check_output(
        ["git", "log", "--first-parent", f"-{count}", "--format=%H%x09%cs%x09%s", SOURCE],
        cwd=ROOT, text=True)
    return [dict(zip(("commit", "date", "subject"), line.split("\t", 2))) for line in raw.splitlines()]


def compact(payload):
    program = """import fs from 'node:fs';
import { compareJson } from './cli/tokens.mjs';
process.stdout.write(compareJson(fs.readFileSync(0, 'utf8'), true).output);"""
    return subprocess.check_output(["node", "--input-type=module", "-e", program],
                                   cwd=ROOT, input=payload, text=True)


def measure(question, payload, expected):
    messages = [
        {"role": "user", "content": question},
        {"role": "assistant", "tool_calls": [{"id": "call_history", "type": "function",
         "function": {"name": "git_history", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call_history", "content": payload}]
    result = complete(messages)
    return {**usage_cost(result), "correct": grades(result["choices"][0]["message"]["content"], expected)}


def complete(messages, **options):
    body = {"model": MODEL, "messages": messages, "temperature": 0, "max_completion_tokens": 140,
            "response_format": {"type": "json_object"}, "store": False, "service_tier": "default", **options}
    req = urllib.request.Request("https://api.openai.com/v1/chat/completions",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.load(response)
    if result["model"] != MODEL or result.get("service_tier") != "default":
        raise ValueError("Unexpected model or service tier. Check pricing before comparing costs.")
    return result


def usage_cost(result):
    usage = result["usage"]
    inp = usage["prompt_tokens"]
    cached = usage["prompt_tokens_details"]["cached_tokens"]
    out = usage["completion_tokens"]
    cost = ((inp-cached)*Decimal(RATES["input"]) + cached*Decimal(RATES["cached_input"])
            + out*Decimal(RATES["output"])) / 1_000_000
    return {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out,
            "usd_at_list_rates": str(cost)}


def grades(content, expected):
    try:
        return json.loads(content) == expected
    except (ValueError, TypeError):
        return False


def changed_files(sha):
    return subprocess.check_output(["git", "diff", "--name-only", sha + "^1", sha],
                                   cwd=ROOT, text=True).splitlines()


def run_agent(variant, records, target, paths):
    history_json = json.dumps(records, ensure_ascii=False, indent=2)
    def encode(text):
        if variant == "tashan":
            return compact(text)
        if variant == "minified":
            return json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
        return text

    tools = []
    for name, desc, props in [
        ("recent_commits", "Return the 60 recent first-parent Git commits.", {}),
        ("changed_files", "Return the changed file paths for a recent commit.",
         {"commit": {"type": "string", "description": "Full Git commit hash"}})]:
        tools.append({"type": "function", "function": {"name": name, "description": desc,
                      "parameters": {"type": "object", "properties": props, "required": list(props),
                                     "additionalProperties": False}}})
    question = (f"Which files changed in the commit titled {json.dumps(target['subject'])}? "
                'Use the Git tools and return a JSON object with "commit" (full SHA) and "paths" '
                "(all changed paths, sorted alphabetically).")
    messages = [{"role": "user", "content": question}]
    calls, turns, correct = [], [], False
    for _ in range(5):
        result = complete(messages, tools=tools, parallel_tool_calls=False)
        turns.append(usage_cost(result))
        msg = result["choices"][0]["message"]
        if not msg.get("tool_calls"):
            correct = grades(msg.get("content"), {"commit": target["commit"], "paths": sorted(paths)})
            break
        messages.append({k: msg[k] for k in ("role", "content", "tool_calls")})
        for call in msg["tool_calls"]:
            name = call["function"]["name"]
            arguments = json.loads(call["function"]["arguments"])
            calls.append(name)
            if name == "recent_commits":
                data = history_json
            elif name == "changed_files" and arguments.get("commit") in {r["commit"] for r in records}:
                files = changed_files(arguments["commit"])
                data = json.dumps(files[:30], ensure_ascii=False, indent=2)
            else:
                data = json.dumps({"error": "unknown tool or recent commit"})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": encode(data)})
    return {"correct": correct, "calls": calls, "requests": turns,
            "usd_at_list_rates": str(sum(Decimal(t["usd_at_list_rates"]) for t in turns))}


def agent_study(live):
    records = history(60)
    target = next(r for r in records[1:] if not r["subject"].startswith("daily:")
                  and sum(x["subject"] == r["subject"] for x in records) == 1
                  and 2 <= len(changed_files(r["commit"])) <= 4)
    paths = changed_files(target["commit"])
    variants = {v: run_agent(v, records, target, paths) for v in ("original", "minified", "tashan")} if live else {}
    return {"task": "Find the commit by subject and list every changed path", "commit": target["commit"],
            "model": MODEL, "source_commit": SOURCE, "observed_at": datetime.now(timezone.utc).isoformat(),
            "usd_per_million": RATES, "variants": variants}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--agent", action="store_true", help="Run the separate multi-turn tool-use task (up to 15 requests with --live).")
    args = parser.parse_args()
    if args.agent:
        print(json.dumps(agent_study(args.live), indent=2))
        return
    rows = []
    for i, (count, pretty) in enumerate(CASES):
        records = history(count)
        assert len(records) == count
        target = records[count // 2]
        expected = {name: target[name] for name in ("date", "subject")}
        question = (f"Find commit {target['commit']} in the tool result. Return a JSON object "
                    "with its exact date and subject. Copy both values verbatim.")
        original = json.dumps(records, ensure_ascii=False, indent=2 if pretty else None,
                              separators=None if pretty else (",", ":"))
        variants = {"original": original, "tashan": compact(original)}
        if pretty:
            variants["minified"] = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
        row = {"records": count, "original_layout": "indented" if pretty else "minified"}
        for variant in (reversed(variants) if i % 2 else variants):
            row[variant] = (measure(question, variants[variant], expected) if args.live
                            else {"bytes": len(variants[variant].encode())})
        rows.append(row)
    print(json.dumps({"mode": "provider_usage" if args.live else "dry_run",
        "observed_at": datetime.now(timezone.utc).isoformat(), "model": MODEL,
        "usd_per_million": RATES, "source_commit": SOURCE, "cases": rows}, indent=2))


if __name__ == "__main__":
    main()
