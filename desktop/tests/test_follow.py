"""Debrief's follow-through: emails, tracker files, meeting-to-meeting changes and risk scores."""
import csv
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())

import core  # noqa: E402
import app  # noqa: E402
import follow  # noqa: E402
from datetime import date  # noqa: E402

follow.TODAY = date(2026, 12, 14)


class Follow(unittest.TestCase):
    def setUp(self):
        self.api = app.Api()
        self.api.s = core.add_sample({"projects": []})
        self.p = self.api.s["projects"][0]
        self.api.answer_update("sample", "AC-001", True)  # the test import went through
        self.m = self.p["meetings"][-1]
        self.out = Path(tempfile.mkdtemp())

    def test_changes_since_kickoff(self):
        c = follow.changes(self.p, self.m)
        self.assertFalse(c["first"])
        self.assertEqual(len(c["new"]), 9)
        self.assertEqual([i["id"] for i in c["closed"]], ["AC-001"])
        self.assertEqual([i["id"] for i in c["overdue"]], ["AC-002"])
        first = follow.changes(self.p, self.p["meetings"][0])
        self.assertTrue(first["first"])

    def test_closed_is_only_since_the_last_meeting(self):
        third = {"id": "m3", "name": "Third", "date": "2026-12-21", "notes": "", "items": []}
        self.p["meetings"].append(third)
        self.assertEqual([i["id"] for i in follow.changes(self.p, third)["closed"]], ["AC-001"], "closed at the meeting before this one")
        fourth = dict(third, id="m4", date="2026-12-28")
        self.p["meetings"].append(fourth)
        self.assertEqual(follow.changes(self.p, fourth)["closed"], [])

    def test_overdue_counts_from_today_not_the_meeting(self):
        self.addCleanup(setattr, follow, "TODAY", follow.TODAY)
        follow.TODAY = date(2026, 12, 22)
        self.assertIn("AC-003", [i["id"] for i in follow.changes(self.p, self.m)["overdue"]])

    def test_text_that_looks_like_a_formula_stays_text(self):
        self.m["items"][0].update(owner="=cmd", title="=HYPERLINK(1)")
        from openpyxl import load_workbook
        for path in (follow.smartsheet_xlsx(self.p, self.out), core.export_excel(self.p)):
            kinds = {c.data_type for row in load_workbook(path).worksheets[0].iter_rows(min_row=2) for c in row}
            self.assertNotIn("f", kinds)
        self.assertIn("'=cmd", follow.jira_csv(self.p, self.out).read_text(encoding="utf-8-sig"))

    def test_agenda_and_status(self):
        a = follow.agenda(self.p, self.m)
        self.assertIn("1. Overdue actions", a)
        self.assertIn("AC-002 Book training rooms", a)
        self.assertTrue(a.rstrip().endswith("Anything else"))
        st = follow.status(self.p, self.m)
        self.assertIn("1 earlier item closed", st)
        self.assertIn("R-002", st)

    def test_risk_scores(self):
        r = next(i for i in self.m["items"] if i["id"] == "R-002")
        self.assertEqual(follow.score(r), (4, 4))
        r.update(likelihood="2", impact="3")
        self.assertEqual((follow.score(r), follow.rating(r)), ((2, 3), "Low"))
        self.assertEqual(len(follow.heat(self.p)), 2)

    def test_recap_for_one_owner_only_has_their_items(self):
        r = follow.recap(self.p, self.m, "Marcus")
        self.assertEqual(r["to"], "marcus@example.org")
        self.assertIn("AC-003", r["body"])
        self.assertNotIn("AC-004", r["body"])
        everyone = follow.recap(self.p, self.m)
        self.assertIn("Cutover frozen", everyone["body"])
        self.assertIn("priya@example.org", everyone["to"])
        self.assertTrue(follow.mailto("a@b.org", "Hi there", "x y").startswith("mailto:a@b.org?subject=Hi%20there"))

    def test_tracker_files(self):
        with open(follow.jira_csv(self.p, self.out), encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0][0], "Summary")
        self.assertEqual(len(rows), 15)
        with open(follow.asana_csv(self.p, self.out), encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0][:4], ["Name", "Description", "Section", "Assignee"])
        ac3 = next(r for r in rows if r[0].startswith("AC-003"))
        self.assertEqual((ac3[3], ac3[6]), ("marcus@example.org", "12/18/2026"))
        for fn in (follow.smartsheet_xlsx, follow.planner_xlsx):
            self.assertTrue(zipfile.is_zipfile(fn(self.p, self.out)))
        with zipfile.ZipFile(follow.planner_xlsx(self.p, self.out)) as z:
            self.assertTrue(any(n.startswith("xl/tables/") for n in z.namelist()))
        ics = follow.calendar_ics(self.p, self.out).read_bytes().decode()
        self.assertIn("DTSTART;VALUE=DATE:20261218", ics)
        self.assertTrue(all(len(line.encode()) <= 75 for line in ics.split("\r\n")))


if __name__ == "__main__":
    unittest.main()
