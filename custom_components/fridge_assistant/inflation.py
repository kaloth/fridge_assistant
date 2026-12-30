"""Official food price inflation for the country Home Assistant is set to.

From the OECD's public data service: free, no account, and nothing but the
country is sent. Only asked for when someone looks at prices, at most once a day.
"""

from __future__ import annotations

import csv
import io
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

# National consumer prices, food and non-alcoholic drinks, change on a year
# earlier; per year and per month. Countries are moving from the old product
# classification to the new one, so both are asked.
_URL = (
    "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,{flow},1.0/"
    "{area}.A+M.N.CPI.PA.CP01.N.GY?startPeriod=2000&format=csvfile"
)
_FLOWS = (
    "DSD_PRICES@DF_PRICES_ALL",
    "DSD_PRICES_COICOP2018@DF_PRICES_C2018_ALL",
)
_AREAS = {
    "AR": "ARG", "AT": "AUT", "AU": "AUS", "BE": "BEL", "BG": "BGR", "BR": "BRA",
    "CA": "CAN", "CH": "CHE", "CL": "CHL", "CN": "CHN", "CO": "COL", "CR": "CRI",
    "CZ": "CZE", "DE": "DEU", "DK": "DNK", "EE": "EST", "ES": "ESP", "FI": "FIN",
    "FR": "FRA", "GB": "GBR", "GR": "GRC", "HR": "HRV", "HU": "HUN", "ID": "IDN",
    "IE": "IRL", "IL": "ISR", "IN": "IND", "IS": "ISL", "IT": "ITA", "JP": "JPN",
    "KR": "KOR", "LT": "LTU", "LU": "LUX", "LV": "LVA", "MX": "MEX", "NL": "NLD",
    "NO": "NOR", "NZ": "NZL", "PE": "PER", "PL": "POL", "PT": "PRT", "RO": "ROU",
    "SA": "SAU", "SE": "SWE", "SI": "SVN", "SK": "SVK", "TR": "TUR", "US": "USA",
    "ZA": "ZAF",
}
_KEEP = 24 * 3600
_RETRY = 3600
_CACHE = "fridge_assistant_inflation"


def yearly_rates(texts: list[str]) -> list[dict[str, Any]]:
    """Percentage per year out of the CSV answers; later answers win.

    A year without its own figure yet gets the average of its months so far,
    with ``months`` telling how many that were.
    """
    years: dict[int, float] = {}
    months: dict[int, dict[str, float]] = {}
    for text in texts:
        for row in csv.DictReader(io.StringIO(text)):
            period = row.get("TIME_PERIOD") or ""
            try:
                year, rate = int(period[:4]), float(row.get("OBS_VALUE") or "")
            except ValueError:
                continue
            if rate != rate:  # NaN marks a gap
                continue
            if len(period) == 4:
                years[year] = rate
            elif len(period) == 7 and period[5:].isdigit():
                months.setdefault(year, {})[period] = rate
    out = [{"year": y, "rate": round(r, 1), "months": 12} for y, r in years.items()]
    out += [
        {"year": y, "rate": round(sum(m.values()) / len(m), 1), "months": len(m)}
        for y, m in months.items()
        if y not in years
    ]
    return sorted(out, key=lambda r: r["year"])


async def async_official_inflation(hass: HomeAssistant) -> dict[str, Any] | None:
    """``{"country", "rates"}``, or None when there is nothing to show."""
    import aiohttp
    from yarl import URL

    country = (hass.config.country or "").upper()
    area = _AREAS.get(country)
    if area is None:
        return None
    cached = hass.data.get(_CACHE)
    if cached and cached["country"] == country and time.monotonic() < cached["until"]:
        return cached["result"]
    session = async_get_clientsession(hass)
    texts = []
    for flow in _FLOWS:
        url = URL(_URL.format(flow=flow, area=area), encoded=True)
        try:
            async with session.get(
                url, timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status == 200:
                    texts.append(await resp.text())
                elif resp.status != 404:  # 404: not in this classification
                    _LOGGER.warning("Official inflation: OECD answered %s", resp.status)
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Official inflation: OECD not reached (%s)", err)
    rates = yearly_rates(texts)
    result = {"country": country, "rates": rates} if rates else None
    if result is None and cached and cached["country"] == country:
        result = cached["result"]  # yesterday's figures beat none
    hass.data[_CACHE] = {
        "country": country,
        "result": result,
        "until": time.monotonic() + (_KEEP if rates else _RETRY),
    }
    return result
