async function execute(input, context) {
  const repo = String(input.repo).trim()
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) throw new Error("repo looks like owner/name, e.g. teltaq/teltaq-code-tools")

  // A handle, not the token: Teltaq swaps the real value in on the way out and never shows it to the tool.
  const token = await context.secrets.header("GITHUB_TOKEN")
  const headers = {
    Accept: "application/vnd.github+json",
    "User-Agent": "teltaq-code-tool",
    Authorization: { ...token, prefix: "Bearer " },
  }
  const reply = await context.http.fetch(`https://api.github.com/repos/${repo}`, { method: "GET", headers })
  if (reply.status === 404) throw new Error(`No repository ${repo}, or the token can't see it`)
  if (reply.status !== 200) throw new Error(`GitHub answered HTTP ${reply.status}`)

  const r = JSON.parse(reply.text)
  context.log(`read ${r.full_name}`)
  return {
    repo: r.full_name,
    description: r.description ?? "",
    stars: r.stargazers_count,
    forks: r.forks_count,
    open_issues: r.open_issues_count,
    language: r.language ?? "",
    licence: r.license?.spdx_id ?? "",
    default_branch: r.default_branch,
    last_push: r.pushed_at,
    url: r.html_url,
  }
}
