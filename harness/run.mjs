// Run a JavaScript code tool on your computer the way Teltaq calls it (see harness/run.py, which
// calls this for JavaScript tools). Not the sandbox: it checks the same manifest rules so a tool that
// works here is likely to work in Teltaq.
//
//   node harness/run.mjs tools/unit_convert --input '{"value": 10, "from": "km", "to": "mi"}'
//   echo '{"input": {...}, "secrets": {...}, "fake": {...}}' | node harness/run.mjs tools/x --json
import { randomUUID } from "node:crypto"
import { readFileSync } from "node:fs"
import { createRequire } from "node:module"
import { join } from "node:path"

class PermissionDenied extends Error {}

const MAX_BACK = 1024 * 1024

function load(dir) {
  const spec = JSON.parse(readFileSync(join(dir, "tool.json"), "utf8"))
  spec.sourceCode = readFileSync(join(dir, spec.source), "utf8")
  return spec
}

function makeContext(spec, secrets, fake, logs) {
  const manifest = spec.manifest ?? {}
  const allowed = new Map((manifest.network ?? []).map((e) => [e.host, new Set(e.methods.map((m) => m.toUpperCase()))]))
  const absent = (name) => new Proxy({}, { get: () => () => Promise.reject(new PermissionDenied(`This tool has no ${name} permission.`)) })
  const header = (value) => {
    if (value && typeof value === "object" && "$secret" in value) {
      const name = value.$secret
      if (!(name in secrets)) throw new PermissionDenied(`Secret ${name} isn't set (TELTAQ_SECRET_${name})`)
      return (value.prefix ?? "") + secrets[name]
    }
    return String(value)
  }
  const http = {
    async fetch(url, options = {}) {
      const method = String(options.method ?? "GET").toUpperCase()
      const parsed = new URL(url)
      if (parsed.protocol !== "https:") throw new PermissionDenied("Only https:// URLs are allowed")
      if (parsed.username || parsed.password || parsed.port) throw new PermissionDenied("No credentials or ports in the URL")
      if (!allowed.get(parsed.hostname)?.has(method)) throw new PermissionDenied(`The manifest doesn't allow ${method} to ${parsed.hostname}`)
      const headers = Object.fromEntries(Object.entries(options.headers ?? {}).map(([k, v]) => [k, header(v)]))
      if (fake) {
        const reply = fake[url]
        if (!reply) throw new PermissionDenied(`No fake reply for ${url}`)
        for (const [name, value] of Object.entries(reply.expect_header ?? {})) {
          if (headers[name] !== value) throw new Error(`header ${name} was ${headers[name]}, expected ${value}`)
        }
        return { url, status: reply.status ?? 200, headers: {}, text: reply.text ?? "", truncated: false }
      }
      const response = await fetch(url, { method, headers, body: options.body, signal: AbortSignal.timeout(15000) })
      let text = await response.text()
      const truncated = text.length > MAX_BACK
      text = text.slice(0, MAX_BACK)
      for (const secret of Object.values(secrets)) text = text.split(secret).join("[secret]")
      return { url, status: response.status, headers: Object.fromEntries(response.headers), text, truncated }
    },
  }
  return {
    tool: spec.name,
    run_id: `local_${randomUUID().slice(0, 12)}`,
    log: (...parts) => logs.push(parts.map(String).join(" ")),
    http: manifest.network?.length ? http : absent("network"),
    secrets: manifest.secrets?.length
      ? {
          async header(name) {
            if (!manifest.secrets.includes(name)) throw new PermissionDenied(`The manifest doesn't declare the secret ${name}`)
            return { $secret: name }
          },
        }
      : absent("secrets"),
    files: absent("files"),
    env: absent("env"),
  }
}

export async function runTool(dir, input, { secrets = {}, fake = null } = {}) {
  const spec = load(dir)
  const logs = []
  const require = createRequire(import.meta.url) // the sandbox allows Node's built-in modules only
  const execute = new Function("require", `${spec.sourceCode}\nreturn execute`)(require)
  const output = await execute(input, makeContext(spec, secrets, fake, logs))
  return { output, logs }
}

async function main() {
  const [dir, flag, value] = process.argv.slice(2)
  const spec = load(dir)
  let input, secrets, fake
  if (flag === "--json") {
    const chunks = []
    for await (const chunk of process.stdin) chunks.push(chunk)
    ;({ input, secrets, fake } = JSON.parse(Buffer.concat(chunks).toString("utf8")))
  } else if (flag === "--input") {
    input = JSON.parse(value)
  } else if (flag === "--example") {
    const example = spec.examples[Number(value) - 1]
    ;({ input, secrets, fake_http: fake } = example)
  } else {
    console.error("usage: node harness/run.mjs <tool dir> --input '<json>' | --example N")
    process.exit(2)
  }
  secrets ??= Object.fromEntries((spec.manifest?.secrets ?? [])
    .filter((name) => process.env[`TELTAQ_SECRET_${name}`]).map((name) => [name, process.env[`TELTAQ_SECRET_${name}`]]))
  try {
    const result = await runTool(dir, input, { secrets, fake })
    if (flag === "--json") process.stdout.write(JSON.stringify(result))
    else {
      for (const entry of result.logs) console.error(`[log] ${entry}`)
      console.log(JSON.stringify(result.output, null, 2))
    }
  } catch (err) {
    console.error(`${err instanceof PermissionDenied ? "permission_denied" : "user_error"}: ${err.message}`)
    process.exit(1)
  }
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop())) await main()
