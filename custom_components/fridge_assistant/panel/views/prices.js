/* Prices over time: how much dearer the same groceries became, and the price
 * of every product bought more than once. Drawer on desktop. */

import { esc, fmtAmount, fmtDate, fmtPrice, parseISO } from "../lib/format.js";
import { lineChart } from "../lib/chart.js";
import { parseCsv } from "../lib/csv.js";
import { openSurface } from "../lib/surface.js";

const PAGE = 40;
const SORTS = {
  most: (a, b) => b.times - a.times,
  up: (a, b) => b.change - a.change,
  down: (a, b) => a.change - b.change,
};

export function openPrices(panel) {
  let data = null, sort = "most", shown = PAGE, openRow = null;
  const h = openSurface(panel, `
    <div class="modal-head">
      <div class="m-title"><h3>${panel.t("pricesTitle")}</h3></div>
      <button class="icon-btn" id="pr-close" aria-label="${panel.t("closeBtn")}"><ha-icon icon="mdi:close"></ha-icon></button>
    </div>
    <div id="pr-index"><div class="loading">${panel.t("loading")}</div></div>
    <div id="pr-products" class="hidden">
      <h4 class="st-h">${panel.t("pricesProducts")}</h4>
      <div class="search big"><ha-icon icon="mdi:magnify" style="--mdc-icon-size:18px;color:var(--fa-muted)"></ha-icon><input id="pr-search" placeholder="${panel.t("searchPlaceholder")}" autocomplete="off"></div>
      <div class="seg" id="pr-sort">${Object.keys(SORTS).map((k) =>
        `<button type="button" data-sort="${k}" class="${k === sort ? "on" : ""}">${panel.t("pricesSort", k)}</button>`).join("")}</div>
      <div id="pr-list"></div>
    </div>
    <div class="pr-import">
      <p class="st-none">${panel.t("pricesImportHint")}</p>
      <label class="btn ghost" for="pr-file"><ha-icon icon="mdi:file-upload-outline"></ha-icon> ${panel.t("pricesImportBtn")}</label>
      <input type="file" id="pr-file" accept=".csv,text/csv,text/comma-separated-values,text/plain">
    </div>
  `, { prefer: "drawer", wide: true });
  const q = (s) => h.modal.querySelector(s);
  const lang = panel._lang();
  // Receipts say 2270 ml where people say 2.27 L.
  const sizeText = ({ amount, unit }) =>
    (amount >= 1000 && (unit === "g" || unit === "ml")
      ? fmtAmount(panel, amount / 1000, unit === "g" ? "kg" : "l") : fmtAmount(panel, amount, unit));
  const money = (v) => fmtPrice(panel, v);
  const percent = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toLocaleString(lang, { maximumFractionDigits: Math.abs(v) < 10 ? 1 : 0 })}%`;

  function renderIndex() {
    const idx = data.index, el = q("#pr-index");
    if (idx.length < 2) {
      el.innerHTML = `<p class="st-none">${panel.t(data.products.length ? "pricesIndexTooLittle" : "pricesEmpty")}</p>`;
      return;
    }
    const first = idx[0], last = idx[idx.length - 1], before = idx[idx.length - 2];
    const rise = (from) => 100 * (last.index / from.index - 1);
    el.innerHTML = `
      <div class="st-tiles two">
        <div class="st-tile"><span>${panel.t("pricesSince", before.year)}</span><b>${percent(rise(before))}</b></div>
        <div class="st-tile"><span>${panel.t("pricesSince", first.year)}</span><b>${percent(rise(first))}</b></div>
      </div>
      <h4 class="st-h">${panel.t("pricesIndexHead", money(100).replace(/[.,]00(?=\D*$)/, ""), first.year)}</h4>
      <div id="pr-chart"></div>
      <p class="st-none">${panel.t("pricesIndexNote")}</p>`;
    lineChart(q("#pr-chart"), idx.map((i) => ({
      x: i.year, y: i.index, value: money(i.index), label: panel.t("pricesIndexTip", i.year, i.products),
    })), {
      ticks: idx.map((i) => ({ x: i.year, text: String(i.year) })),
      fmt: (v) => money(v).replace(/[.,]00(?=\D*$)/, ""),
      describe: panel.t("pricesIndexDescribe", first.year, last.year, percent(rise(first))),
    });
  }

  function visible() {
    const needle = q("#pr-search").value.trim().toLowerCase();
    return data.products
      .filter((p) => p.name.toLowerCase().includes(needle))
      .sort(SORTS[sort]); // stable, so ties stay in order of how often bought
  }

  function renderList() {
    const all = visible();
    const size = (p) => (p.amount ? ` <small class="pr-size">${esc(sizeText(p))}</small>` : "");
    q("#pr-list").innerHTML = all.slice(0, shown).map((p) => {
      const id = data.products.indexOf(p), on = id === openRow;
      const years = p.first_year === p.last_year ? "" : `${p.first_year}: ${money(p.first_price)} → ${p.last_year}: ${money(p.last_price)}`;
      return `<div class="pr-item">
        <button class="pr-row" data-id="${id}" aria-expanded="${on}">
          <span class="st-name">${esc(p.name)}${size(p)}<small>${years ? `${esc(years)} · ` : ""}${panel.t("pricesTimes", p.times)}</small></span>
          <b class="${p.change >= 0.5 ? "up" : p.change <= -0.5 ? "down" : ""}">${percent(p.change)}</b>
        </button>${on ? `<div class="pr-detail" id="pr-detail"></div>` : ""}
      </div>`;
    }).join("") + (all.length > shown ? `<button class="btn ghost pr-more" id="pr-more">${panel.t("loadMoreBtn")}</button>` : "")
      || `<p class="st-none">${panel.t("nothingFound")}</p>`;
    q("#pr-list").querySelectorAll("[data-id]").forEach((b) => b.addEventListener("click", () => {
      const id = Number(b.dataset.id);
      openRow = openRow === id ? null : id;
      renderList();
      q(`[data-id="${id}"]`)?.focus({ preventScroll: true });
    }));
    if (q("#pr-more")) q("#pr-more").addEventListener("click", () => { shown += PAGE; renderList(); });
    if (q("#pr-detail")) renderDetail(data.products[openRow]);
  }

  function renderDetail(p) {
    const when = (iso) => `${fmtDate(iso, lang)} ${iso.slice(0, 4)}`;
    const day = (iso) => parseISO(iso).getTime();
    q("#pr-detail").innerHTML = `<div id="pr-one"></div>
      <div class="pr-paid">${p.points.slice().reverse().map((o) =>
        `<div class="d-row"><span>${esc(when(o.date))}${o.amount ? ` · ${esc(sizeText(o))}` : ""}</span><b>${esc(money(o.paid))}</b></div>`).join("")}</div>`;
    const years = [];
    for (let y = Number(p.points[0].date.slice(0, 4)) + 1; y <= Number(p.points[p.points.length - 1].date.slice(0, 4)); y += 1) {
      years.push({ x: day(`${y}-01-01`), text: String(y) });
    }
    lineChart(q("#pr-one"), p.points.map((o) => ({
      x: day(o.date), y: o.price, value: money(o.price), label: when(o.date),
    })), { ticks: years, fmt: money, describe: panel.t("pricesProductDescribe", p.name, money(p.first_price), money(p.last_price)) });
  }

  async function load() {
    try {
      data = await panel._call("prices");
    } catch (e) {
      if (q("#pr-index")) q("#pr-index").innerHTML = `<p class="st-none">${panel.t("statsLoadFailed")}</p>`;
      return;
    }
    if (!h.modal.isConnected || !q("#pr-index")) return; // closed meanwhile
    openRow = null;
    renderIndex();
    q("#pr-products").classList.toggle("hidden", !data.products.length);
    if (data.products.length) renderList();
  }

  async function importFile(file) {
    let rows = [];
    try { rows = parseCsv(await file.text()); } catch (_) { /* told below */ }
    if (!rows.length || !["date", "name", "price"].every((k) => k in rows[0])) {
      panel._toast(panel.t("pricesImportBad"), { type: "bad" });
      return;
    }
    try {
      const res = await panel._call("import_purchases", { rows });
      panel._toast(panel.t("pricesImported", res.imported, res.skipped), res.imported ? {} : { type: "bad" });
      await load();
    } catch (e) {
      panel._toast(panel.t("errorPrefix") + esc(e.message || e), { type: "bad" });
    }
  }

  q("#pr-close").addEventListener("click", h.close);
  q("#pr-search").addEventListener("input", () => { shown = PAGE; openRow = null; renderList(); });
  q("#pr-sort").querySelectorAll("[data-sort]").forEach((b) => b.addEventListener("click", () => {
    sort = b.dataset.sort; shown = PAGE; openRow = null;
    q("#pr-sort").querySelectorAll("[data-sort]").forEach((x) => x.classList.toggle("on", x === b));
    renderList();
  }));
  q("#pr-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = ""; // so the same file can be chosen again
    if (file) await importFile(file);
  });
  load();
}
