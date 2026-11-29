/* Training Report dashboard. Works against the local API, or as a static snapshot when
   window.__REPORT__ is embedded (python -m backend.export). */
(function () {
  const STATIC = !!window.__REPORT__;
  const CLOUD = !!window.__CLOUD__; // hosted: snapshot data + live soreness API
  const state = { data: null, days: 90, bodyMode: "soreness", selected: null, charts: [] };
  const $ = (s) => document.querySelector(s);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const fmt = (v, d = 0) => (v == null || isNaN(v) ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d }));
  const mean = (a) => { const x = a.filter((v) => v != null); return x.length ? x.reduce((s, v) => s + v, 0) / x.length : null; };
  const sum = (a) => a.reduce((s, v) => s + (v || 0), 0);
  const todayISO = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
  const dayDiff = (a, b) => Math.round((new Date(a + "T12:00:00") - new Date(b + "T12:00:00")) / 86400000);
  const shortDate = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pace = (s) => (s ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}` : "–");
  const rolling = (arr, n) => arr.map((_, i) => mean(arr.slice(Math.max(0, i - n + 1), i + 1)));

  // ---------- storage (theme + static-mode soreness) ----------
  const store = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode */ } },
  };

  // ---------- data ----------
  async function load() {
    if (CLOUD) {
      state.data = structuredClone(window.__REPORT__);
      try { const r = await fetch("/api/soreness"); if (r.ok) state.data.soreness = await r.json(); } catch { /* keep snapshot copy */ }
    } else if (STATIC) {
      state.data = structuredClone(window.__REPORT__);
      const local = store.get("fr.soreness") || [];
      state.data.soreness = [...local, ...state.data.soreness];
    } else {
      const r = await fetch("/api/report?days=365");
      state.data = await r.json();
    }
    render();
  }

  async function saveSoreness(entry) {
    if (CLOUD) {
      const r = await fetch("/api/soreness", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(entry) });
      if (!r.ok) { banner("Could not save: " + esc(await r.text())); return; }
      state.data.soreness.unshift(await r.json()); render();
    } else if (STATIC) {
      const local = store.get("fr.soreness") || [];
      const row = { ...entry, id: "local-" + Date.now() };
      local.unshift(row); store.set("fr.soreness", local);
      state.data.soreness.unshift(row);
      render();
    } else {
      const r = await fetch("/api/soreness", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(entry) });
      if (!r.ok) { banner("Could not save: " + (await r.text())); return; }
      await load();
    }
  }
  async function deleteSoreness(id) {
    if (CLOUD) {
      await fetch("/api/soreness/" + id, { method: "DELETE" });
      state.data.soreness = state.data.soreness.filter((s) => s.id !== id); render();
    } else if (String(id).startsWith("local-")) {
      store.set("fr.soreness", (store.get("fr.soreness") || []).filter((s) => s.id !== id));
      state.data.soreness = state.data.soreness.filter((s) => s.id !== id);
      render();
    } else if (!STATIC) {
      await fetch("/api/soreness/" + id, { method: "DELETE" });
      await load();
    }
  }

  function banner(html, show = true) { const b = $("#banner"); b.innerHTML = html; b.hidden = !show; }

  // ---------- render ----------
  function render() {
    const D = state.data;
    const start = addDays(D.range.end, -(state.days - 1));
    const daily = D.daily.filter((d) => d.date >= start);
    const weekly = D.weekly.filter((w) => w.week >= addDays(start, -6));
    const runs = D.runs.filter((r) => r.date >= start);
    state.charts.forEach((c) => c.destroy()); state.charts = [];
    Chart.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", sans-serif';
    Chart.defaults.font.size = 11;
    Chart.defaults.color = css("--ink-2");
    Chart.defaults.borderColor = css("--grid");

    $("#subtitle").textContent = `${shortDate(start)} – ${shortDate(D.range.end)} · updated ${D.generated.replace("T", " ")}`;
    if (D.demo) banner("<b>Demo data.</b> Add your keys to <code>.env</code> and press Sync to load your own COROS, Strava, Hevy and MacroFactor data.");
    else if (CLOUD) banner(`Data from ${esc(D.generated.replace("T", " "))} · refreshes every 3 hours. New soreness entries show on the map now and count towards readiness and insights after the next refresh.`, true);
    else if (STATIC) banner(`<b>Snapshot</b> from ${esc(D.generated.replace("T", " "))}. Soreness you log here is saved in this browser only.`);
    else $("#banner").hidden = true;

    renderTiles(D, daily);
    renderReadiness(D.readiness);
    renderInsights(D.insights);
    renderBody();
    renderLoad(daily);
    renderCalendar(D.daily);
    renderWeekly(weekly);
    renderRunning(daily, runs);
    renderLifts(D.lifts, start);
    renderRecovery(daily);
    renderNutrition(daily);
    renderTables(runs);
    renderFooter(D);
  }

  // ---------- tiles ----------
  function spark(canvas, values, color) {
    const v = values.filter((x) => x != null);
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    const g = canvas.getContext("2d"); g.scale(dpr, dpr);
    if (v.length < 2) return;
    const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1;
    g.strokeStyle = color; g.lineWidth = 1.5; g.lineJoin = "round"; g.beginPath();
    v.forEach((x, i) => { const px = (i / (v.length - 1)) * (w - 2) + 1, py = h - 2 - ((x - lo) / span) * (h - 4); i ? g.lineTo(px, py) : g.moveTo(px, py); });
    g.stroke();
  }

  function renderTiles(D, daily) {
    const all = D.daily;
    const last = (n, k) => all.slice(-n).map((d) => d[k]);
    const prev = (n, k) => all.slice(-2 * n, -n).map((d) => d[k]);
    const now = all[all.length - 1] || {};
    const ago28 = all[all.length - 29] || {};
    const wTrend = [...all].reverse().find((d) => d.weight_trend)?.weight_trend;
    const wTrend28 = all.slice(-29).find((d) => d.weight_trend)?.weight_trend;
    const prot7 = mean(last(7, "protein"));
    const vo2 = [...all].reverse().find((d) => d.vo2max)?.vo2max;
    const tsbZone = (t) => (t < -30 ? "overreaching" : t < -10 ? "productive" : t <= 5 ? "neutral" : "fresh");
    const delta = (a, b, unit = "", d = 0, goodUp = true) => {
      if (a == null || b == null) return "";
      const x = a - b; const cls = (x > 0) === goodUp && Math.abs(x) > 0 ? "up" : "";
      return `<span class="delta ${cls}">${x >= 0 ? "▲" : "▼"} ${fmt(Math.abs(x), d)}${unit}</span>`;
    };
    const tiles = [
      ["Fitness (42-day load)", fmt(now.ctl), "", delta(now.ctl, ago28.ctl, " vs 4 wks ago"), daily.map((d) => d.ctl)],
      ["Form", (now.tsb > 0 ? "+" : "") + fmt(now.tsb), tsbZone(now.tsb), "", daily.map((d) => d.tsb)],
      ["Running · 7 days", fmt(sum(last(7, "run_km")), 1), "km", delta(sum(last(7, "run_km")), sum(prev(7, "run_km")), " km vs prior 7", 1), daily.map((d) => d.run_km)],
      ["Working sets · 7 days", fmt(sum(last(7, "gym_sets"))), "sets", delta(sum(last(7, "gym_sets")), sum(prev(7, "gym_sets")), " vs prior 7"), daily.map((d) => d.gym_sets)],
      ["HRV · 7-day avg", fmt(mean(last(7, "hrv"))), "ms", delta(mean(last(7, "hrv")), mean(last(28, "hrv")), " vs 28-day"), rolling(daily.map((d) => d.hrv), 7)],
      ["Resting HR · 7-day avg", fmt(mean(last(7, "rhr"))), "bpm", delta(mean(last(7, "rhr")), mean(last(28, "rhr")), " vs 28-day", 0, false), rolling(daily.map((d) => d.rhr), 7)],
      ["Sleep · 7-day avg", fmt(mean(last(7, "sleep_h")), 1), "h", "", rolling(daily.map((d) => d.sleep_h), 7)],
      ["Weight trend", fmt(wTrend, 1), "kg", delta(wTrend, wTrend28, " kg in 4 wks", 1, false), daily.map((d) => d.weight_trend)],
      ["Calories · 7-day avg", fmt(mean(last(7, "calories"))), "kcal", mean(last(7, "cal_target")) ? `<span class="delta">target ${fmt(mean(last(7, "cal_target")))}</span>` : "", rolling(daily.map((d) => d.calories), 7)],
      ["Protein · 7-day avg", fmt(prot7), "g", wTrend && prot7 ? `<span class="delta">${fmt(prot7 / wTrend, 1)} g/kg bodyweight</span>` : "", rolling(daily.map((d) => d.protein), 7)],
      ["VO₂max (COROS)", fmt(vo2, 1), "", "", daily.map((d) => d.vo2max)],
      ["Steps · 7-day avg", fmt(mean(last(7, "steps"))), "", "", rolling(daily.map((d) => d.steps), 7)],
    ];
    $("#tiles").innerHTML = tiles.map(([l, v, u, dl]) =>
      `<div class="tile"><div class="label">${l}</div><div class="value">${v}<small>${u}</small></div>${dl || '<span class="delta">&nbsp;</span>'}<canvas></canvas></div>`).join("");
    [...document.querySelectorAll(".tile canvas")].forEach((c, i) => spark(c, tiles[i][4], css("--ink-2")));
  }

  // ---------- readiness + insights ----------
  function renderReadiness(R) {
    if (!R || R.score == null) { $("#readiness").innerHTML = '<p class="hint">Needs a few days of COROS data.</p>'; return; }
    const r = 52, c = 2 * Math.PI * r, frac = R.score / 100;
    const label = R.score >= 70 ? "Ready to train hard" : R.score >= 50 ? "Train as planned, watch intensity" : "Prioritise recovery";
    $("#readiness").innerHTML = `<div class="readiness">
      <svg class="ring" viewBox="0 0 120 120" role="img" aria-label="Readiness ${R.score} of 100">
        <circle cx="60" cy="60" r="${r}" fill="none" stroke="${css("--surface-2")}" stroke-width="10"/>
        <circle cx="60" cy="60" r="${r}" fill="none" stroke="${css("--ink")}" stroke-width="10" stroke-linecap="round"
          stroke-dasharray="${c * frac} ${c}" transform="rotate(-90 60 60)"/>
        <text x="60" y="62" text-anchor="middle" font-size="30" font-weight="650" fill="${css("--ink")}">${R.score}</text>
        <text x="60" y="80" text-anchor="middle" font-size="10" fill="${css("--ink-2")}">of 100</text>
      </svg>
      <div class="comp"><b>${label}</b>${R.components.map((k) => `
        <div class="comp-row"><span>${esc(k.name)}<span class="d">${esc(k.detail)}</span></span>
        <div class="bar"><i style="width:${k.score}%"></i></div><span>${k.score}</span></div>`).join("")}
      </div></div>`;
  }

  function renderInsights(list) {
    const icon = { warning: "!", critical: "!", good: "✓", info: "i" };
    const word = { warning: "Warning", critical: "Attention", good: "Good", info: "Info" };
    $("#insights").innerHTML = list.length ? list.map((i) =>
      `<li><span class="ic ${i.level}" title="${word[i.level]}" aria-label="${word[i.level]}">${icon[i.level]}</span><div><b>${esc(i.title)}</b><span>${esc(i.detail)}</span></div></li>`).join("")
      : '<li><span class="ic good">✓</span><div><b>Nothing flagged</b><span>Load, recovery and nutrition look balanced.</span></div></li>';
  }

  // ---------- body map ----------
  const HOT = () => [0, 1, 2, 3, 4, 5, 6].map((i) => css(`--hot-${i}`));
  const SEQ = () => [0, 1, 2, 3, 4, 5, 6].map((i) => css(`--seq-${i}`));
  const LEG = new Set(["quadriceps", "hamstrings", "calves", "glutes", "knee", "shin", "ankle", "foot", "hip_flexors", "adductors", "abductors"]);

  function sorenessNow(region, side) {
    const today = state.data.range.end;
    let best = 0;
    for (const s of state.data.soreness) {
      if (s.region !== region || !(s.side === side || s.side === "both" || side === "both")) continue;
      const age = dayDiff(today, s.date);
      if (age < 0 || age > 3) continue;
      best = Math.max(best, s.level * (1 - age * 0.25)); // fades over ~4 days unless re-logged
    }
    return best;
  }
  const painFlag = (region, side) => state.data.soreness.some((s) => s.region === region && (s.kind === "pain" || s.kind === "injury")
    && (s.side === side || s.side === "both") && dayDiff(state.data.range.end, s.date) <= 7);
  const VOL_STEPS = [1, 4, 7, 10, 15, 20];
  const volBucket = (v, mult) => { let i = 0; VOL_STEPS.forEach((t, k) => { if (v >= t * mult) i = k + 1; }); return i; };

  function renderBody() {
    const mode = state.bodyMode, D = state.data;
    const mult = mode === "volume28" ? 4 : 1;
    const sets = mode === "volume28" ? D.muscle_sets_28d : D.muscle_sets_7d;
    const tip = $("#tip") || Object.assign(document.body.appendChild(document.createElement("div")), { id: "tip", className: "tip", hidden: true });
    BodyMap.render($("#bodymap"), {
      fill: (r, s) => {
        if (mode === "soreness") { const v = sorenessNow(r, s); return HOT()[v <= 0 ? 0 : Math.min(6, Math.ceil(v / 10 * 6))]; }
        return SEQ()[volBucket(sets[r] || 0, mult)];
      },
      pain: painFlag,
      selected: state.selected,
      onSelect: (region, side) => { state.selected = { region, side }; renderBody(); },
      tooltip: (ev, r, s) => {
        if (!ev) { tip.hidden = true; return; }
        const name = (BodyMap.PAIRED.has(r) ? s + " " : "") + BodyMap.LABELS[r].toLowerCase();
        const sore = sorenessNow(r, s);
        tip.innerHTML = `<b>${esc(name[0].toUpperCase() + name.slice(1))}</b><br>` +
          (mode === "soreness" ? (sore ? `Soreness ${fmt(sore, 1)}/10 (fading)` : "Nothing logged recently") : `${fmt(sets[r] || 0, 1)} working sets`) +
          (painFlag(r, s) ? "<br>Pain logged in last 7 days" : "");
        tip.hidden = false; tip.style.left = ev.clientX + 12 + "px"; tip.style.top = ev.clientY + 12 + "px";
      },
    });
    const ramp = mode === "soreness" ? HOT() : SEQ();
    const labels = mode === "soreness" ? ["none", "", "", "", "", "", "10/10"] : ["0", "", "", "", "", "", `${VOL_STEPS[5] * mult}+ sets`];
    $("#bodyLegend").innerHTML = ramp.map((c, i) => `${labels[i] && i === 0 ? `<span>${labels[i]}</span>` : ""}<i style="background:${c}"></i>${labels[i] && i > 0 ? `<span>${labels[i]}</span>` : ""}`).join("")
      + '<span class="pain-key"><i></i>pain or injury, last 7 days</span>';
    renderPanel();
  }

  function renderPanel() {
    const P = $("#musclePanel"), D = state.data;
    if (!state.selected) {
      const recent = D.soreness.filter((s) => dayDiff(D.range.end, s.date) <= 3);
      P.innerHTML = `<h3>How does your body feel?</h3><p class="muted">Select a region on the figure to log soreness, tightness or pain (0–10). Entries fade from the map over about four days, so log again if it persists.</p>
        <h3 style="margin-top:14px;font-size:13px">Logged in the last 3 days</h3>
        <ul class="hist">${recent.length ? recent.map((s) => `<li><span>${shortDate(s.date)} · ${esc(BodyMap.LABELS[s.region] || s.region)}${s.side !== "both" ? " (" + s.side + ")" : ""}</span><span>${s.level}/10 <span class="tag ${s.kind}">${s.kind}</span></span></li>`).join("") : "<li><span class='muted'>Nothing logged</span></li>"}</ul>`;
      return;
    }
    const { region, side } = state.selected;
    const paired = BodyMap.PAIRED.has(region);
    const today = D.range.end;
    const sets72 = sum([0, 1, 2].map((i) => (D.muscle_by_day[addDays(today, -i)] || {})[region] || 0));
    const km72 = sum([0, 1, 2].map((i) => D.run_km_by_day[addDays(today, -i)] || 0));
    const hist = D.soreness.filter((s) => s.region === region);
    const name = BodyMap.LABELS[region];
    const f = { level: 3, kind: BodyMap.JOINTS.has(region) ? "pain" : "doms", side: paired ? side : "both" };
    const desc = (l) => (l === 0 ? "none" : l <= 3 ? "mild" : l <= 6 ? "moderate" : l <= 8 ? "strong" : "severe");
    P.innerHTML = `<div class="card-h" style="margin:0"><h3>${esc(name)}</h3><button class="btn ghost" id="closeP" style="padding:3px 9px">×</button></div>
      <div class="ctx">
        ${BodyMap.JOINTS.has(region) ? "" : `<div><span class="muted">Sets, last 72 h</span><b>${fmt(sets72, 1)}</b></div>`}
        ${LEG.has(region) ? `<div><span class="muted">Running, last 72 h</span><b>${fmt(km72, 1)} km</b></div>` : ""}
        ${BodyMap.JOINTS.has(region) ? "" : `<div><span class="muted">Sets, 7 days</span><b>${fmt(D.muscle_sets_7d[region] || 0, 1)}</b></div>`}
      </div>
      <form id="soreForm">
        ${paired ? `<label>Side<div class="chips" data-f="side">${["left", "right", "both"].map((s) => `<button type="button" data-v="${s}" class="${s === f.side ? "on" : ""}">${s[0].toUpperCase() + s.slice(1)}</button>`).join("")}</div></label>` : ""}
        <label>How it feels<div class="chips" data-f="kind">${[["doms", "Sore (DOMS)"], ["tight", "Tight"], ["pain", "Pain"], ["injury", "Injury"]].map(([v, l]) => `<button type="button" data-v="${v}" class="${v === f.kind ? "on" : ""}">${l}</button>`).join("")}</div></label>
        <label>Intensity <span><span class="level-out" id="lvlOut">${f.level}</span>/10 · <span id="lvlDesc">${desc(f.level)}</span></span>
          <input type="range" min="0" max="10" step="1" value="${f.level}" id="lvl"></label>
        <label>Date<input type="date" id="sdate" value="${todayISO()}" max="${todayISO()}"></label>
        <label>Notes<textarea id="snote" placeholder="e.g. sharp on stairs, after long run"></textarea></label>
        <button class="btn" type="submit">Save entry</button>
      </form>
      <h3 style="font-size:13px">History</h3>
      <ul class="hist">${hist.length ? hist.slice(0, 30).map((s) => `<li><span>${shortDate(s.date)}${s.side !== "both" ? " · " + s.side : ""} · ${s.level}/10 <span class="tag ${s.kind}">${s.kind}</span>${s.note ? `<br><span class="muted">${esc(s.note)}</span>` : ""}</span>${STATIC && !CLOUD && !String(s.id).startsWith("local-") ? "" : `<button data-del="${s.id}" aria-label="Delete entry">Delete</button>`}</li>`).join("") : "<li><span class='muted'>No entries yet</span></li>"}</ul>`;
    $("#closeP").onclick = () => { state.selected = null; renderBody(); };
    P.querySelectorAll(".chips").forEach((g) => g.addEventListener("click", (ev) => {
      const b = ev.target.closest("button"); if (!b) return;
      g.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b)); f[g.dataset.f] = b.dataset.v;
    }));
    $("#lvl").oninput = (ev) => { f.level = +ev.target.value; $("#lvlOut").textContent = f.level; $("#lvlDesc").textContent = desc(f.level); };
    $("#soreForm").onsubmit = (ev) => {
      ev.preventDefault();
      saveSoreness({ date: $("#sdate").value || todayISO(), region, side: f.side, level: f.level, kind: f.kind, note: $("#snote").value.trim() || null });
    };
    P.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => deleteSoreness(isNaN(b.dataset.del) ? b.dataset.del : +b.dataset.del)));
  }

  // ---------- charts ----------
  function base(extra = {}) {
    return {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false, position: "top", align: "end", labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: "rectRounded" } },
        tooltip: { backgroundColor: css("--surface"), titleColor: css("--ink"), bodyColor: css("--ink"), borderColor: css("--border"), borderWidth: 1, padding: 8, boxPadding: 4 },
      },
      scales: {
        x: { grid: { display: false }, border: { color: css("--axis") }, ticks: { maxTicksLimit: 7, maxRotation: 0, autoSkip: true } },
        y: { grid: { color: css("--grid") }, border: { display: false }, beginAtZero: true, ticks: { maxTicksLimit: 5 } },
      },
      ...extra,
    };
  }
  function chart(id, config) { const c = new Chart(document.getElementById(id), config); state.charts.push(c); return c; }
  const bar = (label, data, color, more = {}) => ({ type: "bar", label, data, backgroundColor: color, borderRadius: 2, borderSkipped: "start", maxBarThickness: 28, ...more });
  const line = (label, data, color, more = {}) => ({ type: "line", label, data, borderColor: color, backgroundColor: color, borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.25, spanGaps: true, ...more });

  function renderLoad(daily) {
    const L = daily.map((d) => shortDate(d.date));
    const o = base(); o.scales.x.stacked = true; o.scales.y.stacked = true; o.plugins.legend.display = true;
    o.plugins.tooltip.filter = (i) => i.raw !== 0;
    chart("loadChart", { data: { labels: L, datasets: [
      line("Fitness", daily.map((d) => d.ctl), css("--ink"), { stack: "ctl", order: 0 }),
      line("Fatigue", daily.map((d) => d.atl), css("--ink-2"), { stack: "atl", borderDash: [5, 4], order: 0 }),
      bar("Running", daily.map((d) => d.run_load), css("--run"), { stack: "load", order: 1 }),
      bar("Gym", daily.map((d) => d.gym_load), css("--gym"), { stack: "load", order: 1 }),
      bar("Other", daily.map((d) => d.other_load), css("--other"), { stack: "load", order: 1 }),
    ] }, options: o });

    const zones = { id: "zones", beforeDraw(c) {
      const { ctx, chartArea: a, scales: { y } } = c; const band = (lo, hi, col) => {
        const y1 = y.getPixelForValue(Math.min(hi, y.max)), y2 = y.getPixelForValue(Math.max(lo, y.min));
        if (y2 > y1) { ctx.fillStyle = col; ctx.fillRect(a.left, y1, a.right - a.left, y2 - y1); } };
      ctx.save(); ctx.globalAlpha = 0.12;
      band(-999, -30, css("--critical")); band(-30, -10, css("--good")); band(5, 999, css("--run"));
      ctx.restore(); } };
    const f = base(); f.scales.y.beginAtZero = false;
    chart("formChart", { type: "line", data: { labels: L, datasets: [line("Form", daily.map((d) => d.tsb), css("--ink"))] }, options: f, plugins: [zones] });
  }

  function renderWeekly(weekly) {
    const L = weekly.map((w) => "w/c " + shortDate(w.week));
    chart("runWeekChart", { data: { labels: L, datasets: [bar("Running km", weekly.map((w) => w.run_km), css("--run"))] }, options: base() });
    chart("setsWeekChart", { data: { labels: L, datasets: [bar("Working sets", weekly.map((w) => w.gym_sets), css("--gym"))] }, options: base() });
    const o = base(); o.scales.x.stacked = o.scales.y.stacked = true; o.plugins.legend.display = true;
    chart("intensityChart", { data: { labels: L, datasets: [
      bar("Easy <80%", weekly.map((w) => Math.round(w.easy_min)), css("--seq-2"), { borderColor: css("--surface"), borderWidth: { top: 2 } }),
      bar("Moderate 80–88%", weekly.map((w) => Math.round(w.moderate_min)), css("--seq-4"), { borderColor: css("--surface"), borderWidth: { top: 2 } }),
      bar("Hard >88%", weekly.map((w) => Math.round(w.hard_min)), css("--seq-6"), { borderColor: css("--surface"), borderWidth: { top: 2 } }),
    ] }, options: o });
  }

  function renderRunning(daily, runs) {
    const byDate = {}; runs.forEach((r) => { if (r.ef) (byDate[r.date] = byDate[r.date] || []).push(r.ef); });
    const pts = daily.map((d) => (byDate[d.date] ? mean(byDate[d.date]) : null));
    const vals = []; const trend = pts.map((v) => { if (v != null) vals.push(v); return v != null && vals.length >= 3 ? mean(vals.slice(-10)) : null; });
    const o = base(); o.scales.y.beginAtZero = false; o.plugins.legend.display = true;
    o.plugins.tooltip.callbacks = { label: (i) => `${i.dataset.label}: ${i.raw == null ? "–" : i.raw.toFixed(2)}` };
    chart("efChart", { data: { labels: daily.map((d) => shortDate(d.date)), datasets: [
      line("Trend (last 10 runs)", trend, css("--ink")),
      line("Run", pts, css("--run"), { showLine: false, pointRadius: 3.5, pointBorderColor: css("--surface"), pointBorderWidth: 1 }),
    ] }, options: o });
  }

  function renderLifts(lifts, start) {
    const names = Object.keys(lifts);
    $("#lifts").innerHTML = names.length ? names.map((n, i) => {
      const h = lifts[n].filter((p) => p.date >= start); const first = h[0], lastP = h[h.length - 1];
      const best = h.reduce((m, p) => (p.e1rm > (m?.e1rm || 0) ? p : m), null);
      const ch = first && lastP ? ((lastP.e1rm - first.e1rm) / first.e1rm) * 100 : null;
      return `<div class="lift"><div class="t">${esc(n)}</div><div class="v">${lastP ? fmt(lastP.e1rm, 1) : "–"}<small> kg e1RM</small></div>
        <div class="m">${ch != null ? `${ch >= 0 ? "▲" : "▼"} ${fmt(Math.abs(ch), 1)}% in range` : "no sessions in range"}${best ? ` · best ${fmt(best.e1rm, 1)} (${esc(best.set)})` : ""}</div>
        <div class="chart"><canvas id="lift${i}"></canvas></div></div>`;
    }).join("") : '<p class="hint">No Hevy workouts yet.</p>';
    names.forEach((n, i) => {
      const h = lifts[n].filter((p) => p.date >= start);
      const o = base(); o.scales.x.display = false; o.scales.y.beginAtZero = false; o.scales.y.ticks.maxTicksLimit = 3;
      o.plugins.tooltip.callbacks = { label: (c) => `${fmt(c.raw, 1)} kg e1RM · ${h[c.dataIndex].set}` };
      chart("lift" + i, { type: "line", data: { labels: h.map((p) => shortDate(p.date)), datasets: [line("e1RM", h.map((p) => p.e1rm), css("--gym"), { pointRadius: 2 })] }, options: o });
    });
  }

  function renderRecovery(daily) {
    const L = daily.map((d) => shortDate(d.date));
    const two = (id, key, unit) => {
      const raw = daily.map((d) => d[key]); const o = base(); o.scales.y.beginAtZero = false; o.plugins.legend.display = true;
      chart(id, { data: { labels: L, datasets: [
        line("7-day avg", rolling(raw, 7), css("--ink")),
        line("Daily", raw, css("--seq-3"), { borderWidth: 1, pointRadius: 0 }),
      ] }, options: o });
    };
    two("hrvChart", "hrv"); two("rhrChart", "rhr");
    const o = base(); o.plugins.legend.display = true;
    chart("sleepChart", { data: { labels: L, datasets: [
      line("Target 8 h", daily.map(() => 8), css("--ink-2"), { borderDash: [4, 4], borderWidth: 1.5, pointHoverRadius: 0 }),
      bar("Sleep", daily.map((d) => d.sleep_h), css("--seq-3")),
    ] }, options: o });
  }

  function renderNutrition(daily) {
    const L = daily.map((d) => shortDate(d.date));
    const withTarget = (id, key, tkey, label) => {
      const o = base(); o.plugins.legend.display = true;
      chart(id, { data: { labels: L, datasets: [
        line("Target", daily.map((d) => d[tkey]), css("--ink"), { borderDash: [4, 4], borderWidth: 1.5, stepped: true, tension: 0 }),
        bar(label, daily.map((d) => d[key]), css("--other")),
      ] }, options: o });
    };
    withTarget("calChart", "calories", "cal_target", "Calories");
    if (daily.some((d) => d.expenditure)) {  // MacroFactor's expenditure (TDEE) estimate, when exported
      const c = state.charts[state.charts.length - 1];
      c.data.datasets.unshift(line("Expenditure", daily.map((d) => d.expenditure), css("--ink-2"), { borderWidth: 1.5 }));
      c.update();
    }
    renderMfStatus(state.data.macrofactor_import);
    withTarget("protChart", "protein", "protein_target", "Protein");
    const o = base(); o.scales.y.beginAtZero = false; o.plugins.legend.display = true;
    chart("weightChart", { data: { labels: L, datasets: [
      line("Trend", daily.map((d) => d.weight_trend), css("--ink")),
      line("Scale", daily.map((d) => d.weight), css("--ink-2"), { showLine: false, pointRadius: 2.5 }),
    ] }, options: o });
  }

  function renderMfStatus(mf) {
    const el = $("#mfStatus");
    if (STATIC && !CLOUD) { $("#mfLabel").hidden = true; }
    if (!mf) { el.textContent = "No export uploaded yet"; return; }
    const age = Math.floor((Date.now() - new Date(mf.at)) / 86400000);
    el.textContent = `Uploaded ${age === 0 ? "today" : age === 1 ? "yesterday" : age + " days ago"}` +
      (mf.last_day ? ` · data to ${shortDate(mf.last_day)}` : "");
  }

  $("#mfFile").addEventListener("change", async (ev) => {
    const file = ev.target.files[0]; ev.target.value = "";
    if (!file) return;
    if (!/\.(xlsx|csv|zip)$/i.test(file.name)) { banner("That isn't a MacroFactor export (.xlsx, .csv or .zip)."); return; }
    $("#mfStatus").textContent = "Uploading…";
    try {
      const r = await fetch("/api/macrofactor", { method: "POST", headers: { "X-Filename": file.name }, body: file });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { banner("Upload failed: " + esc(j.error || j.detail || r.status)); renderMfStatus(state.data.macrofactor_import); return; }
      if (CLOUD) {
        banner(j.rebuild ? "MacroFactor export uploaded. The dashboard is rebuilding; reload in about 3 minutes."
          : "MacroFactor export uploaded. It will appear at the next refresh (within 3 hours).");
        $("#mfStatus").textContent = "Uploaded just now · processing";
      } else {
        banner(`MacroFactor export imported: ${j.days} days (${esc(j.first)} → ${esc(j.last)}).`);
        await load(); $("#banner").hidden = false;
      }
    } catch (e) { banner("Upload failed: " + esc(e.message)); }
  });

  // ---------- consistency calendar ----------
  function renderCalendar(all) {
    const end = state.data.range.end; const weeks = 26, gap = 3, top = 18, left = 30;
    const cell = Math.max(10, Math.min(28, Math.floor(($("#calendar").clientWidth - left) / weeks) - gap));
    const endDow = (new Date(end + "T12:00:00").getDay() + 6) % 7; // Monday = 0
    const first = addDays(end, -(weeks - 1) * 7 - endDow);
    const by = Object.fromEntries(all.map((d) => [d.date, d]));
    const loads = all.map((d) => d.load).filter((v) => v > 0).sort((a, b) => a - b);
    const q = [0.2, 0.4, 0.6, 0.8, 0.95].map((p) => loads[Math.floor(p * (loads.length - 1))] || 0);
    const seq = SEQ(); const col = (v) => (!v ? seq[0] : seq[1 + q.filter((t) => v > t).length]);
    let s = `<svg width="${left + weeks * (cell + gap)}" height="${top + 7 * (cell + gap)}" role="img" aria-label="Daily training load calendar">`;
    ["Mon", "", "Wed", "", "Fri", "", "Sun"].forEach((l, i) => { if (l) s += `<text x="0" y="${top + i * (cell + gap) + cell / 2 + 4}" font-size="10" fill="${css("--ink-2")}">${l}</text>`; });
    let lastMonth = "";
    for (let w = 0; w < weeks; w++) for (let dw = 0; dw < 7; dw++) {
      const iso = addDays(first, w * 7 + dw); if (iso > end) continue;
      const m = new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short" });
      if (dw === 0 && m !== lastMonth) { s += `<text x="${left + w * (cell + gap)}" y="11" font-size="10" fill="${css("--ink-2")}">${m}</text>`; lastMonth = m; }
      const d = by[iso] || {};
      s += `<rect class="c" data-d="${iso}" x="${left + w * (cell + gap)}" y="${top + dw * (cell + gap)}" width="${cell}" height="${cell}" rx="2" fill="${col(d.load)}"/>`;
    }
    s += "</svg>";
    const legend = `<div class="legend-ramp" style="justify-content:flex-start">rest ${seq.map((c) => `<i style="background:${c}"></i>`).join("")} hardest days</div>`;
    $("#calendar").innerHTML = s + legend;
    const tip = $("#tip");
    $("#calendar").querySelectorAll("rect").forEach((r) => {
      r.addEventListener("mousemove", (ev) => {
        const d = by[r.dataset.d] || {};
        tip.innerHTML = `<b>${shortDate(r.dataset.d)}</b><br>Load ${fmt(d.load)}${d.run_km ? `<br>${fmt(d.run_km, 1)} km run` : ""}${d.gym_sets ? `<br>${d.gym_sets} working sets` : ""}`;
        tip.hidden = false; tip.style.left = ev.clientX + 12 + "px"; tip.style.top = ev.clientY + 12 + "px";
      });
      r.addEventListener("mouseleave", () => (tip.hidden = true));
    });
  }

  // ---------- tables + footer ----------
  function renderTables(runs) {
    $("#runsTable").innerHTML = `<thead><tr><th>Date</th><th>Run</th><th class="num">km</th><th class="num">Pace /km</th><th class="num">Avg HR</th><th class="num">Efficiency</th><th class="num">Load</th></tr></thead><tbody>${
      runs.slice(0, 60).map((r) => `<tr><td>${shortDate(r.date)}</td><td>${esc(r.name)}</td><td class="num">${fmt(r.km, 1)}</td><td class="num">${pace(r.pace_s_km)}</td><td class="num">${fmt(r.avg_hr)}</td><td class="num">${r.ef ? r.ef.toFixed(2) : "–"}</td><td class="num">${fmt(r.load)}</td></tr>`).join("")}</tbody>`;
    const s = state.data.soreness;
    $("#soreTable").innerHTML = `<thead><tr><th>Date</th><th>Region</th><th class="num">Level</th><th>Type</th><th>Note</th></tr></thead><tbody>${
      s.slice(0, 120).map((x) => `<tr><td>${shortDate(x.date)}</td><td>${esc(BodyMap.LABELS[x.region] || x.region)}${x.side !== "both" ? ` (${x.side})` : ""}</td><td class="num">${x.level}/10</td><td><span class="tag ${x.kind}">${x.kind}</span></td><td>${esc(x.note || "")}</td></tr>`).join("")}</tbody>`;
  }
  function renderFooter(D) {
    const ls = Object.entries(D.last_sync || {}).map(([k, v]) => `${k}: ${v.status}${v.at ? " " + v.at.replace("T", " ") : ""}${v.error ? " (" + esc(v.error) + ")" : ""}`).join(" · ");
    $("#foot").innerHTML = `${ls ? "Last sync: " + ls + "<br>" : ""}Estimates: run load uses COROS training load when available, otherwise Banister TRIMP from average HR (max ${D.settings.max_hr}, rest ${D.settings.rest_hr} bpm). Gym load is session-RPE (duration × average RPE × 0.25). e1RM uses the Epley formula. Readiness is a simple average of the listed components, not a medical measure.`;
  }

  // ---------- controls ----------
  $("#range").addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    state.days = +b.dataset.days; document.querySelectorAll("#range button").forEach((x) => x.classList.toggle("on", x === b));
    store.set("fr.days", state.days); render();
  });
  $("#bodyMode").addEventListener("click", (ev) => {
    const b = ev.target.closest("button"); if (!b) return;
    state.bodyMode = b.dataset.mode; document.querySelectorAll("#bodyMode button").forEach((x) => x.classList.toggle("on", x === b)); renderBody();
  });
  $("#themeBtn").onclick = () => {
    const cur = document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.dataset.theme = cur === "dark" ? "light" : "dark"; store.set("fr.theme", document.documentElement.dataset.theme); themeLabel(); render();
  };
  function themeLabel() {
    const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    $("#themeBtn").textContent = dark ? "Light mode" : "Dark mode";
  }
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { themeLabel(); if (state.data) render(); });
  let rz; window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => state.data && renderCalendar(state.data.daily), 200); });
  if (STATIC && !CLOUD) $("#syncBtn").hidden = true;
  $("#syncBtn").onclick = async () => {
    const b = $("#syncBtn"); b.disabled = true; b.textContent = "Syncing…";
    if (CLOUD) {
      const r = await fetch("/api/sync", { method: "POST" }).catch(() => null);
      banner(r && r.ok ? "Refresh started. Reload in about 3 minutes." : "Could not start a refresh" + (r ? ` (${r.status})` : "") + ".");
      b.disabled = false; b.textContent = "Sync"; return;
    }
    try {
      const res = await (await fetch("/api/sync", { method: "POST" })).json();
      banner(Object.entries(res).map(([k, v]) => `<b>${k}</b>: ${v.status}${v.error ? " – " + esc(v.error) : ""}${v.warning ? " – " + esc(v.warning) : ""}`).join("<br>"));
      await load();
      $("#banner").hidden = false;
    } catch (e) { banner("Sync failed: " + esc(e.message)); }
    b.disabled = false; b.textContent = "Sync";
  };

  const savedTheme = store.get("fr.theme"); if (savedTheme) document.documentElement.dataset.theme = savedTheme;
  themeLabel();
  const savedDays = store.get("fr.days");
  if (savedDays) { state.days = savedDays; document.querySelectorAll("#range button").forEach((x) => x.classList.toggle("on", +x.dataset.days === savedDays)); }
  load().catch((e) => banner("Could not load report: " + esc(e.message)));
})();
