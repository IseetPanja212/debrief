"""Debrief for Windows: meeting notes in, RAID log out, in its own window.

The window is a WebView2 page (ui/); this file answers its calls. Talking to the local
model from Python means no browser permissions or CORS settings are needed.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import traceback
import urllib.error
from pathlib import Path

import core
import guard
import follow

UI = core.HERE / "ui" / "index.html"


def log(msg: str) -> None:
    out = os.environ.get("DEBRIEF_LOG")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    print(msg)

LAUNCH_LIMIT = float(os.environ.get("LAUNCH_LIMIT") or 10)  # seconds from double-click to usable


def start_window(*args) -> None:
    """Opens the window. The browser part keeps its files between launches, because building them from nothing each time is slow."""
    import webview
    store = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Debrief", "window")
    webview.start(*args, gui="edgechromium" if sys.platform == "win32" else None, private_mode=False, storage_path=store,
                  debug=bool(os.environ.get("DEBRIEF_DEBUG")))


class Api:
    def __init__(self):
        self._window = None  # the underscore matters: pywebview walks every public attribute at launch, and walking a window freezes it
        self.s = core.load()
        self.gone = None

    # state the page renders from
    def _state(self) -> dict:
        s = self.s
        return {"theme": s.get("theme", "system"), "system": core.system_theme(), "current": s.get("current", 0),
                "projects": [{"name": p["name"], "count": sum(len(m["items"]) for m in p["meetings"])} for p in s["projects"]],
                "project": core.project_view(s)}

    def _project(self) -> dict:
        return self.s["projects"][self.s.get("current", 0)]

    def _save(self) -> None:
        core.save(self.s)

    def get_state(self) -> dict:
        return dict(self._state(), first=not self.s.get("toured") and not self.s["projects"])

    def toured(self) -> bool:
        """The walkthrough shows itself once. Whether it was finished or skipped, the next launch is an ordinary one."""
        self.s["toured"] = True
        self._save()
        return True

    def detect(self) -> dict:
        return {"servers": core.detect(), "pick": self.s.get("model")}

    def set_model(self, url: str, model: str) -> bool:
        self.s["model"] = {"url": url, "model": model}
        self._save()
        return True

    def new_project(self, name: str) -> dict:
        name = name.strip()[:80] or "Untitled project"
        self.s["projects"].insert(0, {"name": name, "meetings": []})
        self.s["current"] = 0
        self._save()
        return self._state()

    def select_project(self, i: int) -> dict:
        self.s["current"] = max(0, min(int(i), len(self.s["projects"]) - 1))
        self._save()
        return self._state()

    def open_sample(self) -> dict:
        core.add_sample(self.s)
        self._save()
        return self._state()

    def build(self, name: str, date: str, notes: str, url: str, model: str) -> dict:
        if not notes.strip():
            return {"error": "Paste some notes first."}
        progress = None
        if self._window:
            progress = lambda i, n: self._window.evaluate_js(f"debrief.progress({int(i)},{int(n)})")
        try:
            meeting = core.build(notes, name.strip() or "Meeting", date, self._project(), url, model, progress)
        except urllib.error.HTTPError as e:
            return {"error": f"The model server answered with an error ({e.code}). Check the model is loaded, then try again."}
        except (urllib.error.URLError, OSError):
            return {"error": "Couldn't reach the model. Check LM Studio or Ollama is still running, then try again."}
        except SystemExit as e:
            return {"error": str(e)}
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"error": f"The model's reply couldn't be read: {e}"}
        self._project()["meetings"].append(meeting)
        self._save()
        return {"meeting": meeting, "state": self._state()}

    def _item(self, mid: str, iid: str):
        m = next(m for m in self._project()["meetings"] if m["id"] == mid)
        return m, next(i for i in m["items"] if i["id"] == iid)

    def update_item(self, mid: str, iid: str, fields: dict) -> bool:
        _, it = self._item(mid, iid)
        for k in ("owner", "due", "severity", "status", "title", "detail", "likelihood", "impact"):
            if k in fields:
                it[k] = str(fields[k])[:2000 if k == "detail" else 500]
        self._stamp(it)
        self._save()
        return True

    def _stamp(self, it: dict) -> None:
        """Remembers when an item was closed, so each meeting shows only what closed since the last one."""
        if follow.is_open(it):
            it.pop("closed_on", None)
        else:
            it.setdefault("closed_on", follow.today().isoformat())

    def add_item(self, mid: str, typ: str, title: str) -> dict:
        m = self._meeting(mid)
        p = self._project()
        taken = [i for x in p["meetings"] for i in x["items"]] + [{"id": i} for i in p.get("used_ids", [])]
        it = core.rb.assign_ids([{"type": typ if typ in core.LANE else "Action", "title": title.strip()[:200], "detail": "", "owner": "", "due": "",
                                  "severity": "", "quote": "", "status": "Open", "source": m["name"], "by_hand": True}], taken)[0]
        m["items"].append(it)
        self._save()
        return {"id": it["id"], "state": self._state()}

    # ---------- what this meeting says about earlier items
    def answer_update(self, mid: str, iid: str, accept: bool) -> dict:
        m = self._meeting(mid)
        u = next(x for x in m.get("updates", []) if x["id"] == iid)
        m["updates"].remove(u)
        if accept:
            it = next(i for x in self._project()["meetings"] for i in x["items"] if i["id"] == iid)
            if u["change"] == "done":
                it["status"], it["closed_on"] = "Done", m["date"]
            else:
                it.update({k: u[k] for k in ("due", "owner") if u.get(k)})
            it.setdefault("history", []).append({"date": m["date"], "meeting": m["name"], "quote": u["quote"], "change": u["change"]})
        self._save()
        return self._state()

    def merge_item(self, mid: str, iid: str, merge: bool) -> dict:
        """A new item that matches an earlier one: fold it in, or keep both."""
        m, it = self._item(mid, iid)
        old_id = it.pop("same_as", None)
        if merge and old_id:
            old = next(i for x in self._project()["meetings"] for i in x["items"] if i["id"] == old_id)
            for k in ("due", "owner", "severity"):
                if it.get(k):
                    old[k] = it[k]
            old.setdefault("history", []).append({"date": m["date"], "meeting": m["name"], "quote": it.get("quote", ""), "change": "raised again"})
            m["items"].remove(it)
            self._retire(iid)
        self._save()
        return self._state()

    def _retire(self, iid: str) -> None:
        """An ID that has been used is never given to a different item, since people may have quoted it."""
        used = self._project().setdefault("used_ids", [])
        if iid not in used:
            used.append(iid)

    # ---------- meetings and projects
    def read_file(self, name: str, data: str) -> dict:
        try:
            r = core.read_file(name, base64.b64decode(data))
        except ValueError as e:
            return {"error": str(e)}
        return r if r["notes"] else {"error": f"{name} has no text in it."}

    def edit_meeting(self, mid: str, name: str, date: str) -> dict:
        m = self._meeting(mid)
        m["name"], m["date"] = name.strip()[:80] or m["name"], date or m["date"]
        self._save()
        return self._state()

    def delete_meeting(self, mid: str) -> dict:
        p, m = self._project(), self._meeting(mid)
        self.gone = ("meeting", p, p["meetings"].index(m), m)
        p["meetings"].remove(m)
        self._save()
        return self._state()

    def delete_project(self) -> dict:
        i = self.s.get("current", 0)
        self.gone = ("project", self.s, i, self.s["projects"].pop(i))
        self.s["current"] = 0
        self._save()
        return self._state()

    def undo(self) -> dict:
        """Puts back the last thing deleted."""
        if self.gone:
            kind, where, i, what = self.gone
            if kind == "project":
                where["projects"].insert(i, what)
                where["current"] = i
            elif kind == "meeting":
                where["meetings"].insert(i, what)
            else:
                where["items"].insert(i, what)
            self.gone = None
            self._save()
        return self._state()

    def delete_item(self, mid: str, iid: str) -> bool:
        m, it = self._item(mid, iid)
        self.gone = ("item", m, m["items"].index(it), it)
        m["items"].remove(it)
        self._retire(iid)
        self._save()
        return True

    def export_excel(self) -> dict:
        try:
            return {"path": core.export_excel(self._project())}
        except PermissionError:
            return {"error": "Windows wouldn't let Debrief save the report. Close it in Excel and try again."}

    # ---------- after the log: follow-ups, exports, changes, risk scores
    def _meeting(self, mid: str) -> dict:
        return next(m for m in self._project()["meetings"] if m["id"] == mid)

    def follow(self, mid: str) -> dict:
        p, m = self._project(), self._meeting(mid)
        return {"changes": follow.changes(p, m), "agenda": follow.agenda(p, m), "status": follow.status(p, m),
                "owners": follow.owners(p, m), "heat": follow.heat(p)}

    def recap(self, mid: str, owner: str = "") -> dict:
        return follow.recap(self._project(), self._meeting(mid), owner or None)

    def save_email(self, name: str, email: str) -> bool:
        self._project().setdefault("emails", {})[name] = email.strip()[:200]
        self._save()
        return True

    def send_email(self, to: str, subject: str, body: str) -> dict:
        """Opens a new message in the default email app. The text also goes on the clipboard, since some apps cut long links."""
        core.copy_text(body)
        url = follow.mailto(to, subject, body)
        cut = len(url) > 1900
        if cut:
            url = follow.mailto(to, subject, "The full message is on your clipboard. Paste it here.")
        if sys.platform == "win32":
            os.startfile(url)  # noqa: S606
        return {"cut": cut}

    def copy(self, text: str) -> bool:
        return core.copy_text(text)

    def export_to(self, kind: str) -> dict:
        try:
            return {"path": str(follow.EXPORTS[kind](self._project(), core.export_dir()))}
        except PermissionError:
            return {"error": "Windows wouldn't let Debrief save the file. Close it in the other app and try again."}

    def open_file(self, path: str) -> bool:
        """Opens a file Debrief saved. Anything else is refused, so the page can never be tricked into starting a program."""
        if os.path.realpath(os.path.dirname(path)) != os.path.realpath(core.export_dir()) or Path(path).suffix.lower() not in {".ics", ".xlsx", ".csv"}:
            return False
        if sys.platform == "win32":
            os.startfile(os.path.normpath(path))  # noqa: S606
        return True

    def report(self) -> bool:
        """Starts an email about something harmful or wrong the AI model wrote. It never includes the person's own text."""
        if sys.platform == "win32":
            os.startfile("mailto:iseetpanja.work@gmail.com?subject=Debrief%3A%20bad%20AI%20result&body=What%20the%20model%20wrote%3A%0A%0AWhich%20model%3A%0A")  # noqa: S606
        return True

    def set_theme(self, theme: str) -> bool:
        self.s["theme"] = theme
        self._save()
        return True

    def reveal(self, path: str) -> bool:
        if sys.platform == "win32":
            subprocess.Popen([guard.explorer(), "/select,", os.path.normpath(path)])
        return True


def self_test() -> int:
    """Windows build check: the sample project through the same calls the window makes, without a model."""
    api = Api()
    st = api.open_sample()
    items = st["project"]["meetings"][-1]["items"]
    ok = len(items) == 9 and all(i["span"] for i in items)
    out = api.export_excel()
    log(f"Debrief self-test: items={len(items)} highlighted={sum(bool(i['span']) for i in items)} excel={out.get('path') or out.get('error')}")
    return 0 if ok and out.get("path") else 1


def smoke_test() -> int:
    """Windows build check: open the real window, load the sample, count highlights and cards."""
    import threading
    import time
    import webview
    result = {"code": 1}
    api = Api()
    # the build passes the moment it started the .exe, so unpacking counts too
    began = float(os.environ.get("LAUNCHED_AT") or time.time() * 1000) / 1000
    log(f"smoke: starting, {time.time() - began:.1f} seconds after launch")

    def run(window):
        try:
            log("smoke: window thread running")
            ready = False
            while not ready and time.time() - began < 60:
                try:
                    ready = window.evaluate_js("window.appReady === true")
                except Exception as e:  # noqa: BLE001  the library stops waiting after 20 seconds; LAUNCH_LIMIT is what decides
                    log(f"smoke: not up yet after {time.time() - began:.1f} seconds: {e}")
                time.sleep(0.05)
            took = time.time() - began
            t = window.evaluate_js("({page: performance.timeOrigin, parsed: performance.timing.domContentLoadedEventEnd, ready: window.appReadyAt || 0})") or {}
            log("smoke: seconds after launch: " + ", ".join(f"{k} {v / 1000 - began:.1f}" for k, v in t.items() if v))
            log(f"smoke: ready to use {took:.1f} seconds after launch (limit {LAUNCH_LIMIT:g})")
            if not ready or took > LAUNCH_LIMIT:
                log("smoke: too slow to launch")
                return
            welcome = bool(window.evaluate_js("Intro.open || Tour.open"))
            log(f"smoke: first-run welcome showing: {welcome}")
            if os.environ.get("FIRST_RUN") and welcome != (os.environ["FIRST_RUN"] == "yes"):
                log("smoke: the welcome should show on the first launch and never again")
                return
            if welcome:  # the opening plays, and skipping it leads to the welcome
                if not window.evaluate_js("Intro.open"):
                    log("smoke: animations are off on this computer, so the opening was skipped. Playing it anyway to test it")
                    window.evaluate_js("Tour.end(); Intro.play(() => Tour.welcome(), true); 1")
                at, rolled = 0, time.monotonic()
                while time.monotonic() - rolled < 15:
                    at = window.evaluate_js("Intro.at") or 0
                    if at > 2 or not window.evaluate_js("Intro.open"):
                        break
                    time.sleep(0.25)
                window.evaluate_js("Intro.skip(); 1")
                log(f"smoke: opening played to {at:.1f} in {time.monotonic() - rolled:.1f} seconds, then the welcome showed: {window.evaluate_js('Tour.open')}")
                if at <= 2 or not window.evaluate_js("Tour.open"):
                    return
            window.evaluate_js("Tour.end(); 1")
            window.evaluate_js("document.getElementById('sample').click()")
            for _ in range(40):
                time.sleep(0.5)
                n = window.evaluate_js("[document.querySelectorAll('#notes .hl').length, document.querySelectorAll('.card').length]")
                if n and n[0] == 9 and n[1] == 9:
                    result["code"] = 0
                    break
            log(f"smoke: highlights and cards={n}")
            if result["code"] == 0:
                window.evaluate_js("Tour.start(); 1")
                at = steps = 0
                for _ in range(60):
                    time.sleep(0.4)
                    at, steps = window.evaluate_js("[Tour.open ? Tour.step + 1 : 0, Tour.steps]")
                    if at == steps:
                        break
                    if at:
                        window.evaluate_js("Tour.next(); 1")
                log(f"smoke: walkthrough reached step {at} of {steps}")
                window.evaluate_js("Tour.end(); 1")
                if at != steps:
                    result["code"] = 5
            if result["code"] == 0:
                home = guard.still_home(window)
                log(f"smoke: refused to open another web page: {home}")
                result["code"] = 0 if home else 4
        except Exception as e:  # noqa: BLE001
            log(f"smoke: {e}")
        finally:
            # exit straight away with the result; closing the WebView2 window can keep the process alive
            log(f"smoke: done, exit {result['code']}")
            os._exit(result["code"])

    api._window = guard.lock(webview.create_window("Debrief", url=str(UI), js_api=api, width=1360, height=860))
    log("smoke: window created")
    for name in ("shown", "before_load", "loaded"):
        def noted(name=name):
            log(f"smoke: {name} at {time.time() - began:.1f}")
        setattr(api._window.events, name, getattr(api._window.events, name) + noted)
    threading.Timer(90, lambda: (log("smoke: gave up after 90 seconds"), os._exit(3))).start()
    start_window(run, api._window)
    return result["code"]


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--smoke-test" in sys.argv:
        return smoke_test()
    import webview
    api = Api()
    bg = "#101216" if core.system_theme() == "dark" else "#e9ebe6"
    api._window = guard.lock(webview.create_window("Debrief", url=str(UI), js_api=api, width=1380, height=880, min_size=(1040, 660), background_color=bg))
    start_window()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
