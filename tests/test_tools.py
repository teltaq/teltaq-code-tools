"""Every example in tools/*/tool.json, through the harness, plus the manifest rules.

    python -m unittest -v        (needs Node for the JavaScript tools)
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "harness"))

import run as harness  # noqa: E402

TOOLS = sorted(d for d in os.listdir(os.path.join(ROOT, "tools")) if os.path.isfile(os.path.join(ROOT, "tools", d, "tool.json")))


def tool_dir(name):
    return os.path.join(ROOT, "tools", name)


def subset(expected, actual):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and subset(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) <= len(actual) and all(subset(e, a) for e, a in zip(expected, actual))
    if isinstance(expected, float) or isinstance(actual, float):
        return abs(float(expected) - float(actual)) < 1e-9
    return expected == actual


class Examples(unittest.TestCase):
    def test_every_example(self):
        for name in TOOLS:
            spec = harness.load(tool_dir(name))
            self.assertTrue(spec["examples"], f"{name} has no example")
            for i, example in enumerate(spec["examples"], start=1):
                with self.subTest(tool=name, example=i):
                    result = harness.run(tool_dir(name), example["input"], example.get("secrets", {}),
                                         example.get("fake_http") or ({} if spec["manifest"].get("network") else None))
                    self.assertEqual(result["problems"], [])
                    self.assertTrue(subset(example["expect"], result["output"]),
                                    f"{json.dumps(result['output'])} doesn't match {json.dumps(example['expect'])}")


class Specs(unittest.TestCase):
    def test_specs_are_complete(self):
        for name in TOOLS:
            spec = harness.load(tool_dir(name))
            with self.subTest(tool=name):
                self.assertEqual(spec["name"], name)
                self.assertRegex(name, r"^[a-z][a-z0-9_]{0,63}$")
                self.assertIn(spec["language"], ("python", "javascript"))
                self.assertIn("execute", spec["source_code"])
                self.assertEqual(spec["input_schema"].get("type"), "object")
                self.assertLessEqual(set(spec["manifest"]), {"network", "secrets"})  # web tools: no files / env


class Manifest(unittest.TestCase):
    def test_a_host_outside_the_manifest_is_refused(self):
        http = harness.Http({"network": [{"host": "date.nager.at", "methods": ["GET"]}]}, {})
        with self.assertRaises(harness.PermissionDenied):
            http.fetch("https://example.com/")
        with self.assertRaises(harness.PermissionDenied):
            http.fetch("https://date.nager.at/x", {"method": "POST"})
        with self.assertRaises(harness.PermissionDenied):
            http.fetch("http://date.nager.at/x")

    def test_no_permission_no_network(self):
        spec = harness.load(tool_dir("text_stats"))
        context = harness.Context(spec, {})
        with self.assertRaises(harness.PermissionDenied):
            context.http.fetch("https://example.com/")

    def test_undeclared_secret_is_refused(self):
        with self.assertRaises(harness.PermissionDenied):
            harness.Secrets(["GITHUB_TOKEN"]).header("OTHER")

    def test_secret_handle_is_swapped_in_on_the_way_out(self):
        http = harness.Http({"network": [{"host": "api.github.com", "methods": ["GET"]}]}, {"T": "s3cret"},
                            fake={"https://api.github.com/x": {"text": "echo s3cret"}})
        self.assertEqual(http.fetch("https://api.github.com/x")["text"], "echo s3cret")  # fakes are returned as given
        self.assertEqual(http._header({"$secret": "T", "prefix": "Bearer "}), "Bearer s3cret")


if __name__ == "__main__":
    unittest.main()
