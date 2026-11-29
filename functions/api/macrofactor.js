// Weekly MacroFactor export upload. Each file is kept (key mf_upload:<ms>:<name>) and merged by the build,
// so a short export adds to history. Auth is in _middleware.js.
import { startRebuild } from "../../lib/github.js";

const json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { "Content-Type": "application/json" } });

export async function onRequestPost({ request, env }) {
  const raw = request.headers.get("X-Filename") || "export.xlsx";
  const name = raw.replace(/[^A-Za-z0-9._-]+/g, "_").slice(-80);
  if (!/\.(xlsx|csv|zip)$/i.test(name)) return json({ error: "Upload the MacroFactor export (.xlsx, .csv or .zip)" }, 415);
  const data = await request.arrayBuffer();
  if (!data.byteLength || data.byteLength > 20_000_000) return json({ error: "File empty or over 20 MB" }, 413);
  const at = Date.now();
  await env.FITNESS_KV.put(`mf_upload:${at}:${name}`, data, { metadata: { name, size: data.byteLength, at } });
  const rebuild = await startRebuild(env);
  return json({ stored: true, name, at, rebuild: rebuild.started }, 201);
}

export async function onRequestGet({ env }) {
  const list = await env.FITNESS_KV.list({ prefix: "mf_upload:" });
  return json(list.keys.map((k) => k.metadata || { name: k.name }));
}
