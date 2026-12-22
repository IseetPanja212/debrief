"""Debrief's engine for the desktop window: projects, meetings, the local model and highlights.

No window code here, so it can be tested on its own.
"""
from __future__ import annotations

import json
import os
import re
import socket
import sys
import time
import urllib.error
import uuid
from concurrent.futures import ThreadPoolExecutor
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
def listening(url: str, wait: float = 0.4) -> bool:
    """Whether anything answers at a local address. Windows can take seconds to say no, so don't wait for it."""
    port = int(re.search(r":(\d+)", url.split("//", 1)[1])[1])
    for host in ("127.0.0.1", "::1"):
        try:
            socket.create_connection((host, port), wait).close()
            return True
        except OSError:
            continue
    return False


def detect(servers=SERVERS) -> list[dict]:
    def look(server):
        name, url = server
        try:
            if not listening(url):
                raise OSError("nothing there")
            return {"name": name, "url": url, "up": True, "models": rb.list_models(url)}
        except (urllib.error.URLError, OSError, ValueError, SystemExit):
            return {"name": name, "url": url, "up": False, "models": []}

    with ThreadPoolExecutor(max_workers=4) as pool:  # all at once, so one that's off doesn't hold up the rest
        return list(pool.map(look, servers))


def build(notes: str, meeting_name: str, date: str, project: dict, url: str, model: str, progress=None) -> dict:
    """Runs the notes through the model and returns a new meeting with its items."""
    existing = [it for m in project["meetings"] for it in m["items"]]
    openi = [it for it in existing if (it.get("status") or "Open") not in ("Done", "Closed") and it["type"] != "Decision"]
    parts = rb.chunk_notes(notes)
    total = len(parts) * (2 if openi else 1)
    done = {"n": 0}

    def ask(messages, schema=rb.SCHEMA):
        if progress:
            progress(done["n"], total)
        out = rb.complete(url, model, messages, schema)
        done["n"] += 1
        return out

    t0 = time.time()
    items = rb.extract(notes, ask, date, meeting_name, project["name"], existing + [{"id": i} for i in project.get("used_ids", [])])
    try:
        updates = rb.find_updates(notes, lambda m: ask(m, rb.UPDATE_SCHEMA), date, openi)
    except (ValueError, OSError, urllib.error.URLError):
        updates = []  # the new log still stands if only this second pass fails
    for it in items:
        twin = max(openi, key=lambda o: same(o, it), default=None)
        if twin and same(twin, it) >= 0.5:
            it["same_as"] = twin["id"]
    meeting = {"id": uuid.uuid4().hex[:8], "name": meeting_name, "date": date, "notes": notes, "items": items, "updates": updates,
               "model": model, "seconds": round(time.time() - t0)}
    return decorate(meeting)


def same(a: dict, b: dict) -> float:
    """How alike two items of the same type are, from 0 to 1."""
    if a["type"] != b["type"]:
        return 0
    return max(rb.similarity(a["title"], b["title"]), rb.similarity(a["title"] + " " + a.get("detail", ""), b["title"] + " " + b.get("detail", "")))


# ---------- reading notes and transcripts
def read_transcript(text: str) -> str:
    """Teams and Zoom transcripts (.vtt, .srt) as "Name: what they said", without the timestamps."""
    lines, who_last = [], None
    for block in re.split(r"\r?\n\s*\r?\n", text.lstrip("\ufeff")):
        rows = [r for r in block.splitlines() if r.strip()]
        at = next((i for i, r in enumerate(rows) if "-->" in r), None)
        if at is None:
            continue
        said = " ".join(rows[at + 1:])
        m = re.match(r"\s*<v(?:\.[^ >]*)? ([^>]+)>", said)
        who = m[1].strip() if m else None
        said = re.sub(r"<[^>]+>", "", said).strip()
        if not who and (m := re.match(r"([A-Z][\w .'-]{1,40}): (.+)", said)):
            who, said = m[1], m[2]
        if not said:
            continue
        if lines and who == who_last:
            lines[-1] += " " + said
        else:
            lines.append(f"{who}: {said}" if who else said)
        who_last = who
    return "\n".join(lines)


def read_file(name: str, data: bytes) -> dict:
    """Notes from a file, with a guess at the meeting's name and date from the file name."""
    p = Path(name)
    ext = p.suffix.lower()
    if ext == ".docx":
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "notes.docx"
            f.write_bytes(data)
            try:
                text = rb.read_notes(f)
            except rb.TooBig:
                raise
            except Exception:  # noqa: BLE001  not a Word file inside
                raise ValueError(f"{p.name} looks damaged or password-protected, so Debrief can't read it.") from None
    elif ext in (".txt", ".md", ".vtt", ".srt", ""):
        text = data.decode("utf-16") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else None
        if text is None:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", errors="replace")
        if ext in (".vtt", ".srt"):
            text = read_transcript(text)
    else:
        raise ValueError(f"Debrief reads text, Markdown, Word (.docx) and transcript (.vtt, .srt) files, not {ext} files.")
    m = re.search(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})", p.stem)
    title = re.sub(r"[-_ ]+", " ", re.sub(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})", " ", p.stem)).strip()
    return {"notes": text.strip(), "name": title[:60], "date": f"{m[1]}-{m[2]}-{m[3]}" if m and m[2] <= "12" and m[3] <= "31" else ""}


# ---------- projects and meetings
def project_view(s: dict) -> dict | None:
    if not s["projects"]:
        return None
    p = s["projects"][min(s.get("current", 0), len(s["projects"]) - 1)]
    for m in p["meetings"]:
        decorate(m)
    return p


def add_sample(s: dict) -> dict:
    """The sample project: a kick-off meeting, then the weekly sync from the web demo."""
    sm = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    ear = json.loads((HERE / "ui" / "sample-earlier.json").read_text(encoding="utf-8"))
    name = sm["project"] + " (sample)"
    s["projects"] = [p for p in s["projects"] if p["name"] != name]
    first = rb.assign_ids([dict(it, source="Kick-off notes") for it in ear["items"]], [])
    items = rb.assign_ids([dict(it, status="Open", source=sm["source"]) for it in sm["items"]], first)
    kickoff = {"id": "sample0", "name": ear["name"], "date": ear["date"], "notes": ear["notes"], "items": first,
               "model": "sample", "seconds": 0}
    meeting = {"id": "sample", "name": "Weekly sync", "date": sm["meetingDate"], "notes": sm["notes"], "items": items,
               "model": "sample", "seconds": 0, "updates": sm.get("updates") or ear["updates_later"]}
    s["projects"].insert(0, {"name": name, "meetings": [decorate(kickoff), decorate(meeting)],
                             "emails": {"Priya": "priya@example.org", "Marcus": "marcus@example.org"}})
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


def copy_text(text: str) -> bool:
    """Puts text on the Windows clipboard."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    data = text.encode("utf-16-le") + b"\0\0"
    if not u32.OpenClipboard(None):
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(data))
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(13, h)
        return True
    finally:
        u32.CloseClipboard()
