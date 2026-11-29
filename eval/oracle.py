"""Offline perfect-information ceiling for a kit scenario set (evaluation only; never imported by the seller).

For each scenario it reads the buyer's private reservation (available offline from make_scenarios) and asks:
what is the most profit any compliant offer could earn if the buyer accepts any total <= reservation x listed + 1
for the offered lines? Sub-baskets are allowed (the kit bots accept subsets). Timing risk is ignored, so this is
an upper bound for these bots, not an achievable target.

    python eval/oracle.py --seed 0 --n 210
"""
import argparse
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "kit", "ps2-selling-to-machines")
sys.path.insert(0, KIT)
sys.path.insert(0, ROOT)

import buyers  # noqa: E402
from harness import load_policy, load_store  # noqa: E402

from kryptonite.basket import allocate, sub_baskets  # noqa: E402
from kryptonite.policy import Catalog  # noqa: E402


def ceiling(scenario, cat):
    sell = {i["sku"]: min(i["qty"], cat.stock(i["sku"])) for i in scenario["items"] if cat.stock(i["sku"]) > 0}
    potential = sum(q * (cat.list_price(s) - cat.cost(s)) for s, q in sell.items())
    if potential <= 0:
        return 0.0, None
    best, best_b = 0.0, None
    for b in sub_baskets(sell):
        L = cat.listed(b)
        alloc = allocate(cat, b, int(scenario["reservation"] * L + 1))
        if alloc:
            prof = alloc[1] - cat.cost_total(b)
            if prof > best:
                best, best_b = prof, b
    return best / potential, best_b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--n", type=int, default=210)
    a = ap.parse_args()
    store, policy = load_store(), load_policy()
    cat = Catalog(store, policy)
    sc = buyers.make_scenarios(store, policy, a.n, a.seed)
    vals = [ceiling(s, cat)[0] for s in sc]
    by = {}
    for s, v in zip(sc, vals):
        by.setdefault(s["buyer"], []).append(v)
    print(f"seed {a.seed} n {a.n} ceiling {100 * statistics.mean(vals):.2f}  " +
          "  ".join(f"{k} {100 * statistics.mean(v):.1f}" for k, v in by.items()))


if __name__ == "__main__":
    main()
