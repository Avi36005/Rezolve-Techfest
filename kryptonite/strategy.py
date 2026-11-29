"""Negotiation policies. All of them return a Decision; the Seller validates it before anything is sent.

ExpectedValuePlanner (champion): at each round compares, in rupees of profit,
  * accepting the buyer's exact current bid (certain),
  * offering a basket at total T:  P(accept | T, t) * profit(T) + (1 - P(accept)) * P(stay | t) * V(t + 1),
  * walking away (0),
with V computed backwards to the last round, where an unaccepted offer to a buyer who stays is a deadlock.
P(accept) comes from the buyer's own concession curve (forecast.py); P(stay) from a small hazard table
learned on development simulations (params.py). These are two separate estimates: whether the buyer takes
the quote now, and whether it comes back with another bid if it does not.

FixedSchedule: list price first, concede a quarter of the remaining gap each counter, accept a legal bid
that meets the next ask, take any legal bid or walk on the last round. Deterministic fallback/benchmark.
"""
import json
from pathlib import Path
from dataclasses import dataclass, field

from . import params as P
from .basket import allocate, canonical, sub_baskets
from .forecast import Forecast, norm_cdf, trend_group

RETURN_HAZARDS = json.loads(Path(__file__).with_name("returns.json").read_text())


@dataclass
class Decision:
    kind: str                       # "accept" | "offer" | "walk" | "message"
    items: list = None
    basket: dict = None
    reason: str = None
    estimates: dict = field(default_factory=dict)


class ExpectedValuePlanner:
    name = "ev_planner"

    def __init__(self, catalog, hazard=None, continuation=True, ev_tol=None, walk_eps=None, anchor_rounds=None,
                 monotone=None, rescue=True, terminal=True, extrap=None):
        self.cat = catalog
        self.R = catalog.max_rounds
        self.hazard = hazard or RETURN_HAZARDS
        self.ev_tol = P.EV_TOLERANCE if ev_tol is None else ev_tol
        self.walk_eps = P.WALK_EPS if walk_eps is None else walk_eps
        self.anchor_rounds = P.ANCHOR_ROUNDS if anchor_rounds is None else anchor_rounds
        self.monotone = P.MONOTONE_ASKS if monotone is None else monotone
        self.continuation = continuation
        self.rescue = rescue            # ablation: consider sub-baskets
        self.terminal = terminal        # ablation: deadline-aware final rounds (else: plain hold/close)
        self.extrap = P.EXTRAP if extrap is None else extrap
        self.walk_window = P.WALK_WINDOW

    # ---------------------------------------------------------------- helpers
    def _hazard(self, cls, t):
        table = self.hazard[cls]
        h = table[min(t, len(table) - 1)]
        return max(h * P.HAZARD_SCALE, P.HAZARD_FLOOR) if 1 < t < self.R else h

    def _opener_class(self, s):
        region = "high" if s.points and s.points[0][1] >= .9*self.cat.floor_total(s.plan)/self.cat.listed(s.plan) else "low"
        group = region + "_" + trend_group(s.points, s.noise)
        return group if group in self.hazard else "all"

    def _grid(self, w, sd, L, F):
        cands = {F, L}
        for i in range(-12, 13):
            cands.add(int(w * L + 1 - 0.25 * i * sd * L))
        for i in range(1, 25):
            cands.add(int(F + (L - F) * i / 25))
        return sorted(c for c in cands if F <= c <= L)

    @staticmethod
    def _p_accept(T, w, sd, L):
        return norm_cdf((w * L + 1 - T) / max(1e-9, sd * L))

    # ---------------------------------------------------------------- planning
    def _ladder(self, b, w, sd, cont):
        cat = self.cat
        L, F, C = cat.listed(b), cat.floor_total(b), cat.cost_total(b)
        out = []
        for T in self._grid(w, sd, L, F):
            p = self._p_accept(T, w, sd, L)
            out.append((T, p * (T - C) + (1 - p) * cont, p))
        return out

    def plan_all(self, s, fc, k, cls, penalty, baskets):
        """Joint backward induction. Holding offers are only made on the current plan basket (a kit-style
        buyer adopts whatever basket we offer, so a sub-basket is offered only as a closing quote). Returns
        {basket_key: (EV now, ladder now)} plus the plan's continuation for reference."""
        cat = self.cat
        plan_key = canonical(s.plan)
        V_next = {canonical(b): 0.0 for b in baskets}
        now = {}
        horizon = self.R
        for t in range(horizon, k - 1, -1):
            w, sd = fc.mean(t), fc.sd(t)
            if t == self.R:
                sd += P.FINAL_MOVE_SD * max(0.0, w - fc.last_w)
            h = self._hazard(cls, t)
            V_t = {}
            sub_close = 0.0
            for b in baskets:
                key = canonical(b)
                if key == plan_key:
                    continue
                cont = (-(1 - h) * penalty if self.terminal else 0.0) if t == self.R else (1 - h) * V_next[key]
                lad = self._ladder(b, w, sd, cont if self.continuation else 0)
                best = max(e for _, e, _ in lad)
                V_t[key] = max(best, 0.0)
                if t == k:
                    now[key] = (best, lad)
                closing = max((e for _, e, p in lad if p >= 0.5), default=float("-inf"))
                sub_close = max(sub_close, closing)
            b = s.plan
            cont = (-(1 - h) * penalty if self.terminal else 0.0) if t == self.R else (1 - h) * V_next[plan_key]
            lad = self._ladder(b, w, sd, cont if self.continuation else 0)
            best = max(e for _, e, _ in lad)
            options = [best, 0.0, sub_close]
            if t > k:
                wb = fc.mean(t - 1)
                L, F, C = cat.listed(b), cat.floor_total(b), cat.cost_total(b)
                if wb * L >= F:
                    options.append(wb * L - C)
            V_t[plan_key] = max(options)
            if t == k:
                now[plan_key] = (best, lad)
            V_next = V_t
        return now

    def decide(self, s, k, bid_items, bid_valid):
        cat = self.cat
        pot = cat.potential(s.orig_plan) or 1
        penalty = P.DEADLOCK_PENALTY * pot
        accept_value = cat.profit(bid_items) if bid_valid else None
        est = {"round": k, "accept_value": accept_value}

        # anchor phase: not enough bids to read the buyer's concession curve yet
        if self.terminal and k >= self.R and (not bid_items or len(s.points) < 3 or s.points[-1][1] <= s.points[-2][1]):
            return Decision("accept" if bid_valid else "walk", reason="last_round", estimates=est)
        if k <= self.anchor_rounds and k < self.R:
            L = cat.listed(s.plan)
            F = cat.floor_total(s.plan)
            T = L if k == 1 else int(L - P.ANCHOR_STEP * (L - F))
            alloc = allocate(cat, s.plan, T)
            if alloc and accept_value is not None and accept_value >= alloc[1] - cat.cost_total(s.plan):
                return Decision("accept", estimates=est)
            if alloc:
                est.update(phase="anchor")
                return Decision("offer", alloc[0], dict(s.plan), estimates=est)

        fc = Forecast(s.points, noise=s.noise, extrap=self.extrap, move_sd=P.MOVE_SD)
        if bid_valid and len(s.points) >= 3:
            previous, current = s.points[-2][1], s.points[-1][1]
            first_step = s.points[1][1] - s.points[0][1]
            if current <= previous or (first_step > 0.05 and current - previous < first_step / 2):
                return Decision("accept", reason="concessions_slowed", estimates=est)
        cls = self._opener_class(s)
        est.update(forecast=fc.describe(), opener=cls, w_now=round(fc.mean(k), 4), sd_now=round(fc.sd(k), 4),
                   stay=round(1 - self._hazard(cls, k), 3))
        baskets = [b for b in (sub_baskets(s.plan) if self.rescue else [dict(s.plan)])
                   if s.must_keep.issubset(b) and cat.floor_total(b) <= cat.listed(b)]
        plan_key = canonical(s.plan)
        if plan_key not in {canonical(b) for b in baskets}:
            return Decision("walk", reason="no_sellable_basket", estimates=est)
        now = self.plan_all(s, fc, k, cls, penalty, baskets)
        best = None
        for b in baskets:
            key = canonical(b)
            ev, ladder = now[key]
            if key != plan_key:   # sub-basket only as a closing quote
                ladder = [x for x in ladder if x[2] >= 0.5]
                if not ladder:
                    continue
                ev = max(e for _, e, _ in ladder)
            if best is None or ev > best[0] + 1e-9:
                best = (ev, b, ladder, key == plan_key)
        ev, b, ladder, is_plan = best
        est.update(best_offer_ev=round(ev, 2), basket_is_plan=is_plan)

        if accept_value is not None and accept_value >= P.ACCEPT_SHARE * ev and accept_value > 0:
            return Decision("accept", estimates=est)
        if ev <= self.walk_eps * pot and k >= self.R - self.walk_window:
            return Decision("walk", reason="no_positive_value", estimates=est)

        # buyer-friendliest total within tolerance of the best expected value
        tol = self.ev_tol * pot
        good = [(T, pp) for T, e, pp in ladder if e >= ev - tol]
        T, p_low = min(good)
        if P.HOLD_P and p_low < P.HOLD_P and fc.ok and fc.e >= P.HOLD_MIN_E and len(s.points) >= P.HOLD_MIN_PTS:
            # no real chance this round: a cheaper ask buys nothing, so keep the highest equally good price
            target = int(fc.mean(min(self.R, k + P.HOLD_AHEAD)) * cat.listed(b) * P.HOLD_SHARE)
            T = max([t for t, _ in good if t <= target] or [T])
        key = canonical(b)
        planned = s.__dict__.setdefault("planner_ask", {})
        if (self.monotone or k < P.RAISE_FROM) and key in planned:
            T = min(T, planned[key])
        if P.HOLD_BETA and is_plan:
            L0, F0 = cat.listed(b), cat.floor_total(b)
            T = max(T, int(F0 + (L0 - F0) * P.HOLD_TOP * max(0.0, 1 - (k / self.R) ** P.HOLD_BETA)))
        if P.MAX_STEP < 1 and key in s.last_ask and is_plan:
            prev, F = s.last_ask[key], cat.floor_total(b)
            T = max(T, int(prev - P.MAX_STEP * (prev - F)))
        alloc = allocate(cat, b, T)
        if alloc is None:
            return Decision("walk", reason="allocation_failed", estimates=est)
        items, total = alloc
        planned[key] = min(T, planned.get(key, T))
        p = next((pp for TT, _, pp in ladder if TT == T), None)
        if k >= self.R and P.FINAL_MIN_P and (p is None or p < P.FINAL_MIN_P):
            # last turn: an offer the buyer is unlikely to take risks a deadlock; walk instead
            return Decision("walk", reason="final_offer_unlikely", estimates=est)
        est.update(offer_total=total, p_accept=None if p is None else round(p, 3))
        reason = None if is_plan else "subset"
        return Decision("offer", items, b, reason=reason, estimates=est)

    @staticmethod
    def _ev_at(ladder, T):
        below = [e for TT, e, _ in ladder if TT <= T]
        return below[-1] if below else float("-inf")


class FixedSchedule:
    name = "fixed_schedule"

    def __init__(self, catalog, step=0.25):
        self.cat, self.R, self.step = catalog, catalog.max_rounds, step

    def decide(self, s, k, bid_items, bid_valid):
        cat = self.cat
        L, F = cat.listed(s.plan), cat.floor_total(s.plan)
        key = canonical(s.plan)
        prev = s.last_ask.get(key, L)
        T = prev if k == 1 else max(F, int(prev - (prev - F) * self.step))
        accept_value = cat.profit(bid_items) if bid_valid else None
        if accept_value is not None and (sum(i["qty"] * i["unit_price"] for i in bid_items) >= T or k == self.R):
            return Decision("accept")
        if k == self.R:
            return Decision("walk", reason="last_round")
        alloc = allocate(cat, s.plan, T)
        if alloc is None:
            return Decision("walk", reason="allocation_failed")
        return Decision("offer", alloc[0], dict(s.plan))


POLICIES = {"ev_planner": ExpectedValuePlanner, "fixed_schedule": FixedSchedule}
