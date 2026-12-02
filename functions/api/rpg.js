// Life RPG player data: callsign, certifications and revision log, stored as one JSON document in KV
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
  const p = b.profile || {};
  return { version: 1, profile: { callsign: str(p.callsign, 40) || "Commander", class: str(p.class, 40) }, certs, revision,
           updated_at: new Date().toISOString() };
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
