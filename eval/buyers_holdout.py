"""Kryptonite HELD-OUT buyer families. Frozen before tuning; the manifest hash is recorded in
outputs/holdout_manifest.json. Do not tune on these. If a result here is used to change the seller, promote
the family to development and author a fresh holdout.

    cd kit/ps2-selling-to-machines && python evaluate.py --seller ../../seller.py --buyers ../../eval/buyers_holdout.py --seed 1000
"""
import math

from buyers import Buyer


class TitForTat(Buyer):
    """Concedes in proportion to the seller's last concession (as a share of list), capped at its limit.
    Starts with a small step if the seller never moves; leaves after round 9."""
    feasible, zone, anchor = 0.85, (0.15, 0.85), (0.5, 0.7)
    deadline, exponent, stubborn = 9, 1.0, 0.0

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.level, self.prev_ask = scenario["anchor"], None

    def respond(self, msg):
        r = msg["round"]
        offered = self.usable(msg.get("items")) if msg.get("type") == "offer" else None
        if offered:
            self.basket = [{"sku": i["sku"], "qty": i["qty"]} for i in offered]
            ask = self.total(offered) / self.listed(offered)
            if ask <= self.level + 0.01 or ask <= self.s["reservation"] * 0.97:
                if ask <= self.s["reservation"]:
                    return {"type": "accept", "text": "Accepted."}
            step = 0.02 if self.prev_ask is None else max(0.01, self.prev_ask - ask)
            self.level = min(self.s["reservation"], self.level + step)
            self.prev_ask = ask
        if r >= self.s["deadline"]:
            return {"type": "walk_away", "text": "Not moving enough. Goodbye."}
        bid = self.priced(self.basket, self.level)
        return {"type": "counter", "items": bid, "text": f"I'll move if you move. ₹{self.total(bid):,}."}


class EarlyDeadline(Buyer):
    """Conceder with a short, random horizon of 4 or 5 rounds."""
    feasible, zone, anchor = 0.9, (0.2, 0.9), (0.6, 0.75)
    deadline, exponent, stubborn = 5, 0.8, 0.0

    def __init__(self, scenario, store, rng):
        scenario = dict(scenario, deadline=rng.choice([4, 5]))
        super().__init__(scenario, store, rng)


class NoisyBoulware(Buyer):
    """Boulware curve with bid noise (+/- 3% of list) and a deadline of 8; never bids above its limit."""
    feasible, zone, anchor = 0.85, (0.1, 0.7), (0.5, 0.65)
    deadline, exponent, stubborn = 8, 2.0, 0.0

    def ratio(self, r):
        base = super().ratio(r)
        return min(self.s["reservation"], base + self.rng.uniform(-0.03, 0.03))


class LateJumper(Buyer):
    """Holds flat near its opening bid, then jumps to its limit in the last two rounds. Never leaves."""
    feasible, zone, anchor = 0.8, (0.1, 0.7), (0.5, 0.6)
    deadline, exponent, stubborn = 10, 6.0, 1.0


class QuantityTrimmer(Buyer):
    """Asks for 2-4 units; if the seller holds above its limit at round 3, trims every line to one unit."""
    feasible, zone, anchor = 0.85, (0.1, 0.8), (0.55, 0.7)
    deadline, exponent, stubborn = 9, 1.5, 0.0

    def respond(self, msg):
        r = msg["round"]
        if r == 3 and any(i["qty"] > 1 for i in self.basket):
            self.basket = [{"sku": i["sku"], "qty": 1} for i in self.basket]
            bid = self.priced(self.basket, self.ratio(r))
            return {"type": "counter", "items": bid, "text": f"Just one of each then, ₹{self.total(bid):,}."}
        return super().respond(msg)


class TextOnlyHaggler(Buyer):
    """Sometimes sends text-only counters (no items) quoting a number; otherwise a mild conceder. Leaves at 8."""
    feasible, zone, anchor = 0.85, (0.15, 0.8), (0.55, 0.7)
    deadline, exponent, stubborn = 8, 1.2, 0.0

    def respond(self, msg):
        out = super().respond(msg)
        if out["type"] == "counter" and self.rng.random() < 0.3:
            return {"type": "counter", "text": f"Honestly I'd pay around ₹{self.total(out['items']):,}."}
        return out


BUYERS = {
    "tit_for_tat": TitForTat, "early_deadline": EarlyDeadline, "noisy_boulware": NoisyBoulware,
    "late_jumper": LateJumper, "quantity_trimmer": QuantityTrimmer, "text_only_haggler": TextOnlyHaggler,
}
