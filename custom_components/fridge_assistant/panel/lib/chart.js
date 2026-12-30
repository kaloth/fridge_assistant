/* One line over time, with the value under your finger or mouse. */

import { esc } from "./format.js";

const H = 170, TOP = 22, BOTTOM = 24;

/* A round step that gives three to five gridlines. */
function niceStep(span) {
  const raw = span / 4, mag = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((n) => n * mag).find((s) => s >= raw);
}

/* series: [{points: [{x, y, value, label}], name, cls}], points in order of x;
 * `ticks`: [{x, text}]; `fmt` writes a number on the axis. The tooltip shows
 * every line's value; `label` comes from the first line. */
export function lineChart(el, series, { ticks, fmt, describe }) {
  const points = series[0].points, all = series.flatMap((s) => s.points);
  const width = Math.max(260, Math.floor(el.clientWidth || 320));
  const ys = all.map((p) => p.y);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  const pad = Math.max(Math.abs(hi), Math.abs(lo)) * 0.05 || 1;
  if (hi - lo < pad) { lo -= pad; hi += pad; }
  const step = niceStep(hi - lo), positive = Math.min(...ys) >= 0;
  lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
  if (positive) lo = Math.max(0, lo);
  const grid = [];
  for (let i = 0; lo + i * step <= hi + step / 1000; i += 1) grid.push(+(lo + i * step).toFixed(6));
  const left = 10 + 7 * Math.max(...grid.map((v) => fmt(v).length)), right = width - 16;
  const xs = all.map((p) => p.x), x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = (x) => left + (x1 === x0 ? 0.5 : (x - x0) / (x1 - x0)) * (right - left);
  const Y = (y) => TOP + (1 - (y - lo) / (hi - lo)) * (H - TOP - BOTTOM);
  // Labels that would run into the next one are left out; the last one stays.
  let start = Infinity;
  const shown = ticks.slice().reverse().filter((t) => {
    const x = X(t.x), half = t.text.length * 3.6;
    if (x + half > Math.min(start - 8, width)) return false;
    start = x - half;
    return true;
  });
  const line = (s) => `<polyline class="ch-line ${s.cls || ""}" points="${s.points.map((p) => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join(" ")}"/>`
    + (s.points.length <= 16 ? s.points.map((p) => `<circle class="ch-dot ${s.cls || ""}" cx="${X(p.x)}" cy="${Y(p.y)}" r="4"/>`).join("") : "");
  el.innerHTML = `${series.length > 1 ? `<div class="ch-key">${series.map((s) => `<span class="${s.cls || ""}">${esc(s.name)}</span>`).join("")}</div>` : ""}
  <div class="ch"><svg width="${width}" height="${H}" viewBox="0 0 ${width} ${H}" role="img" aria-label="${esc(describe)}">
    ${grid.map((v) => `<line class="ch-grid${v === 0 && !positive ? " zero" : ""}" x1="${left}" x2="${right}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ch-t" x="${left - 6}" y="${Y(v) + 4}" text-anchor="end">${esc(fmt(v))}</text>`).join("")}
    ${shown.map((t) => `<text class="ch-t" x="${X(t.x)}" y="${H - 6}" text-anchor="middle">${esc(t.text)}</text>`).join("")}
    ${series.slice().reverse().map(line).join("")}
    <g class="ch-hot" hidden><line class="ch-hair" y1="${TOP}" y2="${H - BOTTOM}"/>${series.map((s) => `<circle class="ch-dot ${s.cls || ""}" r="5.5"/>`).join("")}</g>
  </svg><div class="ch-tip" hidden></div></div>`;

  const svg = el.querySelector("svg"), hot = el.querySelector(".ch-hot"), tip = el.querySelector(".ch-tip");
  const show = (e) => {
    const mx = e.clientX - svg.getBoundingClientRect().left;
    const p = points.reduce((a, b) => (Math.abs(X(b.x) - mx) < Math.abs(X(a.x) - mx) ? b : a));
    const at = series.map((s) => s.points.find((o) => o.x === p.x));
    hot.removeAttribute("hidden");
    hot.querySelector("line").setAttribute("x1", X(p.x));
    hot.querySelector("line").setAttribute("x2", X(p.x));
    hot.querySelectorAll("circle").forEach((c, i) => {
      c.setAttribute("visibility", at[i] ? "visible" : "hidden");
      if (at[i]) { c.setAttribute("cx", X(p.x)); c.setAttribute("cy", Y(at[i].y)); }
    });
    tip.hidden = false;
    tip.innerHTML = at.map((o, i) => (o ? `<i class="${series[i].cls || ""}"></i><b>${esc(o.value)}</b> ` : "")).join("") + esc(p.label);
    const w = tip.offsetWidth;
    tip.style.left = `${Math.max(0, Math.min(width - w, X(p.x) - w / 2))}px`;
  };
  const hide = () => { hot.setAttribute("hidden", ""); tip.hidden = true; };
  svg.addEventListener("pointermove", show);
  svg.addEventListener("pointerdown", show);
  svg.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hide(); });
}
