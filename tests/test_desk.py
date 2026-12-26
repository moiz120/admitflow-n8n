"""Exercise the desk in a disposable database using only the standard library."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from backend import desk

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = {
    "name": "Sara Khan",
    "email": "sara@example.com",
    "destination": "Italy",
    "message": "Do you need my final transcript and degree documents?",
}


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        mock = patch.object(desk, "DB", Path(tmp.name) / "test.sqlite3")
        mock.start()
        self.addCleanup(mock.stop)
        desk.init()

    def test_classification(self):
        for question, topic in [
            ("Hello", "General"),
            ("What is the deadline for fall intake?", "Deadlines"),
            ("When is the scholarship deadline?", "Deadlines"),
            ("What's the document submission deadline?", "Deadlines"),
            ("Can I book an appointment?", "Appointment"),
            ("Which programs fit my profile?", "Programs"),
            ("Can I get a scholarship?", "Funding"),
            (SAMPLE["message"], "Documents"),
        ]:
            with self.subTest(topic=topic):
                self.assertEqual(desk.classify(question), topic)

    def test_idempotent_examples(self):
        desk.examples()
        desk.examples()
        self.assertEqual(len(desk.state()["rows"]), 3)
        self.assertEqual(len(desk.due()), 2)

    def test_analyze_without_writing(self):
        data = desk.route("/api/analyze", SAMPLE)
        self.assertIn("Hi Sara", data["draft"])
        self.assertIn("Italy", data["draft"])
        self.assertEqual(desk.state()["rows"], [])

    def test_review_timer(self):
        desk.route("/api/record", dict(SAMPLE, hours=2))
        row = desk.state()["rows"][0]
        self.assertEqual(row["source"], "n8n")
        self.assertEqual(
            (
                datetime.fromisoformat(row["due"])
                - datetime.fromisoformat(row["created"])
            ).total_seconds(),
            7200,
        )

    def test_retry_preserves_edited_reply(self):
        first = desk.save(SAMPLE)
        desk.update(
            {
                "id": first["id"],
                "action": "draft",
                "draft": "Reviewed",
                "topic": "Documents",
            }
        )
        second = desk.save(dict(SAMPLE, email="  SARA@example.com "))
        self.assertFalse(second["created"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(desk.state()["rows"][0]["draft"], "Reviewed")

    def test_new_question_for_same_student(self):
        desk.save(SAMPLE)
        self.assertTrue(
            desk.save(dict(SAMPLE, message="Can I book an appointment?"))["created"]
        )

    def test_close_reopen_snooze_delete(self):
        key = desk.save(SAMPLE)["id"]
        for action, count in [
            ("now", 1),
            ("close", 0),
            ("now", 1),
            ("later", 0),
            ("delete", 0),
        ]:
            desk.update({"id": key, "action": action})
            self.assertEqual(len(desk.due()), count)
        self.assertEqual(desk.state()["rows"], [])

    def test_followup_data_is_minimal(self):
        desk.examples()
        for item in desk.due():
            self.assertEqual(set(item), {"id", "topic", "due"})
        self.assertIn("2 due", desk.route("/api/refresh", {})["summary"])

    def test_empty_digest(self):
        self.assertIn("All caught up", desk.route("/api/refresh", {})["summary"])

    def test_reject_invalid_inputs(self):
        for changes in [
            {"name": " "},
            {"email": "no-at-sign"},
            {"hours": 0},
            {"hours": 169},
            {"message": "a" * 2001},
        ]:
            with self.subTest(fields=list(changes)), self.assertRaises(ValueError):
                desk.route("/api/record", {**SAMPLE, **changes})
        self.assertFalse(desk.state()["rows"])


class WorkflowTests(unittest.TestCase):
    def test_workflow_contract(self):
        for name, paths in [
            ("01_Intake", {"analyze", "record"}),
            ("02_Followups", {"due", "digest"}),
        ]:
            wf = json.loads(
                (ROOT / "workflows" / (name + ".json")).read_text(encoding="utf-8")
            )
            self.assertFalse(wf["active"])
            self.assertEqual(wf["settings"]["timezone"], "Asia/Karachi")
            nodes = {n["name"]: n for n in wf["nodes"]}
            self.assertEqual(len(nodes), len(wf["nodes"]))
            urls = {
                n["parameters"]["url"]
                for n in nodes.values()
                if n["type"] == "n8n-nodes-base.httpRequest"
            }
            self.assertEqual(urls, {"http://127.0.0.1:8765/api/" + p for p in paths})
            for start, branches in wf["connections"].items():
                self.assertIn(start, nodes)
                for branch in branches["main"]:
                    for edge in branch:
                        self.assertIn(edge["node"], nodes)
