/* Small date/text helpers (timezone-safe, YYYY-MM-DD). */

import { MONTHS } from "../strings.js";

export function todayISO() {
  const n = new Date();
  return `${n.getFullYear()}-${String(n.getMonth() + 1).padStart(2, "0")}-${String(n.getDate()).padStart(2, "0")}`;
}
export function parseISO(d) {
  if (!d) return null;
  const [y, m, dd] = d.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, dd));
}
export function toISO(dt) {
  return dt.toISOString().slice(0, 10);
}
export function addDays(iso, n) {
  const dt = parseISO(iso);
  if (!dt) return null;
  dt.setUTCDate(dt.getUTCDate() + n);
  return toISO(dt);
}
export function daysBetween(fromISO, toISOv) {
  const a = parseISO(fromISO), b = parseISO(toISOv);
  if (!a || !b) return null;
  return Math.round((b - a) / 86400000);
}
export function fmtDate(iso, lang) {
  const dt = parseISO(iso);
  if (!dt) return "—";
  return `${dt.getUTCDate()} ${MONTHS[lang][dt.getUTCMonth()]}`;
}
export function daysLabel(daysLeft, lang) {
  if (daysLeft === null || daysLeft === undefined) return lang === "nl" ? "geen datum" : "no date";
  if (daysLeft < 0) {
    const abs = Math.abs(daysLeft);
    return lang === "nl"
      ? `${abs} dag${abs === 1 ? "" : "en"} over datum`
      : `${abs} day${abs === 1 ? "" : "s"} past date`;
  }
  if (daysLeft === 0) return lang === "nl" ? "vandaag!" : "today!";
  if (daysLeft === 1) return lang === "nl" ? "nog 1 dag" : "1 day left";
  return lang === "nl" ? `nog ${daysLeft} dagen` : `${daysLeft} days left`;
}
/* Amounts: kilos and litres are handled in g/ml so sliders and small
 * leftovers stay whole numbers. */
export const UNITS = ["g", "kg", "ml", "l", "units"];
const SMALL = { kg: ["g", 1000], l: ["ml", 1000] };
export const smallUnit = (unit) => SMALL[unit] || [unit, 1];

export function fmtAmount(panel, amount, unit) {
  let n = amount, u = unit;
  if (SMALL[u] && n < 1) { n *= 1000; u = SMALL[u][0]; }
  const text = new Intl.NumberFormat(panel._lang(), { maximumFractionDigits: 2 }).format(n);
  if (u === "units") return `${text} ${panel.t("amountUnits", text)}`;
  return `${text} ${u === "l" ? "L" : u}`;
}
/* What is left of an item's amount, or null when it has none. */
export function amountLeft(item) {
  if (!item.amount) return null;
  const portions = item.portions || [];
  const open = portions.length ? portions.filter((p) => p.status === "open").length / portions.length : 1;
  return (item.amount_left ?? item.amount) * open;
}
/* "500g", "2 ltr", "6 x 330 ml" typed or scanned -> { amount, unit }. */
export function parseAmount(text) {
  const m = /^\s*(?:(\d+)\s*[x×]\s*)?(\d+(?:[.,]\d+)?)\s*([a-z]+)\.?\s*$/i.exec(text || "");
  if (!m) return null;
  const known = {
    g: ["g", 1], gr: ["g", 1], gram: ["g", 1], grams: ["g", 1], kg: ["kg", 1], kilo: ["kg", 1],
    ml: ["ml", 1], cl: ["ml", 10], l: ["l", 1], lt: ["l", 1], ltr: ["l", 1], litre: ["l", 1], litres: ["l", 1],
    liter: ["l", 1], liters: ["l", 1], unit: ["units", 1], units: ["units", 1], pcs: ["units", 1], stuk: ["units", 1], stuks: ["units", 1],
  }[m[3].toLowerCase()];
  if (!known) return null;
  return { amount: Math.round(Number(m[2].replace(",", ".")) * known[1] * (m[1] || 1) * 1000) / 1000, unit: known[0] };
}
/* A price in Home Assistant's configured currency, e.g. £3.50. */
export function fmtPrice(panel, value) {
  const config = panel._hass?.config || {};
  const locale = panel._hass?.language || "en";
  try {
    return new Intl.NumberFormat(locale, { style: "currency", currency: config.currency || "EUR" }).format(value);
  } catch (e) {
    return Number(value).toFixed(2);
  }
}
export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
export function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
