"""Command-line interface for real200."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .benchmark import run_benchmark
from .card_svg import render_badge_svg, render_receipt_card_svg
from .checker import DEFAULT_UA, audit_sitemap, audit_url
from .mcp_server import main as mcp_main


def _print_report(rep: dict) -> None:
    print(f"real200 v{__version__}  |  {rep['final_url']}")
    print("=" * 68)
    print(
        f"Grade: {rep['grade']} ({rep['score']}/100)  |  HTTP {rep['http_status']}  |  "
        f"Ghost-200 leaks: {rep['ghost_200_leaks']}  |  TTFB: {rep['ttfb_ms']}ms"
    )
    print(
        f"Words: {rep['word_count']}  |  Bytes: {rep['bytes']}  |  Redirects: {rep['redirect_hops']}  |  "
        f"Schemas: {rep['schema_nodes']}  |  Downloads checked: {rep['downloads_checked']}"
    )
    bots = rep.get("bot_access") or {}
    allowed = sum(1 for v in bots.values() if v == "allowed")
    print(
        f"Robots: HTTP {rep['robots_status']} ({allowed}/{len(bots)} bots allowed)  |  "
        f"llms.txt: HTTP {rep['llms_status']} ({rep['llms_links']} links)"
    )
    print("-" * 68)
    findings = rep.get("findings") or []
    if not findings:
        print("[PASS] Zero silent leaks detected beyond HTTP 200.")
    else:
        for f in findings:
            ev = f" ({f['evidence']})" if f.get("evidence") else ""
            print(f"[{f['severity']}] {f['code']}: {f['message']}{ev}")
    print("=" * 68)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="real200",
        description="HTTP 200 never proves your site works. Audit ghost downloads, soft-404 shells, redirect traps, empty schemas, and AI crawler access.",
    )
    parser.add_argument("--version", action="version", version=f"real200 {__version__}")
    sub = parser.add_subparsers(dest="cmd")

    p_chk = sub.add_parser("check", help="Audit a live URL beyond HTTP 200")
    p_chk.add_argument("url", help="Target URL or domain")
    p_chk.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    p_chk.add_argument("--card", help="Write a 1200x630 dark-mode SVG receipt card to path")
    p_chk.add_argument("--badge", help="Write a README SVG badge to path")
    p_chk.add_argument("--timeout", type=float, default=12.0, help="HTTP timeout in seconds (default 12)")
    p_chk.add_argument("--ua", default=DEFAULT_UA, help="Custom User-Agent string")
    p_chk.add_argument("--fail-under", type=int, default=0, help="Exit 1 if score < N")
    p_chk.add_argument("--no-downloads", action="store_true", help="Skip download artifact probes")
    p_chk.add_argument("--no-en-check", action="store_true", help="Skip duplicate /en root check")
    p_chk.add_argument("--insecure", action="store_true", help="Skip TLS certificate verification")
    p_chk.add_argument("--public-only", action="store_true", help="Enforce per-hop SSRF & pinned-IP public-only network guard")
    p_chk.add_argument("--sitemap", action="store_true", help="Fetch /sitemap.xml (or explicit .xml URL) and audit sampled pages")
    p_chk.add_argument("--sample", type=int, default=10, help="Number of sitemap URLs to sample with --sitemap (default 10, max 50)")

    p_bm = sub.add_parser("benchmark", help="Run public benchmark targets and build static leaderboard")
    p_bm.add_argument("--targets", default="benchmarks/targets.json", help="Path to targets JSON")
    p_bm.add_argument("--out-dir", default="benchmarks", help="Output directory for latest.json & history.jsonl")
    p_bm.add_argument("--site-dir", default="site", help="Output directory for static index.html")
    p_bm.add_argument("--timeout", type=float, default=12.0)

    sub.add_parser("mcp", help="Run zero-dependency stdio JSON-RPC 2.0 MCP server for AI coding agents")

    # Allow shorthand: `real200 https://example.com ...`
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] not in ("check", "benchmark", "mcp", "-h", "--help", "--version"):
        raw_args = ["check"] + raw_args

    args = parser.parse_args(raw_args)
    if not args.cmd:
        parser.print_help()
        return 2

    if args.cmd == "check":
        if args.sitemap:
            sm = audit_sitemap(
                args.url,
                sample=args.sample,
                timeout=args.timeout,
                ua=args.ua,
                check_downloads=not args.no_downloads,
                insecure=args.insecure,
                public_only=args.public_only,
            )
            if args.json:
                print(json.dumps(sm, indent=2, ensure_ascii=False))
            else:
                print(f"real200 v{__version__} [SITEMAP]  |  {sm['sitemap_url']} (HTTP {sm['sitemap_status']})")
                print("=" * 68)
                print(
                    f"Overall: {sm['grade']} ({sm['score']}/100)  |  Pages: {sm['pages_audited']}/{sm['sitemap_total_urls']}  |  "
                    f"Min: {sm['min_score']}  |  Total P0: {sm['p0']}  |  Ghost-200 leaks: {sm['ghost_200_leaks']}"
                )
                print("-" * 68)
                for pr in sm["pages"]:
                    codes = ", ".join(f["code"] for f in pr.get("findings", [])[:3]) or "ALL_CLEAR"
                    print(f"  {pr['grade']:2s} {pr['score']:3d} | HTTP {pr['http_status']:3d} | {pr['ttfb_ms']:4d}ms | {pr['final_url']} ({codes})")
                print("=" * 68)
            if sm["p0"] > 0 or (args.fail_under > 0 and sm["score"] < args.fail_under):
                return 1
            return 0

        rep = audit_url(
            args.url,
            timeout=args.timeout,
            ua=args.ua,
            check_downloads=not args.no_downloads,
            check_en_duplicate=not args.no_en_check,
            insecure=args.insecure,
            public_only=args.public_only,
        )
        if args.card:
            Path(args.card).parent.mkdir(parents=True, exist_ok=True)
            Path(args.card).write_text(render_receipt_card_svg(rep), encoding="utf-8")
        if args.badge:
            Path(args.badge).parent.mkdir(parents=True, exist_ok=True)
            Path(args.badge).write_text(render_badge_svg(rep), encoding="utf-8")
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            _print_report(rep)
            if args.card:
                print(f"Receipt card saved: {args.card}")
            if args.badge:
                print(f"README badge saved: {args.badge}")
        if rep["http_status"] == 0:
            return 2
        if rep["p0"] > 0 or (args.fail_under > 0 and rep["score"] < args.fail_under):
            return 1
        return 0

    if args.cmd == "benchmark":
        payload = run_benchmark(Path(args.targets), Path(args.out_dir), Path(args.site_dir), timeout=args.timeout)
        print(f"Benchmark complete: {payload['count']} sites audited, {len(payload['diffs'])} score diff(s) -> {args.site_dir}/index.html")
        return 0

    if args.cmd == "mcp":
        return mcp_main()

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
