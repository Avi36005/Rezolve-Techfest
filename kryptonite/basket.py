"""Turn a basket and a target total into concrete integer-priced lines, and enumerate sub-baskets."""
from itertools import combinations


def allocate(catalog, basket, target_total):
    """Integer unit prices for `basket` (sku -> qty) whose total is as close to `target_total` as
    possible without exceeding it, each line inside [floor, list]. Returns (items, total) or None if
    even the floor exceeds the target. Deterministic: lines sorted by SKU, headroom shared in proportion
    to each line's list-to-floor gap.
    """
    skus = sorted(basket)
    floors = {s: catalog.floor(s) for s in skus}
    lists = {s: catalog.list_price(s) for s in skus}
    floor_total = sum(basket[s] * floors[s] for s in skus)
    list_total = sum(basket[s] * lists[s] for s in skus)
    target = int(min(target_total, list_total))
    if target < floor_total:
        return None
    price = dict(floors)
    room = target - floor_total
    gap_total = sum(basket[s] * (lists[s] - floors[s]) for s in skus)
    if gap_total > 0 and room > 0:
        share = room / gap_total
        for s in skus:
            price[s] = min(lists[s], floors[s] + int((lists[s] - floors[s]) * share))
    # greedy top-up: spend what is left one unit-price step at a time, single-quantity lines first
    total = sum(basket[s] * price[s] for s in skus)
    changed = True
    while changed and total < target:
        changed = False
        for s in sorted(skus, key=lambda k: (basket[k], k)):
            q = basket[s]
            if price[s] < lists[s] and total + q <= target:
                step = min(lists[s] - price[s], (target - total) // q)
                if step > 0:
                    price[s] += step
                    total += step * q
                    changed = True
    items = [{"sku": s, "qty": basket[s], "unit_price": price[s]} for s in skus]
    return items, total


def sub_baskets(basket, max_lines=4):
    """Non-empty subsets of the basket's SKUs (full quantities), largest first. For <= 4 SKUs."""
    skus = sorted(basket)
    if len(skus) > max_lines:
        return [dict(basket)]
    out = []
    for k in range(len(skus), 0, -1):
        for combo in combinations(skus, k):
            out.append({s: basket[s] for s in combo})
    return out


def canonical(basket):
    return tuple(sorted(basket.items()))
