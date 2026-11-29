"""Observed leave rates after a rejected list-price probe; the buyer's type and private limit are excluded."""
import collections
import json
import random
from calibrate import Probe, DEV_SEEDS, ROOT, buyers_dev, seller_mod, load_store, load_policy, run_negotiation
from buyers import make_scenarios
from kryptonite.forecast import trend_group

def fit():
    counts=collections.defaultdict(lambda:[0,0])
    st,po=load_store(),load_policy()
    for seed in DEV_SEEDS:
        for sc in make_scenarios(st,po,315,seed,buyers_dev.BUYERS):
            s=seller_mod.Seller(st,po)
            class Observe(Probe):
                def decide(self,state,k,bid_items,bid_valid):
                    region = "high" if state.points and state.points[0][1] >= .9*self.cat.floor_total(state.plan)/self.cat.listed(state.plan) else "low"
                    groups[k]=region + "_" + trend_group(state.points,state.noise)
                    return super().decide(state,k,bid_items,bid_valid)
            groups={}
            s.policy_impl=Observe(s.catalog)
            b=buyers_dev.BUYERS[sc["buyer"]](sc,st,random.Random(sc["seed"]))
            r=run_negotiation(s,b,st,po,sc["id"])
            transcript=r["transcript"]
            for m,nxt in zip(transcript,transcript[1:]):
                if m["from"]!="seller" or m["type"]!="offer" or nxt["type"]=="accept":
                    continue
                k=m["round"]
                for key in (groups[k],"all"):
                    cell=counts[key,k]
                    cell[0]+=nxt["type"]=="walk_away"
                    cell[1]+=1
    table={}
    for group in sorted({g for g,k in counts}):
        values=[0]
        for t in range(1,11):
            left,total=counts[group,t]
            a,b=counts["all",t]
            prior=(a+0.5)/(b+1)
            values.append(round((left+3*prior)/(total+3),5))
        table[group]=values
    return table

if __name__=="__main__":
    with open(ROOT+"/kryptonite/returns.json","w") as f:
        json.dump(fit(),f,indent=2)
