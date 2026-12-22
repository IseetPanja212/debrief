"""Debrief for Windows: meeting notes in, RAID log out, in its own window.

The window is a WebView2 page (ui/); this file answers its calls. Talking to the local
model from Python means no browser permissions or CORS settings are needed.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import traceback
import urllib.error

import core

UI = core.HERE / "ui" / "index.html"


def log(msg: str) -> None:
    out = os.environ.get("DEBRIEF_LOG")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    print(msg)


class Api:
    def __init__(self):
        self.window = None
        self.s = core.load()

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
        return self._state()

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
        if self.window:
            progress = lambda i, n: self.window.evaluate_js(f"debrief.progress({int(i)},{int(n)})")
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
        for k in ("owner", "due", "severity", "status", "title", "detail"):
            if k in fields:
                it[k] = str(fields[k])[:500]
        self._save()
        return True

    def delete_item(self, mid: str, iid: str) -> bool:
        m, it = self._item(mid, iid)
        m["items"].remove(it)
        self._save()
        return True

    def export_excel(self) -> dict:
        try:
            return {"path": core.export_excel(self._project())}
        except PermissionError:
            return {"error": "Windows wouldn't let Debrief save the report. Close it in Excel and try again."}

    def set_theme(self, theme: str) -> bool:
        self.s["theme"] = theme
        self._save()
        return True

    def reveal(self, path: str) -> bool:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return True


def self_test() -> int:
    """Windows build check: the sample project through the same calls the window makes, without a model."""
    api = Api()
    st = api.open_sample()
    items = st["project"]["meetings"][0]["items"]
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
    log("smoke: starting")

    def run(window):
        try:
            log("smoke: window thread running")
            log(f"smoke: page loaded={window.events.loaded.wait(30)}")
            time.sleep(1.5)
            window.evaluate_js("document.getElementById('sample').click()")
            for _ in range(40):
                time.sleep(0.5)
                n = window.evaluate_js("[document.querySelectorAll('#notes .hl').length, document.querySelectorAll('.card').length]")
                if n and n[0] == 9 and n[1] == 9:
                    result["code"] = 0
                    break
            log(f"smoke: highlights and cards={n}")
        except Exception as e:  # noqa: BLE001
            log(f"smoke: {e}")
        finally:
            # exit straight away with the result; closing the WebView2 window can keep the process alive
            log(f"smoke: done, exit {result['code']}")
            os._exit(result["code"])

    api.window = webview.create_window("Debrief", url=str(UI), js_api=api, width=1360, height=860)
    log("smoke: window created")
    threading.Timer(90, lambda: (log("smoke: gave up after 90 seconds"), os._exit(3))).start()
    import tempfile
    webview.start(run, api.window, gui="edgechromium" if sys.platform == "win32" else None, private_mode=True, storage_path=tempfile.mkdtemp())
    return result["code"]


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    if "--smoke-test" in sys.argv:
        return smoke_test()
    import webview
    api = Api()
    bg = "#101216" if core.system_theme() == "dark" else "#e9ebe6"
    api.window = webview.create_window("Debrief", url=str(UI), js_api=api, width=1380, height=880, min_size=(1040, 660), background_color=bg)
    webview.start(gui="edgechromium" if sys.platform == "win32" else None, debug=bool(os.environ.get("DEBRIEF_DEBUG")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
