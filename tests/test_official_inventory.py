"""Check the dated official documentation comparison without network access."""

import hashlib
import json
import re
import unittest
from pathlib import Path
from zipfile import ZipFile

REFERENCES = Path(__file__).resolve().parents[1] / "references"
STRUCTURE = REFERENCES / "official-api-structure-2026-12-13.zip"
BASELINE = REFERENCES / "official-api-snapshot-2026-09-16.zip"
DOC_KEYS = {"description", "summary", "title", "example", "examples", "x-codeSamples"}


def sha256(blob):
    return hashlib.sha256(blob).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def contract(data, *, retain_hashes=False):
    if isinstance(data, list):
        return [contract(v, retain_hashes=retain_hashes) for v in data]
    if not isinstance(data, dict):
        return data
    return {
        k: "sha256:" + sha256(canonical(v))
        if k in DOC_KEYS
        else contract(v, retain_hashes=retain_hashes)
        for k, v in data.items()
        if retain_hashes or k not in DOC_KEYS
    }


def operations(spec):
    return {
        method.upper() + " " + path: operation
        for path, verbs in spec["paths"].items()
        for method, operation in verbs.items()
        if method in {"get", "post", "delete", "patch", "put", "head", "options", "trace"}
    }


def changed(old, new):
    return {k for k in old.keys() & new.keys() if old[k] != new[k]}


class OfficialInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(BASELINE) as previous, ZipFile(STRUCTURE) as current:
            cls.previous = {
                entry["archiveMember"]: (entry["sha256"], previous.read(entry["archiveMember"]))
                for entry in json.loads(previous.read("sources.json"))
            }
            cls.old = json.loads(cls.previous["openapi.json"][1])
            cls.old_async = json.loads(cls.previous["asyncapi.json"][1])
            cls.sources = {row["name"]: row for row in json.loads(current.read("sources.json"))}
            cls.rest = json.loads(current.read(cls.sources["rest"]["structure"]))
            cls.ws = json.loads(current.read(cls.sources["async"]["structure"]))
        cls.boundary = (REFERENCES / "official-openapi-boundary.md").read_text(encoding="utf-8")

    def test_both_baselines_and_internal_refs(self):
        for expected, blob in self.previous.values():
            self.assertEqual(sha256(blob), expected)
        self.assertEqual(
            set(self.sources), {"rest", "async", "overview", "llms", "markdown", "faq"}
        )
        for entry in self.sources.values():
            self.assertRegex(entry["url"], r"^https://(developers|openapi)\.tossinvest\.com/")
            self.assertEqual(entry["status"], 200)
            self.assertEqual(entry["url"], entry["finalUrl"])
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(entry["retrievedUtc"].startswith("2026-12-13T"))
        for key, doc, count in (("rest", self.rest, 439), ("async", self.ws, 24)):
            self.assertEqual(sha256(canonical(doc)), self.sources[key]["structureSha256"])
            refs = re.findall(r'"\$ref":"#/(.*?)"', canonical(doc).decode())
            self.assertEqual(len(refs), count)
            for ref in refs:
                target = doc
                for field in ref.split("/"):
                    target = target[field.replace("~1", "/").replace("~0", "~")]
                self.assertIsInstance(target, dict)

    def test_rest_changes_and_coverage(self):
        before = operations(self.old)
        now = operations(self.rest)
        self.assertEqual((self.rest["openapi"], self.rest["info"]["version"]), ("3.1.0", "1.2.32"))
        self.assertEqual((len(self.rest["paths"]), len(now), len(self.rest["tags"])), (40, 43, 15))
        self.assertEqual(len({v["operationId"] for v in now.values()}), 43)
        self.assertLessEqual(before.keys(), now.keys())
        additions = {
            "GET /api/v1/" + suffix
            for suffix in (
                "rankings/investor-trading",
                "sectors",
                "sectors/rankings",
                "sectors/{sectorId}",
                "sectors/{sectorId}/etfs",
                "sectors/{sectorId}/stocks",
                "transactions",
            )
        }
        self.assertEqual(now.keys() - before.keys(), additions)
        for endpoint in additions:
            self.assertIn(endpoint, self.boundary)
        self.assertEqual(len(changed(contract(before, retain_hashes=True), now)), 7)
        changed_responses = changed(contract(before), contract(now))
        self.assertEqual(
            changed_responses,
            {
                "DELETE /api/v1/conditional-orders/{conditionalOrderId}",
                "POST /api/v1/conditional-orders/{conditionalOrderId}/modify",
            },
        )
        for key in changed_responses:
            self.assertEqual(
                now[key]["responses"].keys() - before[key]["responses"].keys(), {"409"}
            )
        old_schemas = self.old["components"]["schemas"]
        current = self.rest["components"]["schemas"]
        self.assertLessEqual(old_schemas.keys(), current.keys())
        self.assertEqual(len(current), 109)
        self.assertEqual(len(changed(contract(old_schemas, retain_hashes=True), current)), 5)
        self.assertEqual(
            changed(contract(old_schemas), contract(current)), {"ConditionalOrderCondition"}
        )
        self.assertIn("orderSide", current["ConditionalOrderCondition"]["required"])
        self.assertEqual(len(re.findall(r"^\| `[A-Z_]+` \| \d+ TPS", self.boundary, re.M)), 21)

    def test_async_changes(self):
        self.assertEqual((self.ws["asyncapi"], self.ws["info"]["version"]), ("3.0.0", "1.2.3"))
        self.assertEqual(len(self.ws["channels"]), 5)
        self.assertEqual(len(self.ws["operations"]), 12)
        self.assertEqual(
            self.ws["channels"].keys() - self.old_async["channels"].keys(),
            {"realtime-conditional-order"},
        )
        self.assertEqual(
            self.ws["operations"].keys() - self.old_async["operations"].keys(),
            {"subscribeConditionalOrder", "receiveConditionalOrder"},
        )
        self.assertFalse(
            changed(
                contract(self.old_async["operations"], retain_hashes=True), self.ws["operations"]
            )
        )
