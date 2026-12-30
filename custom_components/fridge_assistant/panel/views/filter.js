/* The filter popup: place, kind and category. Kept off the page so the list
 * starts right under the search box. */

import { esc } from "../lib/format.js";
import { openSurface } from "../lib/surface.js";

export function openFilter(panel) {
  const h = openSurface(panel, `
    <div class="modal-head">
      <div class="m-title"><h2>${panel.t("filterTitle")}</h2></div>
      <button class="icon-btn" id="fl-close" aria-label="${panel.t("closeBtn")}"><ha-icon icon="mdi:close"></ha-icon></button>
    </div>
    <div id="fl-body"></div>
    <div class="modal-actions">
      <button class="btn ghost" id="fl-clear">${panel.t("filterClear")}</button>
      <button class="btn primary" id="fl-show"></button>
    </div>
  `, { prefer: "drawer", onClose: () => { if (panel._refreshFilter === render) panel._refreshFilter = null; } });
  const q = (s) => h.modal.querySelector(s);

  function render() {
    const { items, locations, kinds, categories } = panel._state;
    const group = (title, prop, keys, get, meta) => {
      // A count says what tapping it would give, next to the other filters.
      const rest = panel._filteredItems({ [prop]: "all" });
      // Only the long list of categories is cut down to what is in stock.
      const has = (k) => prop !== "_filterCat" || items.some((i) => get(i) === k) || panel[prop] === k;
      const shown = keys.filter(has);
      if (!shown.length) return "";
      return `<div class="fl-head" id="fl-h${prop}">${title}</div><div class="fl-chips" role="group" aria-labelledby="fl-h${prop}">${shown.map((k) => {
        const on = panel[prop] === k, n = rest.filter((i) => get(i) === k).length, m = meta(k);
        return `<button class="chip ${on ? "active" : n ? "" : "none"}" aria-pressed="${on}" data-prop="${prop}" data-key="${esc(k)}">${m.emoji || ""} ${esc(m.short || m.label || k)} <span class="chip-n">${n}</span></button>`;
      }).join("")}</div>`;
    };
    const active = panel.shadowRoot.activeElement?.dataset || {};
    q("#fl-body").innerHTML =
      group(panel.t("locationLabel"), "_filterLoc", locations, (i) => i.location, (k) => panel._locMeta(k))
      + group(panel.t("filterKindHead"), "_filterKind", Object.keys(kinds || {}), (i) => panel._kindOf(i), (k) => panel._kindMeta(k))
      + group(panel.t("filterCatHead"), "_filterCat", Object.keys(categories || {}), (i) => i.category, (k) => panel._catMeta(k));
    q("#fl-body").querySelectorAll("[data-prop]").forEach((b) => {
      b.addEventListener("click", () => {
        const { prop, key } = b.dataset;
        panel[prop] = panel[prop] === key ? "all" : key;
        panel._filtersChanged();
      });
      if (b.dataset.prop === active.prop && b.dataset.key === active.key) b.focus();
    });
    q("#fl-clear").disabled = !panel._activeFilters().length;
    q("#fl-show").textContent = panel.t("filterShow", panel._filteredItems().length);
  }

  q("#fl-close").addEventListener("click", () => h.close());
  q("#fl-show").addEventListener("click", () => h.close());
  q("#fl-clear").addEventListener("click", () => panel._clearFilters());
  panel._refreshFilter = render;
  render();
}
