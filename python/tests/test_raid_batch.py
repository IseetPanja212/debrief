"""Tests for raid_batch.py. Runs a fake LM Studio server, so no model is needed."""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import raid_batch as rb  # noqa: E402

REPO = HERE.parents[1]
calls = []


class FakeModel(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self.send({"data": [{"id": "nomic-embed-text"}, {"id": "qwen3-8b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append(body)
        if "response_format" in body and len(calls) == 1:
            return self.send({"error": "response_format not supported"}, 400)  # first call exercises the fallback
        notes = body["messages"][1]["content"]
        items = []
        if "vendor" in notes:
            items.append({"type": "Risk", "title": "Vendor may miss delivery", "detail": "d", "owner": "Sam", "due": "", "severity": "high", "quote": "vendor might miss the delivery"})
            items.append({"type": "risk", "title": "Vendor may miss the delivery date", "detail": "longer detail", "owner": "", "due": "", "severity": "", "quote": ""})
            items.append({"type": "Decision", "title": "Invented decision", "detail": "d", "owner": "", "due": "", "severity": "", "quote": "we will move to Mars"})
        if "budget" in notes:
            items.append({"type": "Action", "title": "Send budget", "detail": "d", "owner": "Ana", "due": "2026-12-18", "severity": "", "quote": "Ana will send the budget"})
        self.send({"choices": [{"message": {"content": "<think>ok</think>```json\n" + json.dumps({"items": items}) + "\n```"}}]})


def make_docx(path: Path, paragraphs):
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')


class RaidBatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/v1"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_prompt_matches_web_app(self):
        js = subprocess.run(["node", "-e", "import('./js/raid.js').then(m => console.log(JSON.stringify(m.buildMessages('NOTES', { meetingDate: '2026-12-14', project: 'P' }))))"],
                            cwd=REPO, check=True, capture_output=True, text=True, encoding="utf-8").stdout
        self.assertEqual(json.loads(js), rb.build_messages("NOTES", "2026-12-14", "P"))

    def test_helpers_match_web_app_behavior(self):
        self.assertEqual(rb.check_quote("Single Sign-On is STILL failing", "SSO: single sign-on is still failing today"), "found")
        self.assertEqual(rb.check_quote("budget was cut in half", "nothing like that"), "missing")
        self.assertEqual(rb.parse_model_json('Sure: {"items":[{"type":"Risk","title":"x"},]} thanks'), [{"type": "Risk", "title": "x"}])
        self.assertEqual(rb.normalize_item({"category": "risks", "summary": "Late", "assignee": "N/A", "impact": "critical"})["severity"], "High")
        ids = [i["id"] for i in rb.assign_ids([{"type": "Risk"}, {"type": "Action"}], [{"id": "R-002"}, {"id": "AC-009"}])]
        self.assertEqual(ids, ["R-003", "AC-010"])
        para = " ".join(["word"] * 200)
        chunks = rb.chunk_notes("\n\n".join([para] * 10), 2500)
        self.assertTrue(len(chunks) > 1 and all(len(c) <= 2500 for c in chunks))

    def test_folder_to_excel(self):
        import openpyxl
        calls.clear()
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "2026-12-07 weekly sync.txt").write_text("The vendor might miss the delivery. Sam is chasing.")
            (d / "notes").mkdir()
            (d / "notes" / "20261214-steering.md").write_text("Ana will send the budget by Friday.\nThe vendor might miss the delivery again.")
            make_docx(d / "notes" / "2026-12-21 review.docx", ["Ana will send the budget", "No other news."])
            (d / "ignore.pdf").write_bytes(b"%PDF")
            out = d / "log.xlsx"
            self.assertEqual(rb.main([str(d), "--url", self.url, "--out", str(out)]), 0)

            self.assertEqual(calls[0]["model"], "qwen3-8b")  # skipped the embedding model
            self.assertIn("response_format", calls[0])
            self.assertNotIn("response_format", calls[1])  # fell back after the 400
            self.assertIn("Meeting date: 2026-12-07", calls[1]["messages"][1]["content"])

            wb = openpyxl.load_workbook(out)
            self.assertEqual(wb.sheetnames, ["RAID Log", "Summary", "Meetings"])
            rows = [dict(zip([c.value for c in wb["RAID Log"][1]], [c.value for c in r])) for r in wb["RAID Log"].iter_rows(min_row=2)]
            ids = [r["ID"] for r in rows]
            self.assertEqual(ids, ["R-001", "R-002", "D-001", "D-002", "AC-001", "AC-002"])
            r1 = rows[0]
            self.assertEqual((r1["Owner"], r1["Severity"], r1["Detail"], r1["Quote check"]), ("Sam", "High", "longer detail", "found"))
            self.assertEqual(rows[2]["Quote check"], "missing")  # the invented decision is flagged
            meetings = [[c.value for c in r] for r in wb["Meetings"].iter_rows(min_row=2)]
            self.assertEqual([m[0] for m in meetings], ["2026-12-07 weekly sync.txt", "20261214-steering.md", "2026-12-21 review.docx"])
            self.assertEqual([m[1] for m in meetings], ["2026-12-07", "2026-12-14", "2026-12-21"])
            self.assertEqual([m[2] for m in meetings], [2, 3, 1])

    def test_due_dates(self):
        monday = "2026-12-14"
        for raw, quote, want in [("2026-12-20", "rerun it by Friday", "2026-12-18"), ("2024-12-18", "", "2026-12-18"), ("Friday", "", "2026-12-18"),
                                 ("next Friday", "", "2026-12-25"), ("18 December", "", "2026-12-18"), ("January 6", "", "2027-01-06"), ("12/18", "", "2026-12-18"),
                                 ("end of month", "", "2026-12-31"), ("after go-live", "", ""), ("2026-02-30", "", ""), ("", "", "")]:
            with self.subTest(raw=raw):
                self.assertEqual(rb.resolve_due(raw, monday, quote), want)

    def test_keeps_whole_items_from_a_cut_off_reply(self):
        got = rb.parse_model_json('{"items":[{"type":"Risk","title":"a {b}"},{"type":"Action","title":"b"},{"type":"Iss')
        self.assertEqual([g["title"] for g in got], ["a {b}", "b"])

    def test_refuses_remote_servers(self):
        with self.assertRaises(SystemExit):
            rb.list_models("https://api.example.com/v1")

    def test_no_server(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.txt").write_text("hi")
            self.assertEqual(rb.main([d, "--url", "http://127.0.0.1:9/v1"]), 1)


if __name__ == "__main__":
    unittest.main()


class App(unittest.TestCase):
    def test_app_finds_a_server_and_writes_the_log(self):
        import os
        import app
        os.environ["NO_PAUSE"] = os.environ["NO_OPEN"] = "1"
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeModel)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                Path(d, "2026-12-14 sync.txt").write_text("Ana will send the budget by Friday.")
                servers = [("Dead", "http://127.0.0.1:9/v1"), ("Fake", f"http://127.0.0.1:{srv.server_port}/v1")]
                self.assertEqual(app.main([d], servers), 0)
                self.assertTrue(Path(d, "RAID log.xlsx").exists())
                self.assertEqual(app.main([d], [("Dead", "http://127.0.0.1:9/v1")]), 1)
        finally:
            srv.shutdown()
