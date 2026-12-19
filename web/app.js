const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const inr = (x) => (x < 0 ? "−" : "") + "₹" + Math.abs(Math.round(x)).toLocaleString("en-IN");
const fdate = (s) => new Date(s + "T00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const api = async (path, opts = {}) => {
  const r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail;
    throw new Error(Array.isArray(d) ? d.map((x) => x.msg).join("; ") : d || r.statusText);
  }
  return r.json();
};
let S = null;

// ---------- odometer: digits roll into place ----------
function odometer(el, value) {
  const text = inr(value);
  if (calm) { el.textContent = text; return; }
  el.classList.remove("rolled");
  el.innerHTML = `<span class="sr">${text}</span><span aria-hidden="true">` + [...text].map((ch, i) => /\d/.test(ch)
    ? `<span class="od" aria-hidden="true"><span class="od-col" style="--d:${ch};--k:${i}">${"0123456789".split("").map((n) => `<span>${n}</span>`).join("")}</span></span>`
    : `<span class="od-sep">${ch}</span>`).join("") + "</span>";
  requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("rolled")));
}

// ---------- count-up ----------
function countTo(el, value, fmt = inr, ms = 1400) {
  if (calm) { el.textContent = fmt(value); return; }
  const from = el._v || 0, t0 = performance.now();
  const step = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - k, 4);
    el.textContent = fmt(from + (value - from) * e);
    if (k < 1) requestAnimationFrame(step); else el._v = value;
  };
  requestAnimationFrame(step);
}

// ---------- tabs with gliding pill ----------
const nav = document.querySelector(".pill"), glide = document.querySelector(".glide"), main = document.querySelector("main");
function moveGlide(b) {
  glide.style.width = b.offsetWidth + "px";
  glide.style.transform = `translateX(${b.offsetLeft}px)`;
}
const order = [...nav.querySelectorAll("button")].map((x) => x.dataset.tab);
function stagger(tab) {
  // every block (and every row inside a list) arrives a beat after the one before it
  let i = 0;
  tab.querySelectorAll(":scope > *, .rows > .it, .stack > *, .facts > div, .cols > div > *").forEach((el) => el.style.setProperty("--i", i++));
}
let leaving = null;
function showTab(name) {
  const cur = document.querySelector(".tab.on:not(.leaving)"), next = $(name);
  if (!cur || cur === next) return;
  nav.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.tab === name));
  moveGlide(nav.querySelector(`[data-tab="${name}"]`));
  if (leaving) leaving._done();   // a quick second tap: settle the previous switch at once

  // the old screen stays on top of the new one for a moment: it sinks back and blurs while the new one rises into focus
  // keep what's on screen in place after we jump to the top of the new screen
  const y = cur.getBoundingClientRect().top - main.getBoundingClientRect().top - scrollY;
  Object.assign(cur.style, { position: "absolute", top: y + "px", left: cur.offsetLeft + "px", width: cur.offsetWidth + "px" });
  cur.classList.add("leaving");
  cur._done = done;
  leaving = cur;
  window.scrollTo({ top: 0, behavior: "auto" });
  stagger(next);
  next.classList.add("on");
  if (name === "health" && S) renderHealth();
  // charts are drawn once the screen has started moving, so the swap itself stays smooth
  if (name === "forecast" && S) setTimeout(() => ridges($("ridges"), S.forecast), 260);
  if (name === "whatif" && S) setTimeout(runWhatif, 260);
  if (calm) { done(); return; }

  const ease = "cubic-bezier(.32,.72,0,1)";
  cur.animate([{ opacity: 1, transform: "scale(1)" }, { opacity: 0, transform: "scale(.965)" }],
    { duration: 380, easing: ease, fill: "forwards" }).onfinish = () => { if (cur.classList.contains("leaving")) done(); };
  next.animate([{ opacity: 0, transform: "scale(1.025)" }, { opacity: 1, transform: "scale(1)" }],
    { duration: 620, easing: ease, delay: 40, fill: "backwards" });

  function done() {
    if (!cur.classList.contains("leaving")) return;
    cur.classList.remove("leaving");
    if (nav.querySelector("button.on").dataset.tab !== cur.id) cur.classList.remove("on");   // unless the user came straight back
    cur.getAnimations().forEach((a) => a.cancel());
    cur.removeAttribute("style");
    if (leaving === cur) leaving = null;
  }
}
nav.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
addEventListener("resize", () => { moveGlide(nav.querySelector("button.on")); if (S && $("forecast").classList.contains("on")) ridges($("ridges"), S.forecast); });
requestAnimationFrame(() => moveGlide(nav.querySelector("button.on")));

// ---------- spending colours (Apple Card-style) ----------
const CAT = {
  "Food & Dining": "#FF9F0A", "Groceries": "#30D158", "Shopping": "#BF5AF2", "Travel": "#0A84FF", "Fuel": "#FF453A",
  "Bills & Utilities": "#64D2FF", "Entertainment & Subscriptions": "#FF375F", "Health & Fitness": "#FFD60A",
  "Rent": "#5E5CE6", "Loan EMI": "#AC8E68", "Cash": "#98989D", "Transfers": "#A2845E", "Other": "#8E8E93",
  "Income": "#62E6C4", "Investments": "#40C8E0", "Card bill payment": "#8E8E93",
};
const catColor = (c) => CAT[c] || "#8E8E93";

// ---------- card: spring tilt + flip, one animation loop ----------
const card = $("ccard"), sheen = $("sheen");
let tx = 0, ty = 0, cx = 0, cy = 0, flip = 0, cflip = 0, running = false;
function tick() {
  const k = calm ? 1 : 0.12;                 // ease toward the target each frame
  cx += (tx - cx) * k; cy += (ty - cy) * k; cflip += (flip - cflip) * (calm ? 1 : 0.1);
  card.style.transform = `rotateY(${cflip + cx * 16}deg) rotateX(${-cy * 12}deg)`;
  sheen.style.setProperty("--shx", `${50 - cx * 60}%`);
  if (Math.abs(tx - cx) + Math.abs(ty - cy) + Math.abs(flip - cflip) > 0.01) requestAnimationFrame(tick); else running = false;
}
const kick = () => { if (!running) { running = true; requestAnimationFrame(tick); } };
$("cardwrap").addEventListener("pointermove", (e) => {
  if (calm || e.pointerType === "touch") return;
  const r = card.getBoundingClientRect();
  tx = (e.clientX - r.left) / r.width - 0.5; ty = (e.clientY - r.top) / r.height - 0.5; kick();
});
$("cardwrap").addEventListener("pointerleave", () => { tx = ty = 0; kick(); });
if (!calm) addEventListener("deviceorientation", (e) => {
  if (e.gamma == null || !$("home").classList.contains("on") || matchMedia("(pointer:fine)").matches) return;
  tx = Math.max(-0.5, Math.min(0.5, e.gamma / 50));
  ty = Math.max(-0.5, Math.min(0.5, ((e.beta ?? 45) - 45) / 50));
  kick();
});
card.addEventListener("click", () => {
  flip = flip ? 0 : 180; card.setAttribute("aria-pressed", String(!!flip)); kick();
});

function renderCard() {
  const c = S.card, cats = Object.entries(S.this_month).filter(([, v]) => v > 0);
  const total = cats.reduce((a, [, v]) => a + v, 0) || 1;
  // colour glow on the metal: one soft light per top category, sized by its share
  const spots = [[18, 28], [82, 22], [74, 84], [26, 82], [50, 52]];
  $("glow").style.background = cats.slice(0, 5).map(([k, v], i) =>
    `radial-gradient(circle at ${spots[i][0]}% ${spots[i][1]}%, ${catColor(k)} 0, transparent ${Math.round(22 + 45 * (v / total))}%)`).join(",") || "none";
  $("segbar").innerHTML = cats.map(([k]) => `<i style="background:${catColor(k)}"></i>`).join("");
  requestAnimationFrame(() => requestAnimationFrame(() =>
    $("segbar").querySelectorAll("i").forEach((el, i) => (el.style.width = (cats[i][1] / total) * 100 + "%"))));
  $("cardcats").innerHTML = cats.slice(0, 6).map(([k, v]) =>
    `<div class="cat"><i style="background:${catColor(k)}"></i><span>${esc(k)}</span><b>${inr(v)}</b></div>`).join("") || `<p class="muted">No spending yet this month.</p>`;
  $("cattotal").textContent = inr(total);
  if (c.has_card) {
    $("cardno").textContent = "••••  ••••  ••••  " + c.last4;
    countTo($("cardcycle"), c.billed_due || c.current_cycle);
    $("carduset").textContent = `${Math.round((c.utilisation || 0) * 100)}% of ${inr(c.limit)} limit used`;
    $("carddue").textContent = `${c.billed_due ? "bill due" : "due"} ${fdate(c.due_date)}`;
  }
}

// ---------- hero: expected balance as one platinum line on glossy black ----------
function ridges(svg, fc, base = null) {
  const box = svg.getBoundingClientRect(), W = Math.round(box.width) || 1100, H = Math.round(box.height) || 220, n = fc.days.length;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const lo = Math.min(...fc.p10, ...(base ? base.p50 : []), 0), hi = Math.max(...fc.p90, ...(base ? base.p50 : [])) * 1.08, top = 18, bot = 28;
  const X = (i) => (i / (n - 1)) * (W - 8) + 4, Y = (v) => top + (1 - (v - lo) / (hi - lo)) * (H - top - bot);
  // gentle curve through the daily points
  const curve = (a) => a.reduce((d, v, i) => {
    if (!i) return `M${X(0)} ${Y(v)}`;
    const x0 = X(i - 1), y0 = Y(a[i - 1]), x1 = X(i), y1 = Y(v), mx = (x0 + x1) / 2;
    return d + ` C${mx} ${y0} ${mx} ${y1} ${x1} ${y1}`;
  }, "");
  const band = curve(fc.p90) + " " + fc.p10.slice().reverse().map((v, j) => `L${X(n - 1 - j)} ${Y(v)}`).join(" ") + " Z";
  const pays = fc.events.filter((e) => e.amount > 0 && e.account === "bank" && fc.days.includes(e.date));
  const si = fc.first_stress_date ? fc.days.indexOf(fc.first_stress_date) : -1;
  let ticks = "";
  for (let i = 0; i < n; i += W < 520 ? 30 : 15) ticks += `<text x="${X(i)}" y="${H - 6}" fill="#6E6E76" font-size="12" text-anchor="${i ? "middle" : "start"}">${fdate(fc.days[i])}</text>`;
  svg.innerHTML = `
    <defs>
      <linearGradient id="plat" x1="0" x2="1"><stop offset="0" stop-color="#8E8E96"/><stop offset=".5" stop-color="#FFFFFF"/><stop offset="1" stop-color="#B9B9C0"/></linearGradient>
      <linearGradient id="under" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF" stop-opacity=".10"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>
      <filter id="soft"><feGaussianBlur stdDeviation="6"/></filter>
    </defs>
    ${ticks}
    <path class="fc-fade" d="${band}" fill="url(#under)"/>
    <line x1="0" x2="${W}" y1="${Y(fc.buffer)}" y2="${Y(fc.buffer)}" stroke="#FF7A66" stroke-opacity=".5" stroke-dasharray="2 6"/>
    ${base ? `<path d="${curve(base.p50)}" fill="none" stroke="#8E8E96" stroke-width="1.6" stroke-dasharray="4 5"/>` : ""}
    <path class="fc-line" d="${curve(fc.p50)}" fill="none" stroke="#FFFFFF" stroke-opacity=".35" stroke-width="6" filter="url(#soft)"/>
    <path class="fc-line" d="${curve(fc.p50)}" fill="none" stroke="url(#plat)" stroke-width="2.2"/>
    <g class="fc-fade">
      ${pays.map((e) => { const i = fc.days.indexOf(e.date); return `<line x1="${X(i)}" x2="${X(i)}" y1="${top}" y2="${H - bot}" stroke="#D9C49A" stroke-opacity=".35"/><circle cx="${X(i)}" cy="${top}" r="3" fill="#D9C49A"/>`; }).join("")}
      ${si >= 0 ? `<circle cx="${X(si)}" cy="${Y(fc.p50[si])}" r="5" fill="#FF7A66"><animate attributeName="r" values="4;8;4" dur="2.4s" repeatCount="indefinite"/></circle>` : ""}
    </g>`;
  if (svg.id === "ridges") $("slabnote").innerHTML = `Expected balance. <span style="color:#D9C49A">Gold lines are paydays.</span>` +
    (si >= 0 ? ` <span style="color:#FF7A66">May dip below ₹3,000 on ${fdate(fc.first_stress_date)}.</span>` : "");
}

// ---------- renderers ----------
const row = (ic, title, sub, amt, cls = "", color = "") =>
  `<div class="it"><div class="ic"${color ? ` style="background:${color}"` : ""}>${esc(ic)}</div><div class="m"><b>${esc(title)}</b><span>${esc(sub)}</span></div><div class="a ${cls}">${esc(amt)}</div></div>`;

async function loadTxns() {
  const [tx, rv] = await Promise.all([api("/api/transactions?limit=4"), api("/api/transactions?review=true&limit=500")]);
  $("txns").innerHTML = tx.map((t) => row(t.name[0], t.name, `${t.category}, ${t.account === "card" ? "card ••" + t.card_last4 : "UPI"}, ${fdate(t.date)}`,
    (t.direction === "credit" ? "+" : "−") + inr(t.amount).replace("−", ""), t.direction === "credit" ? "in" : "", catColor(t.category))).join("") ||
    `<p class="muted">No payments yet. They appear here as bank SMS arrive.</p>`;
  const seen = new Set(), uniq = rv.filter((t) => !seen.has(t.payee) && seen.add(t.payee));
  $("reviewh").style.display = uniq.length ? "" : "none";
  $("review").innerHTML = uniq.map((t) => {
    const n = rv.filter((x) => x.payee === t.payee).length;
    const opts = S.categories.map((c) => `<option ${c === t.suggestion ? "selected" : ""}>${esc(c)}</option>`).join("");
    return `<div class="row-act"><span><b>${esc(t.name)}</b><small>${n} payment${n > 1 ? "s" : ""}, suggested ${esc(t.suggestion || "Other")}</small></span>
      <span class="pick"><select data-id="${t.id}" aria-label="Category for ${esc(t.name)}">${opts}</select><button data-ok="${t.id}" class="go">Save</button></span></div>`;
  }).join("");
  $("review").querySelectorAll("[data-ok]").forEach((b) => b.addEventListener("click", async () => {
    const sel = $("review").querySelector(`select[data-id="${b.dataset.ok}"]`);
    b.disabled = true;
    await api(`/api/transactions/${b.dataset.ok}`, { method: "PATCH", body: JSON.stringify({ category: sel.value }) });
    refresh();
  }));
}

function eomIndex(fc) {
  const t = new Date(S.today + "T00:00"), e = new Date(t.getFullYear(), t.getMonth() + 1, 0);
  const key = `${e.getFullYear()}-${String(e.getMonth() + 1).padStart(2, "0")}-${String(e.getDate()).padStart(2, "0")}`;
  return Math.max(0, fc.days.indexOf(key));
}

function renderHome() {
  const c = S.card, fc = S.forecast, i = eomIndex(fc);
  odometer($("bal"), S.balance);
  const risk = Math.round(fc.stress_probability * 100);
  $("lede").innerHTML = S.balance || fc.days.length ? `About <b>${inr(fc.p50[i])}</b> left by ${fdate(fc.days[i])}. ` +
    (fc.first_stress_date ? `<span class="risk">${risk}% chance</span> of dipping below ₹3,000 around ${fdate(fc.first_stress_date)}.`
      : `<span class="safe">No risky days</span> in the next 90.`) : "Waiting for your first bank SMS.";
  renderCard();
  const al = (a) => `<div class="alert ${a.level}"><b>${esc(a.title)}</b><span>${esc(a.body)}</span></div>`;
  $("alerts").innerHTML = S.alerts.length ? al(S.alerts[0]) + (S.alerts.length > 1 ? `<button class="more" data-go="forecast">${S.alerts.length - 1} more in Forecast</button>` : "") : `<p class="muted">All clear. Nothing needs you right now.</p>`;
  $("allalerts").innerHTML = S.alerts.map(al).join("") || `<p class="muted">All clear.</p>`;
  $("alerts").querySelector("[data-go]")?.addEventListener("click", () => showTab("forecast"));
}

function renderForecast() {
  const fc = S.forecast, i = eomIndex(fc);
  countTo($("fend"), fc.p50[i]);
  $("frange").textContent = `on ${fdate(fc.days[i])}, likely between ${inr(fc.p10[i])} and ${inr(fc.p90[i])}`;
  $("fprob").textContent = Math.round(fc.stress_probability * 100) + "%";
  $("fdate").textContent = fc.first_stress_date ? `first risky day ${fdate(fc.first_stress_date)}` : "no risky days";
  countTo($("f90"), fc.end_p50);
  // a dated timeline: day number on the left, what happens on the right
  $("events").innerHTML = fc.events.filter((e) => e.date <= fc.days[29]).map((e) => {
    const d = new Date(e.date + "T00:00"), inflow = e.amount > 0 && e.account === "bank";
    return `<div class="tl it"><div class="day"><b>${d.getDate()}</b><small>${d.toLocaleDateString("en-IN", { month: "short" })}</small></div>
      <div class="m"><b>${esc(e.label)}</b><span>${e.account === "card" ? "goes on the card bill" : inflow ? "money in" : "from your bank"}</span></div>
      <div class="a ${inflow ? "in" : ""}">${inflow ? "+" : ""}${inr(e.account === "card" ? e.amount : e.amount)}</div></div>`;
  }).join("") || `<p class="muted pad">Nothing scheduled in the next 30 days.</p>`;
  $("recurring").innerHTML = S.recurring.map((r) => row(r.name[0], r.name, `${r.cadence}, next ${fdate(r.next_due)}` +
    (r.price_hike ? `, up from ${inr(r.price_hike.from)}` : ""), (r.direction === "credit" ? "+" : "") + inr(r.amount),
    r.direction === "credit" ? "in" : "", catColor(r.category))).join("");
}

function renderHealth() {
  const h = S.health;
  countTo($("hscore"), h.score, (v) => Math.round(v));
  $("hband").textContent = h.band;
  $("arc").style.strokeDasharray = "0 528";
  requestAnimationFrame(() => requestAnimationFrame(() => ($("arc").style.strokeDasharray = `${(h.score / 100) * 528} 528`)));
  $("indicators").innerHTML = h.indicators.map((i) => {
    const tone = i.score < 40 ? "low" : i.score < 70 ? "mid" : "good";
    return `<div class="ind2 it"><div class="m"><b>${esc(i.label)}</b><span>aim for ${esc(i.target)}</span></div>
      <div class="v"><b>${esc(i.display)}</b><span class="score ${tone}">${i.score}</span></div>
      <div class="meter"><i data-w="${i.score}" class="${tone}"></i></div></div>`;
  }).join("");
  requestAnimationFrame(() => requestAnimationFrame(() => $("indicators").querySelectorAll("i[data-w]").forEach((m) => (m.style.width = m.dataset.w + "%"))));
}

function renderWhatifForm() {
  $("cancels").innerHTML = S.recurring.filter((r) => r.direction === "debit").map((r) =>
    `<label class="row-in"><span class="nm"><i style="background:${catColor(r.category)}"></i>${esc(r.name)}<small>${inr(r.amount)}/${r.cadence === "monthly" ? "mo" : "wk"}</small></span>
     <input type="checkbox" class="sw" value="${esc(r.id)}" aria-label="Stop ${esc(r.name)}"></label>`).join("");
  runWhatif();
}

async function refresh() {
  S = await api("/api/summary");
  stagger(document.querySelector(".tab.on"));
  renderHome(); renderForecast(); renderHealth(); renderWhatifForm();
  await loadTxns();
  stagger(document.querySelector(".tab.on"));
}

// ---------- what-if: results follow every change ----------
const fill = (r) => r.style.setProperty("--p", ((r.value - r.min) / (r.max - r.min)) * 100 + "%");
let wTimer = null, wSeq = 0;
$("wform").addEventListener("input", (e) => {
  if (e.target.id === "w_delay") $("w_delayv").textContent = e.target.value;
  if (e.target.id === "w_inc") $("w_incv").textContent = e.target.value;
  if (e.target.type === "range") fill(e.target);
  clearTimeout(wTimer); wTimer = setTimeout(runWhatif, 280);
});
document.querySelectorAll("#wform input[type=range]").forEach(fill);
async function runWhatif() {
  const body = {
    cancel: [...$("cancels").querySelectorAll("input:checked")].map((x) => x.value),
    new_emi: +$("w_emi").value || null,
    salary_delay_days: +$("w_delay").value,
    income_change_pct: +$("w_inc").value,
  };
  if (+$("w_amt").value > 0) body.purchase = { amount: +$("w_amt").value, date: $("w_date").value || null, card: $("w_card").checked };
  const seq = ++wSeq;
  $("wres").classList.add("busy");
  try {
    const r = await api("/api/whatif", { method: "POST", body: JSON.stringify(body) });
    if (seq !== wSeq) return;                       // a newer change is already on its way
    const b = r.base, s = r.scenario;
    const tile = (label, a, c, fmt, goodUp) => {
      const tone = c === a ? "" : (goodUp ? c > a : c < a) ? "up" : "down";
      return `<div class="tile"><small>${label}</small><b class="${tone}">${fmt(c)}</b><span>${c === a ? "same as today" : "today " + fmt(a)}</span></div>`;
    };
    $("wres").innerHTML =
      tile("Health score", b.score, s.score, (x) => x + "/100", true) +
      tile("Chance of going under ₹3,000", b.stress_probability, s.stress_probability, (x) => Math.round(x * 100) + "%", false) +
      tile("In 90 days", b.end_p50, s.end_p50, inr, true) +
      `<div class="tile"><small>First risky day</small><b>${s.first_stress_date ? fdate(s.first_stress_date) : "None"}</b><span>today ${b.first_stress_date ? fdate(b.first_stress_date) : "none"}</span></div>`;
    ridges($("wchart"), r.forecast, S.forecast);
  } catch (e) { $("wres").innerHTML = `<div class="alert high"><b>Simulation failed</b><span>${esc(e.message)}</span></div>`; }
  $("wres").classList.remove("busy");
}

// ---------- ask ----------
const SUG = ["How much did I spend on food in November?", "Can I afford ₹15,000 on 10 Jan?", "What are my subscriptions?",
  "Balance at end of month?", "Where did my money go last month?", "How am I doing?"];
$("suggest").innerHTML = SUG.map((s) => `<button class="sample">${esc(s)}</button>`).join("");
$("suggest").querySelectorAll("button").forEach((b) => (b.onclick = () => { $("q").value = b.textContent; $("askf").requestSubmit(); }));
$("askf").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (!q) return;
  $("chat").insertAdjacentHTML("beforeend", `<div class="bub me">${esc(q)}</div><div class="bub bot typing" aria-label="Working"><i></i><i></i><i></i></div>`);
  $("ask").classList.add("chatting");
  $("q").value = "";
  const typing = $("chat").lastElementChild;
  typing.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "end" });
  let html;
  try {
    const r = await api("/api/ask", { method: "POST", body: JSON.stringify({ question: q }) });
    const src = r.sources && r.sources.length ? `<details><summary>${r.sources.length} source transactions</summary>${esc(r.sources.join(", "))}</details>` : "";
    html = `${esc(r.answer)}${r.detail ? `<div class="d">${esc(r.detail)}</div>` : ""}${src}`;
  } catch (err) { html = esc(err.message); }
  typing.classList.remove("typing"); typing.removeAttribute("aria-label"); typing.innerHTML = html;
  typing.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "end" });
};

// ---------- add data ----------
const today = () => { const d = new Date(); return `${String(d.getDate()).padStart(2, "0")}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getFullYear()).slice(2)}`; };
const ref = () => String(Math.floor(1e11 + Math.random() * 9e11));
const SAMPLES = {
  "UPI debit (HDFC)": () => `Rs.450.00 debited from A/c XX1234 on ${today()} to VPA swiggy@icici UPI Ref ${ref()}. Avl Bal Rs.${(S.balance - 450).toFixed(2)}`,
  "Card spend": () => `INR 2,499.00 spent on HDFC Bank Card XX5678 at AMAZON on ${today()}. Avl Limit: INR 40,000.00`,
  "SBI UPI": () => `Dear UPI user A/C X9876 debited by 120.0 on date ${new Date().getDate()}Dec26 trf to RAMU TEA STALL Refno ${ref()}. If not u? call 1800111109. -SBI`,
  "ICICI": () => `ICICI Bank Acct XX321 debited for Rs 799.00 on ${new Date().getDate()}-Dec-26; ZEPTO credited. UPI:${ref()}. Call 18002662 for dispute.`,
  "Salary credit": () => `Rs.55,000.00 credited to A/c XX1234 on ${today()} by NEFT from ACME TECHNOLOGIES PVT LTD SALARY. Avl Bal Rs.${(S.balance + 55000).toFixed(2)}`,
  "OTP (ignored)": () => `482913 is your OTP for txn of Rs.1,299.00. Do not share it with anyone.`,
};
$("samples").innerHTML = Object.keys(SAMPLES).map((k) => `<button class="sample">${esc(k)}</button>`).join("");
$("samples").querySelectorAll("button").forEach((b) => (b.onclick = () => ($("smsbody").value = SAMPLES[b.textContent]())));
$("smsgo").onclick = async () => {
  const body = $("smsbody").value.trim();
  if (body.length < 5) return;
  try {
    const r = await api("/api/sms", { method: "POST", body: JSON.stringify({ body }) });
    if (r.stored) {
      const t = r.txn, f = (k, v) => v ? `<div><small>${k}</small><b>${esc(v)}</b></div>` : "";
      $("smsout").innerHTML = `<div class="receipt"><div class="r-top"><span class="dot" style="background:${catColor(t.category)}"></span><b>${t.direction === "credit" ? "+" : "−"}${inr(t.amount).replace("−", "")}</b><span>Saved</span></div>
        <div class="r-grid">${f("Paid to", t.payee)}${f("Category", t.needs_review ? `${t.suggestion}? Confirm above` : t.category)}${f("Account", t.account === "card" ? "Card ••" + t.card_last4 : "Bank / UPI")}${f("Date", fdate(t.date))}${t.balance != null ? f("Balance after", inr(t.balance)) : ""}</div></div>`;
      refresh();
    } else $("smsout").innerHTML = `<div class="receipt muted-r"><b>Not saved</b><span>${esc(r.reason === "duplicate" ? "Already recorded" : "This isn't a payment message, so it's ignored")}</span></div>`;
  } catch (e) { $("smsout").innerHTML = `<div class="receipt muted-r"><b>Couldn't read it</b><span>${esc(e.message)}</span></div>`; }
};
$("csv").onchange = async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  const r = await fetch("/api/statement", { method: "POST", body: fd });
  const j = await r.json();
  $("csvout").textContent = r.ok ? `Added ${j.added} payments, skipped ${j.skipped} already known.` : "Upload failed: " + (j.detail || r.statusText);
  refresh();
};
$("reset").onclick = async () => {
  if (!confirm("Rebuild the demo data? Your labels and added SMS will be cleared.")) return;
  await api("/api/demo/reset", { method: "POST" });
  refresh();
};

// ---------- inside the Android app: phone-only actions ----------
// The app injects `CashCompassApp`; on desktop it doesn't exist and the panel stays hidden.
if (window.CashCompassApp) {
  $("phonepanel").hidden = false;
  $("ph_import").onclick = () => CashCompassApp.importSms();
  $("ph_server").onclick = () => CashCompassApp.editServer();
}

history.scrollRestoration = "manual";  // always open at the top
// if the laptop isn't reachable yet (server stopped, USB link reset), keep trying quietly and recover on its own
function boot() {
  refresh().catch(() => {
    $("alerts").innerHTML = `<div class="alert high"><b>Connecting to CashCompass…</b><span>Can't reach the server yet. Retrying every few seconds. On the laptop, run start-cashcompass.ps1.</span></div>`;
    setTimeout(boot, 3000);
  });
}
boot();
