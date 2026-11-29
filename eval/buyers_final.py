"""Second blind suite, after the first six-family suite was examined."""
from buyers import Buyer


class TimedProcurement(Buyer):
    deadline, exponent, stubborn=7,1.3,0.0
    def __init__(self,scenario,store,rng):
        super().__init__(dict(scenario,deadline=rng.choice([5,7,9]),exponent=rng.uniform(.6,2)),store,rng)


class AlternatingCounter(Buyer):
    deadline, exponent, stubborn=8,1.0,0.0
    def ratio(self,r):
        return super().ratio(r-r%2)


class FirmBudget(Buyer):
    deadline, exponent, stubborn=6,1.0,0.0
    def ratio(self,r):
        return self.s["reservation"]


class FullOrder(Buyer):
    deadline,exponent,stubborn=9,1.4,0.0
    def usable(self,items):
        offered=super().usable(items)
        if offered and len(offered)==len(self.s["items"]):
            return offered


BUYERS={"timed_procurement":TimedProcurement,"alternating_counter":AlternatingCounter,
        "firm_budget":FirmBudget,"full_order":FullOrder}
