"""What happens after the RAID log: follow-up emails, tracker exports, meeting-to-meeting changes and risk scores.

Plain functions on Debrief's project dictionaries, so they can be tested without a window.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, timezone
from pathlib import Path

ORDER = ["Action", "Risk", "Issue", "Decision", "Assumption"]
CLOSED = {"Done", "Closed"}
DEFAULT_SCORE = {"High": (4, 4), "Medium": (3, 3), "Low": (2, 2)}
WORDS = {1: "rare", 2: "unlikely", 3: "possible", 4: "likely", 5: "almost certain"}
IMPACT = {1: "minor", 2: "moderate", 3: "serious", 4: "major", 5: "severe"}


def _d(s: str) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


TODAY: date | None = None  # tests pin this


def today() -> date:
    return TODAY or date.today()


def nice(s: str) -> str:
    d = _d(s)
    return f"{d.day} {d.strftime('%b')}" if d else (s or "")


def all_items(project: dict) -> list[dict]:
    return [dict(it, _meeting=m["name"], _date=m["date"]) for m in project["meetings"] for it in m["items"]]


def is_open(it: dict) -> bool:
    return (it.get("status") or "Open") not in CLOSED


# ---------- risk scores
def score(it: dict) -> tuple[int, int]:
    """Likelihood and impact from 1 to 5. Set by hand, or taken from the severity until then."""
    try:
        lk, im = int(it.get("likelihood") or 0), int(it.get("impact") or 0)
    except ValueError:
        lk = im = 0
    dl, di = DEFAULT_SCORE.get(it.get("severity") or "", (3, 3))
    return (lk if 1 <= lk <= 5 else dl, im if 1 <= im <= 5 else di)


def rating(it: dict) -> str:
    lk, im = score(it)
    n = lk * im
    return "High" if n >= 15 else "Medium" if n >= 8 else "Low"


def heat(project: dict) -> list[dict]:
    """Open risks placed on the 5 by 5 grid."""
    out = []
    for it in all_items(project):
        if it["type"] == "Risk" and is_open(it):
            lk, im = score(it)
            out.append({"id": it["id"], "title": it["title"], "likelihood": lk, "impact": im, "rating": rating(it),
                        "set": bool(it.get("likelihood") and it.get("impact"))})
    return out


# ---------- this meeting against the ones before
def changes(project: dict, meeting: dict) -> dict:
    """New items from this meeting, earlier items now closed or still open, and anything past its due date."""
    when = _d(meeting["date"]) or date.today()
    earlier = [it for m in project["meetings"] if m is not meeting and (_d(m["date"]) or when) <= when for it in m["items"]]
    dates = sorted(d for m in project["meetings"] if m is not meeting and (d := _d(m["date"])) and d <= when)
    since = dates[-1] if dates else None

    def just_closed(it: dict) -> bool:
        """Closed since the meeting before this one, not every item ever closed."""
        on = _d(it.get("closed_on"))
        return not is_open(it) and (on is None or since is None or on >= since)

    now = max(when, today())
    view = lambda it: {k: it.get(k, "") for k in ("id", "type", "title", "owner", "due", "status")}
    overdue = [it for m in project["meetings"] for it in m["items"]
               if it["type"] == "Action" and is_open(it) and (_d(it.get("due")) or now) < now]
    return {"new": [view(i) for i in meeting["items"]],
            "closed": [view(i) for i in earlier if just_closed(i)],
            "open": [view(i) for i in earlier if is_open(i)],
            "overdue": [view(i) for i in overdue],
            "first": not earlier}


def agenda(project: dict, meeting: dict) -> str:
    c = changes(project, meeting)
    items = {it["id"]: it for it in all_items(project)}
    openi = [it for it in items.values() if is_open(it)]
    lines = [f"Agenda: {project['name'].replace(' (sample)', '')}", ""]
    n = 1

    def block(title, rows):
        nonlocal n
        if rows:
            lines.append(f"{n}. {title}")
            lines.extend(f"   - {r}" for r in rows)
            n += 1

    block("Overdue actions", [f"{i['id']} {i['title']} ({i['owner'] or 'no owner'}, was due {nice(i['due'])})" for i in c["overdue"]])
    risks = sorted([i for i in openi if i["type"] == "Risk"], key=lambda i: -(score(i)[0] * score(i)[1]))
    block("Top risks", [f"{i['id']} {i['title']} ({rating(i).lower()})" for i in risks[:5]])
    block("Open issues", [f"{i['id']} {i['title']}" + (f" ({i['owner']})" if i["owner"] else "") for i in openi if i["type"] == "Issue"])
    block("Assumptions to confirm", [f"{i['id']} {i['title']}" for i in openi if i["type"] == "Assumption"])
    od = {i["id"] for i in c["overdue"]}
    block("Actions in progress", [f"{i['id']} {i['title']} ({i['owner'] or 'no owner'}" + (f", due {nice(i['due'])})" if i["due"] else ")")
                                  for i in openi if i["type"] == "Action" and i["id"] not in od])
    lines.append(f"{n}. Anything else")
    return "\n".join(lines)


def status(project: dict, meeting: dict) -> str:
    """A short weekly status paragraph to paste into a report."""
    c = changes(project, meeting)
    items = all_items(project)
    openi = [i for i in items if is_open(i)]
    high = [i for i in openi if i["type"] == "Risk" and rating(i) == "High"]
    decisions = [i for i in meeting["items"] if i["type"] == "Decision"]
    acts = [i for i in openi if i["type"] == "Action"]
    out = [f"Status after {meeting['name']}, {nice(meeting['date'])}.",
           f"{plural(len(c['new']), 'new item')} logged" + (f", {plural(len(c['closed']), 'earlier item')} closed." if not c["first"] else ".")]
    out.append(f"{plural(len(acts), 'action')} open" + (f", {len(c['overdue'])} overdue." if c["overdue"] else ", none overdue."))
    if high:
        out.append("High risks: " + "; ".join(f"{i['id']} {i['title']}" for i in high) + ".")
    else:
        out.append("No open risk is rated high.")
    if decisions:
        out.append("Decided: " + "; ".join(i["title"] for i in decisions) + ".")
    return " ".join(out)


# ---------- follow-up emails
def owners(project: dict, meeting: dict) -> list[dict]:
    """Everyone with an open item from this meeting, with their email if it has been saved."""
    emails = project.get("emails", {})
    names: dict[str, int] = {}
    for it in meeting["items"]:
        o = (it.get("owner") or "").strip()
        if o and is_open(it) and it["type"] in ("Action", "Risk", "Issue"):
            names[o] = names.get(o, 0) + 1
    return [{"name": n, "count": k, "email": emails.get(n, "")} for n, k in sorted(names.items(), key=lambda x: (-x[1], x[0]))]


def recap(project: dict, meeting: dict, owner: str | None = None) -> dict:
    """The follow-up email after a meeting: for one owner, or a full recap for everyone."""
    pname = project["name"].replace(" (sample)", "")
    items = [i for i in meeting["items"] if is_open(i) or i["type"] == "Decision"]
    subj = f"{pname}: follow-ups from {meeting['name']}, {nice(meeting['date'])}"

    def line(i):
        bits = [i["owner"] if not owner and i.get("owner") else "", f"due {nice(i['due'])}" if i.get("due") else ""]
        extra = ", ".join(b for b in bits if b)
        return f"- {i['id']} {i['title']}" + (f" ({extra})" if extra else "")

    if owner:
        mine = [i for i in items if (i.get("owner") or "").strip() == owner and i["type"] != "Decision"]
        first = owner.split()[0]
        body = [f"Hi {first},", "", f"Following up from {meeting['name']} on {nice(meeting['date'])}. Here's what's with you:", ""]
        for t in ORDER:
            rows = [i for i in mine if i["type"] == t]
            if rows:
                body += [{"Action": "Actions", "Risk": "Risks to keep an eye on", "Issue": "Issues to sort out"}.get(t, t + "s") + ":"] + [line(i) for i in rows] + [""]
        body += ["Let me know if any of these dates don't work.", ""]
        return {"to": project.get("emails", {}).get(owner, ""), "subject": subj, "body": "\n".join(body)}

    body = ["Hi all,", "", f"Here's the recap from {meeting['name']} on {nice(meeting['date'])}.", ""]
    heads = {"Decision": "Decided", "Action": "Actions", "Risk": "Risks", "Issue": "Issues", "Assumption": "Assumptions we're working on"}
    for t in ["Decision", "Action", "Risk", "Issue", "Assumption"]:
        rows = [i for i in items if i["type"] == t]
        if rows:
            body += [heads[t] + ":"] + [line(i) if t != "Decision" else f"- {i['title']}" for i in rows] + [""]
    body += ["Reply if anything here is wrong or missing.", ""]
    to = ";".join(e for e in (project.get("emails", {}).get(o["name"]) for o in owners(project, meeting)) if e)
    return {"to": to, "subject": subj, "body": "\n".join(body)}


def mailto(to: str, subject: str, body: str) -> str:
    from urllib.parse import quote
    return f"mailto:{quote(to, safe='@;,')}?subject={quote(subject)}&body={quote(body)}"


# ---------- exports to other tools
def _rows(project: dict) -> list[dict]:
    order = {t: i for i, t in enumerate(ORDER)}
    return sorted(all_items(project), key=lambda i: (order.get(i["type"], 9), i["id"]))


def _desc(i: dict) -> str:
    parts = [i.get("detail") or ""]
    if i.get("quote"):
        parts.append(f'From the notes of {i["_meeting"]} ({nice(i["_date"])}): "{i["quote"]}"')
    if i["type"] == "Risk":
        lk, im = score(i)
        parts.append(f"Likelihood {lk} of 5, impact {im} of 5 ({rating(i).lower()}).")
    return "\n\n".join(p for p in parts if p)


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', " ", name).strip() or "Project"


def _write_csv(path: Path, header: list[str], rows: list[list]) -> Path:
    # a leading apostrophe stops Excel running text such as "=HYPERLINK(...)" as a formula
    plain = lambda v: "'" + v if isinstance(v, str) and re.match(r"[=+@]|-(?=[\w(=])", v) else v
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows([[plain(v) for v in r] for r in rows])
    return path


def jira_csv(project: dict, folder: Path) -> Path:
    """Jira's CSV importer: Summary is required, the rest are mapped in its wizard. Dates are yyyy-MM-dd."""
    pri = {"High": "High", "Medium": "Medium", "Low": "Low"}
    rows = [[f"{i['id']} {i['title']}", "Task", _desc(i), i.get("owner", ""), i.get("due", ""),
             pri.get(rating(i) if i["type"] == "Risk" else i.get("severity", ""), ""), "raid-" + i["type"].lower(),
             "Done" if not is_open(i) else "To Do"] for i in _rows(project)]
    return _write_csv(folder / f"{_safe(project['name'])} for Jira.csv",
                      ["Summary", "Issue Type", "Description", "Assignee", "Due Date", "Priority", "Labels", "Status"], rows)


def asana_csv(project: dict, folder: Path) -> Path:
    """Asana's column order: Name, Description, Section, Assignee, Collaborators, Start Date, Due Date. US dates, emails."""
    emails = project.get("emails", {})
    rows = []
    for i in _rows(project):
        d = _d(i.get("due"))
        rows.append([f"{i['id']} {i['title']}", _desc(i), i["type"] + "s", emails.get(i.get("owner", ""), ""), "", "",
                     d.strftime("%m/%d/%Y") if d else ""])
    return _write_csv(folder / f"{_safe(project['name'])} for Asana.csv",
                      ["Name", "Description", "Section", "Assignee", "Collaborators", "Start Date", "Due Date"], rows)


def _xlsx(path: Path, title: str, header: list[str], rows: list[list], widths: list[int], table: str | None = None) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.table import Table, TableStyleInfo
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(header)
    for r in rows:
        ws.append(r)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if c.data_type == "f":  # text that starts with "=" is not a formula
                c.data_type = "s"
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for k, w in enumerate(widths):
        ws.column_dimensions[chr(65 + k)].width = w
    ws.freeze_panes = "A2"
    if table and rows:
        t = Table(displayName=table, ref=f"A1:{chr(64 + len(header))}{len(rows) + 1}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(t)
    wb.save(path)
    return path


def smartsheet_xlsx(project: dict, folder: Path) -> Path:
    """Smartsheet imports an Excel file with the first row as column names."""
    rows = []
    for i in _rows(project):
        lk, im = score(i) if i["type"] == "Risk" else ("", "")
        rows.append([i["id"], i["type"], i["title"], i.get("detail", ""), i.get("owner", ""), _d(i.get("due")) or "",
                     i.get("severity", ""), lk, im, rating(i) if i["type"] == "Risk" else "", i.get("status") or "Open",
                     f"{i['_meeting']}, {nice(i['_date'])}"])
    return _xlsx(folder / f"{_safe(project['name'])} for Smartsheet.xlsx", "RAID log",
                 ["ID", "Type", "Title", "Detail", "Owner", "Due", "Severity", "Likelihood", "Impact", "Rating", "Status", "Raised in"],
                 rows, [9, 11, 40, 50, 14, 12, 10, 11, 9, 9, 12, 26])


def planner_xlsx(project: dict, folder: Path) -> Path:
    """Planner has no import button. This is an Excel table laid out for a Power Automate flow that creates the tasks."""
    emails = project.get("emails", {})
    rows = [[f"{i['id']} {i['title']}", i["type"] + "s", emails.get(i.get("owner", ""), i.get("owner", "")),
             _d(i.get("due")) or "", "High" if (rating(i) if i["type"] == "Risk" else i.get("severity")) == "High" else "Medium", _desc(i)]
            for i in _rows(project) if is_open(i) and i["type"] != "Decision"]
    return _xlsx(folder / f"{_safe(project['name'])} for Planner.xlsx", "Tasks",
                 ["Title", "Bucket", "Assigned to", "Due date", "Priority", "Notes"], rows, [44, 13, 26, 12, 10, 60], table="Tasks")


def calendar_ics(project: dict, folder: Path) -> Path:
    """All-day reminders for every open item that has a due date. Opens in Outlook or any calendar."""
    def esc(s):
        return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Debrief//RAID log//EN", "CALSCALE:GREGORIAN"]
    for i in _rows(project):
        d = _d(i.get("due"))
        if not d or not is_open(i):
            continue
        end = date.fromordinal(d.toordinal() + 1)
        out += ["BEGIN:VEVENT", f"UID:{i['id']}-{re.sub(r'[^A-Za-z0-9]', '', project['name'])[:30]}@debrief",
                f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{end:%Y%m%d}",
                "SUMMARY:" + esc(f"{i['id']} {i['title']}" + (f" ({i['owner']})" if i.get("owner") else "")),
                "DESCRIPTION:" + esc(_desc(i)), "TRANSP:TRANSPARENT", "END:VEVENT"]
    out.append("END:VCALENDAR")
    path = folder / f"{_safe(project['name'])} due dates.ics"
    path.write_text("".join(fold(x) for x in out), encoding="utf-8", newline="")
    return path


def fold(line: str) -> str:
    """Calendar files keep lines to 75 bytes; longer ones continue on the next line after a space."""
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur)
            cur = b""
        cur += b
    out.append(cur)
    return "\r\n ".join(x.decode("utf-8") for x in out) + "\r\n"


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


EXPORTS = {"jira": jira_csv, "asana": asana_csv, "smartsheet": smartsheet_xlsx, "planner": planner_xlsx, "calendar": calendar_ics}
