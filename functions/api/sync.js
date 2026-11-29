// "Sync" button: starts the GitHub Actions workflow that rebuilds the report.
import { startRebuild } from "../../lib/github.js";

export async function onRequestPost({ env }) {
  const r = await startRebuild(env);
  if (r.status === 501) {
    return new Response(JSON.stringify({ error: "Sync button not configured (GH_DISPATCH_TOKEN)" }), { status: 501 });
  }
  return new Response(JSON.stringify(r), { status: r.started ? 202 : 502, headers: { "Content-Type": "application/json" } });
}
