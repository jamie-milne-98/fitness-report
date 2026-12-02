// Life RPG player data: callsign, certifications, revision log, wish list, campaigns and hangar devices, stored as one JSON document in KV
// (single user, small data). XP is worked out in the browser from this plus the build's fitness ledger.
// Auth is in _middleware.js.
const json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { "Content-Type": "application/json" } });
const STATUSES = ["planned", "studying", "passed"];
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const str = (v, max) => (typeof v === "string" ? v.slice(0, max) : "");

function clean(b) {
  if (!b || typeof b !== "object" || !Array.isArray(b.certs) || !Array.isArray(b.revision)) return null;
  if (b.certs.length > 100 || b.revision.length > 20000) return null;
  const certs = [];
  for (const c of b.certs) {
    if (!c || typeof c.id !== "string" || !/^[a-z0-9-]{1,40}$/.test(c.id) || !STATUSES.includes(c.status)) return null;
    certs.push({
      id: c.id, name: str(c.name, 120) || "Untitled", provider: str(c.provider, 80), status: c.status,
      goal_hours: Math.max(1, Math.min(500, Number(c.goal_hours) || 40)),
      target_date: DATE.test(c.target_date || "") ? c.target_date : null,
      passed_on: c.status === "passed" && DATE.test(c.passed_on || "") ? c.passed_on : null,
      notes: str(c.notes, 1000), placeholder: !!c.placeholder,
    });
  }
  const ids = new Set(certs.map((c) => c.id));
  const revision = [];
  for (const r of b.revision) {
    const minutes = Number(r && r.minutes);
    if (!r || !ids.has(r.cert_id) || !DATE.test(r.date || "") || !Number.isInteger(minutes) || minutes < 1 || minutes > 720) return null;
    revision.push({ id: str(String(r.id), 40), cert_id: r.cert_id, date: r.date, minutes, note: str(r.note, 300) });
  }
  // wish list: things the player wants, unlocked as level rewards (only items they added themselves)
  const wishlist = [];
  if (b.wishlist != null && (!Array.isArray(b.wishlist) || b.wishlist.length > 300)) return null;
  for (const w of b.wishlist || []) {
    const price = Number(w && w.price);
    if (!w || typeof w.id !== "string" || !/^[\w-]{1,40}$/.test(w.id) || !str(w.name, 120).trim() || !(price >= 0 && price <= 100000)) return null;
    const url = str(w.url, 500);
    if (url && !/^https?:\/\//i.test(url)) return null;
    wishlist.push({ id: w.id, name: str(w.name, 120).trim(), price: Math.round(price * 100) / 100, url, notes: str(w.notes, 300),
                    added_on: DATE.test(w.added_on || "") ? w.added_on : new Date().toISOString().slice(0, 10),
                    bought_on: DATE.test(w.bought_on || "") ? w.bought_on : null });
  }
  let reward_bands = null;
  if (b.reward_bands != null) {
    if (!Array.isArray(b.reward_bands) || b.reward_bands.length > 40) return null;
    reward_bands = [];
    const seen = new Set();
    for (const x of b.reward_bands) {
      const level = Number(x && x.level), min = Number(x && x.min), max = Number(x && x.max);
      if (!Number.isInteger(level) || level < 1 || level > 100 || seen.has(level) || !(min >= 0 && max >= min && max <= 100000)) return null;
      seen.add(level);
      reward_bands.push({ level, min, max });
    }
  }
  // seasonal campaigns: a 6-8 week arc toward a race or exam date
  const ID = /^[\w-]{1,40}$/;
  const campaigns = [];
  if (b.campaigns != null && (!Array.isArray(b.campaigns) || b.campaigns.length > 50)) return null;
  for (const c of b.campaigns || []) {
    if (!c || !ID.test(c.id || "") || !["race", "exam"].includes(c.kind) || !DATE.test(c.start_date || "") || !DATE.test(c.target_date || "")
        || c.start_date > c.target_date || !str(c.name, 80).trim()) return null;
    const km = Number(c.distance_km);
    if (c.kind === "race" && !(km >= 1 && km <= 200)) return null;
    if (c.kind === "exam" && !ids.has(c.cert_id)) return null;
    if (c.custom != null && (!Array.isArray(c.custom) || c.custom.length > 20)) return null;
    const custom = [];
    for (const q of c.custom || []) {
      const xp = Number(q && q.xp);
      if (!q || !ID.test(q.id || "") || !str(q.label, 120).trim() || !Number.isInteger(xp) || xp < 50 || xp > 500) return null;
      custom.push({ id: q.id, label: str(q.label, 120).trim(), xp, done_on: DATE.test(q.done_on || "") ? q.done_on : null });
    }
    campaigns.push({ id: c.id, name: str(c.name, 80).trim(), kind: c.kind, start_date: c.start_date, target_date: c.target_date,
                     weeks: Math.max(1, Math.min(12, Number(c.weeks) || 8)), distance_km: c.kind === "race" ? km : null,
                     cert_id: c.kind === "exam" ? c.cert_id : null, custom, created_on: DATE.test(c.created_on || "") ? c.created_on : null });
  }
  // hangar: devices whose health is tracked (shoes come from Strava; only their mileage limits are stored here)
  let assets = null;
  if (b.assets != null) {
    if (!Array.isArray(b.assets) || b.assets.length > 100) return null;
    assets = [];
    for (const a of b.assets) {
      const life = a && a.life_years != null ? Number(a.life_years) : null;
      if (!a || !ID.test(a.id || "") || !str(a.name, 80).trim() || !/^\d{4}(-\d{2}(-\d{2})?)?$/.test(a.acquired || "")
          || (life != null && !(life >= 1 && life <= 30))) return null;
      assets.push({ id: a.id, name: str(a.name, 80).trim(), kind: str(a.kind, 20) || "other", acquired: a.acquired, life_years: life,
                    notes: str(a.notes, 300), retired_on: DATE.test(a.retired_on || "") ? a.retired_on : null });
    }
  }
  const gear_prefs = {};
  if (b.gear_prefs != null && (typeof b.gear_prefs !== "object" || Array.isArray(b.gear_prefs) || Object.keys(b.gear_prefs).length > 200)) return null;
  for (const [k, v] of Object.entries(b.gear_prefs || {})) {
    const lim = Number(v && v.limit_km);
    if (!ID.test(k) || !(lim >= 100 && lim <= 3000)) return null;
    gear_prefs[k] = { limit_km: Math.round(lim) };
  }
  const p = b.profile || {};
  return { version: 1, profile: { callsign: str(p.callsign, 40) || "Commander", class: str(p.class, 40) }, certs, revision,
           wishlist, reward_bands, campaigns, assets, gear_prefs, updated_at: new Date().toISOString() };
}

export async function onRequestGet({ env }) {
  return json((await env.FITNESS_KV.get("rpg_player", "json")) || null);
}

export async function onRequestPut({ request, env }) {
  let b;
  try { b = await request.json(); } catch { return json({ error: "bad json" }, 400); }
  const doc = clean(b);
  if (!doc) return json({ error: "invalid player data" }, 422);
  await env.FITNESS_KV.put("rpg_player", JSON.stringify(doc));
  return json(doc);
}
