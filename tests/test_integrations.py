"""Offline regression tests. No credentials or network access required."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import assistant, desk

LEAD = {
    "name": "Zara Ali",
    "email": "zara@example.com",
    "destination": "Germany",
    "message": "I have a BS in AI and a CGPA of 3.1/4. My budget is PKR 35 lakh. Are there scholarships for Fall 2027?",
}


class AssistantTests(unittest.TestCase):
    def test_local_hints(self):
        self.assertEqual(
            assistant.extract(LEAD["message"]),
            {
                "qualification": "BS in AI",
                "cgpa": "3.1/4",
                "budget": "PKR 35 lakh",
                "intake": "Fall 2027",
            },
        )
        self.assertIn("tuition alone", desk.prepare(LEAD)["draft"])
        self.assertFalse(assistant.extract("Will there be scholarships?"))

    def test_roman_urdu(self):
        lead = desk.prepare(
            dict(
                LEAD, message="Mera budget 35 lakh hai. Kya scholarship mil sakti hai?"
            )
        )
        self.assertEqual(lead["topic"], "Funding")
        self.assertIn("35 lakh mein", lead["draft"])
        self.assertEqual(
            desk.classify("Apply karne ki aakhri tareekh kya hai?"), "Deadlines"
        )

    def test_minimized_payload(self):
        x = assistant.request_body(
            dict(LEAD, message="Call +92 300 1234567 or email me@example.com"), desk.ASK
        )
        self.assertTrue(x["response_format"]["json_schema"]["strict"])
        for val in ["1234567", "me@example.com", LEAD["name"], LEAD["email"]]:
            self.assertNotIn(val, json.dumps(x))

    def test_key_missing(self):
        with (
            patch.dict(os.environ, {"GROQ_API_KEY": ""}),
            patch.object(assistant, "HTTPSConnection") as client,
        ):
            with self.assertRaises(assistant.SuggestionError):
                assistant.suggest(LEAD, desk.ASK)
            client.assert_not_called()

    def fake(self, data, status=200):
        with (
            patch.dict(os.environ, {"GROQ_API_KEY": "test-only"}),
            patch.object(assistant, "HTTPSConnection") as conn,
        ):
            response = conn.return_value.getresponse.return_value
            response.status = status
            response.read.return_value = json.dumps(
                {
                    "choices": [
                        {
                            "finish_reason": "stop",
                            "message": {"content": json.dumps(data)},
                        }
                    ]
                }
            ).encode()
            return assistant.suggest(LEAD, desk.ASK)

    def test_keep_only_quoted_fields(self):
        x = self.fake(
            {
                "topic": "Funding",
                "reply": "Does this include housing?",
                "qualification": "BS in AI",
                "cgpa": "3.1/4",
                "budget": "99 dollars",
                "intake": "",
            }
        )
        self.assertEqual(x["profile"], {"qualification": "BS in AI", "cgpa": "3.1/4"})
        self.assertIn("Hi Zara", x["draft"])

    def test_provider_errors(self):
        for status in (200, 401, 429, 503):
            with (
                self.subTest(status=status),
                self.assertRaises(assistant.SuggestionError),
            ):
                self.fake({}, status)


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        mock = patch.object(desk, "DB", Path(temp.name) / "test.db")
        mock.start()
        self.addCleanup(mock.stop)
        desk.init()
        desk.save(LEAD)
        self.row = desk.state()["rows"][0]

    def action(self, action, **changes):
        return desk.update(dict(self.row, action=action, **changes))

    def test_no_automatic_outbound(self):
        self.assertFalse(desk.claim()["available"])
        with patch.object(assistant, "suggest") as method:
            with self.assertRaises(ValueError):
                desk.route("/api/suggest", {"id": self.row["id"], "preview": {}})
            method.assert_not_called()

    def test_suggestion_does_not_save(self):
        d = {"id": self.row["id"]}
        preview = desk.route("/api/preview", d)
        with patch.object(assistant, "suggest", return_value={"draft": "New"}):
            self.assertEqual(
                desk.route("/api/suggest", dict(d, preview=preview))["draft"], "New"
            )
        self.assertEqual(desk.state()["rows"][0]["draft"], self.row["draft"])

    def test_only_current_saved_reply(self):
        with self.assertRaises(ValueError):
            self.action("approve", draft="unsaved")
        self.action("approve")
        self.action("draft", draft="Updated")
        self.assertFalse(desk.claim()["available"])

    def test_cancel_and_close(self):
        self.action("approve")
        self.action("cancel")
        self.assertFalse(desk.claim()["available"])
        self.action("approve")
        self.action("close")
        self.assertFalse(desk.claim()["available"])

    def test_parallel_claim_only_once(self):
        self.action("approve")
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: desk.claim(), range(2)))
        self.assertEqual(sum(v["available"] for v in results), 1)
        record = next(v for v in results if v["available"])
        self.assertNotIn("message", record)
        self.assertEqual(record["draft"], self.row["draft"])
        with self.assertRaises(ValueError):
            self.action("delete")
        for _ in range(2):
            desk.complete({"ticket": record["ticket"], "draftId": "mock"})
        self.assertFalse(desk.claim()["available"])
        self.assertEqual(desk.state()["rows"][0]["phase"], "Draft created")

    def test_no_requeue_without_check(self):
        self.action("approve")
        old = desk.claim()
        with self.assertRaises(ValueError):
            self.action("cancel")
        self.action("cancel", checked=True)
        self.action("approve")
        desk.claim()
        with self.assertRaises(ValueError):
            desk.complete({"ticket": old["ticket"], "draftId": "stale"})
        self.action("reconcile", checked=True)
        self.assertEqual(desk.state()["rows"][0]["phase"], "Draft created")

    def test_integration_is_manual_draft_only(self):
        path = (
            Path(__file__).resolve().parents[1] / "workflows" / "03_Google_Export.json"
        )
        wf = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(wf["active"])
        nodes = wf["nodes"]
        self.assertTrue(all("credentials" not in n for n in nodes))
        self.assertEqual(
            [n["type"] for n in nodes if n["type"].endswith("Trigger")],
            ["n8n-nodes-base.manualTrigger"],
        )
        gmail = next(n["parameters"] for n in nodes if n["type"].endswith(".gmail"))
        self.assertEqual((gmail["resource"], gmail["operation"]), ("draft", "create"))
        sheet = next(
            n["parameters"] for n in nodes if n["type"].endswith(".googleSheets")
        )
        self.assertEqual(sheet["columns"]["matchingColumns"], ["InquiryID"])
        self.assertEqual(sheet["options"]["cellFormat"], "RAW")
