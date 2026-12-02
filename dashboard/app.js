"use strict";
/* Saskatchewan public-sector job market dashboard.
   Reads the JSON files that dashboard/build_data.py writes from MongoDB, then everything
   (filters, aggregates, charts) runs in the browser. No libraries. */

const $ = (id) => document.getElementById(id);
const NF = new Intl.NumberFormat("en-CA");
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const PAGE_SIZE = 25;
const SVGNS = "http://www.w3.org/2000/svg";

const state = { employer: "", field: "", period: "90", search: "", page: 0, sort: { key: "closing", dir: 1 } };
let D = null;   // prepared data

/* ---------- small helpers ---------- */
const toUTC = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
const fromUTC = (t) => new Date(t).toISOString().slice(0, 10);
const addDays = (iso, n) => fromUTC(toUTC(iso) + n * 86400000);
const daysBetween = (a, b) => Math.round((toUTC(b) - toUTC(a)) / 86400000);
const fmtDate = (iso, year = false) => {
  if (!iso) return "";
  const s = `${MONTHS[+iso.slice(5, 7) - 1]} ${+iso.slice(8, 10)}`;
  return year ? `${s}, ${iso.slice(0, 4)}` : s;
};
const fmtPay = (v) => (v == null ? "" : `$${v.toFixed(2)}`);
const pct = (v) => `${Math.round(v * 100)}%`;
const median = (xs) => quantile(xs, 0.5);
function quantile(xs, q) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const pos = (s.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
  return s[lo] + (s[hi] - s[lo]) * (pos - lo);
}
function countBy(items, key) {
  const m = new Map();
  for (const it of items) {
    const k = typeof key === "function" ? key(it) : it[key];
    if (k == null) continue;
    m.set(k, (m.get(k) || 0) + 1);
  }
  return m;
}
function el(tag, attrs = {}, text) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v;
    else e.setAttribute(k, v);
  }
  if (text != null) e.textContent = text;
  return e;
}
function svg(tag, attrs = {}) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}
function niceTicks(lo, hi, count = 4) {
  if (hi <= lo) hi = lo + 1;
  const raw = (hi - lo) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
  const start = Math.floor(lo / step) * step, ticks = [];
  for (let t = start; t <= hi + step * 0.001; t += step) ticks.push(+t.toFixed(6));
  if (ticks[ticks.length - 1] < hi) ticks.push(+(ticks[ticks.length - 1] + step).toFixed(6));
  return ticks;
}
const seriesColor = (n) => `var(--series-${n})`;
const shortName = (name) => name.replace(/^Fine-tuned Qwen 2\.5 3B/i, "Fine-tuned Qwen").replace(/\s+/g, " ").trim();
function modelSlot(name) {   // colour follows the model, never its rank
  if (/fine-tuned/i.test(name)) return 1;
  if (/^base/i.test(name)) return 2;
  if (/gemini/i.test(name)) return 3;
  return 4;
}

/* ---------- tooltip ---------- */
const tip = () => $("tooltip");
function showTip(evt, title, rows) {
  const t = tip();
  t.replaceChildren();
  if (title) t.append(el("div", { class: "tt-title" }, title));
  for (const r of rows) {
    const row = el("div", { class: "tt-row" });
    if (r.color) row.append(el("span", { class: "tt-key", style: `background:${r.color}` }));
    row.append(el("b", {}, r.value));
    if (r.label) row.append(el("span", { class: "muted" }, r.label));
    t.append(row);
  }
  t.hidden = false;
  let x, y;
  if (evt.clientX != null && evt.type !== "focus") { x = evt.clientX; y = evt.clientY; }
  else { const b = evt.currentTarget.getBoundingClientRect(); x = b.left + b.width / 2; y = b.top; }
  const w = t.offsetWidth, h = t.offsetHeight;
  t.style.left = `${Math.min(window.innerWidth - w - 8, Math.max(8, x + 14))}px`;
  t.style.top = `${Math.max(8, y - h - 12)}px`;
}
const hideTip = () => { tip().hidden = true; };
function bindTip(node, title, rows) {
  const show = (e) => showTip(e, title, typeof rows === "function" ? rows() : rows);
  node.addEventListener("pointermove", show);
  node.addEventListener("focus", show);
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("blur", hideTip);
}

/* ---------- data tables (every chart's values without hovering) ---------- */
function dataTable(id, headers, rows, numeric = []) {
  const table = el("table", { class: "simple" });
  const tr = el("tr");
  headers.forEach((h, i) => tr.append(el("th", numeric.includes(i) ? { class: "n" } : {}, h)));
  const thead = el("thead"); thead.append(tr); table.append(thead);
  const body = el("tbody");
  for (const r of rows) {
    const row = el("tr");
    r.forEach((c, i) => row.append(el("td", numeric.includes(i) ? { class: "n" } : {}, c)));
    body.append(row);
  }
  table.append(body);
  $(id).replaceChildren(table);
}
const empty = (id, msg) => $(id).replaceChildren(el("div", { class: "empty" }, msg));

/* ---------- charts ---------- */
// Ranked horizontal bars: one series, one colour, value at the tip.
function bars(id, items, { fmt = (v) => NF.format(v), tipLabel = "", max } = {}) {
  const box = $(id);
  if (!items.length) return empty(id, "No postings match these filters.");
  const top = max ?? Math.max(...items.map((d) => d.value));
  box.replaceChildren();
  for (const d of items) {
    const row = el("div", { class: "row", tabindex: "0", role: "img", "aria-label": `${d.label}: ${fmt(d.value)}` });
    const track = el("div", { class: "track" });
    track.append(el("div", { class: "bar", style: `width:${top ? (d.value / top) * 100 : 0}%` }));
    row.append(el("div", { class: "lab" }, d.label), track, el("div", { class: "val" }, fmt(d.value)));
    bindTip(row, d.label, [{ value: fmt(d.value), label: d.tip ?? tipLabel }]);
    box.append(row);
  }
}

// Median dot + middle-50% bar on one shared $/hour axis.
function ranges(id, items) {
  const box = $(id);
  if (!items.length) return empty(id, "Not enough postings with a salary (5 needed per group).");
  const ticks = niceTicks(Math.min(...items.map((d) => d.q25)), Math.max(...items.map((d) => d.q75)));
  const lo = ticks[0], hi = ticks[ticks.length - 1], x = (v) => ((v - lo) / (hi - lo)) * 100;
  box.replaceChildren();
  for (const d of items) {
    const row = el("div", { class: "row", tabindex: "0", role: "img",
      "aria-label": `${d.label}: median ${fmtPay(d.median)} an hour, middle half ${fmtPay(d.q25)} to ${fmtPay(d.q75)}, ${d.n} postings` });
    const track = el("div", { class: "track" });
    track.append(el("div", { class: "iqr", style: `left:${x(d.q25)}%;width:${Math.max(0.6, x(d.q75) - x(d.q25))}%` }),
                 el("div", { class: "med", style: `left:${x(d.median)}%` }));
    row.append(el("div", { class: "lab" }, d.label), track, el("div", { class: "val" }, `${fmtPay(d.median)}  (n=${NF.format(d.n)})`));
    bindTip(row, d.label, [{ value: fmtPay(d.median), label: "median per hour" },
                           { value: `${fmtPay(d.q25)} – ${fmtPay(d.q75)}`, label: "middle 50%" },
                           { value: NF.format(d.n), label: "postings" }]);
    box.append(row);
  }
  const axis = el("div", { class: "axis-row" });
  const tickBox = el("div", { class: "ticks" });
  ticks.forEach((t) => tickBox.append(el("span", { style: `left:${x(t)}%` }, `$${t}`)));
  axis.append(el("div"), tickBox, el("div"));
  box.append(axis);
}

// Single-series line with a crosshair that snaps to the nearest day.
function lineChart(id, points, { label }) {
  const box = $(id);
  if (points.length < 2) return empty(id, "Not enough days of data yet.");
  const W = Math.max(280, box.clientWidth), H = 230, m = { l: 46, r: 58, t: 12, b: 26 };
  const vals = points.map((p) => p.v);
  let yt = niceTicks(Math.min(...vals), Math.max(...vals), 4);
  const y0 = yt[0], y1 = yt[yt.length - 1];
  const X = (i) => m.l + (i / (points.length - 1)) * (W - m.l - m.r);
  const Y = (v) => H - m.b - ((v - y0) / (y1 - y0 || 1)) * (H - m.t - m.b);
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img",
    "aria-label": `${label}: ${NF.format(vals[0])} on ${fmtDate(points[0].d)}, ${NF.format(vals[vals.length - 1])} on ${fmtDate(points[points.length - 1].d)}` });
  for (const t of yt) {
    s.append(svg("line", { class: "gridline", x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }));
    const tx = svg("text", { x: m.l - 8, y: Y(t) + 4, "text-anchor": "end" }); tx.textContent = NF.format(t); s.append(tx);
  }
  const every = Math.max(1, Math.ceil(points.length / Math.floor((W - m.l - m.r) / 70)));
  points.forEach((p, i) => {
    if (i % every) return;
    const tx = svg("text", { x: X(i), y: H - 8, "text-anchor": "middle" }); tx.textContent = fmtDate(p.d); s.append(tx);
  });
  s.append(svg("path", { d: points.map((p, i) => `${i ? "L" : "M"}${X(i)},${Y(p.v)}`).join(""), fill: "none",
    stroke: seriesColor(1), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
  const last = points.length - 1;
  s.append(svg("circle", { cx: X(last), cy: Y(vals[last]), r: 4, fill: seriesColor(1), stroke: "var(--surface-1)", "stroke-width": 2 }));
  const end = svg("text", { class: "end-label", x: X(last) + 8, y: Y(vals[last]) + 4 }); end.textContent = NF.format(vals[last]); s.append(end);
  const cross = svg("line", { class: "crosshair", y1: m.t, y2: H - m.b, visibility: "hidden" });
  const dot = svg("circle", { r: 4, fill: seriesColor(1), stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" });
  s.append(cross, dot);
  const hit = svg("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent", tabindex: "0" });
  const move = (e) => {
    const r = s.getBoundingClientRect(), px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.max(0, Math.min(last, Math.round(((px - m.l) / (W - m.l - m.r)) * last)));
    cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible");
    dot.setAttribute("cx", X(i)); dot.setAttribute("cy", Y(vals[i])); dot.setAttribute("visibility", "visible");
    showTip(e, fmtDate(points[i].d, true), [{ color: seriesColor(1), value: NF.format(vals[i]), label }]);
  };
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerleave", () => { hideTip(); cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
  s.append(hit);
  box.replaceChildren(s);
}

// Grouped columns (2 series), square at the baseline, 4px rounded tops, hover per column.
function columns(id, groups, series) {
  const box = $(id);
  if (!groups.length) return empty(id, "No weeks in this period yet.");
  const W = Math.max(280, box.clientWidth), H = 230, m = { l: 40, r: 10, t: 34, b: 26 };
  const top = Math.max(1, ...groups.flatMap((g) => series.map((s) => g[s.key])));
  const yt = niceTicks(0, top, 4), y1 = yt[yt.length - 1];
  const Y = (v) => H - m.b - (v / y1) * (H - m.t - m.b);
  const band = (W - m.l - m.r) / groups.length;
  const bw = Math.min(24, Math.max(3, (band * 0.7 - 2) / series.length));
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": "New and closed postings per week" });
  // legend (2 series -> always a legend)
  let lx = m.l;
  series.forEach((sr) => {
    s.append(svg("rect", { x: lx, y: 6, width: 10, height: 10, rx: 2, fill: seriesColor(sr.slot) }));
    const t = svg("text", { x: lx + 15, y: 15 }); t.textContent = sr.name; s.append(t);
    lx += 15 + sr.name.length * 6.4 + 18;
  });
  for (const t of yt) {
    s.append(svg("line", { class: t ? "gridline" : "baseline", x1: m.l, x2: W - m.r, y1: Y(t), y2: Y(t) }));
    const tx = svg("text", { x: m.l - 6, y: Y(t) + 4, "text-anchor": "end" }); tx.textContent = NF.format(t); s.append(tx);
  }
  const every = Math.max(1, Math.ceil(groups.length / Math.floor((W - m.l - m.r) / 54)));
  groups.forEach((g, gi) => {
    const gx = m.l + gi * band + (band - (bw * series.length + 2 * (series.length - 1))) / 2;
    series.forEach((sr, si) => {
      const v = g[sr.key], x = gx + si * (bw + 2), y = Y(v), h = H - m.b - y, r = Math.min(4, h, bw / 2);
      const d = h <= 0 ? "" : `M${x},${H - m.b}V${y + r}Q${x},${y} ${x + r},${y}H${x + bw - r}Q${x + bw},${y} ${x + bw},${y + r}V${H - m.b}Z`;
      if (d) s.append(svg("path", { d, fill: seriesColor(sr.slot) }));
    });
    const hit = svg("rect", { x: m.l + gi * band, y: m.t, width: band, height: H - m.t - m.b, fill: "transparent", tabindex: "0" });
    hit.addEventListener("pointerenter", () => hit.setAttribute("fill", "var(--hover)"));
    hit.addEventListener("pointerleave", () => hit.setAttribute("fill", "transparent"));
    bindTip(hit, g.label, () => series.map((sr) => ({ color: seriesColor(sr.slot), value: NF.format(g[sr.key]), label: sr.name.toLowerCase() })));
    s.append(hit);
    if (gi % every === 0) {
      const tx = svg("text", { x: m.l + gi * band + band / 2, y: H - 8, "text-anchor": "middle" }); tx.textContent = g.short; s.append(tx);
    }
  });
  box.replaceChildren(s);
}

/* ---------- data ---------- */
async function load() {
  const get = (name) => fetch(`data/${name}`, { cache: "no-cache" }).then((r) => {
    if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
    return r.json();
  });
  const [p, skills, model, meta] = await Promise.all(["postings.json", "skills.json", "model.json", "meta.json"].map(get));
  const postings = p.rows.map((r) => ({
    id: r[0], title: r[1] || "(untitled)", source: p.sources[r[2]] ?? "Unknown", field: p.fields[r[3]] ?? "Other",
    city: p.cities[r[4]] ?? null, type: p.types[r[5]] ?? null, pay: r[6], first: r[7], closed: r[8], closing: r[9], url: r[10],
  }));
  const byId = new Map(postings.map((x) => [x.id, x]));
  const skillRows = skills.rows.map(([id, sk, ce, ed]) => ({ p: byId.get(id), sk, ce, ed })).filter((r) => r.p);
  const dates = postings.flatMap((x) => [x.first, x.closed]).filter(Boolean).sort();
  const start = meta.tracking_start || dates[0];
  const lastDay = meta.last_run?.run_date || dates[dates.length - 1];
  return { postings, skills, skillRows, model, meta, start, lastDay };
}

function filtered() {
  return D.postings.filter((x) => (!state.employer || x.source === state.employer) && (!state.field || x.field === state.field));
}
function periodStart() {
  const first = addDays(D.start, 1);   // the first day of tracking is a baseline, not "new"
  if (state.period === "all") return first;
  const s = addDays(D.lastDay, -(+state.period - 1));
  return s < first ? first : s;
}

/* ---------- sections ---------- */
function renderTiles(rows, open, pStart) {
  const inPeriod = (d) => d && d >= pStart && d <= D.lastDay && d > D.start;
  const newN = rows.filter((x) => inPeriod(x.first)).length;
  const closedN = rows.filter((x) => inPeriod(x.closed)).length;
  const paid = open.filter((x) => x.pay != null).map((x) => x.pay);
  const days = daysBetween(pStart, D.lastDay) + 1;
  const capped = state.period === "all" || days < +state.period;
  const when = capped ? `since ${fmtDate(pStart)}` : `in the last ${days} days`;
  const tiles = [
    { label: "Open now", value: NF.format(open.length), note: `as of ${fmtDate(D.lastDay, true)}` },
    { label: "New postings", value: NF.format(newN), note: when },
    { label: "Closed postings", value: NF.format(closedN), note: when },
    { label: "Median pay", value: paid.length ? `${fmtPay(median(paid))}/h` : "–", note: `${pct(open.length ? paid.length / open.length : 0)} of open postings list a salary` },
  ];
  if (!state.employer && open.length) {
    const [name, n] = [...countBy(open, "source")].sort((a, b) => b[1] - a[1])[0];
    tiles.push({ label: "Largest employer", value: pct(n / open.length), note: `of open postings are ${name}` });
  } else {
    tiles.push({ label: "Job fields", value: NF.format(new Set(open.map((x) => x.field)).size), note: "with open postings" });
  }
  $("tiles").replaceChildren(...tiles.map((t) => {
    const d = el("div", { class: "tile" });
    d.append(el("div", { class: "label" }, t.label), el("div", { class: "value" }, t.value), el("div", { class: "note" }, t.note));
    return d;
  }));
}

function renderTrend(rows, pStart) {
  const from = state.period === "all" ? D.start : addDays(pStart, -1);
  const n = daysBetween(from, D.lastDay) + 1, diff = new Array(n + 1).fill(0);
  for (const x of rows) {
    if (!x.first) continue;
    const a = Math.max(0, daysBetween(from, x.first < from ? from : x.first));
    const b = x.closed ? daysBetween(from, x.closed) : n;    // closed day itself no longer counts as open
    if (b <= a || a >= n) continue;
    diff[a] += 1; diff[Math.max(0, Math.min(n, b))] -= 1;
  }
  let run = 0;
  const points = [];
  for (let i = 0; i < n; i++) { run += diff[i]; points.push({ d: addDays(from, i), v: run }); }
  $("trend-sub").textContent = `Tracking began ${fmtDate(D.start, true)}. Includes postings first seen that day.`;
  lineChart("c-open-trend", points, { label: "open postings" });
  const step = Math.max(1, Math.ceil(points.length / 40));
  dataTable("t-open-trend", ["Date", "Open postings"],
    points.filter((_, i) => i % step === 0 || i === points.length - 1).map((p) => [fmtDate(p.d, true), NF.format(p.v)]), [1]);

  // weekly new vs closed (weeks start on Monday)
  const weekOf = (iso) => { const dow = (new Date(toUTC(iso)).getUTCDay() + 6) % 7; return addDays(iso, -dow); };
  const weeks = new Map();
  for (let d = weekOf(pStart); d <= D.lastDay; d = addDays(d, 7)) weeks.set(d, { start: d, new: 0, closed: 0 });
  for (const x of rows) {
    if (x.first && x.first >= pStart && x.first > D.start && x.first <= D.lastDay) weeks.get(weekOf(x.first)).new++;
    if (x.closed && x.closed >= pStart && x.closed > D.start && x.closed <= D.lastDay) weeks.get(weekOf(x.closed)).closed++;
  }
  const groups = [...weeks.values()].map((w) => {
    const from = w.start < pStart ? pStart : w.start, to = addDays(w.start, 6) > D.lastDay ? D.lastDay : addDays(w.start, 6);
    const partial = from !== w.start || to !== addDays(w.start, 6);
    return { ...w, short: fmtDate(w.start), label: `Week of ${fmtDate(w.start, true)}${partial ? ` (${fmtDate(from)}–${fmtDate(to)} only)` : ""}` };
  });
  columns("c-flow", groups, [{ key: "new", name: "New", slot: 1 }, { key: "closed", name: "Closed", slot: 2 }]);
  dataTable("t-flow", ["Week of", "New", "Closed"], groups.map((g) => [fmtDate(g.start, true), NF.format(g.new), NF.format(g.closed)]), [1, 2]);
}

function shareBars(id, tableId, counts, total, { limit = 10, labelHead, other = false } = {}) {
  let items = [...counts].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
  if (other && items.length > limit) {
    const rest = items.slice(limit - 1).reduce((s, d) => s + d.value, 0);
    items = [...items.slice(0, limit - 1), { label: `Other (${items.length - limit + 1})`, value: rest }];
  } else items = items.slice(0, limit);
  const fmt = (v) => `${NF.format(v)}  ·  ${total ? pct(v / total) : "0%"}`;
  bars(id, items, { fmt: (v) => NF.format(v), tipLabel: "postings" });
  [...$(id).querySelectorAll(".val")].forEach((node, i) => { node.textContent = fmt(items[i].value); });
  dataTable(tableId, [labelHead, "Postings", "Share"], items.map((d) => [d.label, NF.format(d.value), total ? pct(d.value / total) : ""]), [1, 2]);
}

function renderComposition(open) {
  shareBars("c-employer", "t-employer", countBy(open, "source"), open.length, { limit: 9, labelHead: "Employer" });
  $("employer-sub").textContent = `${NF.format(open.length)} open postings.`;
  shareBars("c-field", "t-field", countBy(open, "field"), open.length, { limit: 10, labelHead: "Job field", other: true });
  const withCity = open.filter((x) => x.city);
  shareBars("c-city", "t-city", countBy(withCity, "city"), withCity.length, { limit: 10, labelHead: "City", other: true });
  $("city-sub").textContent = `${NF.format(new Set(withCity.map((x) => x.city)).size)} places; ${pct(open.length ? withCity.length / open.length : 0)} of postings name one.`;
  const withType = open.filter((x) => x.type);
  shareBars("c-type", "t-type", countBy(withType, "type"), withType.length, { limit: 8, labelHead: "Employment type", other: true });
}

function payGroups(open, key) {
  const groups = new Map();
  for (const x of open) if (x.pay != null) (groups.get(x[key]) || groups.set(x[key], []).get(x[key])).push(x.pay);
  return [...groups].filter(([, v]) => v.length >= 5)
    .map(([label, v]) => ({ label, n: v.length, median: median(v), q25: quantile(v, 0.25), q75: quantile(v, 0.75) }))
    .sort((a, b) => b.median - a.median);
}
function renderPay(open) {
  for (const [key, id, head] of [["field", "pay-field", "Job field"], ["source", "pay-employer", "Employer"]]) {
    const items = payGroups(open, key);
    ranges(`c-${id}`, items);
    dataTable(`t-${id}`, [head, "Median $/h", "25th pct", "75th pct", "Postings"],
      items.map((d) => [d.label, fmtPay(d.median), fmtPay(d.q25), fmtPay(d.q75), NF.format(d.n)]), [1, 2, 3, 4]);
  }
}

function renderDuration(rows, open, pStart) {
  // Only postings first seen after tracking began, so their full time online is known.
  const done = rows.filter((x) => x.closed && x.first > D.start && x.closed >= pStart && x.closed <= D.lastDay);
  const groups = new Map();
  for (const x of done) (groups.get(x.source) || groups.set(x.source, []).get(x.source)).push(daysBetween(x.first, x.closed));
  const items = [...groups].filter(([, v]) => v.length >= 3)
    .map(([label, v]) => ({ label, value: Math.round(median(v) * 10) / 10, n: v.length })).sort((a, b) => b.value - a.value);
  $("days-sub").textContent = `Postings that opened after ${fmtDate(D.start, true)} and closed in the selected period (${NF.format(done.length)}). Employers with fewer than 3 are left out.`;
  bars("c-days", items.map((d) => ({ ...d, tip: `median days listed (${d.n} postings)` })), { fmt: (v) => `${v} days` });
  dataTable("t-days", ["Employer", "Median days listed", "Postings"], items.map((d) => [d.label, String(d.value), NF.format(d.n)]), [1, 2]);

  const buckets = ["Closing date already passed", "Within 7 days", "8 to 14 days", "15 to 30 days", "More than 30 days", "No closing date"];
  const counts = new Map(buckets.map((b) => [b, 0]));
  for (const x of open) {
    let b = "No closing date";
    if (x.closing) {
      const d = daysBetween(D.lastDay, x.closing);
      b = d < 0 ? buckets[0] : d <= 7 ? buckets[1] : d <= 14 ? buckets[2] : d <= 30 ? buckets[3] : buckets[4];
    }
    counts.set(b, counts.get(b) + 1);
  }
  const items2 = buckets.map((label) => ({ label, value: counts.get(label) }));
  bars("c-closing", items2, { tipLabel: "open postings" });
  dataTable("t-closing", ["Closing", "Open postings"], items2.map((d) => [d.label, NF.format(d.value)]), [1]);
}

function renderSkills() {
  const S = D.skills;
  const rows = D.skillRows.filter((r) => (!state.employer || r.p.source === state.employer) && (!state.field || r.p.field === state.field));
  $("skills-note").textContent = S.snapshot
    ? `from ${NF.format(rows.length)} postings analysed by the NLP step (snapshot ${fmtDate(S.snapshot, true)})`
    : "no NLP results yet";
  const share = (id, tableId, vocab, pick, head, limit) => {
    const counts = new Map();
    for (const r of rows) for (const i of new Set(pick(r))) counts.set(vocab[i], (counts.get(vocab[i]) || 0) + 1);
    const items = [...counts].map(([label, n]) => ({ label, value: rows.length ? n / rows.length : 0, n }))
      .sort((a, b) => b.value - a.value).slice(0, limit);
    bars(id, items.map((d) => ({ ...d, tip: `of postings (${NF.format(d.n)})` })), { fmt: pct });
    dataTable(tableId, [head, "Postings", "Share"], items.map((d) => [d.label, NF.format(d.n), pct(d.value)]), [1, 2]);
  };
  share("c-skills", "t-skills", S.skills, (r) => r.sk, "Skill", 12);
  share("c-certs", "t-certs", S.certs, (r) => r.ce, "Certification", 10);
  const stated = rows.filter((r) => r.ed != null);
  const edu = S.education.map((label, i) => {
    const n = stated.filter((r) => r.ed === i).length;
    return { label, value: stated.length ? n / stated.length : 0, n };
  });
  bars("c-edu", edu.map((d) => ({ ...d, tip: `of postings that state a level (${NF.format(d.n)})` })), { fmt: pct, max: Math.max(...edu.map((d) => d.value), 0.01) });
  dataTable("t-edu", ["Education", "Postings", "Share of those stating a level"], edu.map((d) => [d.label, NF.format(d.n), pct(d.value)]), [1, 2]);
}

function renderModel() {
  const v = D.model.versions?.[0];
  if (!v) {
    empty("c-model", "No model results yet.");
    empty("c-model-field", "No model results yet.");
    $("model-sub").textContent = "";
    return;
  }
  const models = [...v.models].sort((a, b) => modelSlot(a.model) - modelSlot(b.model));
  const bits = [`${v.model_version}: Qwen 2.5 3B fine-tuned with QLoRA`];
  if (v.train_examples) bits.push(`trained on ${NF.format(v.train_examples)} postings${v.train_minutes ? ` in ${v.train_minutes} min` : ""}`);
  bits.push(`tested on ${NF.format(v.eval_postings)} held-out postings with no copy in training`);
  if (v.updated) bits.push(`updated ${fmtDate(v.updated, true)}`);
  $("model-sub").textContent = bits.join(" · ") + ".";

  const metrics = [["valid_json", "Valid JSON"], ["skills_f1", "Skills F1"], ["exp_level_match", "Experience level"], ["education_match", "Education"]];
  const table = el("table", { class: "metrics" });
  const head = el("tr");
  ["Model", ...metrics.map((m) => m[1]), "Sec / posting"].forEach((h) => head.append(el("th", {}, h)));
  const thead = el("thead"); thead.append(head); table.append(thead);
  const body = el("tbody");
  for (const m of models) {
    const tr = el("tr");
    const name = el("td");
    name.append(el("span", { class: "key-inline", style: `background:${seriesColor(modelSlot(m.model))}` }), shortName(m.model));
    name.title = m.model;
    tr.append(name);
    for (const [key] of metrics) {
      const td = el("td", { class: "num" }, m[key] == null ? "–" : m[key].toFixed(2));
      if (m[key] != null) {
        const meter = el("span", { class: "meter", "aria-hidden": "true" });
        meter.append(el("i", { style: `width:${m[key] * 100}%;background:${seriesColor(modelSlot(m.model))}` }));
        td.append(meter);
      }
      tr.append(td);
    }
    tr.append(el("td", { class: "num" }, m.sec_per_posting == null ? "–" : m.sec_per_posting.toFixed(1)));
    body.append(tr);
  }
  table.append(body);
  const note = el("p", { class: "sub" },
    models.length < 4 ? "Online models (Gemini, Claude) appear here once their comparison runs finish." : "");
  const wrap = el("div", { class: "table-wrap" });
  wrap.append(table);
  $("c-model").replaceChildren(wrap, note);

  // dot rows: skills F1 per field, one lane per model
  const legend = $("legend-model-field");
  legend.replaceChildren(...models.map((m) => {
    const s = el("span");
    s.append(el("span", { class: "key dot", style: `background:${seriesColor(modelSlot(m.model))}` }), shortName(m.model));
    return s;
  }));
  const box = $("c-model-field");
  box.replaceChildren();
  for (const f of v.by_field) {
    const track = el("div", { class: "track", style: `height:${8 + models.length * 9}px` });
    models.forEach((m, i) => {
      const val = f.scores[m.model];
      if (val == null) return;
      const dot = el("div", { class: "dot", tabindex: "0", style: `left:${val * 100}%;top:${1 + i * 9}px;background:${seriesColor(modelSlot(m.model))}` });
      bindTip(dot, `${f.field} (${f.n} postings)`, [{ color: seriesColor(modelSlot(m.model)), value: val.toFixed(2), label: shortName(m.model) }]);
      track.append(dot);
    });
    const row = el("div", { class: "row" });
    row.append(el("div", { class: "lab" }, `${f.field} (n=${f.n})`), track);
    box.append(row);
  }
  const axis = el("div", { class: "axis-row" });
  const ticks = el("div", { class: "ticks" });
  [0, 0.25, 0.5, 0.75, 1].forEach((t) => ticks.append(el("span", { style: `left:${t * 100}%` }, t.toFixed(2))));
  axis.append(el("div"), ticks);
  box.append(axis);
  dataTable("t-model-field", ["Job field", "Postings", ...models.map((m) => shortName(m.model))],
    v.by_field.map((f) => [f.field, String(f.n), ...models.map((m) => (f.scores[m.model] == null ? "–" : f.scores[m.model].toFixed(2)))]),
    [1, 2, 3, 4, 5]);
}

/* ---------- postings table ---------- */
const COLS = [
  { key: "title", head: "Job title" }, { key: "source", head: "Employer" }, { key: "field", head: "Field" },
  { key: "city", head: "City" }, { key: "type", head: "Type" }, { key: "pay", head: "Pay $/h", num: true },
  { key: "closing", head: "Closes", num: true }, { key: "first", head: "First seen", num: true },
];
function renderTable(open) {
  const q = state.search.trim().toLowerCase();
  let rows = q ? open.filter((x) => [x.title, x.source, x.city, x.field].some((v) => v && v.toLowerCase().includes(q))) : open;
  const { key, dir } = state.sort;
  rows = [...rows].sort((a, b) => {
    const va = a[key], vb = b[key];
    if (va == null && vb == null) return 0;
    if (va == null) return 1;          // blanks always last
    if (vb == null) return -1;
    return (typeof va === "number" ? va - vb : String(va).localeCompare(String(vb))) * dir;
  });
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  state.page = Math.min(state.page, pages - 1);
  const slice = rows.slice(state.page * PAGE_SIZE, (state.page + 1) * PAGE_SIZE);

  const table = el("table", { class: "postings" });
  const head = el("tr");
  for (const c of COLS) {
    const th = el("th", c.num ? { class: "num" } : {});
    const sorted = key === c.key;
    th.setAttribute("aria-sort", sorted ? (dir > 0 ? "ascending" : "descending") : "none");
    const b = el("button", { type: "button" }, `${c.head}${sorted ? (dir > 0 ? " ▲" : " ▼") : ""}`);
    b.addEventListener("click", () => {
      state.sort = { key: c.key, dir: sorted ? -dir : 1 };
      state.page = 0;
      renderTable(open);
    });
    th.append(b);
    head.append(th);
  }
  const thead = el("thead"); thead.append(head); table.append(thead);
  const body = el("tbody");
  for (const x of slice) {
    const tr = el("tr");
    const t = el("td");
    if (x.url && /^https?:\/\//i.test(x.url)) t.append(el("a", { href: x.url, target: "_blank", rel: "noopener" }, x.title));
    else t.textContent = x.title;
    tr.append(t, el("td", {}, x.source), el("td", {}, x.field), el("td", {}, x.city || ""), el("td", {}, x.type || ""),
      el("td", { class: "num" }, fmtPay(x.pay)), el("td", { class: "num" }, x.closing ? fmtDate(x.closing, true) : ""),
      el("td", { class: "num" }, fmtDate(x.first, true)));
    body.append(tr);
  }
  table.append(body);
  $("postings-table").replaceChildren(rows.length ? table : el("div", { class: "empty" }, "No open postings match."));
  $("table-count").textContent = `${NF.format(rows.length)} open posting${rows.length === 1 ? "" : "s"}`;
  $("page-info").textContent = `Page ${state.page + 1} of ${pages}`;
  $("prev").disabled = state.page === 0;
  $("next").disabled = state.page >= pages - 1;
}

/* ---------- wiring ---------- */
function render() {
  const rows = filtered();
  const open = rows.filter((x) => !x.closed);
  const pStart = periodStart();
  renderTiles(rows, open, pStart);
  renderTrend(rows, pStart);
  renderComposition(open);
  renderPay(open);
  renderDuration(rows, open, pStart);
  renderSkills();
  renderTable(open);
  const bits = [state.employer, state.field].filter(Boolean);
  $("filter-note").textContent = bits.length ? `Showing ${bits.join(" · ")}` : "";
}

function fillSelect(id, values) {
  const s = $(id);
  for (const v of values) s.append(el("option", { value: v }, v));
}

async function main() {
  document.body.classList.add("loading");
  try {
    D = await load();
  } catch (err) {
    const box = $("load-error");
    box.textContent = `The data files couldn't be loaded (${err.message}). If you opened index.html straight from disk, serve the folder instead, e.g. "python -m http.server".`;
    box.hidden = false;
    document.body.classList.remove("loading");
    return;
  }
  const open = D.postings.filter((x) => !x.closed);
  fillSelect("f-employer", [...countBy(open, "source")].sort((a, b) => b[1] - a[1]).map(([k]) => k));
  fillSelect("f-field", [...new Set(D.postings.map((x) => x.field))].sort());
  const run = D.meta.last_run;
  $("updated").textContent = run
    ? `Last updated ${fmtDate(run.run_date, true)}${run.sources_failed?.length ? "" : `, all ${run.sources_ok.length} employers collected`}.`
    : "";
  if (run?.sources_failed?.length) {
    const box = $("load-error");
    box.textContent = `The last scrape couldn't reach: ${run.sources_failed.join(", ")}. Their postings keep the status from the previous run.`;
    box.hidden = false;
  }
  $("built").textContent = `Data built ${D.meta.generated_at.replace("T", " ").replace("Z", " UTC")}.`;

  const onFilter = (key) => (e) => { state[key] = e.target.value; state.page = 0; render(); };
  $("f-employer").addEventListener("change", onFilter("employer"));
  $("f-field").addEventListener("change", onFilter("field"));
  $("f-period").addEventListener("change", onFilter("period"));
  let t;
  $("search").addEventListener("input", (e) => {
    clearTimeout(t);
    t = setTimeout(() => { state.search = e.target.value; state.page = 0; renderTable(filtered().filter((x) => !x.closed)); }, 150);
  });
  $("prev").addEventListener("click", () => { state.page--; renderTable(filtered().filter((x) => !x.closed)); });
  $("next").addEventListener("click", () => { state.page++; renderTable(filtered().filter((x) => !x.closed)); });
  let rt, lastW = window.innerWidth;
  window.addEventListener("resize", () => {
    if (window.innerWidth === lastW) return;
    lastW = window.innerWidth;
    clearTimeout(rt);
    rt = setTimeout(() => renderTrend(filtered(), periodStart()), 150);
  });
  window.addEventListener("scroll", hideTip, { passive: true });

  render();
  renderModel();
  document.body.classList.remove("loading");
}

main();
