/* One line over time, with the value under your finger or mouse. */

import { esc } from "./format.js";

const H = 170, TOP = 22, BOTTOM = 24;

/* A round step that gives three to five gridlines. */
function niceStep(span) {
  const raw = span / 4, mag = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((n) => n * mag).find((s) => s >= raw);
}

/* points: [{x: number, y: number, label, value}] in order of x; `ticks`:
 * [{x, text}]; `fmt` writes a number on the axis. */
export function lineChart(el, points, { ticks, fmt, describe }) {
  const width = Math.max(260, Math.floor(el.clientWidth || 320));
  const ys = points.map((p) => p.y);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (hi - lo < hi * 0.05) { lo -= hi * 0.05; hi += hi * 0.05; }
  const step = niceStep(hi - lo);
  lo = Math.max(0, Math.floor(lo / step) * step); hi = Math.ceil(hi / step) * step;
  const grid = [];
  for (let v = lo; v <= hi + step / 1000; v += step) grid.push(v);
  const left = 10 + 7 * Math.max(...grid.map((v) => fmt(v).length)), right = width - 14;
  const x0 = points[0].x, x1 = points[points.length - 1].x;
  const X = (x) => left + (x1 === x0 ? 0.5 : (x - x0) / (x1 - x0)) * (right - left);
  const Y = (y) => TOP + (1 - (y - lo) / (hi - lo)) * (H - TOP - BOTTOM);
  // Labels that would run into the previous one are left out.
  let end = -Infinity;
  const shown = ticks.filter((t) => {
    const x = X(t.x), half = t.text.length * 3.6;
    if (x - half < end + 8 || x + half > width) return false;
    end = x + half;
    return true;
  });
  el.innerHTML = `<div class="ch"><svg width="${width}" height="${H}" viewBox="0 0 ${width} ${H}" role="img" aria-label="${esc(describe)}">
    ${grid.map((v) => `<line class="ch-grid" x1="${left}" x2="${right}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ch-t" x="${left - 6}" y="${Y(v) + 4}" text-anchor="end">${esc(fmt(v))}</text>`).join("")}
    ${shown.map((t) => `<text class="ch-t" x="${X(t.x)}" y="${H - 6}" text-anchor="middle">${esc(t.text)}</text>`).join("")}
    <polyline class="ch-line" points="${points.map((p) => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join(" ")}"/>
    ${points.length <= 16 ? points.map((p) => `<circle class="ch-dot" cx="${X(p.x)}" cy="${Y(p.y)}" r="4"/>`).join("") : ""}
    <g class="ch-hot" hidden><line class="ch-hair" y1="${TOP}" y2="${H - BOTTOM}"/><circle class="ch-dot" r="5.5"/></g>
  </svg><div class="ch-tip" hidden></div></div>`;

  const svg = el.querySelector("svg"), hot = el.querySelector(".ch-hot"), tip = el.querySelector(".ch-tip");
  const show = (e) => {
    const mx = e.clientX - svg.getBoundingClientRect().left;
    const p = points.reduce((a, b) => (Math.abs(X(b.x) - mx) < Math.abs(X(a.x) - mx) ? b : a));
    hot.removeAttribute("hidden");
    hot.querySelector("line").setAttribute("x1", X(p.x));
    hot.querySelector("line").setAttribute("x2", X(p.x));
    hot.querySelector("circle").setAttribute("cx", X(p.x));
    hot.querySelector("circle").setAttribute("cy", Y(p.y));
    tip.hidden = false;
    tip.innerHTML = `<b>${esc(p.value)}</b> ${esc(p.label)}`;
    const w = tip.offsetWidth;
    tip.style.left = `${Math.max(0, Math.min(width - w, X(p.x) - w / 2))}px`;
  };
  const hide = () => { hot.setAttribute("hidden", ""); tip.hidden = true; };
  svg.addEventListener("pointermove", show);
  svg.addEventListener("pointerdown", show);
  svg.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") hide(); });
}
