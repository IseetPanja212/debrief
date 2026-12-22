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
import follow  # noqa: E402


class Follow(unittest.TestCase):
    def setUp(self):
        self.p = core.add_sample({"projects": []})["projects"][0]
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
