"""Core zero-dependency Beyond-HTTP-200 auditing engine."""
from __future__ import annotations

import concurrent.futures
import datetime as _dt
import gzip
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass, field, asdict
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional, Tuple

from . import __version__

DEFAULT_UA = (
    "Mozilla/5.0 (compatible; real200/0.5; +https://github.com/grantleyzyf-spec/real200)"
)

AI_CRAWLERS = [
    "Googlebot",
    "Bingbot",
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "PerplexityBot",
    "ClaudeBot",
]

DOWNLOAD_EXTS = (
    ".zip", ".pdf", ".tar.gz", ".tgz", ".gz", ".dmg", ".exe", ".pkg",
    ".msi", ".deb", ".rpm", ".csv", ".epub", ".mp3", ".mp4", ".wav", ".xlsx", ".docx",
)

SOFT_404_PATTERNS = [
    re.compile(r"\b404\b.{0,30}\b(not found|missing|oops)\b", re.I),
    re.compile(r"\bpage\s+not\s+found\b", re.I),
    re.compile(r"\bapplication\s+error\b", re.I),
    re.compile(r"\bthis\s+page\s+could\s+not\s+be\s+found\b", re.I),
    re.compile(r"\bunder\s+construction\b", re.I),
    re.compile(r"\blorem\s+ipsum\b", re.I),
]

WAF_200_TITLE_PATTERNS = [
    re.compile(r"one\s+moment,\s+please", re.I),
    re.compile(r"just\s+a\s+moment", re.I),
    re.compile(r"attention\s+required!\s*\|\s*cloudflare", re.I),
    re.compile(r"checking\s+your\s+browser", re.I),
]

HTML_MAGIC_PREFIXES = (b"<!doctype", b"<html", b"<head", b"<body", b"<script", b"<?xml")


def _safe_urljoin(base: str, href: str) -> Optional[str]:
    try:
        joined = urllib.parse.urljoin(base, href)
        urllib.parse.urlparse(joined)
        return joined
    except ValueError:
        return None


def _maybe_decompress(body: bytes, headers: Dict[str, str]) -> bytes:
    if not body:
        return body
    ce = headers.get("content-encoding", "").lower()
    if "gzip" in ce:
        try:
            return gzip.decompress(body)
        except Exception:
            return body
    if "deflate" in ce:
        try:
            return zlib.decompress(body)
        except Exception:
            try:
                return zlib.decompress(body, -zlib.MAX_WBITS)
            except Exception:
                return body
    return body

TRAP_PARAMS = {"lang", "utm_source", "utm_medium", "utm_campaign", "ref", "sessionid", "phpsessid"}


@dataclass
class Finding:
    severity: str  # P0, P1, P2
    category: str  # content, downloads, redirects, seo_schema, ai_ready, interactive
    code: str
    message: str
    evidence: str = ""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _PageParser(HTMLParser):
    """Lightweight stdlib HTML analyzer capturing structure, links, scripts, and CTAs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.in_h1 = False
        self.in_script = False
        self.in_style = False
        self.script_is_ld = False
        self.title_parts: List[str] = []
        self.h1s: List[str] = []
        self._cur_h1: List[str] = []
        self.meta_desc: str = ""
        self.meta_robots: str = ""
        self.canonical: str = ""
        self.json_ld_raw: List[str] = []
        self._cur_ld: List[str] = []
        self.visible_chunks: List[str] = []
        self.links: List[Dict[str, Any]] = []
        self.buttons: List[Dict[str, Any]] = []
        self.forms: List[Dict[str, Any]] = []
        self._cur_a: Optional[Dict[str, Any]] = None
        self._cur_btn: Optional[Dict[str, Any]] = None

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        ad = {k.lower(): (v or "") for k, v in attrs}

        if t == "title":
            self.in_title = True
        elif t == "h1":
            self.in_h1 = True
            self._cur_h1 = []
        elif t == "style":
            self.in_style = True
        elif t == "script":
            self.in_script = True
            stype = ad.get("type", "").lower()
            if "ld+json" in stype:
                self.script_is_ld = True
                self._cur_ld = []
        elif t == "meta":
            name = ad.get("name", "").lower()
            if name == "description" and not self.meta_desc:
                self.meta_desc = ad.get("content", "").strip()
            elif name == "robots":
                self.meta_robots = ad.get("content", "").strip()
        elif t == "link":
            rel = ad.get("rel", "").lower().split()
            if "canonical" in rel and not self.canonical:
                self.canonical = ad.get("href", "").strip()
        elif t == "a":
            self._cur_a = {
                "href": ad.get("href", "").strip(),
                "rel": ad.get("rel", "").lower(),
                "download": "download" in ad,
                "onclick": ad.get("onclick", "").strip(),
                "text": "",
            }
        elif t == "button":
            self._cur_btn = {
                "type": ad.get("type", "").lower(),
                "disabled": "disabled" in ad,
                "onclick": ad.get("onclick", None),
                "id": ad.get("id", ""),
                "text": "",
            }
        elif t == "form":
            self.forms.append(
                {
                    "action": ad.get("action", "").strip(),
                    "method": ad.get("method", "get").lower(),
                    "id": ad.get("id", ""),
                    "onsubmit": ad.get("onsubmit", "").strip(),
                }
            )

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        elif t == "h1":
            self.in_h1 = False
            txt = " ".join("".join(self._cur_h1).split())
            if txt:
                self.h1s.append(txt)
        elif t == "style":
            self.in_style = False
        elif t == "script":
            if self.script_is_ld:
                raw = "".join(self._cur_ld).strip()
                if raw:
                    self.json_ld_raw.append(raw)
                self.script_is_ld = False
            self.in_script = False
        elif t == "a" and self._cur_a is not None:
            self._cur_a["text"] = " ".join(self._cur_a["text"].split())
            self.links.append(self._cur_a)
            self._cur_a = None
        elif t == "button" and self._cur_btn is not None:
            self._cur_btn["text"] = " ".join(self._cur_btn["text"].split())
            self.buttons.append(self._cur_btn)
            self._cur_btn = None

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.in_h1:
            self._cur_h1.append(data)
        if self.script_is_ld:
            self._cur_ld.append(data)
        if self._cur_a is not None:
            self._cur_a["text"] += data
        if self._cur_btn is not None:
            self._cur_btn["text"] += data
        if not self.in_script and not self.in_style:
            stripped = data.strip()
            if stripped:
                self.visible_chunks.append(stripped)


def _ssl_context(insecure: bool = False) -> ssl.SSLContext:
    if insecure:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return ssl.create_default_context()


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """HTTPConnection pinned to a pre-validated IP to prevent DNS rebinding TOCTOU."""

    def __init__(self, host, port=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, pinned_ip=None):
        super().__init__(host, port=port, timeout=timeout, source_address=source_address)
        self._pinned_ip = pinned_ip

    def connect(self):
        target = self.host if self._tunnel_host else (self._pinned_ip or self.host)
        self.sock = self._create_connection((target, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection pinned to a pre-validated IP while preserving original Host & TLS SNI."""

    def __init__(self, host, port=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, context=None, pinned_ip=None):
        super().__init__(host, port=port, timeout=timeout, source_address=source_address, context=context)
        self._pinned_ip = pinned_ip

    def connect(self):
        target = self.host if self._tunnel_host else (self._pinned_ip or self.host)
        raw_sock = self._create_connection((target, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self.sock = raw_sock
            self._tunnel()
            server_hostname = self._tunnel_host
        else:
            server_hostname = self.host
        self.sock = self._context.wrap_socket(raw_sock, server_hostname=server_hostname)


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, pinned_ip: str):
        super().__init__()
        self._pinned_ip = pinned_ip

    def http_open(self, req):
        return self.do_open(lambda host, **kw: _PinnedHTTPConnection(host, pinned_ip=self._pinned_ip, **kw), req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, pinned_ip: str, context: ssl.SSLContext):
        super().__init__(context=context)
        self._pinned_ip = pinned_ip

    def https_open(self, req):
        return self.do_open(
            lambda host, **kw: _PinnedHTTPSConnection(host, context=self._context, pinned_ip=self._pinned_ip, **kw),
            req,
        )


def _http_fetch_once(
    url: str,
    method: str = "GET",
    timeout: float = 12.0,
    ua: str = DEFAULT_UA,
    follow_redirects: bool = True,
    extra_headers: Optional[Dict[str, str]] = None,
    max_bytes: int = 1_500_000,
    insecure: bool = False,
    pinned_ip: Optional[str] = None,
) -> Dict[str, Any]:
    headers = {"User-Agent": ua, "Accept": "*/*"}
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers, method=method)
    ctx = _ssl_context(insecure)
    handlers: List[Any] = []
    if pinned_ip:
        handlers.append(_PinnedHTTPHandler(pinned_ip))
        handlers.append(_PinnedHTTPSHandler(pinned_ip, context=ctx))
    else:
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    if not follow_redirects:
        handlers.append(_NoRedirectHandler())
    opener = urllib.request.build_opener(*handlers)
    t0 = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            final_url = resp.geturl()
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            raw_body = b"" if method == "HEAD" else resp.read(max_bytes)
            body = _maybe_decompress(raw_body, resp_headers) if method != "HEAD" else b""
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            return {
                "ok": True,
                "status": int(status),
                "final_url": final_url,
                "headers": resp_headers,
                "body": body,
                "elapsed_ms": elapsed_ms,
                "error": "",
                "ssrf_blocked": False,
            }
    except urllib.error.HTTPError as e:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        resp_headers = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        body = b""
        try:
            raw_err = e.read(65536) if method != "HEAD" else b""
            body = _maybe_decompress(raw_err, resp_headers) if raw_err else b""
        except Exception:
            pass
        return {
            "ok": False,
            "status": int(e.code),
            "final_url": url,
            "headers": resp_headers,
            "body": body,
            "elapsed_ms": elapsed_ms,
            "error": str(e),
            "ssrf_blocked": False,
        }
    except Exception as e:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": False,
            "status": 0,
            "final_url": url,
            "headers": {},
            "body": b"",
            "elapsed_ms": elapsed_ms,
            "error": str(e),
            "ssrf_blocked": False,
        }


def _http_fetch(
    url: str,
    method: str = "GET",
    timeout: float = 12.0,
    ua: str = DEFAULT_UA,
    follow_redirects: bool = True,
    extra_headers: Optional[Dict[str, str]] = None,
    max_bytes: int = 1_500_000,
    insecure: bool = False,
    public_only: bool = False,
    max_redirects: int = 4,
) -> Dict[str, Any]:
    if not public_only:
        return _http_fetch_once(
            url,
            method=method,
            timeout=timeout,
            ua=ua,
            follow_redirects=follow_redirects,
            extra_headers=extra_headers,
            max_bytes=max_bytes,
            insecure=insecure,
        )

    cur = url
    seen = set()
    hops = max_redirects if follow_redirects else 0
    for _ in range(hops + 1):
        if cur in seen:
            return {
                "ok": False,
                "status": 0,
                "final_url": cur,
                "headers": {},
                "body": b"",
                "elapsed_ms": 0,
                "error": "Redirect loop during safe fetch",
                "ssrf_blocked": False,
            }
        seen.add(cur)
        ok_pub, norm_url, ip_or_err = resolve_and_validate_public_url(cur)
        if not ok_pub:
            return {
                "ok": False,
                "status": 0,
                "final_url": cur,
                "headers": {},
                "body": b"",
                "elapsed_ms": 0,
                "error": f"SSRF_BLOCKED: {ip_or_err}",
                "ssrf_blocked": True,
            }
        res = _http_fetch_once(
            norm_url,
            method=method,
            timeout=timeout,
            ua=ua,
            follow_redirects=False,
            extra_headers=extra_headers,
            max_bytes=max_bytes,
            insecure=insecure,
            pinned_ip=ip_or_err,
        )
        loc = res["headers"].get("location", "")
        if follow_redirects and res["status"] in (301, 302, 303, 307, 308) and loc:
            cur = urllib.parse.urljoin(norm_url, loc)
            continue
        return res
    return {
        "ok": False,
        "status": 0,
        "final_url": cur,
        "headers": {},
        "body": b"",
        "elapsed_ms": 0,
        "error": "Too many redirects",
        "ssrf_blocked": False,
    }


def _trace_redirects(
    url: str,
    timeout: float = 10.0,
    ua: str = DEFAULT_UA,
    max_hops: int = 8,
    insecure: bool = False,
    public_only: bool = False,
) -> Tuple[List[Dict[str, Any]], bool, Optional[str]]:
    chain: List[Dict[str, Any]] = []
    seen = set()
    cur = url
    loop = False
    ssrf_err: Optional[str] = None
    for _ in range(max_hops):
        if cur in seen:
            loop = True
            break
        seen.add(cur)
        res = _http_fetch(
            cur,
            method="GET",
            timeout=timeout,
            ua=ua,
            follow_redirects=False,
            max_bytes=1_500_000,
            insecure=insecure,
            public_only=public_only,
        )
        loc = res["headers"].get("location", "")
        hop = {
            "url": cur,
            "status": res["status"],
            "location": loc,
            "elapsed_ms": res["elapsed_ms"],
            "headers": res["headers"],
            "body": res["body"] if res["status"] not in (301, 302, 303, 307, 308) else b"",
            "error": res["error"],
            "ssrf_blocked": bool(res.get("ssrf_blocked")),
        }
        chain.append(hop)
        if res.get("ssrf_blocked"):
            ssrf_err = res["error"]
            break
        if res["status"] in (301, 302, 303, 307, 308) and loc:
            cur = urllib.parse.urljoin(cur, loc)
        else:
            break
    return chain, loop, ssrf_err


def _parse_robots_for_bots(robots_text: str, bots: List[str]) -> Dict[str, str]:
    """Minimal RFC 9309 robots.txt evaluator for root path '/'."""
    groups: List[Tuple[List[str], List[Tuple[str, str]]]] = []
    cur_agents: List[str] = []
    cur_rules: List[Tuple[str, str]] = []
    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = [p.strip() for p in line.split(":", 1)]
        kl = k.lower()
        if kl == "user-agent":
            if cur_rules:
                groups.append((cur_agents, cur_rules))
                cur_agents = []
                cur_rules = []
            cur_agents.append(v.lower())
        elif kl in ("allow", "disallow"):
            cur_rules.append((kl, v))
    if cur_agents or cur_rules:
        groups.append((cur_agents, cur_rules))

    results: Dict[str, str] = {}
    for bot in bots:
        bl = bot.lower()
        specific_rules: List[Tuple[str, str]] = []
        wild_rules: List[Tuple[str, str]] = []
        for agents, rules in groups:
            if bl in agents:
                specific_rules.extend(rules)
            elif "*" in agents:
                wild_rules.extend(rules)
        active = specific_rules if specific_rules else wild_rules
        verdict = "allowed"
        best_len = -1
        for action, path in active:
            if not path:
                continue
            if path == "/" or "/".startswith(path):
                if len(path) > best_len or (len(path) == best_len and action == "allow"):
                    best_len = len(path)
                    verdict = "blocked" if action == "disallow" else "allowed"
        results[bot] = verdict
    return results


_CONTAINER_KEYS = {
    "FAQPage": "mainEntity",
    "BreadcrumbList": "itemListElement",
    "ItemList": "itemListElement",
}


def resolve_and_validate_public_url(url: str) -> Tuple[bool, str, str]:
    """Validate URL targets a public http/https host and return (ok, normalized_url, pinned_ip_or_err)."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        return False, "", "URL is empty or too long"
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    p = urllib.parse.urlparse(raw)
    if p.scheme.lower() not in ("http", "https"):
        return False, "", "Only http and https schemes are allowed"
    if p.username or p.password:
        return False, "", "Credentials in URL are not allowed"
    host = (p.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal")):
        return False, "", "Private or local hostnames are blocked"
    if p.port not in (None, 80, 443):
        return False, "", "Only standard ports 80 and 443 are allowed"
    try:
        infos = socket.getaddrinfo(host, p.port or (443 if p.scheme.lower() == "https" else 80), type=socket.SOCK_STREAM)
    except Exception as e:
        return False, "", f"DNS resolution failed: {e}"
    if not infos:
        return False, "", "Host resolved to no IP addresses"
    first_safe_ip = ""
    for info in infos:
        ip_str = info[4][0].split("%", 1)[0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            return False, "", f"Invalid resolved IP: {ip_str}"
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False, "", f"Blocked non-public IP address ({ip_str})"
        if not first_safe_ip:
            first_safe_ip = ip_str
    return True, raw, first_safe_ip


def validate_public_url(url: str) -> Tuple[bool, str]:
    """Validate that a URL targets a public http/https host (SSRF protection for hosted web runners)."""
    ok, norm_url, ip_or_err = resolve_and_validate_public_url(url)
    return (True, norm_url) if ok else (False, ip_or_err)


def _audit_json_ld(raw_blocks: List[str]) -> Tuple[int, List[Finding]]:
    findings: List[Finding] = []
    valid_nodes = 0
    empty_nodes = 0
    for idx, raw in enumerate(raw_blocks, 1):
        try:
            parsed = json.loads(raw)
        except Exception as e:
            findings.append(
                Finding("P1", "seo_schema", "INVALID_JSON_LD", f"JSON-LD block #{idx} failed to parse", str(e)[:120])
            )
            continue
        nodes: List[Dict[str, Any]] = []
        if isinstance(parsed, list):
            nodes = [n for n in parsed if isinstance(n, dict)]
        elif isinstance(parsed, dict):
            if "@graph" in parsed and isinstance(parsed["@graph"], list):
                nodes = [n for n in parsed["@graph"] if isinstance(n, dict)]
            else:
                nodes = [parsed]
        for n in nodes:
            valid_nodes += 1
            ntype = n.get("@type")
            non_meta = {k: v for k, v in n.items() if not k.startswith("@")}
            populated = {
                k: v
                for k, v in non_meta.items()
                if v not in ("", None, [], {})
            }
            empty_keys = [k for k, v in non_meta.items() if v in ("", None, [], {})]
            container_key = _CONTAINER_KEYS.get(ntype) if isinstance(ntype, str) else None
            if container_key:
                items = n.get(container_key)
                if not isinstance(items, list) or len(items) == 0:
                    empty_nodes += 1
            elif not ntype or len(populated) < 2:
                empty_nodes += 1
            elif len(empty_keys) >= 3:
                empty_nodes += 1
    if empty_nodes > 0:
        findings.append(
            Finding(
                "P1",
                "seo_schema",
                "EMPTY_SHELL_SCHEMA",
                f"{empty_nodes} JSON-LD schema node(s) look like empty shells (hurts AI citation rates)",
                f"valid_nodes={valid_nodes}, empty_nodes={empty_nodes}",
            )
        )
    return valid_nodes, findings


def _probe_download(url: str, timeout: float, ua: str, insecure: bool, public_only: bool = False) -> Dict[str, Any]:
    res = _http_fetch(url, method="HEAD", timeout=timeout, ua=ua, follow_redirects=True, insecure=insecure, public_only=public_only)
    if res.get("ssrf_blocked"):
        return {
            "url": url,
            "status": 0,
            "bytes": 0,
            "content_type": "",
            "error": res["error"],
            "ssrf_blocked": True,
        }
    cl = res["headers"].get("content-length", "")
    ct = res["headers"].get("content-type", "").lower()
    size = int(cl) if cl.isdigit() else -1
    head_bytes = b""
    path_low = urllib.parse.urlparse(url).path.lower()
    needs_magic_peek = (
        res["status"] == 200
        and size > 0
        and "text/html" not in ct
        and path_low.endswith((".zip", ".pdf"))
    )
    if res["status"] in (405, 403, 501) or size < 0 or needs_magic_peek:
        range_hdr = "bytes=0-63" if (needs_magic_peek and size > 0 and res["status"] == 200) else "bytes=0-1023"
        rget = _http_fetch(
            url,
            method="GET",
            timeout=timeout,
            ua=ua,
            follow_redirects=True,
            extra_headers={"Range": range_hdr},
            max_bytes=2048,
            insecure=insecure,
            public_only=public_only,
        )
        if rget.get("ssrf_blocked"):
            return {
                "url": url,
                "status": 0,
                "bytes": 0,
                "content_type": "",
                "head_bytes_hex": "",
                "magic_mismatch": False,
                "error": rget["error"],
                "ssrf_blocked": True,
            }
        head_bytes = (rget.get("body") or b"")[:64]
        if not needs_magic_peek or rget["status"] in (200, 206):
            if not needs_magic_peek:
                res = rget
                ct = rget["headers"].get("content-type", "").lower()
            cr = rget["headers"].get("content-range", "")
            if "/" in cr and cr.split("/")[-1].isdigit():
                size = int(cr.split("/")[-1])
            elif size < 0:
                cl2 = rget["headers"].get("content-length", "")
                size = int(cl2) if cl2.isdigit() else len(rget["body"])

    magic_mismatch = False
    if head_bytes and "text/html" not in ct:
        stripped = head_bytes.lstrip().lower()
        looks_like_html = any(stripped.startswith(p) for p in HTML_MAGIC_PREFIXES)
        if path_low.endswith(".zip") and looks_like_html and not head_bytes.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
            magic_mismatch = True
        elif path_low.endswith(".pdf") and looks_like_html and not head_bytes.startswith(b"%PDF-"):
            magic_mismatch = True

    return {
        "url": url,
        "status": res["status"],
        "bytes": size,
        "content_type": ct,
        "head_bytes_hex": head_bytes[:8].hex(),
        "magic_mismatch": magic_mismatch,
        "error": res["error"],
        "ssrf_blocked": False,
    }


def audit_url(
    url: str,
    timeout: float = 12.0,
    ua: str = DEFAULT_UA,
    check_downloads: bool = True,
    check_en_duplicate: bool = True,
    insecure: bool = False,
    public_only: bool = False,
) -> Dict[str, Any]:
    """Run all 7 Beyond-HTTP-200 truth checks against a live URL."""
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url

    findings: List[Finding] = []
    chain, loop, ssrf_err = _trace_redirects(url, timeout=timeout, ua=ua, insecure=insecure, public_only=public_only)
    final_hop = chain[-1] if chain else {"url": url, "status": 0, "headers": {}, "body": b"", "elapsed_ms": 0, "error": "empty chain"}
    final_url = final_hop["url"]
    status = final_hop["status"]
    ttfb_ms = final_hop["elapsed_ms"]
    body_bytes = final_hop["body"]
    total_bytes = len(body_bytes)
    parsed_final = urllib.parse.urlparse(final_url)
    origin = f"{parsed_final.scheme}://{parsed_final.netloc}"

    # 1. Redirect & transport checks
    if ssrf_err:
        findings.append(Finding("P0", "redirects", "REDIRECT_SSRF_BLOCKED", "Redirect target blocked by SSRF public-only guard", ssrf_err))
    if loop:
        findings.append(Finding("P0", "redirects", "REDIRECT_LOOP", "Infinite redirect loop detected", f"hops={len(chain)}"))
    elif len(chain) > 2:
        findings.append(
            Finding("P1", "redirects", "REDIRECT_CHAIN", f"Multi-hop redirect chain ({len(chain)-1} hops)", " -> ".join(h["url"] for h in chain[:4]))
        )

    if status != 200 and not ssrf_err:
        extra_hint = " (likely WAF JS challenge)" if status == 202 else ""
        findings.append(
            Finding("P0", "content", "NON_200_STATUS", f"Final status is HTTP {status} (expected 200){extra_hint}", final_hop.get("error", ""))
        )

    # Decode HTML
    text_html = body_bytes.decode("utf-8", errors="replace")
    parser = _PageParser()
    try:
        parser.feed(text_html)
    except Exception:
        pass

    visible_text = " ".join(parser.visible_chunks)
    words = re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]", visible_text)
    word_count = len(words)
    title = " ".join("".join(parser.title_parts).split())

    # 2. Content truth (Ghost-200 detection)
    if status == 200:
        is_waf_200 = (
            bool(title)
            and (word_count < 60 or total_bytes < 30_000)
            and any(p.search(title) for p in WAF_200_TITLE_PATTERNS)
        )
        if is_waf_200:
            findings.append(
                Finding(
                    "P0",
                    "content",
                    "WAF_CHALLENGE_AS_200",
                    f"HTTP 200 returned an anti-bot / WAF JS challenge interstitial ({title[:50]})",
                    final_url,
                )
            )
        elif total_bytes < 512 or word_count < 30:
            findings.append(
                Finding(
                    "P0",
                    "content",
                    "GHOST_200_EMPTY_SHELL",
                    f"HTTP 200 returned an empty or JS-only shell ({word_count} visible units, {total_bytes} bytes)",
                    final_url,
                )
            )
        elif word_count < 120:
            findings.append(
                Finding("P1", "content", "THIN_CONTENT_200", f"Very thin visible content ({word_count} units)", final_url)
            )

        # v0.2 anti-false-positive soft-404 check:
        # Short pages (<300 words) scan title + H1 + visible prose; long pages (>=300 words)
        # scan title + H1 only so docs/articles quoting "Page Not Found" or "Lorem ipsum" never false-alarm.
        headings_text = title + " " + " ".join(parser.h1s)
        sample_text = headings_text if word_count >= 300 else (headings_text + " " + visible_text[:2500])
        for pat in SOFT_404_PATTERNS:
            m = pat.search(sample_text)
            if m:
                findings.append(
                    Finding(
                        "P0",
                        "content",
                        "SOFT_404_AS_200",
                        "HTTP 200 page contains soft-404 or placeholder error wording",
                        m.group(0),
                    )
                )
                break

        if ttfb_ms > 1500:
            findings.append(Finding("P1", "content", "SLOW_TTFB", f"Slow response time ({ttfb_ms} ms > 1500 ms)", final_url))
        elif ttfb_ms > 800:
            findings.append(Finding("P2", "content", "MODERATE_TTFB", f"TTFB {ttfb_ms} ms (> 800 ms target)", final_url))

    # 3. Download artifact byte verification (Itch-style Ghost-200 trap)
    download_probes: List[Dict[str, Any]] = []
    if check_downloads and status == 200:
        cand_urls: List[str] = []
        seen_dl = set()
        for a in parser.links:
            href = a["href"]
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            full = _safe_urljoin(final_url, href)
            if not full:
                continue
            path_l = urllib.parse.urlparse(full).path.lower()
            if a["download"] or any(path_l.endswith(ext) for ext in DOWNLOAD_EXTS):
                if full not in seen_dl:
                    seen_dl.add(full)
                    cand_urls.append(full)
        cand_urls = cand_urls[:6]
        if cand_urls:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                download_probes = list(ex.map(lambda u: _probe_download(u, timeout, ua, insecure, public_only=public_only), cand_urls))
            for dp in download_probes:
                if dp.get("ssrf_blocked"):
                    findings.append(
                        Finding("P0", "downloads", "DOWNLOAD_SSRF_BLOCKED", "Download link target blocked by SSRF public-only guard", dp["url"])
                    )
                elif dp["status"] not in (200, 206):
                    findings.append(
                        Finding("P0", "downloads", "BROKEN_DOWNLOAD_LINK", f"Download link returned HTTP {dp['status']}", dp["url"])
                    )
                elif dp["bytes"] == 0:
                    findings.append(
                        Finding("P0", "downloads", "GHOST_0BYTE_DOWNLOAD", "Download link returned 200 OK with 0 bytes", dp["url"])
                    )
                elif dp.get("magic_mismatch"):
                    findings.append(
                        Finding(
                            "P0",
                            "downloads",
                            "HTML_DISGUISED_AS_DOWNLOAD",
                            "Download URL served HTML markup despite binary Content-Type header (magic bytes mismatch)",
                            f"{dp['url']} ({dp['content_type']}, magic={dp.get('head_bytes_hex', '')})",
                        )
                    )
                elif "text/html" in dp["content_type"] and any(urllib.parse.urlparse(dp["url"]).path.lower().endswith(e) for e in (".zip", ".pdf", ".dmg", ".exe", ".tar.gz")):
                    findings.append(
                        Finding(
                            "P0",
                            "downloads",
                            "HTML_DISGUISED_AS_DOWNLOAD",
                            "Download URL returned text/html instead of a binary archive (likely login wall or soft 404)",
                            f"{dp['url']} ({dp['content_type']})",
                        )
                    )

    # 4. Duplicate /en route & ?lang=/UTM crawl-budget trap check
    trap_links = []
    for a in parser.links:
        href = a["href"]
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full = _safe_urljoin(final_url, href)
        if not full:
            continue
        p = urllib.parse.urlparse(full)
        if p.netloc == parsed_final.netloc and p.query:
            qs_keys = set(urllib.parse.parse_qs(p.query).keys())
            hit = qs_keys & TRAP_PARAMS
            if hit and "nofollow" not in a["rel"]:
                trap_links.append(href)
    if len(trap_links) >= 5:
        findings.append(
            Finding(
                "P1",
                "redirects",
                "PARAM_CRAWL_TRAP",
                f"{len(trap_links)} crawlable internal links carry ?lang=/UTM/session query params",
                ", ".join(trap_links[:3]),
            )
        )

    en_dup_status = None
    if check_en_duplicate and status == 200 and parsed_final.path in ("", "/"):
        en_probe = _http_fetch(origin + "/en", method="GET", timeout=min(timeout, 6.0), ua=ua, follow_redirects=False, max_bytes=200_000, insecure=insecure, public_only=public_only)
        en_dup_status = en_probe["status"]
        if en_probe["status"] == 200 and en_probe["body"]:
            en_len = len(en_probe["body"])
            if total_bytes > 0 and abs(en_len - total_bytes) / max(total_bytes, 1) < 0.08:
                findings.append(
                    Finding(
                        "P1",
                        "redirects",
                        "DUPLICATE_EN_ROOT_200",
                        "/en returned HTTP 200 nearly identical to / instead of HTTP 301 canonical redirect",
                        f"/={total_bytes}B vs /en={en_len}B",
                    )
                )

    # 5. SEO & Schema truth
    if status == 200:
        if not title:
            findings.append(Finding("P0", "seo_schema", "MISSING_TITLE", "Missing <title> tag", final_url))
        elif len(title) > 70:
            findings.append(Finding("P2", "seo_schema", "LONG_TITLE", f"<title> is {len(title)} chars (target 50-60)", title[:72]))

        if len(parser.h1s) == 0:
            findings.append(Finding("P1", "seo_schema", "MISSING_H1", "Missing <h1> heading", final_url))
        elif len(parser.h1s) > 1:
            findings.append(Finding("P2", "seo_schema", "MULTIPLE_H1", f"Found {len(parser.h1s)} <h1> tags (expected 1)", parser.h1s[0][:60]))

        if not parser.meta_desc:
            findings.append(Finding("P2", "seo_schema", "MISSING_META_DESC", "Missing meta description", final_url))

        if not parser.canonical:
            findings.append(Finding("P1", "seo_schema", "MISSING_CANONICAL", "Missing <link rel='canonical'> tag", final_url))
        elif "noindex" in parser.meta_robots.lower():
            findings.append(Finding("P1", "seo_schema", "NOINDEX_ON_TARGET", "Page declares meta robots noindex", parser.meta_robots))

        schema_nodes, schema_findings = _audit_json_ld(parser.json_ld_raw)
        findings.extend(schema_findings)
    else:
        schema_nodes = 0

    # 6. AI crawler & llms.txt checks
    robots_res = _http_fetch(origin + "/robots.txt", method="GET", timeout=min(timeout, 6.0), ua=ua, follow_redirects=True, max_bytes=120_000, insecure=insecure, public_only=public_only) if not ssrf_err else {"status": 0, "body": b""}
    bot_access: Dict[str, str] = {b: "allowed" for b in AI_CRAWLERS}
    robots_status = robots_res["status"]
    if robots_status == 200:
        bot_access = _parse_robots_for_bots(robots_res["body"].decode("utf-8", errors="replace"), AI_CRAWLERS)
        blocked_bots = [b for b, v in bot_access.items() if v == "blocked"]
        if "Googlebot" in blocked_bots or "Bingbot" in blocked_bots:
            findings.append(Finding("P0", "ai_ready", "SEARCH_BOT_BLOCKED", f"Core search crawler blocked in robots.txt: {', '.join(blocked_bots)}", origin + "/robots.txt"))
        elif blocked_bots:
            findings.append(Finding("P2", "ai_ready", "AI_BOT_BLOCKED", f"AI crawler(s) blocked in robots.txt: {', '.join(blocked_bots)}", origin + "/robots.txt"))
    elif not ssrf_err:
        findings.append(Finding("P2", "ai_ready", "MISSING_ROBOTS", f"/robots.txt returned HTTP {robots_status}", origin + "/robots.txt"))

    llms_res = _http_fetch(origin + "/llms.txt", method="GET", timeout=min(timeout, 6.0), ua=ua, follow_redirects=True, max_bytes=120_000, insecure=insecure, public_only=public_only) if not ssrf_err else {"status": 0, "body": b""}
    llms_status = llms_res["status"]
    llms_links = 0
    if llms_status == 200:
        llms_txt = llms_res["body"].decode("utf-8", errors="replace")
        llms_links = len(re.findall(r"https?://[^\s\)\"'>]+", llms_txt))
        if llms_links == 0:
            findings.append(Finding("P2", "ai_ready", "EMPTY_LLMS_TXT", "/llms.txt returned 200 OK with 0 URLs", origin + "/llms.txt"))
        elif llms_links > 100:
            findings.append(Finding("P2", "ai_ready", "BLOATED_LLMS_TXT", f"/llms.txt lists {llms_links} URLs (sweet spot 15-30)", origin + "/llms.txt"))

    # 7. Interactive leak signals (dead CTAs / empty handlers)
    dead_ctas = []
    for a in parser.links:
        if a["href"] in ("#", "javascript:void(0)", "javascript:;") and not a["onclick"]:
            txt = a["text"].lower()
            if any(k in txt for k in ("buy", "start", "download", "sign", "upgrade", "checkout", "try", "get")):
                dead_ctas.append(a["text"][:40])
    if dead_ctas:
        findings.append(
            Finding("P1", "interactive", "DEAD_CTA_LINK", f"{len(dead_ctas)} primary CTA link(s) point to # with no handler", ", ".join(dead_ctas[:3]))
        )

    # Scoring rubric
    p0 = sum(1 for f in findings if f.severity == "P0")
    p1 = sum(1 for f in findings if f.severity == "P1")
    p2 = sum(1 for f in findings if f.severity == "P2")
    score = max(0, 100 - p0 * 25 - p1 * 10 - p2 * 4)
    if p0 > 0:
        score = min(score, 64)

    if score >= 95:
        grade = "A+"
    elif score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 65:
        grade = "C"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"

    ghost_200_leaks = sum(1 for f in findings if f.severity == "P0" and status == 200)

    return {
        "tool": "real200",
        "version": __version__,
        "checked_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "input_url": url,
        "final_url": final_url,
        "host": parsed_final.netloc,
        "http_status": status,
        "ttfb_ms": ttfb_ms,
        "bytes": total_bytes,
        "word_count": word_count,
        "redirect_hops": max(0, len(chain) - 1),
        "title": title,
        "h1_count": len(parser.h1s),
        "canonical": parser.canonical,
        "schema_nodes": schema_nodes,
        "robots_status": robots_status,
        "bot_access": bot_access,
        "llms_status": llms_status,
        "llms_links": llms_links,
        "en_dup_status": en_dup_status,
        "param_trap_links": len(trap_links),
        "downloads_checked": len(download_probes),
        "downloads": download_probes,
        "score": score,
        "grade": grade,
        "p0": p0,
        "p1": p1,
        "p2": p2,
        "ghost_200_leaks": ghost_200_leaks,
        "findings": [asdict(f) for f in findings],
    }


def _extract_sitemap_locs(xml_bytes: bytes) -> Tuple[List[str], List[str]]:
    """Parse XML sitemap returning (page_urls, child_sitemap_urls) with stdlib ElementTree."""
    pages: List[str] = []
    children: List[str] = []
    try:
        root = ET.fromstring(xml_bytes)
    except Exception:
        return pages, children

    tag_low = root.tag.lower()
    if tag_low.endswith("sitemapindex"):
        for sm in root.iter():
            if sm.tag.lower().endswith("loc") and sm.text and sm.text.strip():
                children.append(sm.text.strip())
    elif tag_low.endswith("urlset"):
        for loc in root.iter():
            if loc.tag.lower().endswith("loc") and loc.text and loc.text.strip():
                pages.append(loc.text.strip())
    return pages, children


def audit_sitemap(
    url: str,
    sample: int = 10,
    timeout: float = 12.0,
    ua: str = DEFAULT_UA,
    check_downloads: bool = True,
    insecure: bool = False,
    public_only: bool = False,
) -> Dict[str, Any]:
    """Fetch a site's sitemap.xml (or explicit sitemap URL) and audit up to N sampled URLs."""
    raw = (url or "").strip()
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    p = urllib.parse.urlparse(raw)
    origin = f"{p.scheme}://{p.netloc}"
    sitemap_url = raw if p.path.lower().endswith(".xml") else (origin + "/sitemap.xml")
    limit = max(1, min(int(sample or 10), 50))

    sm_res = _http_fetch(
        sitemap_url,
        method="GET",
        timeout=min(timeout, 10.0),
        ua=ua,
        follow_redirects=True,
        max_bytes=1_500_000,
        insecure=insecure,
        public_only=public_only,
    )

    urls: List[str] = []
    if sm_res["status"] == 200 and sm_res["body"]:
        pages, child_sitemaps = _extract_sitemap_locs(sm_res["body"])
        urls.extend(pages)
        if not urls and child_sitemaps:
            for child_sm in child_sitemaps[:3]:
                cres = _http_fetch(
                    child_sm,
                    method="GET",
                    timeout=min(timeout, 8.0),
                    ua=ua,
                    follow_redirects=True,
                    max_bytes=1_500_000,
                    insecure=insecure,
                    public_only=public_only,
                )
                if cres["status"] == 200 and cres["body"]:
                    cpages, _ = _extract_sitemap_locs(cres["body"])
                    urls.extend(cpages)
                if len(urls) >= limit * 2:
                    break

    # Deduplicate while preserving order; always keep root homepage first if not an explicit .xml
    dedup: List[str] = []
    seen = set()
    if not p.path.lower().endswith(".xml"):
        root_u = raw if p.path else origin + "/"
        dedup.append(root_u)
        seen.add(root_u)
    for u in urls:
        if u not in seen and re.match(r"^https?://", u, re.I):
            seen.add(u)
            dedup.append(u)

    # Evenly sample across sitemap when total > limit so deep pages are covered alongside top pages
    if len(dedup) > limit:
        picked = [dedup[0]]
        rest = dedup[1:]
        need = limit - 1
        step = len(rest) / float(need)
        for i in range(need):
            picked.append(rest[min(int(i * step), len(rest) - 1)])
        targets = picked
    else:
        targets = dedup[:limit]

    if not targets:
        targets = [origin + "/"]

    def _run_one(target_u: str) -> Dict[str, Any]:
        is_root = urllib.parse.urlparse(target_u).path in ("", "/")
        return audit_url(
            target_u,
            timeout=timeout,
            ua=ua,
            check_downloads=check_downloads,
            check_en_duplicate=is_root,
            insecure=insecure,
            public_only=public_only,
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(targets))) as ex:
        reports = list(ex.map(_run_one, targets))

    scores = [int(r.get("score", 0)) for r in reports]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
    min_score = min(scores) if scores else 0
    total_p0 = sum(int(r.get("p0", 0)) for r in reports)
    total_leaks = sum(int(r.get("ghost_200_leaks", 0)) for r in reports)
    if total_p0 > 0:
        overall_score = min(int(round(avg_score)), 64)
    else:
        overall_score = int(round(avg_score))
    if overall_score >= 95:
        grade = "A+"
    elif overall_score >= 90:
        grade = "A"
    elif overall_score >= 80:
        grade = "B"
    elif overall_score >= 65:
        grade = "C"
    elif overall_score >= 50:
        grade = "D"
    else:
        grade = "F"

    return {
        "tool": "real200",
        "version": __version__,
        "mode": "sitemap",
        "checked_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sitemap_url": sitemap_url,
        "sitemap_status": sm_res["status"],
        "sitemap_total_urls": len(dedup),
        "pages_audited": len(reports),
        "score": overall_score,
        "avg_score": avg_score,
        "min_score": min_score,
        "grade": grade,
        "p0": total_p0,
        "ghost_200_leaks": total_leaks,
        "pages": reports,
    }
