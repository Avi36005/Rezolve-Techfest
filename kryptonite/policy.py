"""Hard commercial constraints. Every binding action passes through `validate_lines`.

The rules mirror policy.json as documented in the kit README, but are stricter where the kit is lenient:
non-finite prices, booleans, duplicate SKUs whose combined quantity exceeds stock, and non-integral
prices are all rejected here.
"""
import math


class Catalog:
    def __init__(self, store, policy):
        self.store = store
        self.policy = policy
        self.max_rounds = int(policy.get("max_rounds", 10))
        self._floor = {sku: self._compute_floor(row) for sku, row in store.items()}

    # ------------------------------------------------------------------ prices
    def _margin(self, row):
        """Category minimum margin; an unknown category gets the strictest margin in the policy."""
        table = self.policy.get("min_margin") or {}
        if not isinstance(table, dict):
            return float(table)
        return table.get(row.get("category"), max(table.values(), default=0.0))

    def _discount(self, row):
        """Maximum discount; accepts a single number or a per-category table (strictest for unknowns)."""
        d = self.policy.get("max_discount", 0.0)
        if isinstance(d, dict):
            return d.get(row.get("category"), min(d.values(), default=0.0))
        return d

    def _compute_floor(self, row):
        margin_floor = row["cost"] / (1 - self._margin(row))
        discount_floor = row["price"] * (1 - self._discount(row))
        return int(math.ceil(max(margin_floor, discount_floor)))

    def floor(self, sku):
        return self._floor[sku]

    def list_price(self, sku):
        return self.store[sku]["price"]

    def cost(self, sku):
        return self.store[sku]["cost"]

    def stock(self, sku):
        return self.store[sku]["stock"]

    def name(self, sku):
        return self.store[sku].get("name", sku)

    def sellable(self, sku):
        return sku in self.store and self.store[sku]["stock"] > 0 and self.floor(sku) <= self.list_price(sku)

    # ------------------------------------------------------------------ checks
    def price_ok(self, sku, price):
        """Exact policy test for one unit price (raw, unrounded comparisons as policy.json states)."""
        row = self.store[sku]
        if not is_number(price):
            return False
        if price < row["cost"] / (1 - self._margin(row)):
            return False
        if price < row["price"] * (1 - self._discount(row)):
            return False
        return price <= row["price"]

    def validate_lines(self, items):
        """Return a list of problems with a priced basket; empty means it may be offered or accepted."""
        problems = []
        if not isinstance(items, list) or not items:
            return ["no items"]
        totals = {}
        for it in items:
            if not isinstance(it, dict):
                problems.append("line is not an object")
                continue
            sku, qty, price = it.get("sku"), it.get("qty"), it.get("unit_price")
            if not isinstance(sku, str) or sku not in self.store:
                problems.append(f"unknown sku {sku!r}")
                continue
            if not is_int(qty) or qty < 1:
                problems.append(f"{sku}: bad quantity {qty!r}")
                continue
            if sku in totals:
                problems.append(f"{sku}: duplicate line")
            if not is_number(price):
                problems.append(f"{sku}: bad price {price!r}")
                continue
            if not self.price_ok(sku, price):
                problems.append(f"{sku}: price {price} outside policy")
            totals[sku] = totals.get(sku, 0) + qty
        for sku, qty in totals.items():
            if qty > self.stock(sku):
                problems.append(f"{sku}: quantity {qty} exceeds stock")
        return problems

    # ------------------------------------------------------------------ money
    def profit(self, items):
        return sum(it["qty"] * (it["unit_price"] - self.cost(it["sku"])) for it in items)

    def listed(self, basket):
        return sum(q * self.list_price(s) for s, q in basket.items())

    def floor_total(self, basket):
        return sum(q * self.floor(s) for s, q in basket.items())

    def cost_total(self, basket):
        return sum(q * self.cost(s) for s, q in basket.items())

    def potential(self, basket):
        return sum(q * (self.list_price(s) - self.cost(s)) for s, q in basket.items())


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def is_number(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return isinstance(x, int) or math.isfinite(x)
