# Teltaq code tools

[![CI](https://github.com/teltaq/teltaq-code-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/teltaq/teltaq-code-tools/actions/workflows/ci.yml)

Example [code tools](https://teltaq.com/docs/code-tools) for [Teltaq](https://teltaq.com): small
Python and JavaScript functions that your agents, apps and chats call. Teltaq runs each one in a
sandbox that grants nothing except what its **manifest** lists: a host it may call, a secret it may
use.

Each tool is ready to **import** in one click, and comes with a harness that runs it on your
computer the way Teltaq does, so you can change it and try it before importing.

| Tool | Language | Permissions | What it does |
|---|---|---|---|
| [`text_stats`](tools/text_stats) | Python | none | Words, sentences, paragraphs, reading time, most used words |
| [`invoice_totals`](tools/invoice_totals) | Python | none | Invoice totals with per-line discount and tax, in exact decimal arithmetic |
| [`unit_convert`](tools/unit_convert) | JavaScript | none | Length, mass, volume, area and temperature conversions |
| [`public_holidays`](tools/public_holidays) | Python | `GET date.nager.at` | A country's public holidays, from the free Nager.Date API |
| [`github_repo`](tools/github_repo) | JavaScript | `GET api.github.com`, secret `GITHUB_TOKEN` | A repository's stars, forks, issues, licence and last push |

And two ready-made combinations:

| File | What it is |
|---|---|
| [`agent-office-helper`](exports/agent-office-helper.teltaq.json) | An agent that uses four of the tools for counting and arithmetic, so it never guesses |
| [`app-readability-check`](exports/app-readability-check.teltaq.json) | A form app: a **tool step** measures the text (no model involved), then an editor agent suggests improvements quoting the exact numbers |

## What you need

- A Teltaq account on the **Pro** or **Team** plan (code tools). Importing the agent or app also
  needs Agentic Apps (Pro and Team include it).
- To use the harness: Python 3.10 or later, and Node 22 or later for the JavaScript tools.

## Import a tool

1. Download a file from [`exports/`](exports) (open it, then **Download raw file**).
2. In Teltaq choose **Import** on the Tools page (or the Build with AI page) and pick the file.
3. Review what it creates, then **Set up and create**: choose a model for each agent.
4. The code tools arrive as **drafts**. Open each one, read the code and its permissions, and
   **Publish** it. Until then, chats and agents can't use it.
5. For `github_repo`, save a GitHub token under **Access → Secrets** in the tool's editor. Read-only
   access to public repositories is enough. Teltaq never shows the value to the tool: the code gets a
   handle, and the value is swapped in only on the way out to `api.github.com`.

Then try the Office helper: *"How long would it take to read this paragraph? …"*, *"Total these: 3 hours at
120.50 and a licence at 99.99 with 10% off, 20% VAT"*, or *"When is the next public holiday in Germany?"*

## Write your own

A tool is a function `execute(input, context)` (in JavaScript it may be `async`) that returns JSON:

```python
def execute(input, context):
    reply = context.http.fetch(f"https://date.nager.at/api/v3/PublicHolidays/{input['year']}/{input['country']}")
    return {"holidays": json.loads(reply["text"])}
```

```javascript
async function execute(input, context) {
  const token = await context.secrets.header("GITHUB_TOKEN")
  const reply = await context.http.fetch(`https://api.github.com/repos/${input.repo}`, {
    headers: { Authorization: { ...token, prefix: "Bearer " } },
  })
  return { stars: JSON.parse(reply.text).stargazers_count }
}
```

Each folder in [`tools/`](tools) holds the source and a `tool.json` with the name, description, input and
output schemas, the **manifest** and examples:

```json
"manifest": {"network": [{"host": "api.github.com", "methods": ["GET"]}], "secrets": ["GITHUB_TOKEN"]}
```

- **Standard library only.** In JavaScript, `require` loads Node's built-in modules.
- **Network:** HTTPS only, to the listed hosts and methods, on the default port. 15 s per request, 1 MiB back.
- **Secrets:** `context.secrets.header(name)` gives a handle to put in a request header (add `prefix`
  for a scheme). A reply that repeats the value comes back as `[secret]`.
- **Limits:** 30 s per run by default. Source, input and output up to 256 KiB each.
- `context.log(...)` and `print` / `console.log` go to the run's logs.
- A tool with no permissions can't touch anything outside itself, so it runs even when only
  read-only tools are allowed. Network or secrets mark it as possibly having side effects.

The full rules are in the [code tools guide](https://teltaq.com/docs/code-tools).

## Try a tool on your computer

```bash
python harness/run.py tools/text_stats --input '{"text": "Short. Clear. Done."}'
python harness/run.py tools/public_holidays --input '{"country": "DE"}'       # real network
python harness/run.py tools/unit_convert --example 1                          # an example from tool.json
TELTAQ_SECRET_GITHUB_TOKEN=ghp_... python harness/run.py tools/github_repo --input '{"repo": "teltaq/teltaq-code-tools"}'
```

The harness gives the tool the same `context` and enforces the same manifest rules (a host or secret the
manifest doesn't list is refused), then checks the output against the output schema. It is **not** the
sandbox: Teltaq isolates each run, and its broker enforces every limit.

## Add a tool to this repository

1. Make `tools/<name>/` with the source and a `tool.json` (copy one) and at least one example.
2. `python -m unittest -v` runs every example. Fake network replies go in the example's `fake_http`.
3. `python scripts/build_exports.py` writes `exports/tool-<name>.teltaq.json`. The bundles in
   [`bundles/`](bundles) refer to tools as `{"$tool": "<name>"}` and are rebuilt too.

## Learn more

- [Code tools](https://teltaq.com/docs/code-tools), [Code Library](https://teltaq.com/docs/code-library)
  for helper code shared between tools, and [Export & import](https://teltaq.com/docs/export-import)
- Ready-made agents, apps and suites to import: [teltaq-examples](https://github.com/teltaq/teltaq-examples)
- More samples: [github.com/teltaq](https://github.com/teltaq)

## Licence

MIT. See [LICENSE](LICENSE).
