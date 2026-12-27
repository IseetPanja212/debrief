"""Files, addresses and pages built to do harm. Each of these once worked."""
import http.server
import io
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("APPDATA", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402
import core  # noqa: E402
import guard  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def docx(xml) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", xml)
    return b.getvalue()


class Files(unittest.TestCase):
    def test_file_that_unpacks_into_gigabytes(self):
        with self.assertRaisesRegex(ValueError, "too big"):
            core.read_file("a.docx", docx(f"<w:document {W}><w:p><w:t>{'A' * (core.rb.MOST_UNPACKED + 1)}</w:t></w:p></w:document>"))

    def test_file_with_its_own_text_shortcuts(self):
        with self.assertRaisesRegex(ValueError, "damaged"):
            core.read_file("a.docx", docx(f'<!DOCTYPE x [<!ENTITY a "aaaa">]><w:document {W}><w:p><w:t>&a;</w:t></w:p></w:document>'))

    def test_only_saved_exports_can_be_opened(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"DEBRIEF_EXPORTS": d}):
            api = app.Api()
            self.assertTrue(api.open_file(os.path.join(d, "Project.ics")) if sys.platform != "win32" else True)
            for bad in (r"C:\Windows\System32\calc.exe", os.path.join(d, "x.exe"), os.path.join(d, "..", "x.ics"), "https://example.com/x.ics"):
                self.assertFalse(api.open_file(bad), bad)


class Network(unittest.TestCase):
    def test_notes_never_go_through_a_proxy(self):
        got = []

        class Proxy(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append(self.requestline)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass

        s = http.server.HTTPServer(("127.0.0.1", 0), Proxy)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        addr = f"http://127.0.0.1:{s.server_port}"
        with mock.patch.dict(os.environ, {"http_proxy": addr, "HTTP_PROXY": addr, "no_proxy": "", "NO_PROXY": ""}):
            with self.assertRaises(OSError):
                core.rb._http("http://localhost:9/v1/chat/completions", {"messages": "private"}, timeout=5)
        s.shutdown()
        s.server_close()
        self.assertEqual(got, [])


class Window(unittest.TestCase):
    def test_only_our_own_page_may_open(self):
        home = "http://127.0.0.1:43210/index.html"
        for ok in (home, home + "?sample", "about:blank"):
            self.assertTrue(guard.own_page(ok, home), ok)
        for bad in ("https://example.com/", "http://127.0.0.1:9999/", "http://127.0.0.1:43210.evil.com/", "file:///C:/Users/me/Downloads/x.html",
                    "http://127.0.0.1:43210@evil.com/", "data:text/html,hi", "javascript:1"):
            self.assertFalse(guard.own_page(bad, home), bad)
            self.assertFalse(guard.own_page(bad, ""), bad)
        self.assertFalse(guard.own_page("file:///C:/x/evil.html", "file:///C:/app/ui/index.html"))

    def test_explorer_is_named_in_full(self):
        self.assertTrue(guard.explorer().lower().endswith("explorer.exe") and len(guard.explorer()) > 15)

    def test_page_rules(self):
        html = (Path(guard.__file__).parent / "ui" / "index.html").read_text(encoding="utf-8")
        # pywebview joins the page to Python with new Function() and eval(). Without 'unsafe-eval' every button goes dead.
        self.assertIn("default-src 'none'; script-src 'self' 'unsafe-eval';", html)


if __name__ == "__main__":
    unittest.main()
