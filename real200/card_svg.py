"""Zero-dependency SVG receipt card & shields-style README badge renderer."""
from __future__ import annotations

import html
from typing import Any, Dict


def _grade_palette(grade: str) -> tuple[str, str]:
    if grade in ("A+", "A"):
        return ("#10B981", "#052E2B")  # emerald
    if grade == "B":
        return ("#38BDF8", "#0B2942")  # sky
    if grade == "C":
        return ("#F59E0B", "#3B2606")  # amber
    return ("#EF4444", "#3B0D11")  # red


def render_badge_svg(report: Dict[str, Any]) -> str:
    grade = str(report.get("grade", "F"))
    score = int(report.get("score", 0))
    leaks = int(report.get("ghost_200_leaks", 0))
    accent, _ = _grade_palette(grade)
    left_label = "real200"
    right_label = f"{grade} · {score}/100" if leaks == 0 else f"{grade} · {leaks} ghost-200"
    lw = 62
    rw = max(86, len(right_label) * 7 + 16)
    total = lw + rw
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="22" role="img" aria-label="{html.escape(left_label)}: {html.escape(right_label)}">
  <rect width="{lw}" height="22" rx="4" fill="#111827"/>
  <rect x="{lw - 4}" width="{rw + 4}" height="22" rx="4" fill="{accent}"/>
  <rect x="{lw - 4}" width="4" height="22" fill="{accent}"/>
  <g fill="#FFFFFF" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" font-weight="700">
    <text x="{lw / 2:.1f}" y="15">{html.escape(left_label)}</text>
    <text x="{lw + rw / 2:.1f}" y="15">{html.escape(right_label)}</text>
  </g>
</svg>
"""


def render_receipt_card_svg(report: Dict[str, Any]) -> str:
    """Render a 1200x630 dark-mode developer receipt card ready for X or README."""
    host = html.escape(str(report.get("host") or report.get("input_url", ""))[:44])
    grade = html.escape(str(report.get("grade", "F")))
    score = int(report.get("score", 0))
    status = int(report.get("http_status", 0))
    ttfb = int(report.get("ttfb_ms", 0))
    words = int(report.get("word_count", 0))
    leaks = int(report.get("ghost_200_leaks", 0))
    dl_cnt = int(report.get("downloads_checked", 0))
    checked_at = html.escape(str(report.get("checked_at", "")))
    accent, accent_bg = _grade_palette(str(report.get("grade", "F")))

    bot_access = report.get("bot_access") or {}
    allowed_bots = sum(1 for v in bot_access.values() if v == "allowed")
    total_bots = len(bot_access) or 7

    findings = report.get("findings") or []
    rows_svg = []
    if not findings:
        rows_svg.append(
            '<rect x="64" y="388" width="1072" height="58" rx="10" fill="#0D2824" stroke="#10B981" stroke-opacity="0.4"/>'
            '<text x="90" y="424" fill="#A7F3D0" font-size="20" font-weight="600" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">'
            'ALL CLEAR: Real content, redirects, schemas, downloads, and AI crawlers verified.'
            "</text>"
        )
    else:
        y = 384
        for f in findings[:3]:
            sev = str(f.get("severity", "P2"))
            code = html.escape(str(f.get("code", "")))
            msg = html.escape(str(f.get("message", ""))[:74])
            sev_color = "#EF4444" if sev == "P0" else ("#F59E0B" if sev == "P1" else "#38BDF8")
            rows_svg.append(
                f'<rect x="64" y="{y}" width="1072" height="48" rx="8" fill="#111827" stroke="#1F2937"/>'
                f'<rect x="78" y="{y+11}" width="44" height="26" rx="6" fill="{sev_color}"/>'
                f'<text x="100" y="{y+29}" text-anchor="middle" fill="#0B0F17" font-size="14" font-weight="800" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{sev}</text>'
                f'<text x="138" y="{y+29}" fill="#F3F4F6" font-size="17" font-weight="600" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{code}: {msg}</text>'
            )
            y += 58

    leak_color = "#10B981" if leaks == 0 else "#EF4444"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0B0F17"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="630" fill="url(#bg)"/>
  <rect x="24" y="24" width="1152" height="582" rx="22" fill="#0F172A" stroke="#1E293B" stroke-width="2"/>

  <!-- Header -->
  <text x="64" y="84" fill="#94A3B8" font-size="18" font-weight="700" letter-spacing="2" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">REAL200 · BEYOND HTTP 200 LAUNCH AUDIT</text>
  <text x="64" y="142" fill="#F8FAFC" font-size="40" font-weight="800" font-family="system-ui,-apple-system,Segoe UI,sans-serif">{host}</text>
  <text x="64" y="176" fill="#64748B" font-size="17" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">Checked {checked_at}  |  HTTP {status}  |  P0={int(report.get("p0",0))}  P1={int(report.get("p1",0))}  P2={int(report.get("p2",0))}</text>

  <!-- Grade Badge -->
  <rect x="964" y="60" width="172" height="124" rx="18" fill="{accent_bg}" stroke="{accent}" stroke-width="2.5"/>
  <text x="1050" y="132" text-anchor="middle" fill="{accent}" font-size="62" font-weight="900" font-family="system-ui,-apple-system,Segoe UI,sans-serif">{grade}</text>
  <text x="1050" y="166" text-anchor="middle" fill="#E2E8F0" font-size="18" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{score} / 100</text>

  <!-- 4 Metric Tiles -->
  <g font-family="ui-monospace,SFMono-Regular,Menlo,monospace">
    <rect x="64" y="216" width="250" height="118" rx="14" fill="#111827" stroke="#1F2937"/>
    <text x="86" y="250" fill="#94A3B8" font-size="14" font-weight="700">GHOST-200 LEAKS</text>
    <text x="86" y="304" fill="{leak_color}" font-size="40" font-weight="800">{leaks}</text>

    <rect x="338" y="216" width="250" height="118" rx="14" fill="#111827" stroke="#1F2937"/>
    <text x="360" y="250" fill="#94A3B8" font-size="14" font-weight="700">TTFB / VISIBLE WORDS</text>
    <text x="360" y="302" fill="#F8FAFC" font-size="30" font-weight="800">{ttfb}ms · {words}w</text>

    <rect x="612" y="216" width="250" height="118" rx="14" fill="#111827" stroke="#1F2937"/>
    <text x="634" y="250" fill="#94A3B8" font-size="14" font-weight="700">AI + SEARCH BOTS</text>
    <text x="634" y="304" fill="#38BDF8" font-size="38" font-weight="800">{allowed_bots} / {total_bots}</text>

    <rect x="886" y="216" width="250" height="118" rx="14" fill="#111827" stroke="#1F2937"/>
    <text x="908" y="250" fill="#94A3B8" font-size="14" font-weight="700">FILES / SCHEMAS</text>
    <text x="908" y="302" fill="#F8FAFC" font-size="32" font-weight="800">{dl_cnt} dl · {int(report.get("schema_nodes",0))} ld</text>
  </g>

  <!-- Findings header -->
  <text x="64" y="368" fill="#94A3B8" font-size="15" font-weight="700" letter-spacing="1.5" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">TOP DIAGNOSTIC SIGNALS</text>
  {''.join(rows_svg)}

  <!-- Footer -->
  <text x="64" y="582" fill="#64748B" font-size="15" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">HTTP 200 never proves your site works.  ·  github.com/grantleyzyf-spec/real200</text>
  <text x="1136" y="582" text-anchor="end" fill="#475569" font-size="15" font-family="ui-monospace,SFMono-Regular,Menlo,monospace">MIT Open Source</text>
</svg>
"""
