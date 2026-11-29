// "Sync now" button: starts the GitHub Actions workflow that rebuilds the report.
// Needs GH_REPO (owner/name) and GH_DISPATCH_TOKEN (fine-grained token, Actions: read & write, this repo only).
export async function onRequestPost({ env }) {
  if (!env.GH_REPO || !env.GH_DISPATCH_TOKEN) {
    return new Response(JSON.stringify({ error: "Sync button not configured (GH_DISPATCH_TOKEN)" }), { status: 501 });
  }
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/report.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "fitness-report" },
    body: JSON.stringify({ ref: "main" }),
  });
  return new Response(JSON.stringify({ started: r.status === 204, status: r.status }), {
    status: r.status === 204 ? 202 : 502, headers: { "Content-Type": "application/json" },
  });
}
