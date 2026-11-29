// Runs before EVERY request to the site (pages and API). Cloudflare Access does the login; this
// independently verifies the Access token and the email, so the site fails closed if Access is
// ever misconfigured or switched off. Needs ACCESS_TEAM_DOMAIN, ACCESS_AUD and ALLOWED_EMAIL.

let certCache = { at: 0, keys: [] };

const b64urlBytes = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
const b64urlJson = (s) => JSON.parse(new TextDecoder().decode(b64urlBytes(s)));

async function accessKeys(team) {
  if (Date.now() - certCache.at < 3600_000 && certCache.keys.length) return certCache.keys;
  const r = await fetch(`https://${team}/cdn-cgi/access/certs`);
  if (!r.ok) throw new Error("certs fetch failed");
  certCache = { at: Date.now(), keys: (await r.json()).keys || [] };
  return certCache.keys;
}

function tokenFrom(request) {
  const h = request.headers.get("Cf-Access-Jwt-Assertion");
  if (h) return h;
  const m = (request.headers.get("Cookie") || "").match(/(?:^|;\s*)CF_Authorization=([^;]+)/);
  return m ? m[1] : null;
}

async function verify(token, env) {
  const [h, p, sig] = token.split(".");
  if (!h || !p || !sig) return null;
  const header = b64urlJson(h), payload = b64urlJson(p);
  if (header.alg !== "RS256") return null;
  const jwk = (await accessKeys(env.ACCESS_TEAM_DOMAIN)).find((k) => k.kid === header.kid);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64urlBytes(sig), new TextEncoder().encode(`${h}.${p}`));
  if (!ok) return null;
  const aud = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!aud.includes(env.ACCESS_AUD)) return null;
  if (payload.iss !== `https://${env.ACCESS_TEAM_DOMAIN}`) return null;
  if (!payload.exp || payload.exp * 1000 < Date.now()) return null;
  if ((payload.email || "").toLowerCase() !== env.ALLOWED_EMAIL.toLowerCase()) return null;
  return payload;
}

export async function onRequest({ request, env, next, data }) {
  if (!env.ACCESS_TEAM_DOMAIN || !env.ACCESS_AUD || !env.ALLOWED_EMAIL) {
    return new Response("Not configured: Cloudflare Access settings are missing.", { status: 503 });
  }
  const token = tokenFrom(request);
  let user = null;
  try { user = token && (await verify(token, env)); } catch { user = null; }
  if (!user) return new Response("Forbidden", { status: 403 });
  data.email = user.email;
  const res = await next();
  const out = new Response(res.body, res);
  out.headers.set("Cache-Control", "private, no-store");
  out.headers.set("X-Robots-Tag", "noindex");
  out.headers.set("X-Frame-Options", "DENY");
  return out;
}
