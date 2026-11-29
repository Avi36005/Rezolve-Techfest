"""Third blind suite (frozen 2026-11-29, before any seller run against it). Written after buyers_final.py
was examined and promoted to development. Do not tune on these families or seeds; the hash is in
outputs/holdout_manifest.json.
"""
from buyers import Buyer


class StepwiseRaiser(Buyer):
    """Raises in discrete plateaus every third round; random deadline 6-10."""
    deadline, exponent, stubborn = 9, 1.0, 0.0
    def __init__(self, scenario, store, rng):
        super().__init__(dict(scenario, deadline=rng.randint(6, 10)), store, rng)
    def ratio(self, r):
        return super().ratio(r - r % 3)


class FrontLoaded(Buyer):
    """Big concession up front, then tiny moves; deadline 7."""
    feasible, anchor = 0.85, (0.5, 0.6)
    deadline, exponent, stubborn = 7, 0.35, 0.0


class PatientNoDeadline(Buyer):
    """Slow linear concession, never walks, accepts at its limit."""
    feasible, zone = 0.85, (0.1, 0.6)
    deadline, exponent, stubborn = 12, 1.0, 1.0


class RandomWalkBidder(Buyer):
    """Trend toward the limit with +/-4% jitter that can move backwards; deadline 6-9."""
    deadline, exponent, stubborn = 8, 1.0, 0.0
    def __init__(self, scenario, store, rng):
        super().__init__(dict(scenario, deadline=rng.randint(6, 9)), store, rng)
    def ratio(self, r):
        return min(self.s["reservation"], super().ratio(r) + self.rng.uniform(-0.04, 0.04))


class ImpatientAccepter(Buyer):
    """Accepts anything within 3% above its current willingness; leaves at round 5 or 6."""
    deadline, exponent, stubborn = 6, 1.0, 0.0
    def __init__(self, scenario, store, rng):
        super().__init__(dict(scenario, deadline=rng.choice([5, 6])), store, rng)
    def ratio(self, r):
        return min(self.s["reservation"], super().ratio(r) * 1.03) if r > 1 else super().ratio(r)


BUYERS = {"stepwise_raiser": StepwiseRaiser, "front_loaded": FrontLoaded,
          "patient_no_deadline": PatientNoDeadline, "random_walk": RandomWalkBidder,
          "impatient_accepter": ImpatientAccepter}
