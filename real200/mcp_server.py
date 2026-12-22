"""Zero-dependency stdio JSON-RPC 2.0 MCP server for Claude Code, Codex, and Cursor."""
from __future__ import annotations

import concurrent.futures
import json
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .card_svg import render_badge_svg, render_receipt_card_svg
from .checker import audit_sitemap, audit_url

PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "real200_audit_url",
        "description": (
            "Audit a live URL beyond HTTP 200: catches empty JS shells, soft-404 pages, "
            "0-byte or HTML-walled downloads, duplicate /en routes, ?lang= crawl traps, "
            "empty JSON-LD schemas, dead # CTAs, and blocked search/AI crawlers."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Target HTTP/HTTPS URL or domain to audit"},
                "public_only": {
                    "type": "boolean",
                    "default": True,
                    "description": "Enforce per-hop SSRF & pinned-IP public-only guard (set false for localhost dev)",
                },
                "include_svg": {
                    "type": "boolean",
                    "default": False,
                    "description": "Include rendered 1200x630 card_svg and badge_svg in the response",
                },
                "timeout": {"type": "number", "default": 12.0, "description": "Per-request timeout in seconds"},
            },
        },
    },
    {
        "name": "real200_audit_sitemap",
        "description": (
            "Fetch a site's /sitemap.xml (or explicit XML sitemap URL) and audit up to N sampled pages "
            "to catch broken inner/docs pages hiding behind a healthy homepage."
        ),
        "inputSchema": {
            "type": "object",
            "required": ["url"],
            "properties": {
                "url": {"type": "string", "description": "Site root URL or explicit sitemap.xml URL"},
                "sample": {"type": "integer", "default": 10, "description": "Number of URLs to sample (1-50)"},
                "public_only": {"type": "boolean", "default": True},
                "timeout": {"type": "number", "default": 12.0},
            },
        },
    },
    {
        "name": "real200_check_batch",
        "description": "Audit up to 10 deployed URLs in parallel and return a consolidated post-deploy scorecard.",
        "inputSchema": {
            "type": "object",
            "required": ["urls"],
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 10,
                    "description": "List of up to 10 URLs to verify in parallel",
                },
                "public_only": {"type": "boolean", "default": True},
                "timeout": {"type": "number", "default": 12.0},
            },
        },
    },
]


def _call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    timeout = float(args.get("timeout", 12.0))
    public_only = bool(args.get("public_only", True))

    if name == "real200_audit_url":
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required argument: url")
        rep = audit_url(url, timeout=timeout, public_only=public_only)
        if args.get("include_svg"):
            rep["card_svg"] = render_receipt_card_svg(rep)
            rep["badge_svg"] = render_badge_svg(rep)
        return rep

    if name == "real200_audit_sitemap":
        url = str(args.get("url", "")).strip()
        if not url:
            raise ValueError("Missing required argument: url")
        sample = max(1, min(int(args.get("sample", 10)), 50))
        return audit_sitemap(url, sample=sample, timeout=timeout, public_only=public_only)

    if name == "real200_check_batch":
        raw_urls = args.get("urls")
        if not isinstance(raw_urls, list) or not raw_urls:
            raise ValueError("Missing non-empty array argument: urls")
        urls = [str(u).strip() for u in raw_urls[:10] if str(u).strip()]
        if not urls:
            raise ValueError("No valid URLs provided")
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(urls))) as ex:
            results = list(ex.map(lambda u: audit_url(u, timeout=timeout, public_only=public_only), urls))
        total_p0 = sum(int(r.get("p0", 0)) for r in results)
        total_leaks = sum(int(r.get("ghost_200_leaks", 0)) for r in results)
        avg_score = round(sum(int(r.get("score", 0)) for r in results) / len(results), 1)
        return {
            "tool": "real200",
            "version": __version__,
            "mode": "batch",
            "count": len(results),
            "avg_score": avg_score,
            "total_p0": total_p0,
            "total_ghost_leaks": total_leaks,
            "passed": total_p0 == 0,
            "results": results,
        }

    raise ValueError(f"Unknown tool: {name}")


def handle_rpc(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process one JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "real200", "version": __version__},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tname = str(params.get("name", ""))
        targs = params.get("arguments") or {}
        try:
            payload = _call_tool(tname, targs)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(exc)})}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
