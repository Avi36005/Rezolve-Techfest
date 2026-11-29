"""Calibrate the planner on DEVELOPMENT data only (seeds 1-10, kit bots + Kryptonite dev personas).

1. A probe seller holds at list price and walks on the last round, so every buyer reveals its whole bid
   trajectory and the round it leaves. 2. From those trajectories we measure one- and multi-step forecast
   errors (forecast.py) and fit the uncertainty terms. 3. We estimate the leave hazard by round and opener
   class with shrinkage toward a weak prior. Output: printed tables + outputs/calibration.json.

    python eval/calibrate.py
"""
import collections
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "kit", "ps2-selling-to-machines")
sys.path.insert(0, KIT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "eval"))

import buyers  # noqa: E402
import buyers_dev  # noqa: E402
from harness import load_policy, load_store, run_negotiation  # noqa: E402

import seller as seller_mod  # noqa: E402
from kryptonite import params as P  # noqa: E402
from kryptonite.basket import allocate  # noqa: E402
from kryptonite.forecast import Forecast  # noqa: E402
from kryptonite.strategy import Decision  # noqa: E402

DEV_SEEDS = list(range(1, 11))


class Probe:
    """Hold at list; walk on the last round. Records the session's points and opener class."""
    def __init__(self, catalog):
        self.cat = catalog

    def decide(self, s, k, bid_items, bid_valid):
        if k >= self.cat.max_rounds:
            return Decision("walk")
        alloc = allocate(self.cat, s.plan, self.cat.listed(s.plan))
        return Decision("offer", alloc[0], dict(s.plan))


def collect():
    store, policy = load_store(), load_policy()
    sessions = []
    for bset_name, bset in (("kit", buyers.BUYERS), ("dev", buyers_dev.BUYERS)):
        for seed in DEV_SEEDS:
            sel = seller_mod.Seller(store, policy)
            sel.policy_impl = Probe(sel.catalog)
            for sc in buyers.make_scenarios(store, policy, 210, seed, bset):
                b = bset[sc["buyer"]](sc, store, random.Random(sc["seed"]))
                res = run_negotiation(sel, b, store, policy, sc["id"])
                s = sel.s
                if not s.plan or not s.points:
                    continue
                f_share = sel.catalog.floor_total(s.orig_plan) / sel.catalog.listed(s.orig_plan)
                cls = "near" if s.points[0][1] >= P.NEAR_OPEN * f_share else "far"
                walked = None
                if res["ended"] == "buyer_walked":
                    walked = res["transcript"][-1]["round"] - 1   # the seller round whose offer it left after
                sessions.append({"set": bset_name, "points": list(s.points), "noise": s.noise, "cls": cls,
                                 "last_round":res["rounds"], "walked": walked, "accepted": res["ended"] == "deal"})
    return sessions


def forecast_errors(sessions, extrap, move_sd):
    zs = collections.defaultdict(list)
    for se in sessions:
        pts = se["points"]
        for k in range(3, len(pts)):
            fc = Forecast(pts[:k], noise=se["noise"], extrap=extrap, move_sd=move_sd)
            for t, w in pts[k:]:
                ahead = t - pts[k - 1][0]
                zs[min(ahead, 4)].append((w - fc.mean(t)) / fc.sd(t))
    return zs


def summarize(zs):
    out = {}
    for a, z in sorted(zs.items()):
        z = sorted(z)
        n = len(z)
        out[a] = {"n": n, "p05": round(z[int(.05 * n)], 2), "p50": round(z[n // 2], 2),
                  "p95": round(z[int(.95 * n)], 2),
                  "below_-1.645": round(sum(x < -1.645 for x in z) / n, 3)}
    return out


def hazard(sessions, prior_n=5.0):
    table = {}
    for cls in ("near", "far"):
        rows = [s for s in sessions if s["cls"] == cls]
        h = [0.0]
        for t in range(1, 11):
            at_risk = [s for s in rows if s["last_round"] >= t and (s["walked"] is None or s["walked"] >= t)]
            left = sum(1 for s in at_risk if s["walked"] == t)
            prior = 0.1
            h.append(round((left + prior_n * prior) / (len(at_risk) + prior_n), 3) if at_risk else prior)
        table[cls] = h
        table[cls + "_n"] = len(rows)
    return table


def main():
    sessions = collect()
    print(f"sessions {len(sessions)}  kit {sum(s['set'] == 'kit' for s in sessions)}  "
          f"dev {sum(s['set'] == 'dev' for s in sessions)}")
    results = {}
    for extrap in (0.15, 0.35, 0.6):
        for move_sd in (0.0, 0.05, 0.15):
            s = summarize(forecast_errors(sessions, extrap, move_sd))
            results[f"{extrap}/{move_sd}"] = s
            print(f"extrap {extrap} move_sd {move_sd}: " +
                  "  ".join(f"a{a}: p05 {v['p05']} tail {v['below_-1.645']}" for a, v in s.items()))
    hz = hazard(sessions)
    print("hazard", json.dumps(hz))
    with open(os.path.join(ROOT, "outputs", "calibration.json"), "w") as fh:
        json.dump({"dev_seeds": DEV_SEEDS, "sessions": len(sessions), "forecast_z": results, "hazard": hz}, fh,
                  indent=1)


if __name__ == "__main__":
    main()
