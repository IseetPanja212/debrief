#!/usr/bin/env python3
"""Build one RAID log from a whole folder of meeting notes, using the AI model on
your own computer (LM Studio or Ollama). Same prompt and checks as the web app.

    python raid_batch.py notes/ --out raid-log.xlsx
    python raid_batch.py notes/*.txt --model qwen3-8b --url http://localhost:11434/v1

Reads .txt, .md and .docx files. A date in the file name (2026-12-14 or 20261214)
is used as the meeting date, otherwise the file's modified date.
Needs Python 3.10+ and openpyxl.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

TYPES = ["Risk", "Assumption", "Issue", "Decision", "Action"]
PREFIX = {"Risk": "R", "Assumption": "A", "Issue": "I", "Decision": "D", "Action": "AC"}
COLUMNS = [("id", "ID", 9), ("type", "Type", 12), ("title", "Title", 40), ("detail", "Detail", 60), ("owner", "Owner", 18),
           ("due", "Due", 12), ("severity", "Severity", 10), ("status", "Status", 12), ("source", "Source", 22),
           ("quote", "From the notes", 50), ("check", "Quote check", 14)]

# Keep in step with buildMessages() in js/raid.js. tests/test_raid_batch.py checks they match.
SYSTEM_PROMPT = """You turn meeting notes into a RAID log for a project manager.

Item types:
- Risk: something that might go wrong in the future and would hurt the project.
- Assumption: something the team is treating as true without confirming it.
- Issue: a problem that is already happening.
- Decision: something the group agreed or someone with authority decided.
- Action: a task someone has to do.

Rules:
- Only use what is in the notes. Never invent owners, dates or facts.
- owner: the person's name exactly as written in the notes, or "" if nobody owns it.
- due: a date as YYYY-MM-DD if the notes give one. Work out relative dates like "next Friday" from the meeting date. Otherwise "".
- severity: High, Medium or Low for Risks and Issues, based on how the notes describe the impact. "" for other types.
- title: a short label, under 12 words.
- detail: one or two plain sentences.
- quote: copy a short phrase from the notes word for word that supports the item.
- One item per distinct point. Skip small talk and status updates with no risk, decision or task in them.

Reply with JSON only, shaped like {"items":[{"type":"Risk","title":"","detail":"","owner":"","due":"","severity":"","quote":""}]}."""

SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
        "type": {"type": "string", "enum": TYPES}, "title": {"type": "string"}, "detail": {"type": "string"},
        "owner": {"type": "string"}, "due": {"type": "string"}, "severity": {"type": "string", "enum": ["High", "Medium", "Low", ""]},
        "quote": {"type": "string"}}, "required": ["type", "title", "detail", "owner", "due", "severity", "quote"]}}},
    "required": ["items"],
}


def build_messages(notes: str, meeting_date: str = "", project: str = "") -> list[dict]:
    header = "\n".join(x for x in (project and f"Project: {project}", meeting_date and f"Meeting date: {meeting_date}") if x)
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{header + chr(10) + chr(10) if header else ''}Meeting notes:\n\"\"\"\n{notes}\n\"\"\""}]


# ---------- reading files ----------
MOST_UNPACKED = 150 * 1024 * 1024  # a small file can be built to unpack into gigabytes and use up all the memory


class TooBig(ValueError):
    pass


def unpack(z: zipfile.ZipFile, names: list[str]) -> list[bytes]:
    """The named parts of a Word or Excel file, refused if they're absurdly large or carry their own text shortcuts (DTDs)."""
    if sum(z.getinfo(n).file_size for n in names) > MOST_UNPACKED:
        raise TooBig("That file is too big once it's unpacked. Split it, or paste the part you need.")
    out = [z.read(n) for n in names]
    if any(re.search(rb"<\0?!\0?D\0?O\0?C\0?T\0?Y\0?P\0?E", x) for x in out):  # Word and Excel never write one
        raise zipfile.BadZipFile("unexpected DOCTYPE")
    return out


def read_notes(path: Path) -> str:
    if path.suffix.lower() == ".docx":
        with zipfile.ZipFile(path) as z:
            root = ElementTree.fromstring(unpack(z, ["word/document.xml"])[0])
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        return "\n".join("".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p")).strip()
    return path.read_text(encoding="utf-8", errors="replace").strip()


def meeting_date(path: Path) -> str:
    m = re.search(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})", path.stem)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        except ValueError:
            pass
    return datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


# ---------- same logic as js/raid.js ----------
def chunk_notes(text: str, max_chars: int = 6000) -> list[str]:
    clean = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]
    parts = [q for p in re.split(r"\n\s*\n", clean) for q in (p.split("\n") if len(p) > max_chars else [p])]
    chunks, cur = [], ""
    for p in parts:
        while len(p) > max_chars:
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(p[:max_chars])
            p = p[max_chars:]
        if cur and len(cur) + len(p) + 2 > max_chars:
            chunks.append(cur)
            cur = ""
        cur = cur + "\n\n" + p if cur else p
    if cur:
        chunks.append(cur)
    return chunks


def parse_model_json(raw: str) -> list:
    s = re.sub(r"<think>[\s\S]*?</think>", "", raw or "", flags=re.I)
    s = re.sub(r"<think>[\s\S]*$", "", s, flags=re.I)
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
    if fence:
        s = fence.group(1)
    obj = None
    for attempt in (s.strip(),):
        try:
            obj = json.loads(attempt)
        except ValueError:
            pass
    for open_, close in (("{", "}"), ("[", "]")):
        if obj is None:
            a, b = s.find(open_), s.rfind(close)
            if a != -1 and b > a:
                try:
                    obj = json.loads(re.sub(r",\s*([}\]])", r"\1", s[a:b + 1]))
                except ValueError:
                    pass
    if obj is None:  # a reply cut off part way: keep the items that did arrive whole
        whole, dec, at = [], json.JSONDecoder(), s.find("[")
        while at != -1:
            at = s.find("{", at + 1)
            if at == -1:
                break
            try:
                item, end = dec.raw_decode(s, at)
            except ValueError:
                continue
            whole.append(item)
            at = end - 1
        if not whole:
            raise ValueError("The model did not return readable JSON.")
        obj = whole
    if isinstance(obj, list):
        return obj
    if isinstance(obj.get("items"), list):
        return obj["items"]
    return next((v for v in obj.values() if isinstance(v, list)), [])


def _canon_type(t) -> str | None:
    v = str(t or "").strip().lower()
    for prefix, name in (("risk", "Risk"), ("assum", "Assumption"), ("issue", "Issue"), ("decis", "Decision"), ("action", "Action")):
        if v.startswith(prefix):
            return name
    return {"problem": "Issue", "task": "Action", "todo": "Action"}.get(v)


def _canon_sev(s) -> str:
    v = str(s or "").strip().lower()
    if v.startswith("h") or v == "critical":
        return "High"
    return "Medium" if v.startswith("m") else "Low" if v.startswith("l") else ""


_NO_ONE = re.compile(r"^(n/?a|none|unknown|unassigned|tbd|null|-)$", re.I)


def normalize_item(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    s = lambda v: "" if v is None else str(v).strip()
    typ = _canon_type(raw.get("type") or raw.get("category") or raw.get("kind"))
    title = s(raw.get("title") or raw.get("summary") or raw.get("name"))
    if not typ or not title:
        return None
    owner = s(raw.get("owner") or raw.get("assignee"))
    due = s(raw.get("due") or raw.get("due_date") or raw.get("dueDate"))
    return {"type": typ, "title": title, "detail": s(raw.get("detail") or raw.get("description")),
            "owner": "" if _NO_ONE.match(owner) else owner, "due": "" if _NO_ONE.match(due) else due,
            "severity": _canon_sev(raw.get("severity") or raw.get("impact")) if typ in ("Risk", "Issue") else "",
            "quote": s(raw.get("quote") or raw.get("source_quote") or raw.get("evidence"))}


# ---------- due dates ----------
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_DAY = re.compile(r"\b(next |this |coming )?(" + "|".join(DAYS) + r")\b", re.I)


def _on_or_after(y: int | None, mo: int, d: int, meeting: date) -> date | None:
    """A date with no year, or a year that makes no sense, means the next time that day comes round."""
    for year in ([y] if y else []) + [meeting.year, meeting.year + 1]:
        try:
            got = date(year, mo, d)
        except ValueError:
            return None
        if got >= meeting - timedelta(days=60):
            return got
    return None


def _weekday(m: re.Match, meeting: date) -> date:
    want = DAYS.index(m[2].lower())
    if (m[1] or "").strip().lower() == "next":  # that day in the week after this one
        return meeting + timedelta(days=7 - meeting.weekday() + want)
    return meeting + timedelta(days=(want - meeting.weekday()) % 7 or 7)


def resolve_due(raw: str, meeting: str, quote: str = "") -> str:
    """A due date as YYYY-MM-DD, or "" if the text doesn't pin one down.

    Small models are poor at date sums, so when the sentence names one weekday, that is worked out here."""
    try:
        base = date.fromisoformat(meeting[:10])
    except ValueError:
        base = date.today()
    raw = (raw or "").strip()
    said = _DAY.findall(quote or "")
    if raw and len({d.lower() for _, d in said}) == 1 and not re.search(r"\d", re.sub(r"\b\d+[,.]?\d*%?\s*(?=[a-z]{4,})", "", quote)):
        return _weekday(_DAY.search(quote), base).isoformat()
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", raw)
    if m:
        got = _on_or_after(int(m[1]), int(m[2]), int(m[3]), base)
        return got.isoformat() if got else ""
    low = raw.lower()
    if "today" in low or "end of day" in low or low == "eod":
        return base.isoformat()
    if "tomorrow" in low:
        return (base + timedelta(days=1)).isoformat()
    if re.search(r"end of (the |this )?week|\beow\b", low):
        return (base + timedelta(days=max(0, 4 - base.weekday()))).isoformat()
    if re.search(r"end of (the |this )?month|\beom\b", low):
        return ((base.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).isoformat()
    m = re.search(r"\bin (\d+|a|one|two|three|four) (day|week)s?\b", low)
    if m:
        n = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4}.get(m[1]) or int(m[1])
        return (base + timedelta(days=n * (7 if m[2] == "week" else 1))).isoformat()
    mon = "(" + "|".join(MONTHS) + ")[a-z]*"
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? {mon}\.?,?(?: (\d{{4}}))?", low)
    if m:
        got = _on_or_after(int(m[3]) if m[3] else None, MONTHS.index(m[2]) + 1, int(m[1]), base)
        return got.isoformat() if got else ""
    m = re.search(rf"\b{mon}\.? (\d{{1,2}})(?:st|nd|rd|th)?,?(?: (\d{{4}}))?", low)
    if m:
        got = _on_or_after(int(m[3]) if m[3] else None, MONTHS.index(m[1]) + 1, int(m[2]), base)
        return got.isoformat() if got else ""
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", low)
    if m:  # US order, unless the first number can't be a month
        a, b, y = int(m[1]), int(m[2]), int(m[3]) if m[3] else None
        got = _on_or_after(y + 2000 if y and y < 100 else y, *((a, b) if a <= 12 else (b, a)), base)
        return got.isoformat() if got else ""
    m = _DAY.search(low)
    return _weekday(m, base).isoformat() if m else ""


def _norm(s: str) -> str:
    s = (s or "").lower().replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", s)).strip()


def check_quote(quote: str, notes: str) -> str:
    q, n = _norm(quote), _norm(notes)
    if not q:
        return "missing"
    if q in n:
        return "found"
    words = q.split(" ")
    if len(words) < 3:
        return "missing"
    grams = {" ".join(words[i:i + 3]) for i in range(len(words) - 2)}
    return "close" if sum(g in n for g in grams) / len(grams) >= 0.6 else "missing"


def similarity(a: str, b: str) -> float:
    A = {w for w in _norm(a).split(" ") if len(w) > 2}
    B = {w for w in _norm(b).split(" ") if len(w) > 2}
    return len(A & B) / len(A | B) if A and B else 0


def dedupe(items: list[dict], threshold: float = 0.6) -> list[dict]:
    out: list[dict] = []
    for it in items:
        twin = next((o for o in out if o["type"] == it["type"] and similarity(o["title"], it["title"]) >= threshold), None)
        if not twin:
            out.append(dict(it))
            continue
        for k in ("detail", "owner", "due", "severity", "quote"):
            if len(it.get(k) or "") > len(twin.get(k) or ""):
                twin[k] = it[k]
    return out


def assign_ids(new: list[dict], existing: list[dict]) -> list[dict]:
    nxt = {}
    for t in TYPES:
        nums = [int(m[1]) for e in existing if (m := re.match(rf"^{PREFIX[t]}-(\d+)$", e.get("id", "")))]
        nxt[t] = max(nums, default=0)
    out = []
    for it in new:
        nxt[it["type"]] += 1
        out.append({**it, "id": f"{PREFIX[it['type']]}-{nxt[it['type']]:03d}"})
    return out


# ---------- talking to the local model ----------
# A company or VPN proxy in Windows settings would otherwise be handed the notes on their way to this same computer
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
LOCAL = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?(/|$)", re.I)


def _http(url: str, body: dict | None = None, timeout: float = 900) -> dict:
    if not LOCAL.match(url):
        raise SystemExit("This tool only talks to a model on your own computer (localhost).")

    def go(address: str) -> dict:
        req = urllib.request.Request(address, data=json.dumps(body).encode() if body else None,
                                     headers={"Content-Type": "application/json"}, method="POST" if body else "GET")
        with DIRECT.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    # Windows tries IPv6 first for "localhost" and waits about two seconds before giving up on it
    direct = re.sub(r"^http://localhost", "http://127.0.0.1", url, flags=re.I)
    try:
        return go(direct)
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError as e:
        if direct == url or not isinstance(e.reason, ConnectionRefusedError):
            raise
        return go(url)


def list_models(base: str) -> list[str]:
    data = _http(base.rstrip("/") + "/models", timeout=8)
    return [m["id"] for m in data.get("data", []) if "embed" not in m.get("id", "").lower()]


def complete(base: str, model: str, messages: list[dict], schema: dict = SCHEMA) -> str:
    url = base.rstrip("/") + "/chat/completions"
    body = {"model": model, "messages": messages, "temperature": 0.1, "stream": False}
    try:
        data = _http(url, {**body, "response_format": {"type": "json_schema", "json_schema": {"name": "result", "strict": True, "schema": schema}}})
    except urllib.error.HTTPError:
        data = _http(url, body)  # server doesn't support structured output
    msg = (data.get("choices") or [{}])[0].get("message", {})
    return msg.get("content") or msg.get("reasoning_content") or ""


def extract(notes: str, ask, meeting: str, source: str, project: str, existing: list[dict]) -> list[dict]:
    raw = []
    for part in chunk_notes(notes):
        raw += parse_model_json(ask(build_messages(part, meeting, project)))
    items = [dict(it, status="Open", source=source, check=check_quote(it["quote"], notes))
             for it in dedupe([n for n in map(normalize_item, raw) if n])]
    for it in items:
        said = it["due"]
        if not said and it["type"] == "Action" and (m := re.search(rf"\b(?:by|before|on|due) ((?:next |this )?(?:{'|'.join(DAYS)}))\b", it["quote"], re.I)):
            said = m[1]  # the model skipped a date that its own quote gives
        it["due"] = resolve_due(said, meeting, it["quote"])
        if said and not it["due"]:  # "after go-live" isn't a date, but it's worth keeping
            it["detail"] = f"{it['detail']} Due in the notes: {said}.".strip()
    return assign_ids(items, existing)


# ---------- earlier items this meeting settled ----------
UPDATE_PROMPT = """You check whether meeting notes say anything about items already in a project's RAID log.

You get a list of open items, each with an ID, then the notes from a later meeting.
Report an item only if the notes clearly say something about that same item.

- change: "done" if the notes say it was finished, resolved or no longer applies. "changed" if it is still open but has a new due date or owner.
- due: the new date as YYYY-MM-DD or the words used, only if the notes change it. Otherwise "".
- owner: the new owner, only if the notes change it. Otherwise "".
- quote: copy the words from the notes that show it, word for word.

If the notes say nothing about an item, leave it out. An empty list is a good answer.
Reply with JSON only, shaped like {"updates":[{"id":"AC-001","change":"done","due":"","owner":"","quote":""}]}."""

UPDATE_SCHEMA = {"type": "object", "properties": {"updates": {"type": "array", "items": {"type": "object", "properties": {
    "id": {"type": "string"}, "change": {"type": "string", "enum": ["done", "changed"]}, "due": {"type": "string"},
    "owner": {"type": "string"}, "quote": {"type": "string"}}, "required": ["id", "change", "due", "owner", "quote"]}}}, "required": ["updates"]}


def find_updates(notes: str, ask, meeting: str, open_items: list[dict]) -> list[dict]:
    """What these notes say about earlier open items. Anything the notes don't back up word for word is dropped."""
    if not open_items:
        return []
    known = {i["id"]: i for i in open_items}
    listing = "\n".join(f"{i['id']} | {i['type']} | {i['title']} | owner: {i.get('owner') or 'nobody'} | due: {i.get('due') or 'none'}" for i in open_items)
    out: dict[str, dict] = {}
    for part in chunk_notes(notes):
        raw = parse_model_json(ask([{"role": "system", "content": UPDATE_PROMPT},
                                    {"role": "user", "content": f"Open items:\n{listing}\n\nMeeting date: {meeting}\nMeeting notes:\n\"\"\"\n{part}\n\"\"\""}]))
        for u in raw:
            if not isinstance(u, dict):
                continue
            iid, change, quote = str(u.get("id", "")).strip().upper(), str(u.get("change", "")).strip().lower(), str(u.get("quote") or "").strip()
            if iid not in known or change not in ("done", "changed") or check_quote(quote, notes) != "found":
                continue
            it = known[iid]
            due = resolve_due(str(u.get("due") or ""), meeting, quote if u.get("due") else "")
            owner = str(u.get("owner") or "").strip()
            due, owner = ("" if due == it.get("due") else due), ("" if _NO_ONE.match(owner) or owner == it.get("owner") else owner)
            if owner and _norm(owner) not in _norm(notes):
                owner = ""
            if change == "changed" and not (due or owner):
                continue
            if iid not in out or change == "done":
                out[iid] = {"id": iid, "change": change, "due": due if change == "changed" else "", "owner": owner if change == "changed" else "", "quote": quote}
    return list(out.values())


# ---------- output ----------
def write_excel(path: Path, items: list[dict], meetings: list[list]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    def sheet(ws, header, rows, widths):
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
        for r in rows:
            ws.append(r)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if c.data_type == "f":  # notes that start with "=" are text, not formulas
                    c.data_type = "s"
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for i, w in enumerate(widths):
            ws.column_dimensions[chr(65 + i)].width = w
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = ws.dimensions

    order = {t: i for i, t in enumerate(TYPES)}
    items = sorted(items, key=lambda i: (order[i["type"]], i["id"]))
    wb = Workbook()
    ws = wb.active
    ws.title = "RAID Log"
    sheet(ws, [c[1] for c in COLUMNS], [[it.get(k, "") for k, _, _ in COLUMNS] for it in items], [c[2] for c in COLUMNS])
    summary = [[t, sum(i["type"] == t for i in items), sum(i["type"] == t and i["severity"] == "High" for i in items),
                sum(i["type"] == t and not i["owner"] for i in items)] for t in TYPES]
    sheet(wb.create_sheet("Summary"), ["Type", "Total", "High severity", "No owner"], summary, [14, 8, 14, 10])
    sheet(wb.create_sheet("Meetings"), ["File", "Meeting date", "Items", "Seconds", "Notes"], meetings, [36, 14, 8, 9, 50])
    wb.save(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build one RAID log from a folder of meeting notes using your local AI model.")
    ap.add_argument("inputs", nargs="+", type=Path, help="files or folders of .txt, .md or .docx notes")
    ap.add_argument("--out", type=Path, default=Path("raid-log.xlsx"), help="Excel file to write (default raid-log.xlsx)")
    ap.add_argument("--url", default="http://localhost:1234/v1", help="model server (LM Studio default; Ollama is http://localhost:11434/v1)")
    ap.add_argument("--model", help="model name (default: the first chat model the server lists)")
    ap.add_argument("--project", default="", help="project name to give the model as context")
    args = ap.parse_args(argv)

    files = sorted({f for p in args.inputs for f in ([p] if p.is_file() else p.rglob("*"))
                    if f.is_file() and f.suffix.lower() in (".txt", ".md", ".docx")}, key=lambda f: (meeting_date(f), f.name))
    if not files:
        print("No .txt, .md or .docx files found.", file=sys.stderr)
        return 1
    try:
        model = args.model or (list_models(args.url) or [None])[0]
    except (urllib.error.URLError, OSError):
        print(f"Couldn't reach a model server at {args.url}. Start LM Studio's server (or Ollama) and try again.", file=sys.stderr)
        return 1
    if not model:
        print("The server is running but no chat model is loaded.", file=sys.stderr)
        return 1

    print(f"Using {model} on {args.url} for {len(files)} file(s).")
    log: list[dict] = []
    meetings: list[list] = []
    for f in files:
        when = meeting_date(f)
        t0 = time.time()
        try:
            items = extract(read_notes(f), lambda m: complete(args.url, model, m), when, f"{f.stem} ({when})", args.project, log)
            note = f"{sum(i['check'] == 'missing' for i in items)} item(s) not matched to the notes, check those" if any(i["check"] == "missing" for i in items) else ""
        except (ValueError, urllib.error.URLError, OSError, zipfile.BadZipFile) as e:
            items, note = [], f"Skipped: {e}"
        log += items
        secs = round(time.time() - t0, 1)
        meetings.append([f.name, when, len(items), secs, note])
        print(f"  {f.name}: {len(items)} items in {secs}s{'  (' + note + ')' if note else ''}")

    write_excel(args.out, log, meetings)
    print(f"\nWrote {len(log)} items to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
