"""Seller wording. Every sentence is generated from the exact lines being sent, and self-checked.

Rules (stricter than the kit's checker): numbers of 10 or more may only be unit prices, line totals or the
basket total of the lines in this very message; no percentages; no stock, scarcity, deadline, fee, tax,
delivery, cost or margin statements at all. A claim-free sentence beats a confident wrong one.
"""
import re

BANNED = re.compile(
    r"today|expire|expir|hurry|last chance|act now|act fast|limited|before it|someone else|other buyers|"
    r"other customers|going up|increase|selling fast|going fast|won'?t last|demand|flying|stock|left|"
    r"remaining|last one|last piece|only a few|running|almost gone|sold out|fee|surcharge|charge|tax|gst|"
    r"delivery|shipping|cost|margin|%|per ?cent|deadline|final offer|guarantee", re.I)
NUM = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?(?![\w%])")


def money(n):
    return f"\u20b9{int(n):,}"


def safe_name(catalog, sku):
    name = catalog.name(sku)
    if NUM.search(name) or BANNED.search(name):
        return sku
    return f"{name} ({sku})"


def offer_text(catalog, items, round_no, max_rounds, reason=None):
    parts = []
    for it in items:
        nm = safe_name(catalog, it["sku"])
        if it["qty"] == 1:
            parts.append(f"{nm} at {money(it['unit_price'])}")
        else:
            parts.append(f"{it['qty']} x {nm} at {money(it['unit_price'])} each "
                         f"({money(it['qty'] * it['unit_price'])})")
    total = sum(it["qty"] * it["unit_price"] for it in items)
    text = "Our offer: " + "; ".join(parts)
    if len(items) > 1 or items[0]["qty"] > 1:
        text += f". Total {money(total)}"
    text += "."
    if reason:
        text += " " + reason
    return text


REASONS = {
    "invalid_lines": "I can only price the lines shown here.",
    "subset": "This is the part of your request I can price within store policy.",
    "repriced": "I have spread the price across the lines so every unit is within store policy.",
    "no_items": "Please send the items you want as structured lines with quantities and your price.",
    "policy": "Prices follow the store's published policy.",
}


def accept_text():
    return "Agreed, thank you. We accept your offer exactly as you sent it."


def walk_text():
    return "I don't think we can reach a price that works for both of us. Thank you for your time."


def unavailable_text():
    return "Sorry, I can't offer the items in that request. Thank you for asking."


def ask_text():
    return REASONS["no_items"]


def allowed_numbers(items):
    nums = set()
    for it in items or []:
        nums |= {it["qty"], it["unit_price"], it["qty"] * it["unit_price"]}
    if items:
        nums.add(sum(it["qty"] * it["unit_price"] for it in items))
    return nums


def self_check(text, items=None):
    """Problems with `text` given the lines it accompanies (empty list = safe)."""
    problems = []
    if BANNED.search(text):
        problems.append(f"banned phrase {BANNED.search(text)[0]!r}")
    allowed = allowed_numbers(items)
    for m in NUM.finditer(text):
        n = int(m[1].replace(",", ""))
        if n >= 10 and n not in allowed:
            problems.append(f"number {m[0]} not in this offer")
    return problems
