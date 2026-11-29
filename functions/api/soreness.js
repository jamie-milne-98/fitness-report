// Soreness log stored as one JSON array in KV (single user, small data). Auth is in _middleware.js.
const KINDS = ["doms", "tight", "pain", "injury"], SIDES = ["left", "right", "both"];
const json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { "Content-Type": "application/json" } });

export async function onRequestGet({ env }) {
  return json((await env.FITNESS_KV.get("soreness", "json")) || []);
}

export async function onRequestPost({ request, env }) {
  let b;
  try { b = await request.json(); } catch { return json({ error: "bad json" }, 400); }
  const level = Number(b.level);
  if (typeof b.region !== "string" || !/^[a-z_]{2,30}$/.test(b.region) || !Number.isInteger(level) || level < 0 || level > 10
      || !KINDS.includes(b.kind) || !SIDES.includes(b.side) || !/^\d{4}-\d{2}-\d{2}$/.test(b.date || "")) {
    return json({ error: "invalid entry" }, 422);
  }
  const row = { id: Date.now(), date: b.date, region: b.region, side: b.side, level, kind: b.kind,
                note: typeof b.note === "string" ? b.note.slice(0, 500) : null, created_at: new Date().toISOString() };
  const list = (await env.FITNESS_KV.get("soreness", "json")) || [];
  list.unshift(row);
  await env.FITNESS_KV.put("soreness", JSON.stringify(list.slice(0, 5000)));
  return json(row, 201);
}
