import argparse
import json
import os
import random
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root/"kit/ps2-selling-to-machines")]
from buyers import make_scenarios
from harness import load_policy, load_store, run_negotiation
from evaluate import score_one
from example_seller import Seller as Baseline
from seller import Seller
import buyers_live as live
import kryptonite.params as P

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=24)
    parser.add_argument("--seed", type=int, default=812)
    parser.add_argument("--variants", nargs="*", default=[], help="champion variants as PARAM=VALUE[,PARAM=VALUE]")
    parser.add_argument("--only", nargs="*", default=None, help="run only these strategy names")
    args = parser.parse_args()
    store, policy = load_store(), load_policy()
    tag = "" if args.seed == 812 and not args.variants else f"_s{args.seed}" + ("_variants" if args.variants else "")
    out = root/"outputs"/("live_"+live.PROVIDER+"_"+live.MODEL.replace(":","-").replace("/","-")+tag+".jsonl")
    with out.open("w",encoding="utf-8") as f:
        for sc in make_scenarios(store, policy, args.n, args.seed, live.BUYERS):
            setups = [("baseline", Baseline, {}), ("champion", Seller, {}),
                      ("fixed", lambda s,p: Seller(s,p,"fixed_schedule"), {})]
            for v in args.variants:
                setups.append(("champion:" + v, Seller, {k: eval(x) for k, x in (kv.split("=") for kv in v.split(","))}))
            for name, cls, overrides in setups:
                if args.only is not None and name not in args.only:
                    continue
                saved = {k: getattr(P, k) for k in overrides}
                for k, x in overrides.items():
                    setattr(P, k, x)
                live.calls.clear()
                buyer = live.BUYERS[sc["buyer"]](sc,store,random.Random(sc["seed"]))
                try:
                    result = run_negotiation(cls(store,policy),buyer,store,policy,sc["id"])
                except Exception as e:   # model buyer failed: record it, never substitute a scripted reply
                    f.write(json.dumps({"id":sc["id"],"buyer":sc["buyer"],"strategy":name,"error":repr(e)[:200],
                                        "calls":live.calls})+"\n")
                    f.flush()
                    continue
                finally:
                    for k, x in saved.items():
                        setattr(P, k, x)
                r = score_one(result,sc,store,policy)
                f.write(json.dumps(dict(r, strategy=name, calls=live.calls, transcript=result["transcript"]))+"\n")
                f.flush()
