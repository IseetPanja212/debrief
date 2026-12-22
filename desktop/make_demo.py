"""Writes ui/demo.json: the sample project and its follow-through, for previewing the window in a browser."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("APPDATA", tempfile.mkdtemp())
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402
import follow  # noqa: E402
from datetime import date  # noqa: E402

follow.TODAY = date(2026, 12, 14)  # the sample's own day, so this file doesn't change with the calendar

s = core.add_sample({"projects": []})
p = s["projects"][0]
m = p["meetings"][-1]
out = {"project": p, "follow": {"changes": follow.changes(p, m), "agenda": follow.agenda(p, m), "status": follow.status(p, m),
                                "owners": follow.owners(p, m), "heat": follow.heat(p)},
       "recap": {o["name"]: follow.recap(p, m, o["name"]) for o in follow.owners(p, m)} | {"": follow.recap(p, m)}}
(HERE / "ui" / "demo.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote ui/demo.json")
