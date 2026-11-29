// Remove one uploaded export (e.g. the wrong file). key = the upload's timestamp (ms).
export async function onRequestDelete({ params, env }) {
  if (!/^\d{13}$/.test(params.key)) return new Response("bad key", { status: 400 });
  const list = await env.FITNESS_KV.list({ prefix: `mf_upload:${params.key}:` });
  await Promise.all(list.keys.map((k) => env.FITNESS_KV.delete(k.name)));
  return new Response(JSON.stringify({ deleted: list.keys.length }), { headers: { "Content-Type": "application/json" } });
}
