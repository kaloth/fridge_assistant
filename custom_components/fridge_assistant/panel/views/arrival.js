/* Life on arrival: how many days products still had when they came in.
 * Drawer on desktop. */

import { esc, fmtDate } from "../lib/format.js";
import { openSurface } from "../lib/surface.js";

export function openArrival(panel) {
  let all = null, longest = false, openRow = null;
  const h = openSurface(panel, `
    <div class="modal-head">
      <div class="m-title"><h3>${panel.t("arrivalTitle")}</h3></div>
      <button class="icon-btn" id="ar-close" aria-label="${panel.t("closeBtn")}"><ha-icon icon="mdi:close"></ha-icon></button>
    </div>
    <p class="st-none">${panel.t("arrivalNote")}</p>
    <div id="ar-tools" class="hidden">
      <div class="search big"><ha-icon icon="mdi:magnify" style="--mdc-icon-size:18px;color:var(--fa-muted)"></ha-icon><input id="ar-search" placeholder="${panel.t("searchPlaceholder")}" autocomplete="off"></div>
      <div class="seg" id="ar-sort">${["shortest", "longest"].map((k) =>
        `<button type="button" data-sort="${k}" class="${k === "shortest" ? "on" : ""}">${panel.t("arrivalSort", k)}</button>`).join("")}</div>
    </div>
    <div id="ar-list"><div class="loading">${panel.t("loading")}</div></div>
  `, { prefer: "drawer", wide: true });
  const q = (s) => h.modal.querySelector(s);
  const lang = panel._lang();
  // 6.5 days, 14 days, 5 months, 1.5 years: as exact as is useful.
  const UNITS = [[90, "day", 1, 0], [730, "month", 30.44, 0], [Infinity, "year", 365.25, 1]];
  const span = (days, to = null) => {
    const [, unit, size, digits] = UNITS.find(([max]) => (to ?? days) < max);
    const fmt = new Intl.NumberFormat(lang, {
      style: "unit", unit, unitDisplay: "long", maximumFractionDigits: days < 14 && unit === "day" ? 1 : digits,
    });
    return to === null ? fmt.format(days / size) : fmt.formatRange(days / size, to / size);
  };
  const when = (iso) => `${fmtDate(iso, lang)} ${iso.slice(0, 4)}`;

  function row(r) {
    const on = r.name === openRow;
    const type = r.date_type ? panel.t("arrivalType", r.date_type) : "";
    const sub = [
      r.deliveries > 1 ? panel.t("arrivalTimes", r.deliveries) : when(r.points[0].date),
      r.shortest === r.longest ? "" : span(r.shortest, r.longest),
      type,
    ].filter(Boolean).join(" · ");
    return `<div class="pr-item">
      <button class="pr-row" data-name="${esc(r.name)}" aria-expanded="${on}">
        <span class="st-name">${esc(r.name)}<small>${esc(sub)}</small></span><b>${esc(span(r.average_days))}</b>
      </button>${on ? `<div class="pr-detail">${r.points.map((p) =>
        `<div class="d-row"><span class="st-name">${esc(when(p.date))}${p.packs > 1 ? ` (${panel.t("statsPacks", p.packs)})` : ""}<small>${esc(panel.t("arrivalPack", when(p.pack_date)))}</small></span><b>${esc(span(p.days))}</b></div>`).join("")}</div>` : ""}
    </div>`;
  }

  function render() {
    const needle = q("#ar-search").value.trim().toLowerCase();
    const found = all.filter((r) => r.name.toLowerCase().includes(needle));
    if (longest) found.reverse();
    const repeated = found.filter((r) => r.deliveries > 1), once = found.filter((r) => r.deliveries === 1);
    const section = (key, rows) => (rows.length ? `<h4 class="st-h">${panel.t(key)}</h4>${rows.map(row).join("")}` : "");
    q("#ar-list").innerHTML = !all.length ? `<p class="st-none">${panel.t("arrivalEmpty")}</p>`
      : section("arrivalRepeated", repeated) + section("arrivalOnce", once) || `<p class="st-none">${panel.t("nothingFound")}</p>`;
    q("#ar-list").querySelectorAll("[data-name]").forEach((b) => b.addEventListener("click", () => {
      openRow = openRow === b.dataset.name ? null : b.dataset.name;
      const name = b.dataset.name;
      render();
      [...q("#ar-list").querySelectorAll("[data-name]")].find((x) => x.dataset.name === name)?.focus({ preventScroll: true });
    }));
  }

  q("#ar-close").addEventListener("click", h.close);
  q("#ar-search").addEventListener("input", render);
  q("#ar-sort").querySelectorAll("[data-sort]").forEach((b) => b.addEventListener("click", () => {
    longest = b.dataset.sort === "longest";
    q("#ar-sort").querySelectorAll("[data-sort]").forEach((x) => x.classList.toggle("on", x === b));
    render();
  }));
  panel._call("arrival").then((rows) => {
    if (!q("#ar-list")) return; // closed meanwhile
    all = rows;
    q("#ar-tools").classList.toggle("hidden", !all.length);
    render();
  }).catch(() => {
    if (q("#ar-list")) q("#ar-list").innerHTML = `<p class="st-none">${panel.t("statsLoadFailed")}</p>`;
  });
}
