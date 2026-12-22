"""Debrief window engine: building a log through a fake local model, highlights, edits and export."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["DEBRIEF_EXPORTS"] = tempfile.mkdtemp()

import core  # noqa: E402
import app  # noqa: E402

NOTES = """Steering group
Budget review: Sam said the cloud bill is running 20% over plan.
If nothing changes we will run out of hosting budget by March.
We decided to move the test servers to the cheaper tier.
Sam will send the new forecast on Friday."""

REPLY = {"items": [
    {"type": "Risk", "title": "Hosting budget runs out by March", "detail": "", "owner": "", "due": "", "severity": "High",
     "quote": "we will run out of hosting budget by March"},
    {"type": "Decision", "title": "Move test servers to cheaper tier", "detail": "", "owner": "", "due": "", "severity": "",
     "quote": "We decided to move the test servers to the cheaper tier"},
    {"type": "Action", "title": "Send new forecast", "detail": "", "owner": "Sam", "due": "", "severity": "",
     "quote": "Sam will send the new forecast on Friday"},
    {"type": "Issue", "title": "Made up item", "detail": "", "owner": "", "due": "", "severity": "Low",
     "quote": "the auditors rejected the invoices"},
]}


# a second meeting: one real update, one with no proof, one about an item that doesn't exist
LATER = "Sam sent the forecast this morning, so that one is finished.\nWe decided to move the test servers to the cheaper tier. We will run out of hosting budget by March."
UPDATES = {"updates": [
    {"id": "AC-001", "change": "done", "due": "", "owner": "", "quote": "Sam sent the forecast this morning"},
    {"id": "R-001", "change": "done", "due": "", "owner": "", "quote": "the board approved more budget"},
    {"id": "AC-099", "change": "done", "due": "", "owner": "", "quote": "that one is finished"},
]}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send({"data": [{"id": "test-model"}]})

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply = UPDATES if asked["messages"][0]["content"].startswith("You check whether") else REPLY
        self._send({"choices": [{"message": {"content": json.dumps(reply)}}]})


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_sample_highlights(self):
        st = app.Api().open_sample()
        self.assertEqual([len(m["items"]) for m in st["project"]["meetings"]], [5, 9])
        for it in [i for m in st["project"]["meetings"] for i in m["items"]]:
            m = next(x for x in st["project"]["meetings"] if it in x["items"])
            a, b = it["span"]
            self.assertTrue(m["notes"][a:b].lower().startswith(it["quote"].lower()[:12]))

    def test_build_and_edit(self):
        api = app.Api()
        api.new_project("Cloud move")
        r = api.build("Steering group", "2026-12-21", NOTES, self.url, "test-model")
        self.assertNotIn("error", r)
        items = {i["type"]: i for i in r["meeting"]["items"]}
        self.assertEqual(items["Risk"]["id"], "R-001")
        self.assertIsNotNone(items["Risk"]["span"])
        self.assertEqual(items["Issue"]["check"], "missing")
        self.assertIsNone(items["Issue"]["span"])
        # a second meeting keeps numbering going
        r2 = api.build("Steering group 2", "2026-12-28", NOTES, self.url, "test-model")
        self.assertEqual({i["type"]: i for i in r2["meeting"]["items"]}["Risk"]["id"], "R-002")
        mid = r["meeting"]["id"]
        self.assertTrue(api.update_item(mid, "AC-001", {"status": "Done", "owner": "Sam K"}))
        self.assertTrue(api.delete_item(mid, "I-001"))
        again = app.Api()  # reload from disk
        m = next(x for x in again.get_state()["project"]["meetings"] if x["id"] == mid)
        self.assertEqual(next(i for i in m["items"] if i["id"] == "AC-001")["owner"], "Sam K")
        self.assertFalse(any(i["id"] == "I-001" for i in m["items"]))
        out = again.export_excel()
        self.assertTrue(Path(out["path"]).exists())

    def test_model_down(self):
        api = app.Api()
        api.new_project("Offline")
        r = api.build("x", "2026-12-21", NOTES, "http://127.0.0.1:9/v1", "none")
        self.assertIn("error", r)
        servers = core.detect([("Fake", self.url), ("Nothing", "http://127.0.0.1:9/v1")])
        self.assertEqual([s["up"] for s in servers], [True, False])

    def test_not_local(self):
        api = app.Api()
        api.new_project("Remote")
        self.assertIn("error", api.build("x", "2026-12-21", NOTES, "http://example.com/v1", "m"))


class FirstRun(unittest.TestCase):
    def setUp(self):
        for f in core.data_dir().glob("projects.json"):
            f.unlink()

    def test_walkthrough_shows_once(self):
        self.assertTrue(app.Api().get_state()["first"])
        app.Api().toured()
        self.assertFalse(app.Api().get_state()["first"])

    def test_people_already_using_it_are_left_alone(self):
        app.Api().open_sample()
        self.assertFalse(app.Api().get_state()["first"])


if __name__ == "__main__":
    unittest.main()


class Projects(Desktop):
    """Second meetings, files, and undoing mistakes."""
    test_sample_highlights = None

    def two_meetings(self):
        api = app.Api()
        api.new_project("Two meetings")
        api.build("Budget review", "2026-12-14", NOTES, self.url, "test-model")
        r = api.build("Follow-up", "2026-12-21", LATER, self.url, "test-model")
        return api, r["meeting"]

    def test_second_meeting_settles_earlier_items(self):
        api, m = self.two_meetings()
        first = api._project()["meetings"][0]
        self.assertEqual(next(i for i in first["items"] if i["id"] == "AC-001")["due"], "2026-12-18", "Friday, worked out from the meeting date")
        self.assertEqual([u["id"] for u in m["updates"]], ["AC-001"], "only updates the notes back up word for word")
        api.answer_update(m["id"], "AC-001", True)
        done = next(i for i in first["items"] if i["id"] == "AC-001")
        self.assertEqual((done["status"], done["closed_on"]), ("Done", "2026-12-21"))

    def test_repeated_items_can_be_folded_in(self):
        api, m = self.two_meetings()
        again = next(i for i in m["items"] if i["type"] == "Risk")
        self.assertEqual(again["same_as"], "R-001")
        api.merge_item(m["id"], again["id"], True)
        self.assertNotIn(again["id"], [i["id"] for i in api._meeting(m["id"])["items"]])
        self.assertEqual(api._project()["meetings"][0]["items"][0]["history"][0]["change"], "raised again")

    def test_delete_undo_and_ids_never_come_back(self):
        api, m = self.two_meetings()
        new = api.add_item(m["id"], "Action", "Call the bank")["id"]
        api.delete_item(m["id"], new)
        api.undo()
        self.assertIn(new, [i["id"] for i in api._meeting(m["id"])["items"]])
        api.delete_item(m["id"], new)
        self.assertNotEqual(api.add_item(m["id"], "Action", "Something else")["id"], new)
        api.delete_meeting(m["id"])
        self.assertEqual(len(api._project()["meetings"]), 1)
        api.undo()
        self.assertEqual(len(api._project()["meetings"]), 2)
        n = len(api.s["projects"])
        api.delete_project()
        api.undo()
        self.assertEqual((len(api.s["projects"]), api._project()["name"]), (n, "Two meetings"))

    def test_transcripts_and_files(self):
        import base64
        vtt = ("WEBVTT\n\n1\n00:00:01.000 --> 00:00:04.000\n<v Priya Raman>Morning all.</v>\n\n2\n00:00:04.000 --> 00:00:06.000\n<v Priya Raman>Let's start.</v>\n\n"
               "3\n00:00:06.000 --> 00:00:09.000\nMarcus Webb: The export is done.\n")
        r = app.Api().read_file("Weekly_sync 2026-12-14.vtt", base64.b64encode(vtt.encode()).decode())
        self.assertEqual(r, {"notes": "Priya Raman: Morning all. Let's start.\nMarcus Webb: The export is done.", "name": "Weekly sync", "date": "2026-12-14"})
        self.assertIn("not .pdf", app.Api().read_file("a.pdf", "")["error"])


class Clipboard(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows clipboard")
    def test_copy_text(self):
        self.assertTrue(core.copy_text("Copied by the Windows build check"))


class Launch(unittest.TestCase):
    def test_nothing_public_for_the_window_library_to_walk(self):
        """pywebview scans public attributes when the window opens. A window object there froze every launch."""
        api = app.Api()
        api._window = object()
        import inspect
        for name in dir(api):
            if name.startswith("_"):
                continue
            v = getattr(api, name)
            self.assertTrue(inspect.ismethod(v) or type(v).__module__ == "builtins", f"{name} would be scanned at launch")
