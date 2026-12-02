/* Hangar: the health of the things I own. Devices are judged by age against a typical lifespan for their kind;
   running shoes by distance (from Strava gear) against a mileage limit. Each gets a best-guess replacement date.
   Device list and shoe limits live in the RPG player document (player.assets, player.gear_prefs). */
window.Hangar = (() => {
  // Typical useful life in years [low, high] by kind. Below low it's fine; between low and high, plan for it; past high, replace.
  const KINDS = {
    laptop:  { label: "Laptop",  glyph: "⌨", life: [5, 7], note: "Intel Macs are losing support: macOS Tahoe (26) is the last version for any Intel Mac, and some 2019–2020 models stopped a version earlier. Once security updates end, replace it or keep it offline." },
    phone:   { label: "Phone",   glyph: "▯", life: [3, 5], note: "Battery is the usual first failure: check Settings › Battery › Battery Health, and consider a battery swap below ~80% before replacing the whole phone." },
    watch:   { label: "Watch",   glyph: "◷", life: [3, 5], note: "Battery life is the limit. If it no longer lasts a long run with GPS, it's time." },
    tablet:  { label: "Tablet",  glyph: "▭", life: [5, 7], note: "Lasts well for reading and video; replace when it stops getting iPadOS updates or apps you need drop support." },
    console: { label: "Console", glyph: "◈", life: [6, 9], note: "Consoles usually last a whole generation. Clean the dust from the vents yearly to keep it cool and quiet." },
    audio:   { label: "Headphones", glyph: "◖", life: [3, 5], note: "Wireless earbuds' batteries can't be swapped; expect shorter listening times after about 3 years." },
    other:   { label: "Other",   glyph: "◇", life: [4, 6], note: "" },
  };
  const DEFAULT_ASSETS = [
    { id: "mac", name: "Mac", kind: "laptop", acquired: "2020",
      notes: "MacBook Pro 13-inch 2020, two Thunderbolt 3 ports · 1.4 GHz quad-core Intel i5 · Iris Plus 645 · 8 GB. This model can't run macOS Tahoe (26): Sequoia (15) is its last macOS, and Apple usually keeps security fixes going for about two more years (so likely until late 2027)." },
    { id: "phone", name: "Phone", kind: "phone", acquired: "2025",
      notes: "iPhone 15, 128 GB (released Sept 2023). iOS updates for about 6–7 years from release; the battery and 128 GB of storage are more likely to be the limit." },
    { id: "watch", name: "Watch", kind: "watch", acquired: "2025" },
    { id: "ps5", name: "PS5", kind: "console", acquired: "2021" },
    { id: "ipad", name: "iPad", kind: "tablet", acquired: "2020" },
  ].map((a) => ({ notes: "", ...a, life_years: null, retired_on: null }));
  const SHOE_LIMIT = 700;  // km; most running shoes lose their cushioning somewhere between 500 and 800 km
  const STATUS = [  // [name, css class]
    ["Nominal", "ok"], ["Monitor", "watch"], ["Plan replacement", "plan"], ["Replace", "replace"],
  ];
  let ui = { edit: null, add: false };
  let A = null;  // api + helpers from app.js / rpg.js

  // "2020" means mid-2020; "2020-03" mid-March 2020
  const acquiredDate = (s) => new Date(s.length === 4 ? `${s}-07-01T12:00:00` : s.length === 7 ? `${s}-15T12:00:00` : `${s}T12:00:00`);
  const iso = (d) => d.toISOString().slice(0, 10);
  const addYears = (d, y) => new Date(d.getTime() + y * 365.25 * 86400000);
  const monthYear = (d) => d.toLocaleDateString("en-GB", { month: "short", year: "numeric" });
  const yrs = (n) => (n < 1 ? `${Math.max(0, Math.round(n * 12))} months` : `${n.toFixed(1)} years`);

  function deviceState(a, today) {
    const k = KINDS[a.kind] || KINDS.other;
    const [lo0, hi0] = k.life;
    // a personal lifespan override moves the window but keeps its width
    const hi = a.life_years || hi0, lo = a.life_years ? Math.max(1, hi - (hi0 - lo0)) : lo0;
    const start = acquiredDate(a.acquired), age = (today - start) / (365.25 * 86400000);
    const st = age >= hi ? 3 : age >= lo ? 2 : age >= 0.6 * lo ? 1 : 0;
    const due = addYears(start, (lo + hi) / 2);  // best guess: the middle of the usual window
    return { ...a, type: "device", k, lo, hi, age, health: Math.max(0, 1 - age / hi), st, due, from: addYears(start, lo), to: addYears(start, hi) };
  }

  function shoeState(g, prefs, today) {
    const limit = (prefs[g.id] && prefs[g.id].limit_km) || SHOE_LIMIT;
    const r = g.km / limit;
    const st = r >= 1 ? 3 : r >= 0.85 ? 2 : r >= 0.6 ? 1 : 0;
    const left = Math.max(0, limit - g.km);
    const due = g.retired ? null : r >= 1 ? today : g.km_per_week > 0.5 ? new Date(today.getTime() + (left / g.km_per_week) * 7 * 86400000) : null;
    return { ...g, type: "shoe", limit, ratio: r, health: Math.max(0, 1 - r), st, left, due };
  }

  const bar = (health, st) => `<div class="hbar s${st}" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(health * 100)}" aria-label="Health ${Math.round(health * 100)}%"><i style="width:${Math.max(2, health * 100)}%"></i></div>`;
  const badge = (st) => `<span class="hstat ${STATUS[st][1]}">${STATUS[st][0]}</span>`;

  async function persist() {
    if (await A.save()) A.rerender();
  }

  function render(D, api) {
    A = api;
    const { esc, fmt, shortDate } = A;
    const player = A.getPlayer();
    if (player.assets == null) player.assets = DEFAULT_ASSETS.map((a) => ({ ...a }));  // first visit: the kit I told Claude about
    for (const a of player.assets) {  // fill in specs on the seeded devices if they were saved before the specs were added
      const d = DEFAULT_ASSETS.find((x) => x.id === a.id);
      if (d && d.notes && !a.notes) a.notes = d.notes;
    }
    player.gear_prefs = player.gear_prefs || {};
    const today = new Date(A.todayISO() + "T12:00:00");
    const devices = player.assets.map((a) => deviceState(a, today));
    const live = devices.filter((d) => !d.retired_on), retiredDevices = devices.filter((d) => d.retired_on);
    const shoes = (D.gear || []).filter((g) => g.kind === "shoes").map((g) => shoeState(g, player.gear_prefs, today));
    const activeShoes = shoes.filter((s) => !s.retired), retiredShoes = shoes.filter((s) => s.retired);
    const items = [...live, ...activeShoes];
    const attention = items.filter((x) => x.st >= 2);
    const queue = items.filter((x) => x.due).sort((a, b) => a.due - b.due);
    const next = queue[0];
    const name = (x) => esc(x.name || [x.brand, x.model].filter(Boolean).join(" ") || "Shoe");

    const tiles = `<div class="tiles">
      <div class="tile"><div class="label">Tracked</div><div class="value">${items.length}<small>${live.length} devices · ${activeShoes.length} shoes</small></div></div>
      <div class="tile"><div class="label">Needs attention</div><div class="value" style="color:${attention.length ? "var(--warning)" : "var(--good-text)"}">${attention.length}<small>${attention.length ? "plan or replace" : "all nominal"}</small></div></div>
      <div class="tile"><div class="label">Next replacement</div><div class="value" style="font-size:16px">${next ? name(next) : "—"}<small>${next ? (next.due <= today ? "now" : monthYear(next.due)) : ""}</small></div></div>
      <div class="tile"><div class="label">Shoe km logged</div><div class="value">${fmt(activeShoes.reduce((s, x) => s + x.km, 0), 0)}<small>km</small></div></div>
    </div>`;

    const forecast = `<section class="card"><div class="card-h"><h2>Replacement forecast</h2><span class="hint">best guess, soonest first</span></div>
      ${queue.length ? `<ol class="forecast">${queue.map((x) => {
        const why = x.type === "shoe" ? `${fmt(x.km, 0)} / ${fmt(x.limit, 0)} km · ${x.km_per_week > 0.5 ? `${fmt(x.km_per_week, 1)} km a week` : "not used lately"}`
          : `${yrs(x.age)} old · usually ${x.lo}–${x.hi} years`;
        return `<li class="s${x.st}"><span class="when">${x.due <= today ? "Now" : monthYear(x.due)}</span><span><b>${name(x)}</b><span class="d">${why}</span></span>${badge(x.st)}</li>`;
      }).join("")}</ol>` : '<p class="hint">Nothing tracked yet.</p>'}
    </section>`;

    const kindOpts = (sel) => Object.entries(KINDS).map(([k, v]) => `<option value="${k}" ${k === sel ? "selected" : ""}>${v.label}</option>`).join("");
    const deviceForm = (a) => `<form class="dev-form" data-id="${a ? esc(a.id) : ""}">
      <div class="form-row"><label>Name<input name="name" required maxlength="80" value="${a ? esc(a.name) : ""}" placeholder="e.g. AirPods Pro"></label>
        <label>Type<select name="kind">${kindOpts(a ? a.kind : "other")}</select></label></div>
      <div class="form-row"><label>Bought (year, or year-month)<input name="acquired" required pattern="\\d{4}(-\\d{2})?" value="${a ? esc(a.acquired) : ""}" placeholder="2024 or 2024-03"></label>
        <label>Expected life (years, optional)<input name="life_years" type="number" min="1" max="30" step="0.5" value="${a && a.life_years ? a.life_years : ""}" placeholder="use the usual"></label></div>
      <label>Notes<input name="notes" maxlength="300" value="${a ? esc(a.notes || "") : ""}" placeholder="model, storage, battery health…"></label>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><button class="btn small-btn">${a ? "Save" : "Add to hangar"}</button><button type="button" class="btn ghost small-btn" data-cancel>Cancel</button></div>
    </form>`;

    const deviceCard = (d) => ui.edit === d.id ? `<div class="bay">${deviceForm(d)}</div>` : `<div class="bay s${d.st}">
      <div class="bay-h"><span class="glyph">${d.k.glyph}</span><div><h3>${esc(d.name)}</h3><span class="hint">${d.k.label} · since ${esc(d.acquired)} · ${yrs(d.age)}</span></div>${badge(d.st)}</div>
      ${bar(d.health, d.st)}
      <div class="bay-meta"><span>Health <b>${Math.round(d.health * 100)}%</b></span><span>Replace window <b>${d.from.getFullYear()}–${d.to.getFullYear()}</b></span><span>Best guess <b>${d.due <= today ? "now" : monthYear(d.due)}</b></span></div>
      ${d.notes ? `<p class="hint">${esc(d.notes)}</p>` : ""}${d.k.note && d.st >= 1 ? `<p class="hint bay-tip">${esc(d.k.note)}</p>` : ""}
      <div class="bay-actions"><button class="more-btn" data-edit="${esc(d.id)}">Edit</button><button class="more-btn" data-retire="${esc(d.id)}">Replaced it</button></div>
    </div>`;

    const shoeCard = (s) => `<div class="bay s${s.st}">
      <div class="bay-h"><span class="glyph">⟰</span><div><h3>${name(s)}${s.primary ? ' <span class="k">default</span>' : ""}</h3>
        <span class="hint">${s.first_used ? `since ${shortDate(s.first_used)} · ` : ""}${s.activities || 0} runs${s.last_used ? ` · last ${shortDate(s.last_used)}` : ""}</span></div>${badge(s.st)}</div>
      ${bar(s.health, s.st)}
      <div class="bay-meta"><span><b>${fmt(s.km, 0)}</b> / ${fmt(s.limit, 0)} km</span><span>${s.left > 0 ? `<b>${fmt(s.left, 0)} km</b> left` : "<b>past its limit</b>"}</span>
        <span>Best guess <b>${s.due ? (s.due <= today ? "now" : monthYear(s.due)) : "—"}</b></span></div>
      <form class="limit-form" data-gear="${esc(s.id)}"><label>Limit <input name="limit" type="number" min="100" max="3000" step="50" value="${s.limit}"> km</label><button class="btn ghost small-btn">Set</button></form>
    </div>`;

    const shoeSection = `<section class="card"><div class="card-h"><h2>Running shoes</h2><span class="hint">distance from Strava · default limit ${SHOE_LIMIT} km</span></div>
      ${activeShoes.length ? `<div class="bays">${activeShoes.map(shoeCard).join("")}</div>`
        : `<p class="hint">No shoes yet. They come from your Strava gear on the next sync: add them in Strava (Settings › My Gear) and pick a shoe on each run, or set a default shoe so new runs get it automatically.</p>`}
      ${retiredShoes.length ? `<details class="camp-archive"><summary class="hint">Retired shoes (${retiredShoes.length})</summary><ul class="log">${retiredShoes.map((s) =>
        `<li><span class="when">${s.last_used ? shortDate(s.last_used) : ""}</span><span>${name(s)}</span><span>${fmt(s.km, 0)} km</span></li>`).join("")}</ul></details>` : ""}
      <p class="hint">Retire a shoe in Strava and it moves here on the next sync.</p>
    </section>`;

    const deviceSection = `<section class="card"><div class="card-h"><h2>Devices</h2>${ui.add ? "" : '<button class="btn ghost small-btn" id="devAdd">Add device</button>'}</div>
      ${ui.add ? `<div class="bay">${deviceForm(null)}</div>` : ""}
      <div class="bays">${live.map(deviceCard).join("")}</div>
      ${retiredDevices.length ? `<details class="camp-archive"><summary class="hint">Replaced (${retiredDevices.length})</summary><ul class="log">${retiredDevices.map((d) =>
        `<li><span class="when">${shortDate(d.retired_on)}</span><span>${esc(d.name)}<span class="k">${esc(d.acquired)}</span></span><span><button class="more-btn" data-restore="${esc(d.id)}">Restore</button> <button class="more-btn" data-del="${esc(d.id)}">Delete</button></span></li>`).join("")}</ul></details>` : ""}
      <p class="hint">Devices are judged by age against a typical lifespan for their type (laptop and tablet 5–7 years, phone and watch 3–5, console 6–9). Set an expected life on a device to override it.</p>
    </section>`;

    const el = document.getElementById("hangarPage");
    el.innerHTML = `<div class="page-intro"><h1>Hangar</h1><p class="hint">Health checks on the kit you own, and a best guess at when each needs replacing.</p></div>
      ${tiles}<div class="grid two hangar-grid"><div class="stack">${deviceSection}</div><div class="stack">${shoeSection}${forecast}</div></div>`;
    wire(el, player);
  }

  function wire(el, player) {
    const todayISO = A.todayISO();
    const on = (sel, fn) => el.querySelectorAll(sel).forEach((b) => (b.onclick = () => fn(b)));
    const add = el.querySelector("#devAdd"); if (add) add.onclick = () => { ui.add = true; ui.edit = null; A.rerender(); };
    on("[data-cancel]", () => { ui.add = false; ui.edit = null; A.rerender(); });
    on("[data-edit]", (b) => { ui.edit = b.dataset.edit; ui.add = false; A.rerender(); });
    on("[data-retire]", (b) => {
      const a = player.assets.find((x) => x.id === b.dataset.retire);
      if (!confirm(`Mark "${a.name}" as replaced? Add the new one with "Add device".`)) return;
      a.retired_on = todayISO; persist();
    });
    on("[data-restore]", (b) => { player.assets.find((x) => x.id === b.dataset.restore).retired_on = null; persist(); });
    on("[data-del]", (b) => {
      const a = player.assets.find((x) => x.id === b.dataset.del);
      if (!confirm(`Delete "${a.name}" for good?`)) return;
      player.assets = player.assets.filter((x) => x !== a); persist();
    });
    el.querySelectorAll("form.dev-form").forEach((f) => (f.onsubmit = (ev) => {
      ev.preventDefault();
      const d = new FormData(f), acquired = String(d.get("acquired")).trim();
      if (!/^\d{4}(-\d{2})?$/.test(acquired) || acquired.slice(0, 4) < "1980" || acquired > todayISO.slice(0, 7)) { A.banner("Enter the year bought, like 2024 or 2024-03."); return; }
      const life = d.get("life_years") ? +d.get("life_years") : null;
      const fields = { name: String(d.get("name")).trim(), kind: d.get("kind"), acquired, life_years: life, notes: String(d.get("notes") || "").trim() };
      if (f.dataset.id) Object.assign(player.assets.find((x) => x.id === f.dataset.id), fields);
      else player.assets.push({ id: "d" + Date.now(), retired_on: null, ...fields });
      ui.add = false; ui.edit = null; persist();
    }));
    el.querySelectorAll("form.limit-form").forEach((f) => (f.onsubmit = (ev) => {
      ev.preventDefault();
      const v = +new FormData(f).get("limit");
      if (!(v >= 100 && v <= 3000)) { A.banner("Shoe limits are between 100 and 3000 km."); return; }
      player.gear_prefs[f.dataset.gear] = { limit_km: Math.round(v) }; persist();
    }));
  }

  return { render, _test: { deviceState, shoeState, KINDS } };
})();
