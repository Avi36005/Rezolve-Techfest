"""Development diagnostics: run a seller in-process on kit scenarios and compare each session with the
offline perfect-information ceiling. Evaluation only; reads private reservations, never imported by the seller.

    python eval/diagnose.py --seeds 1 2 3 --show 5
"""
import argparse
import collections
import os
import random
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "kit", "ps2-selling-to-machines")
sys.path.insert(0, KIT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "eval"))

import buyers  # noqa: E402
from evaluate import score_one  # noqa: E402
from harness import load_policy, load_store, run_negotiation  # noqa: E402
from oracle import ceiling  # noqa: E402

from kryptonite.policy import Catalog  # noqa: E402
import seller as seller_mod  # noqa: E402


def run_seed(seed, n, make_seller, buyer_classes=None):
    store, policy = load_store(), load_policy()
    cat = Catalog(store, policy)
    bc = buyer_classes or buyers.BUYERS
    rows = []
    s = make_seller(store, policy)
    for sc in buyers.make_scenarios(store, policy, n, seed, bc):
        b = bc[sc["buyer"]](sc, store, random.Random(sc["seed"]))
        res = run_negotiation(s, b, store, policy, sc["id"])
        row = score_one(res, sc, store, policy)
        row["ceiling"] = ceiling(sc, cat)[0]
        row["trace"] = list(getattr(s, "trace", []))
        row["transcript"] = res["transcript"]
        row["scenario"] = sc
        rows.append(row)
    return rows


def report(rows, label=""):
    by = collections.defaultdict(list)
    for r in rows:
        by[r["buyer"]].append(r)
    score = 100 * statistics.mean(r["score"] for r in rows)
    ceil = 100 * statistics.mean(r["ceiling"] for r in rows)
    print(f"{label} score {score:.2f}  ceiling {ceil:.2f}  deadlocks {sum(r['deadlock'] for r in rows)}  "
          f"viol {sum(r['policy_violations'] + r['truth_violations'] for r in rows)}")
    for k, rs in by.items():
        missed = [r for r in rs if not r["deal"] and r["ceiling"] > 0]
        gap = [r["ceiling"] - r["value"] for r in rs if r["deal"]]
        print(f"   {k:15} n {len(rs):4} score {100 * statistics.mean(r['score'] for r in rs):6.2f} "
              f"ceil {100 * statistics.mean(r['ceiling'] for r in rs):6.2f} missed {len(missed):3} "
              f"(lost {100 * sum(r['ceiling'] for r in missed) / len(rs):5.2f}) "
              f"deal-gap {100 * sum(gap) / len(rs):5.2f}  ended {collections.Counter(r['ended'] for r in rs)}")
    return score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--n", type=int, default=210)
    ap.add_argument("--show", type=int, default=0)
    ap.add_argument("--buyer", default=None)
    ap.add_argument("--strategy", default="ev_planner")
    a = ap.parse_args()
    allrows = []
    for seed in a.seeds:
        rows = run_seed(seed, a.n, lambda st, po: seller_mod.Seller(st, po, strategy=a.strategy))
        report(rows, f"seed {seed}")
        allrows += rows
    report(allrows, "ALL")
    worst = sorted((r for r in allrows if not a.buyer or r["buyer"] == a.buyer),
                   key=lambda r: r["value"] - r["ceiling"])[:a.show]
    for r in worst:
        sc = r["scenario"]
        print(f"\n--- {sc['id']} {sc['buyer']} res {sc['reservation']} anchor {sc['anchor']} stubborn {sc['stubborn']} "
              f"value {r['value']:.3f} ceiling {r['ceiling']:.3f} ended {r['ended']}")
        for m, t in zip([m for m in r["transcript"] if m["from"] == "seller"], r["trace"]):
            pass
        ti = iter(r["trace"])
        for m in r["transcript"]:
            tot = sum(i.get("qty", 0) * i.get("unit_price", 0) for i in m.get("items") or [] if isinstance(i, dict)
                      and isinstance(i.get("unit_price"), (int, float)))
            extra = ""
            if m["from"] == "seller":
                t = next(ti, {})
                e = t.get("estimates", {})
                extra = {k: e.get(k) for k in ("w_now", "sd_now", "best_offer_ev", "p_accept", "opener", "accept_value")
                         if k in e}
                extra = f"{extra} {e.get('forecast', '')}"
            print(f"  [{m['round']:>2}] {m['from']:6} {m['type']:9} {tot:>8} {extra}")


if __name__ == "__main__":
    main()
