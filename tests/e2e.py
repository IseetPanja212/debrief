"""End-to-end check: serves the site, fakes an LM Studio server, drives Chrome.
Run: python3 tests/e2e.py  (needs playwright)"""
import json, threading, http.server, functools, os, sys
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
seen = {}

REPLY = {"items": [
    {"type": "Issue", "title": "SSO fails for personal Gmail accounts", "detail": "About 30 volunteers blocked.", "owner": "Dev", "due": "", "severity": "High", "quote": "single sign-on is still failing for volunteers with personal Gmail accounts"},
    {"type": "Decision", "title": "Cutover frozen until January 6", "detail": "Receipts run first.", "owner": "", "due": "2027-01-06", "severity": "", "quote": "Group agreed to freeze cutover until January 6"},
    {"type": "Risk", "title": "Budget overrun", "detail": "Not in notes.", "owner": "", "due": "", "severity": "Medium", "quote": "budget will run out in February"},
]}

class Fake(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    def send(self, obj):
        b = json.dumps(obj).encode()
        self.send_response(200); self.cors(); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self.cors(); self.end_headers()
    def do_GET(self):
        self.send({"data": [{"id": "qwen3-8b"}, {"id": "text-embedding-nomic-embed-text-v1.5"}]})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        seen["body"] = body
        content = "<think>let me think</think>" + json.dumps(REPLY)
        self.send({"choices": [{"message": {"role": "assistant", "content": content}}]})

class NoCors(Fake):
    def cors(self): pass

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def serve(port, handler):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

serve(8080, functools.partial(Quiet, directory=ROOT))

problems = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = b.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.on("console", lambda m: m.type in ("error", "warning") and problems.append(m.text))
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto("http://localhost:8080/")

    # sample without a model
    page.click("#sample")
    assert page.locator("#rows tr").count() == 9, "sample rows"
    assert page.is_visible("#sample-note")
    page.screenshot(path="/tmp/raid-sample.png", full_page=True)
    page.click("#clear")  # leaves sample, restores (empty) log
    assert page.locator("#rows tr").count() == 0

    # nothing running yet: the page says how to start LM Studio
    page.wait_for_selector("#conn-state.bad")
    assert "Can't find LM Studio" in page.text_content("#conn-title")
    # a server that blocks the page: the page says to turn on CORS
    nocors = serve(1234, NoCors)
    page.click("#connect")
    page.wait_for_selector("#conn-state.fix")
    assert "blocking this page" in page.text_content("#conn-title"), page.text_content("#conn-title")
    assert "Enable CORS" in page.text_content("#conn-body")
    page.screenshot(path="/tmp/raid-cors.png")
    nocors.shutdown(); nocors.server_close()
    # the real thing: the page connects by itself within a few seconds, no click needed
    serve(1234, Fake)
    page.wait_for_selector("#conn-pill.on", timeout=10000)
    assert "Connected to LM Studio" in page.text_content("#conn-title")
    opts = page.eval_on_selector_all("#model option", "o => o.map(x => x.value)")
    assert opts == ["qwen3-8b"], opts

    page.click("#sample")  # with a model, this only fills the notes
    page.click("#extract")
    page.wait_for_selector("#rows tr:nth-child(3)")
    msg = page.text_content("#run-msg")
    assert "Added 3 items" in msg and "1 couldn't be matched" in msg, msg
    assert seen["body"]["response_format"]["type"] == "json_schema"
    assert seen["body"]["model"] == "qwen3-8b"
    assert page.locator(".tag.missing").count() == 1
    ids = page.eval_on_selector_all(".c-id", "e => e.map(x => x.textContent)")
    assert ids == ["R-001", "I-001", "D-001"], ids

    # edit, filter, persist
    page.fill("#rows tr:first-child .title", "Budget may run out")
    page.press("#rows tr:first-child .title", "Tab")
    page.click(".chip[data-type=Decision]")
    assert page.locator("#rows tr").count() == 1
    page.click(".chip[data-type='']")
    page.reload()
    page.wait_for_selector("#rows tr")
    assert page.input_value("#rows tr:first-child .title") == "Budget may run out"
    assert page.locator("#rows tr").count() == 3

    # second meeting continues numbering
    page.wait_for_selector("#conn-pill.on")
    page.click("#sample")
    page.click("#extract")
    page.wait_for_selector("#rows tr:nth-child(6)")
    ids = page.eval_on_selector_all(".c-id", "e => e.map(x => x.textContent)")
    assert sorted(ids) == sorted(["R-001", "R-002", "I-001", "I-002", "D-001", "D-002"]), ids

    with page.expect_download() as d:
        page.click("#xlsx")
    d.value.save_as("/tmp/raid-e2e.xlsx")
    page.screenshot(path="/tmp/raid-desktop.png", full_page=True)

    m = b.new_page(viewport={"width": 390, "height": 844})
    m.goto("http://localhost:8080/")
    m.screenshot(path="/tmp/raid-mobile.png", full_page=True)
    b.close()

import openpyxl
wb = openpyxl.load_workbook("/tmp/raid-e2e.xlsx")
assert wb["RAID Log"].max_row == 7
problems = [x for x in problems if not any(k in x for k in ("ERR_CONNECTION_REFUSED", "ERR_FAILED", "blocked by CORS"))]  # expected: the server-off and CORS-off checks
print("console problems:", problems or "none")
print("E2E PASSED")
