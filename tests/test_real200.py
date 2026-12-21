"""End-to-end tests for real200 using a local stdlib HTTP server (zero network needed)."""
from __future__ import annotations

import http.server
import json
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path

from real200.benchmark import run_benchmark
from real200.card_svg import render_badge_svg, render_receipt_card_svg
from real200.checker import _audit_json_ld, audit_url, validate_public_url
from real200.cli import main as cli_main


class _MockSiteHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8", extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        p = self.path
        if p == "/robots.txt":
            txt = "User-agent: *\nAllow: /\n"
            self._send(200, txt.encode(), "text/plain; charset=utf-8")
        elif p == "/llms.txt":
            links = "\n".join(f"- https://example.test/page-{i}" for i in range(1, 18))
            self._send(200, f"# Example\n{links}\n".encode(), "text/plain; charset=utf-8")
        elif p == "/good.zip":
            self._send(200, b"PK\x03\x04" + b"x" * 2048, "application/zip")
        elif p == "/zero.zip":
            self._send(200, b"", "application/zip")
        elif p == "/fake.zip":
            self._send(200, b"<html><body>Please sign in to download</body></html>", "text/html; charset=utf-8")
        elif p == "/en":
            self._send(301, b"", "text/plain", {"Location": "/"})
        elif p == "/":
            filler = " ".join(["Reliable browser utility documentation and transparent specs."] * 25)
            schema = json.dumps(
                {
                    "@context": "https://schema.org",
                    "@type": "SoftwareApplication",
                    "name": "Clean Demo Tool",
                    "applicationCategory": "DeveloperApplication",
                    "operatingSystem": "Web",
                }
            )
            page = f"""<!doctype html><html><head>
            <title>Clean Demo Tool — Fast Browser Verification</title>
            <meta name="description" content="A clean, well-structured demo page with verified downloads and complete JSON-LD.">
            <link rel="canonical" href="http://127.0.0.1/">
            <script type="application/ld+json">{schema}</script>
            </head><body>
            <h1>Clean Demo Tool</h1>
            <p>{filler}</p>
            <a href="/good.zip" download>Download Pack</a>
            </body></html>"""
            self._send(200, page.encode())
        elif p == "/ghost-spa":
            self._send(200, b"<!doctype html><html><head><title>App</title></head><body><div id='root'></div></body></html>")
        elif p == "/soft404":
            filler = " ".join(["Oops page not found try returning home."] * 15)
            self._send(200, f"<!doctype html><html><head><title>404 Page Not Found</title></head><body><h1>Missing</h1><p>{filler}</p></body></html>".encode())
        elif p == "/bad-downloads":
            filler = " ".join(["Free resource bundle with multiple archives attached below."] * 25)
            schema = json.dumps({"@context": "https://schema.org", "@type": "Product", "name": "", "sku": "", "offers": []})
            trap_links = "".join(f'<a href="/item-{i}?lang=en">Item {i}</a>' for i in range(6))
            page = f"""<!doctype html><html><head>
            <title>Broken Bundle Demo</title>
            <script type="application/ld+json">{schema}</script>
            </head><body>
            <h1>Broken Bundle</h1>
            <p>{filler}</p>
            <a href="/zero.zip">Zero Zip</a>
            <a href="/fake.zip">Fake Zip</a>
            <a href="#">Buy Now</a>
            {trap_links}
            </body></html>"""
            self._send(200, page.encode())
        elif p == "/loop-a":
            self._send(302, b"", "text/plain", {"Location": "/loop-b"})
        elif p == "/loop-b":
            self._send(302, b"", "text/plain", {"Location": "/loop-a"})
        else:
            self._send(404, b"Not Found", "text/plain")


class TestReal200(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = socketserver.TCPServer(("127.0.0.1", 0), _MockSiteHandler)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_clean_site_scores_a_plus(self):
        rep = audit_url(self.base + "/")
        self.assertEqual(rep["http_status"], 200)
        self.assertEqual(rep["p0"], 0)
        self.assertEqual(rep["ghost_200_leaks"], 0)
        self.assertEqual(rep["grade"], "A+")
        self.assertEqual(rep["downloads_checked"], 1)
        self.assertEqual(rep["downloads"][0]["bytes"], 2052)

    def test_ghost_spa_shell_flagged_p0(self):
        rep = audit_url(self.base + "/ghost-spa")
        codes = {f["code"] for f in rep["findings"]}
        self.assertIn("GHOST_200_EMPTY_SHELL", codes)
        self.assertGreaterEqual(rep["ghost_200_leaks"], 1)

    def test_soft_404_as_200_flagged_p0(self):
        rep = audit_url(self.base + "/soft404")
        codes = {f["code"] for f in rep["findings"]}
        self.assertIn("SOFT_404_AS_200", codes)

    def test_broken_downloads_empty_schema_param_traps_dead_cta(self):
        rep = audit_url(self.base + "/bad-downloads")
        codes = {f["code"] for f in rep["findings"]}
        self.assertIn("GHOST_0BYTE_DOWNLOAD", codes)
        self.assertIn("HTML_DISGUISED_AS_DOWNLOAD", codes)
        self.assertIn("EMPTY_SHELL_SCHEMA", codes)
        self.assertIn("PARAM_CRAWL_TRAP", codes)
        self.assertIn("DEAD_CTA_LINK", codes)

    def test_redirect_loop_detected(self):
        rep = audit_url(self.base + "/loop-a")
        codes = {f["code"] for f in rep["findings"]}
        self.assertIn("REDIRECT_LOOP", codes)

    def test_faq_container_schema_and_ssrf_guard(self):
        valid_faq = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "Q1"}]})
        _, f_ok = _audit_json_ld([valid_faq])
        self.assertEqual(len(f_ok), 0)

        empty_faq = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": []})
        _, f_bad = _audit_json_ld([empty_faq])
        self.assertEqual({f.code for f in f_bad}, {"EMPTY_SHELL_SCHEMA"})

        for bad_url in ("http://127.0.0.1:8090/health", "http://localhost/", "http://169.254.169.254/latest", "file:///etc/passwd", "https://example.com:8443/"):
            ok, _ = validate_public_url(bad_url)
            self.assertFalse(ok, f"Expected SSRF block for {bad_url}")

    def test_svg_card_and_badge_and_cli_and_benchmark(self):
        rep = audit_url(self.base + "/")
        card = render_receipt_card_svg(rep)
        badge = render_badge_svg(rep)
        self.assertIn("<svg", card)
        self.assertIn("1200", card)
        self.assertIn("A+", card)
        self.assertIn("real200", badge)

        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            card_p = tdp / "card.svg"
            badge_p = tdp / "badge.svg"
            rc = cli_main(["check", self.base + "/", "--card", str(card_p), "--badge", str(badge_p)])
            self.assertEqual(rc, 0)
            self.assertTrue(card_p.exists() and card_p.stat().st_size > 500)
            self.assertTrue(badge_p.exists() and badge_p.stat().st_size > 200)

            rc_bad = cli_main(["check", self.base + "/ghost-spa"])
            self.assertEqual(rc_bad, 1)

            targets_p = tdp / "targets.json"
            targets_p.write_text(
                json.dumps([{"name": "Clean", "url": self.base + "/", "category": "Demo"}]),
                encoding="utf-8",
            )
            bm = run_benchmark(targets_p, tdp / "bm", tdp / "site")
            self.assertEqual(bm["count"], 1)
            self.assertTrue((tdp / "site" / "index.html").exists())
            self.assertIn("real200 Live Truth Index", (tdp / "site" / "index.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
