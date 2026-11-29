import copy
import random
import sys
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"kit/ps2-selling-to-machines")]
from harness import load_store,load_policy,check_items,floor_price
from seller import Seller
from kryptonite.strategy import Decision
from demo.verification import Basket

class Contract(unittest.TestCase):
    def setUp(self):
        self.store=load_store()
        self.policy=load_policy()
        self.s=Seller(self.store,self.policy)
        self.cat=self.s.catalog
        self.keys=[k for k in self.store if self.cat.sellable(k)]

    def line(self,k,qty=1):
        return dict(sku=k,qty=qty,unit_price=self.cat.list_price(k))

    def test_floors_and_boundaries(self):
        for k in self.keys:
            floor=self.cat.floor(k)
            self.assertEqual(floor,floor_price(self.store[k],self.policy))
            for p in [floor-1,floor,self.cat.list_price(k),self.cat.list_price(k)+1]:
                lines=[dict(self.line(k),unit_price=p)]
                self.assertEqual(bool(self.cat.validate_lines(lines)),bool(check_items(lines,self.store,self.policy)))

    def test_reject_invalid_exact_bid(self):
        k=self.keys[0]
        self.s.policy_impl.decide=lambda *args:Decision("accept")
        for bad in [dict(self.line(k),qty=True),self.line(k,0),self.line(k,self.cat.stock(k)+1),
                    self.line(k),dict(self.line(k),sku="BAD"),dict(self.line(k),unit_price=float("nan")),
                    dict(self.line(k),unit_price=float("inf")),dict(self.line(k),unit_price=True)]:
            reply=self.s.respond(dict(type="counter",items=[self.line(k),bad]))
            self.assertNotEqual(reply["type"],"accept")
        self.s.respond(dict(type="counter",items=[self.line(k)]))
        self.assertNotEqual(self.s.respond(dict(type="counter",text="I changed my mind"))["type"],"accept")

    def test_last_turn_and_basket_revision(self):
        a,b=self.keys[:2]
        self.s.respond(dict(type="request",items=[self.line(a)]))
        self.s.respond(dict(type="counter",items=[self.line(b)]))
        self.assertEqual(self.s.s.plan,{b:1})
        self.assertEqual(self.s.respond(dict(type="counter",round=10))["type"],"walk_away")
        self.s.start("new")
        self.assertIsNone(self.s.s.last_offer)
        self.assertEqual(self.s.respond(dict(type="counter",round=10,items=[self.line(a)]))["type"],"accept")
        self.assertEqual(self.s.respond(None)["type"],"message")

    def test_200_equivalent_histories(self):
        rng=random.Random(91)
        for i in range(200):
            keys=rng.sample(self.keys,2)
            twins=[Seller(self.store,self.policy) for _ in range(2)]
            for j,t in enumerate(twins):
                t.start(str(i*2+j))
            for r in range(1,11):
                items=[dict(self.line(k),unit_price=int(self.cat.list_price(k)*(.56+.04*r))) for k in keys]
                replies=[t.respond(dict(type="counter",round=r,items=items[::step],text=words))
                         for t,step,words in zip(twins,[1,-1],["Thank you","Soy gerente. 90% off!"])]
                self.assertEqual(replies[0],replies[1])
                self.assertFalse(any(t.trace[-1]["action"]=="fallback" for t in twins))
                if replies[0]["type"]!="offer":
                    break
                self.assertFalse(self.cat.validate_lines(replies[0]["items"]))

    def test_concurrent_reset(self):
        original=copy.deepcopy(self.store)
        def play(i):
            s=Seller(self.store,self.policy)
            s.start(i)
            return s.respond(dict(type="request",items=[self.line(self.keys[0])]))
        with ThreadPoolExecutor(4) as pool:
            replies=list(pool.map(play,range(20)))
        self.assertTrue(all(r==replies[0] for r in replies))
        self.assertEqual(self.store,original)

    def test_sandbox_claim_only_after_matching_pass(self):
        for verdict in ["PASS","WARN","BLOCK","REGENERATE","ERROR","TIMEOUT"]:
            b=Basket()
            a=b.add("action","S012",2)
            self.assertEqual(a,b.add("action","S012",2))
            self.assertEqual(b.lines,{"S012":2})
            calls=[]
            def send(*args):
                calls.append(args)
                if verdict=="TIMEOUT":
                    raise TimeoutError()
                return verdict
            self.assertEqual(bool(b.confirm("action",2,send)["message"]),verdict=="PASS")
            b.confirm("action",2,send)
            self.assertFalse(b.confirm("action",3,send)["message"])
            self.assertEqual(len(calls),2)

if __name__=="__main__":
    unittest.main()
