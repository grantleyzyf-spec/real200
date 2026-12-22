"""End-to-end tests for real200 using a local stdlib HTTP server (zero network needed)."""
from __future__ import annotations

import gzip
import http.server
import json
import socketserver
import tempfile
import threading
import unittest
from pathlib import Path

from unittest import mock

from real200.benchmark import run_benchmark
from real200.card_svg import render_badge_svg, render_receipt_card_svg
from real200.checker import (
    _PinnedHTTPConnection,
    _audit_json_ld,
    _probe_download,
    _trace_redirects,
    audit_sitemap,
    audit_url,
    resolve_and_validate_public_url,
    validate_public_url,
)
from real200.cli import main as cli_main
from real200.mcp_server import handle_rpc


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
        elif p == "/mislabeled.zip":
            self._send(200, b"<!doctype html><html><body>Sign in to download archive</body></html>", "application/octet-stream")
        elif p == "/gzip-page":
            filler = " ".join(["Compressed clean page documentation and complete metadata."] * 25)
            html_bytes = (
                "<!doctype html><html><head>"
                "<title>Gzipped Docs Page — Clean Test</title>"
                "<meta name='description' content='Testing automatic gzip decompression.'>"
                "<link rel='canonical' href='http://127.0.0.1/gzip-page'>"
                "</head><body><h1>Gzipped Docs</h1>"
                f"<p>{filler}</p>"
                '<a href="http://[::bad-ipv6]/broken">Malformed Link</a>'
                "</body></html>"
            ).encode("utf-8")
            gz = gzip.compress(html_bytes)
            self._send(200, gz, "text/html; charset=utf-8", {"Content-Encoding": "gzip"})
        elif p == "/waf-200":
            self._send(200, b"<!doctype html><html><head><title>One moment, please...</title></head><body><p>Loader</p></body></html>")
        elif p == "/octet-zip-page":
            filler = " ".join(["Public archive download portal with transparent release notes."] * 25)
            page = (
                "<!doctype html><html><head>"
                "<title>Archive Portal — Direct Downloads</title>"
                "<meta name='description' content='Direct archive download page.'>"
                "<link rel='canonical' href='http://127.0.0.1/octet-zip-page'>"
                "</head><body><h1>Archive Portal</h1>"
                f"<p>{filler}</p>"
                '<a href="/mislabeled.zip">Download Bundle</a>'
                "</body></html>"
            )
            self._send(200, page.encode("utf-8"))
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
        elif p == "/long-docs-quoting-404":
            filler = " ".join(["Detailed engineering guide explaining how crawlers inspect status codes and headers."] * 35)
            page = (
                "<!doctype html><html><head>"
                "<title>Launch Audit Docs — How Soft Errors Work</title>"
                "<meta name='description' content='Technical guide explaining how to audit error pages cleanly.'>"
                "<link rel='canonical' href='http://127.0.0.1/long-docs-quoting-404'>"
                "</head><body>"
                "<h1>How Our Auditor Inspects Error Templates</h1>"
                f"<p>{filler}</p>"
                "<p>For example, a broken route may render 'Page Not Found' or 'Lorem ipsum' while returning HTTP 200.</p>"
                "</body></html>"
            )
            self._send(200, page.encode())
        elif p == "/long-real-soft404":
            filler = " ".join(["Navigation links sidebar catalog footer items help docs support contact."] * 40)
            page = (
                "<!doctype html><html><head>"
                "<title>404 - Page Not Found</title>"
                "</head><body>"
                "<h1>Page Not Found</h1>"
                f"<p>{filler}</p>"
                "</body></html>"
            )
            self._send(200, page.encode())
        elif p == "/echo-host":
            host_hdr = self.headers.get("Host", "")
            self._send(200, f"HOST={host_hdr}".encode(), "text/plain")
        elif p == "/sitemap.xml":
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                f"<url><loc>{base}/</loc></url>"
                f"<url><loc>{base}/long-docs-quoting-404</loc></url>"
                "</urlset>"
            )
            self._send(200, xml.encode(), "application/xml; charset=utf-8")
        elif p == "/sitemap-bad.xml":
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                f"<url><loc>{base}/</loc></url>"
                f"<url><loc>{base}/ghost-spa</loc></url>"
                "</urlset>"
            )
            self._send(200, xml.encode(), "application/xml; charset=utf-8")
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
                json.dumps([
                    {"name": "Clean", "url": self.base + "/", "category": "Open-Source Frameworks"},
                    {"name": "Ghost", "url": self.base + "/ghost-spa", "category": "Indie & Creator Tools"},
                ]),
                encoding="utf-8",
            )
            bm = run_benchmark(targets_p, tdp / "bm", tdp / "site")
            self.assertEqual(bm["count"], 2)
            self.assertEqual(bm["summary"]["ghost_leak_sites"], 1)
            self.assertEqual(len(bm["categories"]), 2)
            self.assertTrue((tdp / "bm" / "daily_digest.md").exists())
            self.assertIn("Active Ghost-200 P0 Alerts", (tdp / "bm" / "daily_digest.md").read_text(encoding="utf-8"))
            self.assertTrue((tdp / "site" / "index.html").exists())
            self.assertIn("real200 Live Truth Index", (tdp / "site" / "index.html").read_text(encoding="utf-8"))

    def test_long_editorial_page_quoting_soft404_does_not_false_alarm(self):
        rep_docs = audit_url(self.base + "/long-docs-quoting-404")
        codes_docs = {f["code"] for f in rep_docs["findings"]}
        self.assertGreaterEqual(rep_docs["word_count"], 300)
        self.assertNotIn("SOFT_404_AS_200", codes_docs)
        self.assertEqual(rep_docs["p0"], 0)

        rep_bad = audit_url(self.base + "/long-real-soft404")
        codes_bad = {f["code"] for f in rep_bad["findings"]}
        self.assertGreaterEqual(rep_bad["word_count"], 300)
        self.assertIn("SOFT_404_AS_200", codes_bad)

    def test_public_only_blocks_direct_and_302_redirect_ssrf(self):
        rep_direct = audit_url(self.base + "/", public_only=True)
        self.assertIn("REDIRECT_SSRF_BLOCKED", {f["code"] for f in rep_direct["findings"]})

        # Simulate hop 1 on a public domain redirecting (302) to cloud metadata 169.254.169.254
        hop1_res = {
            "ok": False,
            "status": 302,
            "final_url": "https://public.example/",
            "headers": {"location": "http://169.254.169.254/latest/meta-data/"},
            "body": b"",
            "elapsed_ms": 15,
            "error": "",
            "ssrf_blocked": False,
        }
        with mock.patch("real200.checker.resolve_and_validate_public_url") as m_val, mock.patch(
            "real200.checker._http_fetch_once", return_value=hop1_res
        ) as m_once:
            m_val.side_effect = [
                (True, "https://public.example/", "93.184.216.34"),
                (False, "", "Blocked non-public IP address (169.254.169.254)"),
            ]
            chain, loop, ssrf_err = _trace_redirects("https://public.example/", public_only=True)
            self.assertFalse(loop)
            self.assertIsNotNone(ssrf_err)
            self.assertIn("169.254.169.254", ssrf_err)
            self.assertEqual(len(chain), 2)
            self.assertTrue(chain[1]["ssrf_blocked"])
            # Crucially, _http_fetch_once was ONLY called once (never connected to 169.254.169.254!)
            self.assertEqual(m_once.call_count, 1)

        dl_res = _probe_download("http://169.254.169.254/secret.zip", 5.0, "test", False, public_only=True)
        self.assertTrue(dl_res.get("ssrf_blocked"))

    def test_pinned_ip_connection_preserves_host_header(self):
        conn = _PinnedHTTPConnection("pinned.example", port=self.port, timeout=5.0, pinned_ip="127.0.0.1")
        try:
            conn.request("GET", "/echo-host")
            resp = conn.getresponse()
            body = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertTrue(body.startswith("HOST=pinned.example"))
        finally:
            conn.close()

    def test_sitemap_sampling_and_cli_mode(self):
        sm_ok = audit_sitemap(self.base + "/", sample=5)
        self.assertEqual(sm_ok["mode"], "sitemap")
        self.assertEqual(sm_ok["sitemap_status"], 200)
        self.assertEqual(sm_ok["pages_audited"], 2)
        self.assertEqual(sm_ok["p0"], 0)
        self.assertEqual(sm_ok["grade"], "A+")

        rc_ok = cli_main(["check", self.base + "/", "--sitemap", "--sample", "5", "--fail-under", "90"])
        self.assertEqual(rc_ok, 0)

        rc_bad = cli_main(["check", self.base + "/sitemap-bad.xml", "--sitemap", "--sample", "5"])
        self.assertEqual(rc_bad, 1)

    def test_mcp_server_initialize_list_and_call(self):
        r_init = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(r_init["result"]["serverInfo"]["name"], "real200")
        self.assertIsNone(handle_rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        r_list = handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        names = {t["name"] for t in r_list["result"]["tools"]}
        self.assertEqual(names, {"real200_audit_url", "real200_audit_sitemap", "real200_check_batch"})

        r_call = handle_rpc({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "real200_audit_url", "arguments": {"url": self.base + "/", "public_only": False, "include_svg": True}},
        })
        self.assertFalse(r_call["result"]["isError"])
        data = json.loads(r_call["result"]["content"][0]["text"])
        self.assertEqual(data["grade"], "A+")
        self.assertIn("<svg", data["card_svg"])

        r_batch = handle_rpc({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "real200_check_batch", "arguments": {"urls": [self.base + "/", self.base + "/ghost-spa"], "public_only": False}},
        })
        bdata = json.loads(r_batch["result"]["content"][0]["text"])
        self.assertEqual(bdata["count"], 2)
        self.assertFalse(bdata["passed"])
        self.assertGreaterEqual(bdata["total_p0"], 1)

    def test_v054_gzip_malformed_href_waf200_and_zip_magic_bytes(self):
        rep_gz = audit_url(self.base + "/gzip-page")
        self.assertEqual(rep_gz["http_status"], 200)
        self.assertEqual(rep_gz["title"], "Gzipped Docs Page — Clean Test")
        self.assertGreater(rep_gz["word_count"], 120)
        self.assertEqual(rep_gz["p0"], 0)

        rep_waf = audit_url(self.base + "/waf-200")
        waf_codes = {f["code"] for f in rep_waf["findings"]}
        self.assertIn("WAF_CHALLENGE_AS_200", waf_codes)
        self.assertGreaterEqual(rep_waf["p0"], 1)

        rep_magic = audit_url(self.base + "/octet-zip-page")
        magic_codes = {f["code"] for f in rep_magic["findings"]}
        self.assertIn("HTML_DISGUISED_AS_DOWNLOAD", magic_codes)
        self.assertTrue(rep_magic["downloads"][0]["magic_mismatch"])


if __name__ == "__main__":
    unittest.main()
