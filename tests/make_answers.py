"""Writes what the Windows app's Python says about the sample and a set of awkward dates, for tests/engine.test.js to compare."""
import json, os, sys, tempfile
from datetime import date
from pathlib import Path
os.environ["APPDATA"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "desktop"))
import core, follow  # noqa: E401,E402
rb = core.rb
follow.TODAY = date(2026, 12, 22)
p = core.add_sample({"projects": []})["projects"][0]
first = json.loads(json.dumps(p))
m = p["meetings"][-1]
p["meetings"][0]["items"][0].update(status="Done", closed_on="2026-12-14")
m["items"][0].update(likelihood="5", impact="4", owner="=cmd", title="=HYPERLINK(1)")
folder = Path(tempfile.mkdtemp())
files = {k: [f.name, f.read_bytes().decode("utf-8")] for k in ("jira", "asana", "calendar") for f in [follow.EXPORTS[k](p, folder)]}
RAW = ["Friday", "next Friday", "this Friday", "tomorrow", "EOD", "end of the week", "end of month", "in two weeks", "in 10 days", "Jan 5", "5th of January", "January 5, 2027", "12/31", "31/12/26", "2026-12-18", "2024-12-18", "Feb 30", "after go-live", "", "monday", "Mar 3rd", "2026-13-40"]
dues = [[r, w, q, rb.resolve_due(r, w, q)] for r in RAW for w in ("2026-12-14", "2026-12-20", "bad") if w != "bad" or r == "x" for q in ("", "send it by next Tuesday", "needs 40 seats by Friday", "by Friday or 12 Jan")]
notes = "Marcus will send the plan by Friday.\nThe test import went through.\nPriya now owns the vendor call, due January 8.\nWe might lose the venue if the deposit is late. The vendor keeps the old system read-only."
reply = '<think>hm</think>```json\n{"items":[{"type":"action","title":"Send the plan","detail":"","owner":"Marcus","due":"","severity":"","quote":"Marcus will send the plan by Friday"},{"category":"RISK item","summary":"Venue may be lost","description":"Deposit late","assignee":"n/a","due_date":"after go-live","impact":"critical","evidence":"lose the venue if the deposit is late"},{"type":"Action","title":"Send the plan soon","detail":"Longer detail here","owner":"","due":"Friday","severity":"","quote":"Marcus will send the plan"},{"type":"Assumption","title":"Vendor keeps old system read-only until March","detail":"","owner":"","due":"","severity":"","quote":"made up words entirely here"}]}\n```'
cut = '{"items":[{"type":"Issue","title":"One {brace}","detail":"","owner":"","due":"","severity":"h","quote":""},{"type":"Risk","title":"Tw'
ups = '{"updates":[{"id":"ac-001","change":"done","due":"","owner":"","quote":"The test import went through"},{"id":"R-001","change":"changed","due":"January 8","owner":"Priya","quote":"Priya now owns the vendor call, due January 8"},{"id":"I-001","change":"done","due":"","owner":"","quote":"never said"}]}'
openi = [i for x in first["meetings"] for i in x["items"] if i["type"] != "Decision"]
spans = [[q, core.find_span(q, m["notes"])] for q in ["single", "about 4,000 records", "DATA   MIGRATION", "words that are not there at all", "the vendor will keep the old system running"]]
vtt = "WEBVTT\n\n00:01.000 --> 00:02.000\n<v Dana W>Hello there</v>\n\n2\n00:03.000 --> 00:04.000\n<v Dana W>again</v>\n\n00:05.000 --> 00:06.000\nTom Baker: Right, let's go\n"
out = {"sample": first, "edited": p, "changes": [follow.changes(p, x) for x in p["meetings"]], "agenda": follow.agenda(p, m), "status": follow.status(p, m), "owners": follow.owners(p, m), "heat": follow.heat(p),
       "recap": [follow.recap(p, m, o["name"]) for o in follow.owners(p, m)] + [follow.recap(p, m)], "mail": follow.mailto("a@b.org;c@d.org", "Hi & bye", "Line 1\nLine (2)"), "files": files, "dues": dues, "spans": spans,
       "notes": notes, "reply": reply, "cut": cut, "ups": ups, "open": openi, "extract": rb.extract(notes, lambda *_: reply, "2026-12-14", "Sync", "P", openi), "extract_cut": rb.extract(notes, lambda *_: cut, "2026-12-14", "Sync", "P", []),
       "updates": rb.find_updates(notes, lambda *_: ups, "2026-12-14", openi), "vtt": vtt, "said": core.read_transcript(vtt), "file": core.read_file("2026-12-18 weekly_sync notes.vtt", vtt.encode())}
(ROOT / "tests/fixtures").mkdir(exist_ok=True)
(ROOT / "tests/fixtures/app-answers.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
