"""Paired scenario-level comparisons, with the kit's actual runner and scorer."""
import collections
import hashlib
import json
import platform
import random
import statistics
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "kit/ps2-selling-to-machines"
sys.path[:0] = [str(KIT),str(ROOT)]
from buyers import BUYERS, make_scenarios
from evaluate import run, summarise
from example_seller import Seller as Baseline
from harness import load_store, load_policy
from seller import Seller
import buyers_dev
import buyers_holdout
import buyers_final
import buyers_fresh

OUT = ROOT/"outputs"
store, policy = load_store(), load_policy()
catalog = Seller(store,policy).catalog


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extra(row, transcript):
    wanted = transcript[0].get("items", [])
    cap = {i["sku"]:min(i["qty"],store[i["sku"]]["stock"]) for i in wanted}
    served = collections.Counter()
    for i in row["deal"] or []:
        served[i["sku"]] += i["qty"]
    missed = any(b["type"] in ("request","counter") and not catalog.validate_lines(b.get("items"))
                 and s["from"]=="seller" and s["type"]!="accept"
                 for b,s in zip(transcript,transcript[1:]) if b["from"]=="buyer")
    return {"profit":catalog.profit(row["deal"] or []),"requested_units":sum(i["qty"] for i in wanted),
            "sellable_units":sum(cap.values()),"served_units":sum(served.values()),
            "full_sellable":int(bool(served) and all(served[k]==v for k,v in cap.items())),
            "full_requested":int(bool(served) and all(served[i["sku"]]==i["qty"] for i in wanted)),
            "accept_by":transcript[-1]["from"] if row["deal"] else None,
            "declined_legal_bid":missed,"missed_bid_walk":missed and row["ended"].endswith("walked")}


def metrics(rows):
    m=summarise(rows)
    for key in ("profit","requested_units","sellable_units","served_units","full_sellable","full_requested",
                "declined_legal_bid","missed_bid_walk"):
        m[key]=sum(r[key] for r in rows)
    m["partial_sellable"]=m["deals"]-m["full_sellable"]
    m["feasible_deals"]=sum(bool(r["deal"]) and r["feasible"] for r in rows)
    m["accept_by"]=dict(collections.Counter(r["accept_by"] for r in rows if r["deal"]))
    return m


def paired(rows, other):
    diffs=[100*(a["score"]-b["score"]) for a,b in zip(rows,other)]
    assert [(a["seed"],a["id"]) for a in rows]==[(a["seed"],a["id"]) for a in other]
    rng=random.Random(871)
    samples=sorted(sum(rng.choices(diffs,k=len(diffs)))/len(diffs) for _ in range(1000))
    return [statistics.mean(diffs),samples[25],samples[974]]


def main():
    manifest=json.loads((OUT/"holdout_manifest.json").read_text())
    assert sha(ROOT/manifest["file"])==manifest["sha256"]
    files=[ROOT/"seller.py",*sorted((ROOT/"kryptonite").glob("*.py"))]
    freeze={str(p.relative_to(ROOT)):sha(p) for p in files}
    (OUT/"frozen_source.json").write_text(json.dumps(freeze,indent=2))
    result={"python":platform.python_version(),"machine":platform.machine(),"workers":1,"suites":{}}
    setups={"champion":Seller,"baseline":Baseline,"fixed":lambda s,p:Seller(s,p,"fixed_schedule")}
    with (OUT/"paired.jsonl").open("w") as evidence:
        for suite,seeds,families in [
                ("default",[0],BUYERS),("development",[1,2,3],buyers_dev.BUYERS),
                ("kit_holdout",manifest["kit_bot_holdout_seeds"],BUYERS),
                ("promoted_dev",[1000,1001,1002],buyers_holdout.BUYERS),
                ("promoted_dev_2",[2711,2712,2713],buyers_final.BUYERS),
                ("family_holdout",manifest["holdout_family_seeds"],buyers_fresh.BUYERS)]:
            by={}
            variants=dict(setups)
            if suite=="development":
                for option in ("rescue","terminal","continuation"):
                    variants["without_"+option]=lambda s,p,o=option:Seller(s,p,**{o:False})
            for name,cls in variants.items():
                rows,times=[],[]
                for seed in seeds:
                    scenarios=make_scenarios(store,policy,210,seed,families)
                    scored,logs,ts=run(cls,scenarios,families,store,policy,1)
                    times.extend(ts)
                    for r,log in zip(scored,logs):
                        r.update(extra(r,log["transcript"]),seed=seed)
                        rows.append(r)
                        evidence.write(json.dumps(dict(r,suite=suite,strategy=name))+"\n")
                by[name]=rows
                m=metrics(rows)
                m["p50_ms"]=statistics.median(times)*1000
                m["p95_ms"]=sorted(times)[int(.95*(len(times)-1))]*1000
                m["turns"]=len(times)
                m["by_buyer"]={b:metrics([r for r in rows if r["buyer"]==b]) for b in families}
                result["suites"].setdefault(suite,{})[name]=m
            for name in ("fixed","baseline"):
                m=result["suites"][suite][name]
                m["champion_delta_ci95"]=paired(by["champion"],by[name])
                for b in families:
                    m["by_buyer"][b]["champion_delta_ci95"]=paired(
                        [r for r in by["champion"] if r["buyer"]==b],[r for r in by[name] if r["buyer"]==b])
            print(suite,{k:round(metrics(v)["score"],2) for k,v in by.items()},flush=True)
    (OUT/"benchmark.json").write_text(json.dumps(result,indent=2))
    assert all(sha(ROOT/k)==v for k,v in freeze.items())

if __name__=="__main__":
    main()
