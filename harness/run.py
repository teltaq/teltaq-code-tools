"""Run a code tool on your computer the way Teltaq calls it, to try it before you import it.

    python harness/run.py tools/text_stats --input '{"text": "Hello there."}'
    python harness/run.py tools/public_holidays --example 1      # an example from tool.json, network faked
    python harness/run.py tools/github_repo --input '{"repo": "teltaq/teltaq-code-tools"}'   # real network

JavaScript tools are handed to harness/run.mjs (needs Node). Secrets come from TELTAQ_SECRET_<NAME>.

This is a convenience, NOT the sandbox: Teltaq runs tools in an isolated sandbox with a broker that
enforces the manifest, limits and timeouts. The harness checks the same manifest rules (HTTPS, listed
hosts and methods, declared secrets) so a tool that works here is likely to work there.
"""
from __future__ import annotations

import argparse
import inspect
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BACK = 1024 * 1024


class PermissionDenied(Exception):
    pass


def load(tool_dir: str) -> Dict[str, Any]:
    with open(os.path.join(tool_dir, "tool.json"), encoding="utf-8") as fh:
        spec = json.load(fh)
    with open(os.path.join(tool_dir, spec["source"]), encoding="utf-8") as fh:
        spec["source_code"] = fh.read()
    return spec


class Http:
    """``context.http``: only HTTPS, only the manifest's hosts and methods. Secret handles are swapped in here."""

    def __init__(self, manifest: Dict[str, Any], secrets: Dict[str, str], fake: Optional[Dict[str, Any]] = None):
        self.allowed = {e["host"]: {m.upper() for m in e["methods"]} for e in manifest.get("network", [])}
        self.secrets = secrets
        self.fake = fake

    def _header(self, value: Any) -> str:
        if isinstance(value, dict) and "$secret" in value:
            name = value["$secret"]
            if name not in self.secrets:
                raise PermissionDenied(f"Secret {name} isn't set (TELTAQ_SECRET_{name})")
            return str(value.get("prefix", "")) + self.secrets[name]
        return str(value)

    def fetch(self, url: str, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        options = options or {}
        method = str(options.get("method", "GET")).upper()
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https":
            raise PermissionDenied("Only https:// URLs are allowed")
        if parts.username or parts.password or parts.port:
            raise PermissionDenied("No credentials or ports in the URL")
        if method not in self.allowed.get(parts.hostname or "", set()):
            raise PermissionDenied(f"The manifest doesn't allow {method} to {parts.hostname}")
        headers = {k: self._header(v) for k, v in (options.get("headers") or {}).items()}
        if self.fake is not None:
            reply = self.fake.get(url)
            if reply is None:
                raise PermissionDenied(f"No fake reply for {url}")
            for name, value in (reply.get("expect_header") or {}).items():
                if headers.get(name) != value:
                    raise AssertionError(f"header {name} was {headers.get(name)!r}, expected {value!r}")
            return {"url": url, "status": reply.get("status", 200), "headers": {}, "text": reply.get("text", ""),
                    "truncated": False}
        body = options.get("body")
        request = urllib.request.Request(url, method=method, headers=headers,
                                         data=body.encode() if isinstance(body, str) else None)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - https only, checked above
                raw, status, got = response.read(MAX_BACK + 1), response.status, dict(response.headers)
        except urllib.error.HTTPError as err:
            raw, status, got = err.read(MAX_BACK + 1), err.code, dict(err.headers)
        text = raw[:MAX_BACK].decode("utf-8", "replace")
        for secret in self.secrets.values():  # as the broker does: a secret never comes back
            text = text.replace(secret, "[secret]")
        return {"url": url, "status": status, "headers": got, "text": text, "truncated": len(raw) > MAX_BACK}


class Secrets:
    def __init__(self, declared: List[str]):
        self.declared = declared

    def header(self, name: str) -> Dict[str, str]:
        if name not in self.declared:
            raise PermissionDenied(f"The manifest doesn't declare the secret {name}")
        return {"$secret": name}


class Absent:
    def __init__(self, name: str):
        self.name = name

    def __getattr__(self, _method: str) -> Callable[..., Any]:
        def refuse(*_args: Any, **_kwargs: Any) -> Any:
            raise PermissionDenied(f"This tool has no {self.name} permission.")
        return refuse


class Context:
    def __init__(self, spec: Dict[str, Any], secrets: Dict[str, str], fake: Optional[Dict[str, Any]] = None):
        manifest = spec.get("manifest") or {}
        self.tool = spec["name"]
        self.run_id = f"local_{uuid.uuid4().hex[:12]}"
        self.logs: List[str] = []
        self.http = Http(manifest, secrets, fake) if manifest.get("network") else Absent("network")
        self.secrets = Secrets(manifest.get("secrets", [])) if manifest.get("secrets") else Absent("secrets")
        self.files, self.env = Absent("files"), Absent("env")

    def log(self, *parts: Any) -> None:
        self.logs.append(" ".join(str(p) for p in parts))


def check_output(schema: Dict[str, Any], output: Any) -> List[str]:
    """The checks Teltaq makes on a result: an object, with the schema's required keys and simple types."""
    if schema.get("type") == "object" and not isinstance(output, dict):
        return ["the output must be a JSON object"]
    problems = [f"missing '{key}'" for key in schema.get("required", []) if key not in output]
    kinds = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}
    for key, prop in (schema.get("properties") or {}).items():
        want = kinds.get(prop.get("type", ""))
        if key in output and want and not isinstance(output[key], want):
            problems.append(f"'{key}' should be {prop['type']}")
    try:
        json.dumps(output)
    except (TypeError, ValueError):
        problems.append("the output isn't JSON")
    return problems


def run_python(spec: Dict[str, Any], value: Dict[str, Any], secrets: Dict[str, str],
               fake: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    scope: Dict[str, Any] = {"__name__": "teltaq_tool"}
    exec(compile(spec["source_code"], spec["source"], "exec"), scope)  # noqa: S102 - your own tool, on purpose
    context = Context(spec, secrets, fake)
    result = scope["execute"](value, context)
    if inspect.iscoroutine(result):
        import asyncio
        result = asyncio.run(result)
    return {"output": result, "logs": context.logs}


def run(tool_dir: str, value: Dict[str, Any], secrets: Optional[Dict[str, str]] = None,
        fake: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Run a tool once: ``{"output": ..., "logs": [...], "problems": [...]}``."""
    spec = load(tool_dir)
    secrets = secrets if secrets is not None else {
        name: os.environ[f"TELTAQ_SECRET_{name}"] for name in spec.get("manifest", {}).get("secrets", [])
        if f"TELTAQ_SECRET_{name}" in os.environ}
    if spec["language"] == "javascript":
        payload = json.dumps({"input": value, "secrets": secrets, "fake": fake})
        proc = subprocess.run(["node", os.path.join(HERE, "run.mjs"), tool_dir, "--json"], input=payload,
                              capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "the JavaScript tool failed")
        result = json.loads(proc.stdout)
    else:
        result = run_python(spec, value, secrets, fake)
    result["problems"] = check_output(spec.get("output_schema") or {}, result["output"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("tool", help="A tool folder, e.g. tools/text_stats")
    parser.add_argument("--input", help="The input as JSON")
    parser.add_argument("--example", type=int, help="Run example N from tool.json (1-based, network faked)")
    args = parser.parse_args()
    spec = load(args.tool)
    fake = None
    secrets = None
    if args.example:
        example = spec["examples"][args.example - 1]
        value, fake, secrets = example["input"], example.get("fake_http"), example.get("secrets")
    elif args.input:
        value = json.loads(args.input)
    else:
        parser.error("give --input or --example")
    try:
        result = run(args.tool, value, secrets, fake)
    except PermissionDenied as err:
        sys.exit(f"permission_denied: {err}")
    except RuntimeError as err:  # a JavaScript tool's error, already labelled by run.mjs
        sys.exit(str(err))
    for entry in result["logs"]:
        print(f"[log] {entry}", file=sys.stderr)
    print(json.dumps(result["output"], indent=2))
    for problem in result["problems"]:
        print(f"[output] {problem}", file=sys.stderr)
    sys.exit(1 if result["problems"] else 0)


if __name__ == "__main__":
    main()
