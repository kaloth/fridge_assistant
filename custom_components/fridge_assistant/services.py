"""Services for Fridge Assistant."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import persistent_notification
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .ai import AIEstimateError, async_estimate
from .amounts import UNITS
from .codes import split_portion_code
from .const import (
    ACTION_EATEN,
    CONF_AI_ENABLED,
    CONF_PRINTER_ENABLED,
    DATE_TYPES,
    DOMAIN,
    HISTORY_ACTIONS,
    LEGACY_LOCATIONS,
    LOCATIONS,
    MAX_PORTIONS,
    localized,
    resolve_language,
    shared_text,
)
from .coordinator import FridgeRuntime, get_runtime
from .store import parse_date, wasted_cost
from .inflation import async_official_inflation
from .prices import price_history

_LOGGER = logging.getLogger(__name__)

# Follows resolve_language() — same nl-if-Dutch-else-English rule as everywhere else.
_STRINGS: dict[str, dict[str, str]] = {
    "nl": {
        "ai_disabled": "AI-schattingen staan uit in de instellingen.",
        "printer_disabled": "De printer staat uit in de instellingen van Fridge "
        "Assistant.",
        "printer_unreachable": "De Label Printer add-on is niet bereikbaar. Staat de "
        "add-on aan?",
        "printer_not_connected": "De printer is niet verbonden of staat uit. Zet hem "
        "aan en probeer opnieuw.",
        "print_failed": "Printen mislukte ({reason}).",
        "sticker_title": "🖨️ Sticker printen",
        "sticker_body": "{msg}\n\nSticker voor **{name}** (`{code}`).",
        "order_exists": "Bestelling {order} is al toegevoegd. Zet "
        "allow_existing_order aan om er items aan toe te voegen.",
        "path_not_allowed": "Pad {path} is niet toegestaan; gebruik een pad onder "
        "{allowed} of voeg het toe aan allowlist_external_dirs.",
    },
    "en": {
        "ai_disabled": "AI estimates are turned off in the settings.",
        "printer_disabled": "The printer is turned off in Fridge Assistant's settings.",
        "printer_unreachable": "The Label Printer add-on is unreachable. Is the "
        "add-on running?",
        "printer_not_connected": "The printer is not connected or powered off. Turn "
        "it on and try again.",
        "print_failed": "Print failed ({reason}).",
        "sticker_title": "🖨️ Print sticker",
        "sticker_body": "{msg}\n\nSticker for **{name}** (`{code}`).",
        "order_exists": "Order {order} was already added. Turn on "
        "allow_existing_order to add more items to it.",
        "path_not_allowed": "Path {path} is not allowed; use a path under {allowed} "
        "or add it to allowlist_external_dirs.",
    },
}

# export_label may write anywhere these trees allow — and nowhere else, so a
# service call can't overwrite e.g. /config/configuration.yaml with PNG bytes.
_EXPORT_BASES = (Path("/share/fridge-assistant"), Path("/tmp"))

SERVICE_ADD_ITEM = "add_item"
SERVICE_UPDATE_ITEM = "update_item"
SERVICE_REMOVE_ITEM = "remove_item"
SERVICE_COMPLETE_ITEM = "complete_item"
SERVICE_EAT_PORTION = "eat_portion"
SERVICE_REMOVE_EXPIRED = "remove_expired"
SERVICE_ESTIMATE = "estimate"
SERVICE_ADD_TEMPLATE = "add_template"
SERVICE_PRINT_STICKER = "print_sticker"
SERVICE_EXPORT_LABEL = "export_label"
SERVICE_RUN_CHECK = "run_check"
SERVICE_LIST_ITEMS = "list_items"
SERVICE_GET_HISTORY = "get_history"
SERVICE_ADD_ITEMS = "add_items"
SERVICE_GET_STATS = "get_stats"
SERVICE_USE_AMOUNT = "use_amount"
SERVICE_GET_PRICES = "get_prices"

_ALL_SERVICES = [
    SERVICE_ADD_ITEM,
    SERVICE_UPDATE_ITEM,
    SERVICE_REMOVE_ITEM,
    SERVICE_COMPLETE_ITEM,
    SERVICE_EAT_PORTION,
    SERVICE_REMOVE_EXPIRED,
    SERVICE_ESTIMATE,
    SERVICE_ADD_TEMPLATE,
    SERVICE_PRINT_STICKER,
    SERVICE_EXPORT_LABEL,
    SERVICE_RUN_CHECK,
    SERVICE_LIST_ITEMS,
    SERVICE_GET_HISTORY,
    SERVICE_ADD_ITEMS,
    SERVICE_GET_STATS,
    SERVICE_USE_AMOUNT,
    SERVICE_GET_PRICES,
]

_SAMPLE_ITEM = {
    "code": "MV12",
    "name": "Macaroni met gehakt",
    "contents": "restje van zondag, dubbele portie",
    "location": "freezer",
    "category": "dinner",
    "kind": "dish",
    "added_date": "2026-07-20",
    "expiry_date": "2026-09-20",
    "quantity": "2 bakjes",
}

EXPORT_LABEL_SCHEMA = vol.Schema(
    {
        vol.Optional("item_id"): cv.string,
        vol.Optional("item"): dict,
        vol.Optional("portion"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("path"): cv.string,
        vol.Optional("reload", default=False): cv.boolean,
        vol.Optional("printer"): cv.string,
    }
)

def _iso_date(value: Any) -> str:
    """Validate a YYYY-MM-DD date."""
    day = parse_date(str(value))
    if day is None:
        raise vol.Invalid("expected a date as YYYY-MM-DD")
    return day.isoformat()


def _past_date(value: Any) -> str:
    """Validate an ISO date that is today or earlier."""
    day = parse_date(_iso_date(value))
    if day > dt_util.now().date():
        raise vol.Invalid("date is in the future")
    return day.isoformat()


_ADD_ITEM_FIELDS = {
    vol.Optional("name"): cv.string,
    vol.Optional("contents"): cv.string,
    # Legacy Dutch values stay accepted so old automations keep working;
    # store.build_item canonicalises them to the English ones.
    vol.Optional("location", default=LOCATIONS[0]): vol.In(
        [*LOCATIONS, *LEGACY_LOCATIONS]
    ),
    vol.Optional("category"): cv.string,
    vol.Optional("kind"): cv.string,
    vol.Optional("template_id"): cv.string,
    vol.Optional("added_date"): cv.string,
    vol.Optional("expiry_date"): cv.string,
    vol.Optional("quantity"): cv.string,
    vol.Optional("portions"): vol.All(
        vol.Coerce(int), vol.Range(min=1, max=MAX_PORTIONS)
    ),
    vol.Optional("emoji"): cv.string,
    vol.Optional("icon"): cv.string,
    vol.Optional("photo"): cv.string,
    vol.Optional("notes"): cv.string,
    vol.Optional("barcode"): cv.string,
    vol.Optional("price"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("order_ref"): cv.string,
    vol.Optional("date_type"): vol.In(DATE_TYPES),
    # A number with its unit, or text such as "500g". Left out, it is read
    # from the quantity or name.
    vol.Optional("amount"): vol.Any(vol.Coerce(float), cv.string),
    vol.Optional("unit"): vol.In(UNITS),
    vol.Optional("estimate_expiry", default=True): cv.boolean,
}
ADD_ITEM_SCHEMA = vol.Schema(_ADD_ITEM_FIELDS)

USE_AMOUNT_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Exclusive("id", "item"): cv.string,
            vol.Exclusive("code", "item"): cv.string,
            vol.Exclusive("used", "how"): vol.All(vol.Coerce(float), vol.Range(min=0)),
            vol.Exclusive("left", "how"): vol.All(vol.Coerce(float), vol.Range(min=0)),
            vol.Optional("unit"): vol.In(UNITS),
            vol.Optional("action", default=ACTION_EATEN): vol.In(HISTORY_ACTIONS),
            vol.Optional("finished_date"): _past_date,
        }
    ),
    cv.has_at_least_one_key("id", "code"),
    cv.has_at_least_one_key("used", "left"),
)

# A delivery: rows are checked together, so one bad row adds nothing at all.
ADD_ITEMS_SCHEMA = vol.Schema(
    {
        vol.Required("items"): vol.All(
            cv.ensure_list,
            vol.Length(min=1, max=300),
            [
                {
                    **{
                        k: v
                        for k, v in _ADD_ITEM_FIELDS.items()
                        if k not in ("name", "added_date", "expiry_date")
                    },
                    vol.Required("name"): cv.string,
                    vol.Optional("added_date"): _iso_date,
                    vol.Optional("expiry_date"): _iso_date,
                    vol.Optional("finished_date"): _past_date,
                    # Identical packs; each becomes an item of its own.
                    vol.Optional("count", default=1): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=50)
                    ),
                }
            ],
        ),
        vol.Optional("order_ref"): cv.string,
        vol.Optional("added_date"): _iso_date,
        # Already eaten, such as an old receipt: straight to the history.
        vol.Optional("finished_date"): _past_date,
        vol.Optional("allow_existing_order", default=False): cv.boolean,
    }
)

GET_STATS_SCHEMA = vol.Schema(
    {vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3650))}
)


LIST_ITEMS_SCHEMA = vol.Schema(
    {
        vol.Optional("search"): cv.string,
        vol.Optional("location"): vol.In([*LOCATIONS, *LEGACY_LOCATIONS]),
        vol.Optional("category"): cv.string,
        vol.Optional("expiring_within_days"): vol.Coerce(int),
    }
)

GET_HISTORY_SCHEMA = vol.Schema(
    {
        vol.Optional("limit", default=50): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=200)
        ),
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
    }
)

UPDATE_ITEM_SCHEMA = vol.Schema(
    {vol.Required("id"): cv.string}, extra=vol.ALLOW_EXTRA
)

REMOVE_ITEM_SCHEMA = vol.Schema({vol.Required("id"): cv.string})

COMPLETE_ITEM_SCHEMA = vol.Schema(
    {
        vol.Required("id"): cv.string,
        vol.Required("action"): vol.In(HISTORY_ACTIONS),
        vol.Optional("finished_date"): _past_date,
    }
)

EAT_PORTION_SCHEMA = vol.Schema(
    {
        # Either the internal id or the printed code — a portion sub-code
        # ("AB12-3") picks that specific portion.
        vol.Optional("id"): cv.string,
        vol.Optional("code"): cv.string,
        vol.Optional("portion"): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("action", default=ACTION_EATEN): vol.In(HISTORY_ACTIONS),
        vol.Optional("finished_date"): _past_date,
    }
)

ESTIMATE_SCHEMA = vol.Schema({vol.Required("name"): cv.string})

PRINT_STICKER_SCHEMA = vol.Schema(
    {
        vol.Required("id"): cv.string,
        vol.Optional("printer"): cv.string,
    }
)


def _get_runtime(hass: HomeAssistant) -> FridgeRuntime:
    runtime = get_runtime(hass)
    if runtime is None:
        raise HomeAssistantError(shared_text(hass, "not_configured"))
    return runtime


def async_setup_services(hass: HomeAssistant) -> None:
    """Register all services (idempotent).

    All mutations go through the FridgeRuntime methods, which persist and
    fire the public bus events — the websocket API uses the same ones, so
    the two surfaces cannot drift apart.
    """

    async def handle_add_item(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        # Attribute the item to the HA user behind the service call, if any.
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        item = await runtime.async_add_item(dict(call.data), by=by, by_name=by_name)
        return {"item": item}

    async def handle_update_item(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        data = dict(call.data)
        item_id = data.pop("id")
        item = runtime.store.update_item(item_id, data)
        if item is None:
            raise HomeAssistantError(shared_text(hass, "item_not_found", id=item_id))
        await runtime.async_changed()
        return {"item": item}

    async def handle_remove_item(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        item = await runtime.async_remove_item(call.data["id"])
        if item is None:
            raise HomeAssistantError(shared_text(hass, "item_not_found", id=call.data["id"]))
        return {"item": item}

    async def handle_complete_item(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        event = await runtime.async_complete_item(
            call.data["id"], call.data["action"], by=by, by_name=by_name,
            finished_date=call.data.get("finished_date"),
        )
        if event is None:
            raise HomeAssistantError(shared_text(hass, "item_not_found", id=call.data["id"]))
        return {"event": event}

    async def handle_eat_portion(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        item_id = call.data.get("id")
        portion = call.data.get("portion")
        if not item_id:
            base, code_portion = split_portion_code(call.data.get("code") or "")
            if portion is None:
                portion = code_portion
            item = next(
                (i for i in runtime.store.items.values()
                 if (i.get("code") or "").upper() == base),
                None,
            )
            if item is None:
                raise HomeAssistantError(
                    shared_text(hass, "item_not_found", id=call.data.get("code"))
                )
            item_id = item["id"]
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        result = await runtime.async_consume_portion(
            item_id, portion=portion, action=call.data["action"], by=by, by_name=by_name,
            finished_date=call.data.get("finished_date"),
        )
        if isinstance(result, str):
            if result == "item_not_found":
                raise HomeAssistantError(shared_text(hass, "item_not_found", id=item_id))
            raise HomeAssistantError(shared_text(hass, result, n=portion))
        return result

    async def handle_use_amount(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        data = dict(call.data)
        code = data.pop("code", None)
        item_id = data.pop("id", None)
        if item_id is None:
            base, _portion = split_portion_code(code)
            item_id = next(
                (i["id"] for i in runtime.store.items.values()
                 if (i.get("code") or "").upper() == base),
                None,
            )
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        result = await runtime.async_use_amount(item_id, by=by, by_name=by_name, **data)
        if isinstance(result, str):
            raise HomeAssistantError(shared_text(hass, result, id=item_id or code))
        return result

    async def handle_remove_expired(call: ServiceCall) -> ServiceResponse:
        # Same behaviour as the panel's clean-up mode: completing as "tossed"
        # keeps a history record of what was thrown out and by whom, instead
        # of deleting silently.
        runtime = _get_runtime(hass)
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        removed = await runtime.async_remove_expired(by=by, by_name=by_name)
        return {"removed": removed, "count": len(removed)}

    async def handle_estimate(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        if not runtime.options.get(CONF_AI_ENABLED):
            raise HomeAssistantError(localized(_STRINGS, resolve_language(hass), "ai_disabled"))
        try:
            result = await async_estimate(hass, call.data["name"], runtime.options)
        except AIEstimateError as err:
            raise HomeAssistantError(str(err)) from err
        return {"estimate": result}

    async def handle_add_template(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        tpl = runtime.store.upsert_user_template(dict(call.data))
        await runtime.async_changed()
        return {"template": tpl}

    async def handle_print_sticker(call: ServiceCall) -> ServiceResponse:
        from .printer import async_print_item

        runtime = _get_runtime(hass)
        item = runtime.store.items.get(call.data["id"])
        if item is None:
            raise HomeAssistantError(shared_text(hass, "item_not_found", id=call.data["id"]))
        result = await async_print_item(
            hass, item, runtime.options, printer=call.data.get("printer")
        )
        if not result.get("printed"):
            lang = resolve_language(hass)
            reasons = {
                "printer_disabled": localized(_STRINGS, lang, "printer_disabled"),
                "printer_unreachable": localized(_STRINGS, lang, "printer_unreachable"),
                "printer_not_connected": localized(
                    _STRINGS, lang, "printer_not_connected"
                ),
            }
            msg = reasons.get(
                result.get("reason"),
                localized(_STRINGS, lang, "print_failed", reason=result.get("reason")),
            )
            # The add-on's detail/hint says what to actually do (which queues
            # exist, plug in the printer, …) — losing it made failures vague.
            detail = result.get("detail")
            if detail:
                msg = f"{msg}\n{detail}"
            persistent_notification.async_create(
                hass,
                localized(
                    _STRINGS, lang, "sticker_body",
                    msg=msg, name=item["name"], code=item["code"],
                ),
                title=localized(_STRINGS, lang, "sticker_title"),
                notification_id="fridge_assistant_print",
            )
        return result

    async def handle_export_label(call: ServiceCall) -> ServiceResponse:
        from .printer import async_canvas_for_printer, async_render_png

        runtime = _get_runtime(hass)
        item_id = call.data.get("item_id")
        if call.data.get("item"):
            item = dict(call.data["item"])
        elif item_id:
            item = runtime.store.items.get(item_id)
            if item is None:
                raise HomeAssistantError(shared_text(hass, "item_not_found", id=item_id))
        else:
            item = dict(_SAMPLE_ITEM)
        path = call.data.get("path") or "/share/fridge-assistant/_preview/label.png"
        # Any authenticated user/automation can call this service, so the
        # target must stay inside known-safe trees — otherwise a stray path
        # overwrites arbitrary files (e.g. /config/configuration.yaml).
        resolved = Path(path).resolve()
        allowed = [*_EXPORT_BASES, Path(hass.config.path("www"))]
        if not (
            any(resolved.is_relative_to(base) for base in allowed)
            or hass.config.is_allowed_path(str(resolved))
        ):
            raise HomeAssistantError(
                localized(
                    _STRINGS, resolve_language(hass), "path_not_allowed",
                    path=path, allowed=", ".join(str(b) for b in allowed),
                )
            )
        path = str(resolved)
        # Same canvas rule as the live preview: size for the target printer
        # when one is named or printing is enabled, else the design canvas.
        canvas = None
        if call.data.get("printer") or runtime.options.get(CONF_PRINTER_ENABLED):
            canvas = await async_canvas_for_printer(
                hass, runtime.options, call.data.get("printer")
            )
        png = await async_render_png(
            hass, item,
            portion=call.data.get("portion"),
            reload=call.data.get("reload", False),
            canvas=canvas,
        )

        def _write() -> int:
            target = Path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(png)
            return len(png)

        size = await hass.async_add_executor_job(_write)
        _LOGGER.info("Exported label for %s -> %s (%d bytes)",
                     item.get("code"), path, size)
        return {"path": path, "bytes": size, "code": item.get("code")}

    async def handle_run_check(call: ServiceCall) -> None:
        runtime = _get_runtime(hass)
        await runtime.async_run_expiry_check()

    async def handle_list_items(call: ServiceCall) -> ServiceResponse:
        items = _get_runtime(hass).store.list_items(**call.data)
        return {"items": items, "count": len(items)}

    async def handle_add_items(call: ServiceCall) -> ServiceResponse:
        runtime = _get_runtime(hass)
        shared = {
            k: call.data[k]
            for k in ("order_ref", "added_date", "finished_date")
            if k in call.data
        }
        rows = []
        for row in call.data["items"]:
            data = {**shared, **row}
            rows.extend([data] * data.pop("count"))
        if not call.data["allow_existing_order"]:
            # Sending the same delivery twice (a retry after a timeout, say)
            # must not double the stock.
            for ref in {r["order_ref"] for r in rows if r.get("order_ref")}:
                if runtime.store.has_order(ref):
                    raise HomeAssistantError(
                        localized(
                            _STRINGS, resolve_language(hass), "order_exists", order=ref
                        )
                    )
        by, by_name = await runtime.async_user_attrs(call.context.user_id)
        added = await runtime.async_add_items(rows, by=by, by_name=by_name)
        return {
            "count": len(added),
            "total_price": round(sum(i.get("price") or 0 for i in added), 2),
            "items": [
                {k: i.get(k) for k in ("id", "code", "name", "price", "expiry_date")}
                for i in added
                if i["id"] in runtime.store.items
            ],
        }

    async def handle_get_stats(call: ServiceCall) -> ServiceResponse:
        store = _get_runtime(hass).store
        return {
            **store.stats(call.data.get("days")),
            "life_on_arrival": [
                {k: v for k, v in row.items() if k != "points"}
                for row in store.life_on_arrival()
            ],
        }

    async def handle_get_prices(call: ServiceCall) -> ServiceResponse:
        result = await hass.async_add_executor_job(
            price_history, _get_runtime(hass).store.known_items()
        )
        needle = str(call.data.get("search") or "").casefold()
        products = [p for p in result["products"] if needle in p["name"].casefold()]
        if not needle:
            # Every single price of everything is a lot; ask for a product.
            products = [
                {k: v for k, v in p.items() if k != "points"} for p in products
            ]
        return {
            **result,
            "products": products,
            "official": await async_official_inflation(hass),
        }

    async def handle_get_history(call: ServiceCall) -> ServiceResponse:
        page = _get_runtime(hass).store.history_page(
            call.data["limit"], call.data["offset"]
        )
        events = []
        for event in page["events"]:
            snap = {k: v for k, v in (event.get("item") or {}).items() if k != "photo"}
            events.append(
                {**event, "item": snap, "wasted_cost": wasted_cost(event)}
            )
        return {**page, "events": events}

    hass.services.async_register(
        DOMAIN, SERVICE_ADD_ITEMS, handle_add_items,
        schema=ADD_ITEMS_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_STATS, handle_get_stats,
        schema=GET_STATS_SCHEMA, supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_PRICES, handle_get_prices,
        schema=vol.Schema({vol.Optional("search"): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_ITEMS, handle_list_items,
        schema=LIST_ITEMS_SCHEMA, supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_HISTORY, handle_get_history,
        schema=GET_HISTORY_SCHEMA, supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_ITEM, handle_add_item,
        schema=ADD_ITEM_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UPDATE_ITEM, handle_update_item,
        schema=UPDATE_ITEM_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_ITEM, handle_remove_item,
        schema=REMOVE_ITEM_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_COMPLETE_ITEM, handle_complete_item,
        schema=COMPLETE_ITEM_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EAT_PORTION, handle_eat_portion,
        schema=EAT_PORTION_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_USE_AMOUNT, handle_use_amount,
        schema=USE_AMOUNT_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_EXPIRED, handle_remove_expired,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ESTIMATE, handle_estimate,
        schema=ESTIMATE_SCHEMA, supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_TEMPLATE, handle_add_template,
        schema=vol.Schema({vol.Required("name"): cv.string}, extra=vol.ALLOW_EXTRA),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_PRINT_STICKER, handle_print_sticker,
        schema=PRINT_STICKER_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_LABEL, handle_export_label,
        schema=EXPORT_LABEL_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, SERVICE_RUN_CHECK, handle_run_check)


def async_unload_services(hass: HomeAssistant) -> None:
    for service in _ALL_SERVICES:
        if hass.services.has_service(DOMAIN, service):
            hass.services.async_remove(DOMAIN, service)
