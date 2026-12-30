"""What the same groceries cost over the years.

Compares like with like: one product in about the same pack size, per gram,
millilitre or piece, so a pack that shrinks counts as dearer and a bigger pack
does not count as cheaper. Pure functions; no Home Assistant needed.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Any, Iterable

from .amounts import clean_amount, product_name

_BASE = {"g": ("g", 1), "kg": ("g", 1000), "ml": ("ml", 1), "l": ("ml", 1000)}

# Packs up to this much bigger than the smallest one still count as the same.
_SAME_SIZE = 1.25
# A year needs this many products in common with other years to say anything.
_MIN_PRODUCTS = 8


def clean_purchase(row: dict[str, Any]) -> dict[str, Any] | None:
    """One bought product, checked, or None when it cannot be used."""
    try:
        day = date.fromisoformat(str(row.get("date") or "")[:10]).isoformat()
        price = round(float(row.get("price")), 4)
        quantity = float(row.get("quantity") or 1)
    except (TypeError, ValueError):
        return None
    name = str(row.get("name") or "").strip()[:200]
    if not name or not (0 < price < 100000) or not (0 < quantity < 100000):
        return None
    amount = clean_amount(row.get("amount"))
    unit = str(row.get("unit") or "units").strip().lower()
    if amount is None or unit not in (*_BASE, "units"):
        amount = unit = None
    return {
        "date": day, "name": name, "price": price, "quantity": quantity,
        "amount": amount, "unit": unit,
        "order": str(row.get("order") or "").strip()[:60] or None,
    }


def from_items(items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The purchases behind stocked and finished items."""
    rows = (
        clean_purchase({
            "date": i.get("added_date"), "name": i.get("name"),
            "price": i.get("price"), "amount": i.get("amount"),
            "unit": i.get("unit"), "order": i.get("order_ref"),
        })
        for i in items
    )
    return [r for r in rows if r]


def _series(purchases: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Purchases grouped per product and pack size, each with a unit price."""
    products: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for p in purchases:
        base, factor = _BASE.get(p["unit"], (p["unit"] or "each", 1))
        size = (p["amount"] or 1) * factor
        products[(product_name(p["name"]).casefold(), base)].append(
            {**p, "size": size, "each": p["price"] / size}
        )
    out = []
    for rows in products.values():
        start = None
        for row in sorted(rows, key=lambda r: r["size"]):
            if start is None or row["size"] / start > _SAME_SIZE:
                start = row["size"]
                out.append([])
            out[-1].append(row)
    return out


def _mean(rows: list[dict[str, Any]]) -> float:
    return sum(r["each"] * r["quantity"] for r in rows) / sum(r["quantity"] for r in rows)


def _solve(matrix: list[list[float]], right: list[float]) -> list[float | None]:
    """Gaussian elimination; None for what the data cannot determine."""
    n = len(right)
    rows = [list(matrix[i]) + [right[i]] for i in range(n)]
    pivots: dict[int, int] = {}
    used = 0
    for col in range(n):
        best = max(range(used, n), key=lambda r: abs(rows[r][col]), default=None)
        if best is None or abs(rows[best][col]) < 1e-9:
            continue
        rows[used], rows[best] = rows[best], rows[used]
        head = rows[used]
        for r in range(n):
            if r != used and rows[r][col]:
                f = rows[r][col] / head[col]
                rows[r] = [a - f * b for a, b in zip(rows[r], head)]
        pivots[col] = used
        used += 1
    return [
        rows[pivots[c]][n] / rows[pivots[c]][c] if c in pivots else None
        for c in range(n)
    ]


def price_index(purchases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The price level per year, the first year being 100.

    A time-product-dummy index: every product gets its own level, every year
    one common level, fitted so that together they explain the prices best.
    Products only bought now and then still count, weighted by what was spent
    on them, which a year-to-year comparison would have to throw away.
    """
    seen: list[dict[str, tuple[float, float]]] = []  # year -> (log price, spend)
    for rows in _series(purchases):
        years = defaultdict(list)
        for r in rows:
            years[r["date"][:4]].append(r)
        if len(years) > 1:
            seen.append({
                y: (
                    sum(math.log(r["each"]) * r["price"] * r["quantity"] for r in rs)
                    / sum(r["price"] * r["quantity"] for r in rs),
                    sum(r["price"] * r["quantity"] for r in rs),
                )
                for y, rs in years.items()
            })
    count: dict[str, int] = defaultdict(int)
    for s in seen:
        for y in s:
            count[y] += 1
    years = sorted(y for y, n in count.items() if n >= _MIN_PRODUCTS)
    if len(years) < 2:
        return []
    seen = [kept for s in seen if len(kept := {y: v for y, v in s.items() if y in years}) > 1]
    spent = {y: sum(s[y][1] for s in seen if y in s) for y in years}
    if not all(spent.values()):
        return []
    pos = {y: i - 1 for i, y in enumerate(years)}  # the first year is fixed at 0
    n = len(years) - 1
    matrix = [[0.0] * n for _ in range(n)]
    right = [0.0] * n
    for s in seen:
        w = {y: spend / spent[y] for y, (_, spend) in s.items()}
        total = sum(w.values())
        level = sum(w[y] * s[y][0] for y in s) / total
        for y in s:
            if pos[y] < 0:
                continue
            right[pos[y]] += w[y] * (s[y][0] - level)
            for z in s:
                if pos[z] >= 0:
                    matrix[pos[y]][pos[z]] += (w[y] if y == z else 0.0) - w[y] * w[z] / total
    levels = [0.0, *_solve(matrix, right)]
    return [
        {
            "year": int(y),
            "index": round(100 * math.exp(level), 1),
            "products": sum(1 for s in seen if y in s),
        }
        for y, level in zip(years, levels)
        if level is not None
    ]


def price_history(purchases: list[dict[str, Any]]) -> dict[str, Any]:
    """The index, and every product bought on more than one day.

    A product's prices are all given for the pack size bought last, so they
    can be compared at a glance.
    """
    products = []
    for rows in _series(purchases):
        rows.sort(key=lambda r: r["date"])
        if rows[0]["date"] == rows[-1]["date"]:
            continue
        latest = rows[-1]
        years = defaultdict(list)
        for r in rows:
            years[r["date"][:4]].append(r)
        first_year, last_year = min(years), max(years)
        if first_year == last_year:
            first, last = rows[0]["each"], latest["each"]
        else:
            first, last = _mean(years[first_year]), _mean(years[last_year])
        points: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            points[r["date"]].append(r)
        products.append({
            "name": product_name(latest["name"]),
            "amount": latest["amount"],
            "unit": latest["unit"],
            "times": len(points),
            "first_year": int(first_year),
            "last_year": int(last_year),
            "first_price": round(first * latest["size"], 2),
            "last_price": round(last * latest["size"], 2),
            "change": round(100 * (last / first - 1), 1),
            "points": [
                {
                    "date": day,
                    "price": round(_mean(rs) * latest["size"], 2),
                    "paid": rs[-1]["price"],
                    "amount": rs[-1]["amount"],
                    "unit": rs[-1]["unit"],
                }
                for day, rs in sorted(points.items())
            ],
        })
    products.sort(key=lambda p: (-p["times"], p["name"].casefold()))
    return {
        "index": price_index(purchases),
        "purchases": len(purchases),
        "since": min((p["date"] for p in purchases), default=None),
        "products": products,
    }
