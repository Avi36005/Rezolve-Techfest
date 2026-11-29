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

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=24)
    parser.add_argument("--seed", type=int, default=812)
    args = parser.parse_args()
    store, policy = load_store(), load_policy()
    out = root/"outputs"/("live_"+live.PROVIDER+"_"+live.MODEL.replace(":","-").replace("/","-")+".jsonl")
    with out.open("w",encoding="utf-8") as f:
        for sc in make_scenarios(store, policy, args.n, args.seed, live.BUYERS):
            for name, cls in [("baseline", Baseline), ("champion", Seller), ("fixed", lambda s,p: Seller(s,p,"fixed_schedule"))]:
                live.calls.clear()
                buyer = live.BUYERS[sc["buyer"]](sc,store,random.Random(sc["seed"]))
                result = run_negotiation(cls(store,policy),buyer,store,policy,sc["id"])
                r = score_one(result,sc,store,policy)
                f.write(json.dumps(dict(r, strategy=name, calls=live.calls, transcript=result["transcript"]))+"\n")
                f.flush()
