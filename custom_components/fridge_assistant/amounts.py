"""Amounts with a unit: reading them from text, converting and showing them."""

from __future__ import annotations

import math
import re
from typing import Any

UNITS: tuple[str, ...] = ("g", "kg", "ml", "l", "units")

# What people and shops write, mapped onto (unit, factor).
_ALIASES: dict[str, tuple[str, float]] = {
    "g": ("g", 1), "gr": ("g", 1), "gram": ("g", 1), "grams": ("g", 1),
    "kg": ("kg", 1), "kilo": ("kg", 1), "kilos": ("kg", 1),
    "ml": ("ml", 1), "cl": ("ml", 10), "dl": ("ml", 100),
    "l": ("l", 1), "ltr": ("l", 1), "lt": ("l", 1), "litre": ("l", 1),
    "litres": ("l", 1), "liter": ("l", 1), "liters": ("l", 1),
    "unit": ("units", 1), "units": ("units", 1), "pcs": ("units", 1),
    "pc": ("units", 1), "stuk": ("units", 1), "stuks": ("units", 1),
}
# Size of each unit in its smallest sibling; only siblings convert.
_BASE: dict[str, tuple[str, float]] = {
    "g": ("mass", 1), "kg": ("mass", 1000),
    "ml": ("volume", 1), "l": ("volume", 1000),
    "units": ("count", 1),
}

_NUM = r"(\d+(?:[.,]\d+)?)"
_WORDS = "|".join(sorted(_ALIASES, key=len, reverse=True))
_SIZE_RE = re.compile(rf"(?:(\d+)\s*[x×]\s*)?(?<![\d.,/]){_NUM}\s*({_WORDS})(?![a-z0-9])", re.I)
_PACK_RE = re.compile(r"(?<![\d.,/])(\d+)[\s-]*(?:pack|pk|bags?|zakjes)(?![a-z0-9])", re.I)


def clean_unit(value: Any) -> str | None:
    alias = _ALIASES.get(str(value or "").strip().lower())
    return alias[0] if alias else None


def clean_amount(value: Any) -> float | None:
    """A positive number with at most 3 decimals, or None if unusable."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(number) or not 0 < number <= 1_000_000:
        return None
    return round(number, 3) or None


def parse_amount(text: str | None) -> tuple[float, str] | None:
    """The amount in free text: '500g', 'Milk 2 ltr', '6 x 330ml', 'Eggs (12 pack)'."""
    text = text or ""
    pack = _PACK_RE.search(text)
    sizes = list(_SIZE_RE.finditer(text))
    if sizes:
        times, number, word = sizes[-1].groups()
        unit, factor = _ALIASES[word.lower()]
        amount = clean_amount(number)
        if amount is not None:
            amount *= factor * int(times or 1)
            # "(4 pack) 440ml" is four cans; a weight is that of the whole pack.
            if pack and not times and _BASE[unit][0] == "volume":
                amount *= int(pack.group(1))
            amount = clean_amount(amount)
            if amount is not None:
                return amount, unit
    if pack and (amount := clean_amount(pack.group(1))):
        return amount, "units"
    return None


def product_name(name: str | None) -> str:
    """The name without its size, so 'Thyme 20g' and 'Thyme' are one product."""
    text = (name or "").strip()
    while True:
        for pattern in (rf"\s+{_SIZE_RE.pattern}\s*$", rf"\s*\({_PACK_RE.pattern}\)\s*$"):
            shorter = re.sub(pattern, "", text, flags=re.I)
            if shorter and shorter != text:
                text = shorter
                break
        else:
            return text


def exact_amount(text: Any) -> tuple[float, str] | None:
    """The amount if the text is nothing but one: '20g' yes, '2 tubs of 20g' no."""
    text = str(text or "").strip().rstrip(".")
    if _SIZE_RE.fullmatch(text) or _PACK_RE.fullmatch(text):
        return parse_amount(text)
    return None


def resolve_amount(value: Any, unit: Any, fallback: str) -> tuple[float, str] | None:
    """An amount given as a number plus unit, or as text such as '2 ltr'."""
    amount = clean_amount(value)
    if amount is not None:
        return amount, clean_unit(unit) or fallback
    return parse_amount(value) if isinstance(value, str) else None


def convert(amount: float, unit: str, to: str) -> float | None:
    """Same amount in a sibling unit (kg -> g), None when they don't compare."""
    kind, size = _BASE.get(unit, (None, 1))
    to_kind, to_size = _BASE.get(to, (None, 1))
    if kind is None or kind != to_kind:
        return None
    return round(amount * size / to_size, 3)


_LIQUID = {
    "milk", "buttermilk", "juice", "drink", "soup", "broth", "stock",
    "melk", "karnemelk", "sap", "jus", "soep", "bouillon",
}


def default_unit(category: str | None, name: str = "") -> str:
    """The unit people would normally use for this kind of food."""
    if category == "eggs":
        return "units"
    if category == "drinks" or _LIQUID & set(re.findall(r"[a-z]+", name.lower())):
        return "l"
    if category in ("fruit", "bread_bakery"):
        return "units"
    return "g"


def format_amount(amount: float, unit: str, lang: str = "en") -> str:
    """'500 g', '1.5 kg', '12 units'; parts of a kilo or litre in g and ml."""
    small = {"kg": "g", "l": "ml"}.get(unit)
    if small and amount < 1:
        amount, unit = amount * 1000, small
    number = f"{round(amount, 2):g}" if amount < 100_000 else str(round(amount))
    if lang == "nl":
        number = number.replace(".", ",")
    if unit == "units":
        one = number == "1"
        word = "stuks" if lang == "nl" else ("unit" if one else "units")
        return f"{number} {word}"
    return f"{number} {'L' if unit == 'l' else unit}"
