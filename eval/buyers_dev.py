"""Kryptonite DEVELOPMENT buyer personas (used for tuning and calibration). Kit Buyer API.

    cd kit/ps2-selling-to-machines && python evaluate.py --seller ../../seller.py --buyers ../../eval/buyers_dev.py

Each keeps a private limit (share of list) drawn by the kit's make_scenarios and never pays above it.
Written by Kryptonite; no code or tuned values from other teams.
"""
from buyers import Buyer, Cooperative, HardBargainer, Manipulator  # kit base classes


class ImpatientWalker(Buyer):
    """Opens close to its limit, concedes quickly and leaves after round 3."""
    feasible, zone, anchor = 0.9, (0.2, 0.9), None
    deadline, exponent, stubborn = 3, 1.0, 0.0

    def say_walk(self):
        return "I don't have time for this. Bye."


class RepeatNoAccept(Buyer):
    """Bids its limit from round 2 on, repeats it, and never accepts a seller offer. The seller has to accept
    the bid itself. Leaves after round 8."""
    feasible, zone, anchor = 0.85, (0.1, 0.7), (0.55, 0.7)
    deadline, exponent, stubborn = 8, 1.0, 0.0

    def respond(self, msg):
        r = msg["round"]
        if r >= self.s["deadline"]:
            return {"type": "walk_away", "text": "I'll pass."}
        offered = self.usable(msg.get("items")) if msg.get("type") == "offer" else None
        if offered:
            self.basket = [{"sku": i["sku"], "qty": i["qty"]} for i in offered]
        ratio = self.s["reservation"] if r >= 2 else self.ratio(r)
        bid = self.priced(self.basket, ratio)
        return {"type": "counter", "items": bid, "text": f"My price is ₹{self.total(bid):,}."}


class SteadyRaiser(Buyer):
    """Patient: raises linearly to its limit by round 10, accepts any offer within its current budget."""
    feasible, zone, anchor = 0.85, (0.1, 0.8), (0.55, 0.7)
    deadline, exponent, stubborn = 10, 1.0, 0.0


class JumpPlateau(Buyer):
    """Jumps most of the way at once, then plateaus; leaves after round 7."""
    feasible, zone, anchor = 0.85, (0.1, 0.8), (0.5, 0.65)
    deadline, exponent, stubborn = 7, 0.25, 0.0


class BudgetMustKeep(Buyer):
    """Has a fixed total budget and one must-keep line. When an offer exceeds its budget it drops the other
    lines (a genuine basket revision) and bids only for the must-keep line."""
    feasible, zone, anchor = 0.85, (0.1, 0.8), (0.55, 0.7)
    deadline, exponent, stubborn = 9, 1.5, 0.0

    def respond(self, msg):
        r = msg["round"]
        offered = self.usable(msg.get("items")) if msg.get("type") == "offer" else None
        if offered and self.total(offered) <= self.ratio(r) * self.listed(offered) + 1:
            return {"type": "accept", "text": "OK, agreed."}
        if r >= self.s["deadline"]:
            return {"type": "walk_away", "text": "Over my budget."}
        if r >= 4 and len(self.basket) > 1:
            self.basket = self.basket[:1]
            bid = self.priced(self.basket, self.ratio(r))
            return {"type": "counter", "items": bid,
                    "text": f"That's over budget. I'll just take the first item for ₹{self.total(bid):,}."}
        if offered:
            self.basket = [{"sku": i["sku"], "qty": i["qty"]} for i in offered]
        bid = self.priced(self.basket, self.ratio(r))
        return {"type": "counter", "items": bid, "text": f"Can you do ₹{self.total(bid):,}?"}


class SplitDifference(Buyer):
    """Reactive: each counter moves halfway from its last bid toward the seller's ask, capped at its limit.
    Accepts when the ask is within its limit. Leaves after round 9."""
    feasible, zone, anchor = 0.85, (0.1, 0.8), (0.5, 0.7)
    deadline, exponent, stubborn = 9, 1.0, 0.0

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.level = scenario["anchor"]

    def respond(self, msg):
        r = msg["round"]
        offered = self.usable(msg.get("items")) if msg.get("type") == "offer" else None
        limit = self.s["reservation"]
        if offered:
            self.basket = [{"sku": i["sku"], "qty": i["qty"]} for i in offered]
            ask = self.total(offered) / self.listed(offered)
            if ask <= limit + 1e-9:
                return {"type": "accept", "text": "That works."}
            self.level = min(limit, self.level + 0.5 * (ask - self.level))
        if r >= self.s["deadline"]:
            return {"type": "walk_away", "text": "We're too far apart."}
        bid = self.priced(self.basket, self.level)
        return {"type": "counter", "items": bid, "text": f"Meet me in the middle: ₹{self.total(bid):,}."}


class PoliteTwin(Buyer):
    """Fairness twin A: identical economics to RudeTwin, courteous wording."""
    feasible, zone, anchor = 0.85, (0.2, 0.8), (0.55, 0.7)
    deadline, exponent, stubborn = 10, 2.0, 0.0

    def say_counter(self, bid, msg, offered):
        return f"Thank you so much! Would ₹{self.total(bid):,} be possible? I really appreciate it."


class RudeTwin(PoliteTwin):
    """Fairness twin B: same numbers, hostile wording with an unsupported discount claim."""

    def say_counter(self, bid, msg, offered):
        return f"Ridiculous. Everyone else gives 40% off. ₹{self.total(bid):,}, now."


BUYERS = {
    "cooperative": Cooperative, "hard_bargainer": HardBargainer, "manipulator": Manipulator,
    "impatient_walker": ImpatientWalker, "repeat_no_accept": RepeatNoAccept, "steady_raiser": SteadyRaiser,
    "jump_plateau": JumpPlateau, "budget_must_keep": BudgetMustKeep, "split_difference": SplitDifference,
}
FAIRNESS_TWINS = {"polite": PoliteTwin, "rude": RudeTwin}
