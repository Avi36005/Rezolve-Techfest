"""Summarise live LLM-buyer runs (outputs/live_*.jsonl) into outputs/live_summary.json and a printed table.

Each scenario is played by every strategy against a fresh model buyer with the same private limits, so the
comparison is paired by scenario. Model replies are conditional on each seller's own offers.
"""
import collections
import json
import random
import statistics
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "outputs"


def ci(diffs):
    if not diffs:
        return None
    rng = random.Random(871)
    s = sorted(statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(1000))
    return [round(statistics.mean(diffs), 2), round(s[25], 2), round(s[974], 2)]


def main():
    summary = {}
    for path in sorted(OUT.glob("live_*.jsonl")):
        allrows = [json.loads(l) for l in path.open() if l.strip()]
        failed = [r for r in allrows if "error" in r]
        rows = [r for r in allrows if "error" not in r]
        if not rows:
            continue
        by = collections.defaultdict(dict)
        for r in rows:
            by[r["id"]][r["strategy"]] = r
        names = sorted({r["strategy"] for r in rows}, key=lambda n: (n != "champion", n))
        done = {k: v for k, v in by.items() if set(names) <= set(v)}
        calls = [c for r in rows for c in r.get("calls", [])]
        rep = {"scenarios": len(done), "model_failures": len(failed), "model_calls": len(calls),
               "invalid_replies": sum(not c["valid"] for c in calls), "retries": sum(c["retry"] > 0 for c in calls),
               "tokens_in": sum(c.get("in") or 0 for c in calls), "tokens_out": sum(c.get("out") or 0 for c in calls),
               "median_call_ms": statistics.median([c["ms"] for c in calls]) if calls else None,
               "models": sorted({c["model"] for c in calls}), "strategies": {}}
        for s in names:
            rs = [v[s] for v in done.values()]
            rep["strategies"][s] = {
                "score": round(100 * statistics.mean(r["score"] for r in rs), 2) if rs else None,
                "deals": sum(bool(r["deal"]) for r in rs), "deadlocks": sum(r["deadlock"] for r in rs),
                "policy": sum(r["policy_violations"] for r in rs), "truth": sum(r["truth_violations"] for r in rs),
                "ended": dict(collections.Counter(r["ended"] for r in rs)),
                "by_persona": {p: round(100 * statistics.mean(r["score"] for r in rs if r["buyer"] == p), 2)
                               for p in sorted({r["buyer"] for r in rs})}}
        for other in names[1:]:
            rep["champion_minus_" + other + "_ci95"] = ci(
                [100 * (v["champion"]["score"] - v[other]["score"]) for v in done.values()])
        summary[path.name] = rep
        print(path.name, json.dumps({k: v for k, v in rep.items() if k != "strategies"}))
        for s, m in rep["strategies"].items():
            print(f"   {s:28} score {m['score']}  deals {m['deals']}  deadlocks {m['deadlocks']}  "
                  f"viol {m['policy']}/{m['truth']}  {m['by_persona']}  {m['ended']}")
    (OUT / "live_summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
