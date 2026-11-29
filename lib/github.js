// Starts the "Build report" GitHub Actions workflow. Needs GH_REPO and GH_DISPATCH_TOKEN (see DEPLOY.md Part H).
export async function startRebuild(env) {
  if (!env.GH_REPO || !env.GH_DISPATCH_TOKEN) return { started: false, status: 501 };
  const r = await fetch(`https://api.github.com/repos/${env.GH_REPO}/actions/workflows/report.yml/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.GH_DISPATCH_TOKEN}`, Accept: "application/vnd.github+json", "User-Agent": "fitness-report" },
    body: JSON.stringify({ ref: "main" }),
  });
  return { started: r.status === 204, status: r.status };
}
