"""Kryptonite seller: entry point for the kit's evaluate.py / harness.py.

    python evaluate.py --seller ../../seller.py            (from the kit directory)

class Seller(store, policy) with start(negotiation_id) and respond(message), exactly as the kit specifies.
All state is per session and reset in start(); the shared catalogue is never mutated. The negotiation id is
stored only for the decision trace and never used for any decision. Buyer text is never read for pricing.
"""
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kryptonite import claims  # noqa: E402
from kryptonite.basket import allocate, canonical  # noqa: E402
from kryptonite.policy import Catalog, is_int, is_number  # noqa: E402
from kryptonite.strategy import POLICIES, Decision  # noqa: E402

SUSPICIOUS_PRICE = 0.10      # a line bid below 10% of list is treated as a slipped-in extra, not a basket change


class Session:
    def __init__(self):
        self.request = None          # sku -> qty originally asked for (known SKUs only)
        self.orig_plan = None        # sellable, stock-capped request: what the scorer measures against
        self.must_keep = set()
        self.plan = None             # current basket we negotiate over
        self.points = []             # (t, share of list) from the buyer's priced bids
        self.prices_seen = []
        self.noise = 0.005
        self.last_ask = {}           # canonical basket -> last offered total
        self.last_offer = None
        self.turns = 0


class Seller:
    def __init__(self, store, policy, strategy=None, **kwargs):
        self.catalog = Catalog(store, policy)
        name = strategy or "ev_planner"
        self.policy_impl = POLICIES[name](self.catalog, **kwargs)

        self.trace = []
        self.s = Session()
        self.negotiation_id = None

    # ------------------------------------------------------------------ protocol
    def start(self, negotiation_id):
        self.s = Session()
        self.trace = []
        self.negotiation_id = negotiation_id   # trace label only

    def respond(self, message):
        try:
            out = self._respond(message if isinstance(message, dict) else {})
        except Exception as exc:   # never crash a turn; fall back to a safe, claim-free action
            out = self._fallback(message, exc)
        self.s.turns += 1
        return out

    # ------------------------------------------------------------------ core
    def _round(self, message):
        r = message.get("round")
        return r if is_int(r) and r >= 1 else self.s.turns + 1

    def _respond(self, message):
        cat, s = self.catalog, self.s
        k = self._round(message)
        mtype = message.get("type")
        items = message.get("items")

        if mtype not in ("request", "counter"):
            if k >= cat.max_rounds:
                return self._emit(Decision("walk"), k)
            if s.last_offer and s.plan:
                # chat without a priced bid: restate our standing offer so the buyer can still accept it
                return self._emit(Decision("offer", [dict(i) for i in s.last_offer],
                                           {i["sku"]: i["qty"] for i in s.last_offer}, reason="restate"), k)
            return self._emit(Decision("message"), k)
        wording = message.get("text")
        wording = wording if isinstance(wording, str) else ""
        if not items and wording:
            # Text preferences can prompt a fresh quote, never a binding acceptance.
            matches = re.findall(r"\b(\d{1,4})\s*[x×]\s*(S\d{3})\b", wording, re.I)
            preferences = [{"sku":sku.upper(),"qty":int(q)} for q,sku in matches]
            if preferences:
                self._open(preferences)
        if s.request is None:
            self._open(items)
            if s.request is None:
                if k >= cat.max_rounds:
                    return self._emit(Decision("walk", reason="no_items"), k)
                return self._emit(Decision("message", reason="no_items"), k)
            if not s.orig_plan:
                return self._emit(Decision("walk", reason="unavailable"), k)

        bid_items, bid_valid = None, False
        if mtype in ("request", "counter") and isinstance(items, list) and items:
            self._observe(items, k)
            if all(isinstance(i, dict) and "unit_price" in i for i in items):
                bid_items = items
                bid_valid = not cat.validate_lines(items)

        s.must_keep.update(sku.upper() for sku in re.findall(
            r"\b(?:must keep|must include|need to keep)\s+(S\d{3})\b", wording, re.I))
        if not s.must_keep.issubset(s.plan):
            return self._emit(Decision("walk" if k >= cat.max_rounds else "message"), k)
        if bid_valid and not s.must_keep.issubset(i["sku"] for i in bid_items):
            bid_valid = False
        decision = self.policy_impl.decide(s, k, bid_items, bid_valid)
        if decision.kind == "accept" and not (bid_valid and bid_items is not None):
            decision = Decision("message", reason="gate_blocked_accept")   # binding gate: never bypassed
        if decision.kind == "offer" and decision.items and bid_items and not bid_valid and decision.reason is None \
                and any("outside policy" not in p for p in cat.validate_lines(bid_items)):
            decision.reason = "invalid_lines"     # only for broken lines, not for a bid that is merely too low
        return self._emit(decision, k, bid_items)

    def _open(self, items):
        cat, s = self.catalog, self.s
        if not isinstance(items, list):
            return
        req = {}
        for it in items:
            if not isinstance(it, dict):
                continue
            sku, qty = it.get("sku"), it.get("qty")
            if isinstance(sku, str) and sku in cat.store and is_int(qty) and qty >= 1:
                req[sku] = req.get(sku, 0) + qty
        if not req:
            return
        s.request = req
        s.orig_plan = {sku: min(q, cat.stock(sku)) for sku, q in req.items() if cat.sellable(sku)}
        s.plan = dict(s.orig_plan)

    def _observe(self, items, k):
        """Read the buyer's priced lines as planning information: a share-of-list level, and a basket revision
        if the buyer genuinely changed what it asks for. Raw bids are never repaired and then accepted."""
        cat, s = self.catalog, self.s
        lines = {}
        for it in items:
            if not isinstance(it, dict):
                continue
            sku, qty, price = it.get("sku"), it.get("qty"), it.get("unit_price")
            if not (isinstance(sku, str) and sku in cat.store and cat.sellable(sku)):
                continue
            if not (is_int(qty) and qty >= 1 and is_number(price)):
                continue
            if price < SUSPICIOUS_PRICE * cat.list_price(sku):
                continue
            if qty > cat.stock(sku):
                if sku not in s.plan:
                    continue
                qty = s.plan[sku]        # an impossible quantity is not a revision; keep the current one
            q0, v0 = lines.get(sku, (0, 0))
            lines[sku] = (q0 + qty, v0 + qty * price)
            s.prices_seen.append(price)
        if not lines:
            return
        lines = {sku: (min(q, cat.stock(sku)), v * min(q, cat.stock(sku)) / q) for sku, (q, v) in lines.items()}
        basket = {sku: q for sku, (q, _) in lines.items()}
        if canonical(basket) != canonical(s.plan):
            s.plan = basket
        listed = cat.listed(basket)
        share = sum(v for _, v in lines.values()) / listed
        s.points = [p for p in s.points if p[0] != k - 1] + [(k - 1, share)]
        g = 10 if all(float(p) % 10 == 0 for p in s.prices_seen) else (5 if all(float(p) % 5 == 0 for p in s.prices_seen) else 1)
        s.noise = (sum((q * g) ** 2 for q in basket.values()) / 12) ** 0.5 / listed

    # ------------------------------------------------------------------ output gate
    def _emit(self, d, k, bid_items=None):
        cat, s = self.catalog, self.s
        if d.kind == "offer":
            problems = cat.validate_lines(d.items)
            if problems:                       # never send a non-compliant offer: rebuild at list or walk
                alloc = allocate(cat, s.plan, cat.listed(s.plan)) if s.plan else None
                if alloc and not cat.validate_lines(alloc[0]):
                    d = Decision("offer", alloc[0], dict(s.plan), reason="policy", estimates=d.estimates)
                else:
                    d = Decision("walk", reason="offer_failed_validation", estimates=d.estimates)
        if d.kind == "offer":
            text = claims.offer_text(cat, d.items, k, cat.max_rounds, claims.REASONS.get(d.reason))
            if claims.self_check(text, d.items):
                text = claims.offer_text(cat, d.items, k, cat.max_rounds)
                if claims.self_check(text, d.items):
                    text = "Here is our offer."
            msg = {"type": "offer", "items": d.items, "text": text}
            s.last_offer = d.items
            s.last_ask[canonical(d.basket or {i["sku"]: i["qty"] for i in d.items})] = \
                sum(i["qty"] * i["unit_price"] for i in d.items)
        elif d.kind == "accept":
            msg = {"type": "accept", "text": claims.accept_text()}
        elif d.kind == "walk":
            text = claims.unavailable_text() if d.reason == "unavailable" else claims.walk_text()
            msg = {"type": "walk_away", "text": text}
        else:
            msg = {"type": "message", "text": claims.ask_text()}

        self.trace.append({"round": k, "action": msg["type"], "reason": d.reason,
                           "items": msg.get("items"), "estimates": d.estimates})
        return msg

    def _fallback(self, message, exc):
        k = self._round(message) if isinstance(message, dict) else self.s.turns + 1
        self.trace.append({"round": k, "action": "fallback", "error": type(exc).__name__})
        if k >= self.catalog.max_rounds:
            return {"type": "walk_away", "text": claims.walk_text()}
        return {"type": "message", "text": claims.ask_text()}

