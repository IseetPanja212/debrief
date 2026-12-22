"""Debrief's engine for the desktop window: projects, meetings, the local model and highlights.

No window code here, so it can be tested on its own.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import uuid
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.append(str(HERE.parent / "python"))  # raid_batch.py in this repo

import raid_batch as rb  # noqa: E402

SERVERS = [("LM Studio", "http://localhost:1234/v1"), ("Ollama", "http://localhost:11434/v1"),
           ("llama.cpp", "http://localhost:8080/v1"), ("Magnitude", "http://localhost:10100/v1")]
LANE = {"Risk": "r", "Assumption": "a", "Issue": "i", "Decision": "d", "Action": "c"}


# ---------- where things are kept
def data_dir() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home() / ".config")
    d = base / "Debrief"
    d.mkdir(parents=True, exist_ok=True)
    return d


def export_dir() -> Path:
    d = Path(os.environ.get("DEBRIEF_EXPORTS") or Path.home() / "Documents" / "Debrief")
    d.mkdir(parents=True, exist_ok=True)
    return d


def load() -> dict:
    try:
        s = json.loads((data_dir() / "projects.json").read_text(encoding="utf-8"))
        s.setdefault("projects", [])
        return s
    except (OSError, ValueError):
        return {"projects": [], "current": 0, "theme": "system"}


def save(s: dict) -> None:
    tmp = data_dir() / "projects.json.tmp"
    tmp.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, data_dir() / "projects.json")


# ---------- highlights: where each quote sits in the notes
def find_span(quote: str, notes: str) -> list[int] | None:
    """Character span of a quote inside the notes, ignoring case, spacing and punctuation differences."""
    words = re.findall(r"[A-Za-z0-9']+", quote or "")
    if len(words) < 2:
        return None
    pat = r"\b" + r"[^A-Za-z0-9']+".join(re.escape(w) for w in words) + r"\b"
    m = re.search(pat, notes, re.I)
    if m:
        return [m.start(), m.end()]
    # close match: the longest run of 4+ quoted words that does appear
    for n in range(len(words) - 1, 3, -1):
        for i in range(len(words) - n + 1):
            m = re.search(r"\b" + r"[^A-Za-z0-9']+".join(re.escape(w) for w in words[i:i + n]) + r"\b", notes, re.I)
            if m:
                return [m.start(), m.end()]
    return None


def decorate(meeting: dict) -> dict:
    """Adds lane, span and quote check to each item, and drops overlapping spans."""
    taken: list[list[int]] = []
    for it in sorted(meeting["items"], key=lambda x: (find_span(x.get("quote", ""), meeting["notes"]) or [10**9])[0]):
        it["lane"] = LANE.get(it["type"], "c")
        it["check"] = rb.check_quote(it.get("quote", ""), meeting["notes"])
        sp = find_span(it.get("quote", ""), meeting["notes"]) if it["check"] != "missing" else None
        if sp and any(sp[0] < b and a < sp[1] for a, b in taken):
            sp = None
        if sp:
            taken.append(sp)
        it["span"] = sp
    return meeting


# ---------- the local model
def detect(servers=SERVERS) -> list[dict]:
    out = []
    for name, url in servers:
        try:
            models = rb.list_models(url)
            out.append({"name": name, "url": url, "up": True, "models": models})
        except (urllib.error.URLError, OSError, ValueError, SystemExit):
            out.append({"name": name, "url": url, "up": False, "models": []})
    return out


def build(notes: str, meeting_name: str, date: str, project: dict, url: str, model: str, progress=None) -> dict:
    """Runs the notes through the model and returns a new meeting with its items."""
    existing = [it for m in project["meetings"] for it in m["items"]]
    parts = rb.chunk_notes(notes)
    done = {"n": 0}

    def ask(messages):
        if progress:
            progress(done["n"], len(parts))
        out = rb.complete(url, model, messages)
        done["n"] += 1
        return out

    t0 = time.time()
    items = rb.extract(notes, ask, date, meeting_name, project["name"], existing)
    meeting = {"id": uuid.uuid4().hex[:8], "name": meeting_name, "date": date, "notes": notes, "items": items,
               "model": model, "seconds": round(time.time() - t0)}
    return decorate(meeting)


# ---------- projects and meetings
def project_view(s: dict) -> dict | None:
    if not s["projects"]:
        return None
    p = s["projects"][min(s.get("current", 0), len(s["projects"]) - 1)]
    for m in p["meetings"]:
        decorate(m)
    return p


def add_sample(s: dict) -> dict:
    sm = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    name = sm["project"] + " (sample)"
    s["projects"] = [p for p in s["projects"] if p["name"] != name]
    items = [dict(it, status="Open", source=sm["source"]) for it in sm["items"]]
    meeting = {"id": "sample", "name": "Weekly sync", "date": sm["meetingDate"], "notes": sm["notes"], "items": items,
               "model": "sample", "seconds": 0}
    s["projects"].insert(0, {"name": name, "meetings": [decorate(meeting)]})
    s["current"] = 0
    return s


def export_excel(project: dict) -> str:
    items = [it for m in project["meetings"] for it in m["items"]]
    meetings = [[m["name"], m["date"], len(m["items"]), m.get("seconds", 0), m.get("model", "")] for m in project["meetings"]]
    safe = re.sub(r'[<>:"/\\|?*]+', " ", project["name"]).strip() or "Project"
    out = export_dir() / f"{safe} RAID log.xlsx"
    try:
        rb.write_excel(out, items, meetings)
    except PermissionError:  # open in Excel
        out = out.with_name(f"{safe} RAID log (new).xlsx")
        rb.write_excel(out, items, meetings)
    return str(out)


def system_theme() -> str:
    if sys.platform != "win32":
        return "dark"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"
