export async function onRequestDelete({ params, env }) {
  const id = Number(params.id);
  const list = (await env.FITNESS_KV.get("soreness", "json")) || [];
  await env.FITNESS_KV.put("soreness", JSON.stringify(list.filter((s) => s.id !== id)));
  return new Response(JSON.stringify({ ok: true }), { headers: { "Content-Type": "application/json" } });
}
