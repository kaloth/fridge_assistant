/* Statistics: spend, waste and how long things last. Drawer on desktop. */

import { esc, fmtDate, fmtPrice } from "../lib/format.js";
import { openSurface } from "../lib/surface.js";
import { openPrices } from "./prices.js";
import { openArrival } from "./arrival.js";

const PERIODS = [[30, "stats30"], [90, "stats90"], [null, "statsAll"]];

export function openStats(panel) {
  let days = 30;
  const h = openSurface(panel, `
    <div class="modal-head">
      <div class="m-title"><h3>${panel.t("statsTitle")}</h3></div>
      <button class="icon-btn" id="st-close" aria-label="${panel.t("closeBtn")}"><ha-icon icon="mdi:close"></ha-icon></button>
    </div>
    <button class="pr-link" id="st-prices"><ha-icon icon="mdi:chart-line"></ha-icon><span>${panel.t("pricesTitle")}<small>${panel.t("pricesLinkSub")}</small></span><ha-icon icon="mdi:chevron-right"></ha-icon></button>
    <button class="pr-link" id="st-arrival"><ha-icon icon="mdi:truck-delivery-outline"></ha-icon><span>${panel.t("arrivalTitle")}<small>${panel.t("arrivalLinkSub")}</small></span><ha-icon icon="mdi:chevron-right"></ha-icon></button>
    <div class="seg" id="st-period">${PERIODS.map(([d, key]) =>
      `<button type="button" data-days="${d ?? ""}" class="${d === days ? "on" : ""}">${panel.t(key)}</button>`).join("")}</div>
    <div id="st-body"><div class="loading">${panel.t("loading")}</div></div>
  `, { prefer: "drawer", wide: true });
  const q = (s) => h.modal.querySelector(s);
  q("#st-close").addEventListener("click", h.close);
  q("#st-prices").addEventListener("click", () => openPrices(panel));
  q("#st-arrival").addEventListener("click", () => openArrival(panel));

  const load = async () => {
    const asked = days;
    let html;
    try {
      const s = await panel._call("stats", { days: asked });
      html = render(panel, s);
    } catch (e) {
      html = `<div class="empty small"><p>${panel.t("statsLoadFailed")}</p></div>`;
    }
    // A slower, older reply must not replace the period picked since.
    if (asked === days && q("#st-body")) q("#st-body").innerHTML = html;
  };
  h.modal.querySelectorAll("[data-days]").forEach((b) =>
    b.addEventListener("click", () => {
      days = b.dataset.days ? Number(b.dataset.days) : null;
      h.modal.querySelectorAll("[data-days]").forEach((x) => x.classList.toggle("on", x === b));
      load();
    }));
  load();
}

function render(panel, s) {
  if (!s.packs) return `<div class="empty small"><p>${panel.t("statsEmpty")}</p></div>`;
  const lang = panel._lang();
  const money = (v) => esc(fmtPrice(panel, v));
  const tile = (label, value, sub) =>
    `<div class="st-tile"><span>${label}</span><b>${value}</b><small>${sub}</small></div>`;
  const row = (name, value, sub = "") =>
    `<div class="d-row"><span class="st-name">${name}${sub ? `<small>${sub}</small>` : ""}</span><b>${value}</b></div>`;
  // Where the money went: eaten, binned or still there. The bar can be shorter
  // than full width; rounding must not show a stray penny.
  const split = (r, width = 100) => {
    const parts = [["eaten", r.spent - r.wasted - r.left], ["binned", r.wasted], ["left", r.left]].filter(([, v]) => v >= 0.01);
    return r.spent > 0 && parts.length ? `
      <div class="st-split" style="width:${width.toFixed(1)}%" aria-hidden="true">${parts.map(([k, v]) => `<i class="${k}" style="flex-grow:${v.toFixed(2)}"></i>`).join("")}</div>
      <div class="st-key">${parts.map(([k, v]) => `<span class="${k}">${panel.t("statsPart", k)} <b>${money(v)}</b></span>`).join("")}</div>` : "";
  };
  const top = Math.max(...s.by_category.map((c) => c.spent), 0.01);

  const categories = s.by_category.filter((c) => c.spent > 0).map((c) => {
    const m = panel._catMeta(c.category);
    return `<div class="st-cat">
      <div class="st-cat-top"><span>${m.emoji || ""} ${esc(m.label)}</span><b>${money(c.spent)}</b></div>
      ${split(c, 100 * c.spent / top)}
    </div>`;
  }).join("");

  const section = (title, body) => (body ? `<h4 class="st-h">${title}</h4>${body}` : "");
  const none = (key) => `<p class="st-none">${panel.t(key)}</p>`;
  const orders = s.by_order.map((o) => `<div class="st-order">
      <div class="st-cat-top"><span>${fmtDate(o.date, lang)} <em>${panel.t("statsPacks", o.packs)}</em></span><b>${money(o.spent)}</b></div>${split(o)}
    </div>`).join("");
  const binned = s.most_wasted.map((w) => row(esc(w.name), money(w.wasted))).join("");
  const lasts = s.lasts.map((l) =>
    row(esc(l.name), panel.t("statsAvgDays", l.average_days), panel.t("statsPacks", l.packs))).join("");

  return `
    <div class="st-tiles">
      ${tile(panel.t("statsSpent"), money(s.spent), panel.t("statsPacks", s.packs))}
      ${tile(panel.t("statsWasted"), money(s.wasted), s.wasted_percent == null ? "" : panel.t("statsOfSpend", s.wasted_percent))}
      ${tile(panel.t("statsStock"), money(s.stock_value), panel.t("statsStockSub"))}
    </div>
    ${s.unpriced ? `<p class="st-none">${panel.t("statsUnpriced", s.unpriced)}</p>` : ""}
    ${section(panel.t("statsByCategory"), categories)}
    ${section(panel.t("statsMostWasted"), binned || none("statsNoWaste"))}
    ${section(panel.t("statsByOrder"), orders)}
    ${section(panel.t("statsLasts"), lasts || none("statsLastsNone"))}
  `;
}
