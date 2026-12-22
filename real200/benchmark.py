"""Layer C: Open community benchmark runner, daily diff radar, and static leaderboard builder."""
from __future__ import annotations

import concurrent.futures
import datetime as _dt
import html
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

from .checker import audit_url


def run_benchmark(
    targets_path: Path,
    out_dir: Path,
    site_dir: Path,
    timeout: float = 12.0,
    max_workers: int = 8,
) -> Dict[str, Any]:
    targets = json.loads(targets_path.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    site_dir.mkdir(parents=True, exist_ok=True)

    prev_path = out_dir / "latest.json"
    prev_map: Dict[str, Dict[str, Any]] = {}
    if prev_path.exists():
        try:
            prev_data = json.loads(prev_path.read_text(encoding="utf-8"))
            for row in prev_data.get("sites", []):
                prev_map[row["input_url"]] = row
        except Exception:
            pass

    def _run_one(item: Dict[str, Any]) -> Dict[str, Any]:
        rep = audit_url(item["url"], timeout=timeout)
        rep["name"] = item.get("name", rep["host"])
        rep["category"] = item.get("category", "General")
        return rep

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as ex:
        results: List[Dict[str, Any]] = list(ex.map(_run_one, targets))

    results.sort(key=lambda r: (-int(r["score"]), int(r["ttfb_ms"])))
    now_iso = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    diffs: List[Dict[str, Any]] = []
    notable_movers: List[Dict[str, Any]] = []
    for r in results:
        old = prev_map.get(r["input_url"])
        if old:
            old_score = int(old.get("score", 0))
            new_score = int(r["score"])
            delta = new_score - old_score
            old_leaks = int(old.get("ghost_200_leaks", 0))
            new_leaks = int(r["ghost_200_leaks"])
            if delta != 0 or r["grade"] != old.get("grade") or new_leaks != old_leaks:
                item = {
                    "name": r["name"],
                    "category": r["category"],
                    "url": r["input_url"],
                    "old_score": old_score,
                    "new_score": new_score,
                    "delta": delta,
                    "old_grade": old.get("grade"),
                    "new_grade": r["grade"],
                    "old_leaks": old_leaks,
                    "new_leaks": new_leaks,
                }
                diffs.append(item)
                if abs(delta) >= 10 or new_leaks != old_leaks:
                    notable_movers.append(item)

    cat_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in results:
        cat_groups[r["category"]].append(r)

    categories = []
    for cname, rows in sorted(cat_groups.items()):
        c_scores = [int(x["score"]) for x in rows]
        c_leaks = sum(int(x["ghost_200_leaks"]) for x in rows)
        categories.append(
            {
                "name": cname,
                "count": len(rows),
                "avg_score": round(sum(c_scores) / len(c_scores), 1) if c_scores else 0.0,
                "clean_a": sum(1 for x in rows if x["grade"] in ("A+", "A")),
                "ghost_leaks": c_leaks,
            }
        )
    categories.sort(key=lambda c: (-c["avg_score"], c["name"]))

    all_scores = [int(r["score"]) for r in results]
    summary = {
        "avg_score": round(sum(all_scores) / len(all_scores), 1) if all_scores else 0.0,
        "clean_a_count": sum(1 for r in results if r["grade"] in ("A+", "A")),
        "perfect_100_count": sum(1 for r in results if int(r["score"]) == 100),
        "ghost_leak_sites": sum(1 for r in results if int(r["ghost_200_leaks"]) > 0),
        "total_ghost_leaks": sum(int(r["ghost_200_leaks"]) for r in results),
        "notable_movers_count": len(notable_movers),
    }

    payload = {
        "generated_at": now_iso,
        "count": len(results),
        "summary": summary,
        "categories": categories,
        "notable_movers": notable_movers,
        "diffs": diffs,
        "sites": results,
    }

    (out_dir / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with (out_dir / "history.jsonl").open("a", encoding="utf-8") as fh:
        compact = {
            "at": now_iso,
            "count": len(results),
            "avg_score": summary["avg_score"],
            "ghost_leak_sites": summary["ghost_leak_sites"],
            "sites": [
                {"host": r["host"], "score": r["score"], "grade": r["grade"], "leaks": r["ghost_200_leaks"], "ttfb": r["ttfb_ms"]}
                for r in results
            ],
        }
        fh.write(json.dumps(compact, ensure_ascii=False) + "\n")

    render_daily_digest(payload, out_dir / "daily_digest.md")
    render_static_leaderboard(payload, site_dir / "index.html")
    return payload


def render_daily_digest(payload: Dict[str, Any], md_path: Path) -> None:
    """Emit a crisp Markdown daily diff radar report for GitHub, X, or Bluesky updates."""
    s = payload.get("summary") or {}
    sites = payload.get("sites") or []
    cats = payload.get("categories") or []
    movers = payload.get("notable_movers") or []

    lines = [
        f"# real200 Daily Truth Index Digest ({payload.get('generated_at', '')})",
        "",
        f"- **Sites Audited**: `{payload.get('count', 0)}`",
        f"- **Cohort Average Score**: `{s.get('avg_score', 0)}/100`",
        f"- **Clean A+/A Sites**: `{s.get('clean_a_count', 0)}` (`{s.get('perfect_100_count', 0)}` scored `100/100`)",
        f"- **Sites With Active Ghost-200 P0 Leaks**: `{s.get('ghost_leak_sites', 0)}` (`{s.get('total_ghost_leaks', 0)}` total leaks)",
        "",
        "## Category Breakdown",
        "",
        "| Category | Sites | Avg Score | Clean A+/A | Ghost-200 Leaks |",
        "|---|---:|---:|---:|---:|",
    ]
    for c in cats:
        lines.append(f"| {c['name']} | {c['count']} | {c['avg_score']} | {c['clean_a']} | {c['ghost_leaks']} |")

    lines += [
        "",
        "## Top 5 Cleanest Sites",
        "",
        "| Site | Category | Grade | Score | TTFB | Words |",
        "|---|---|---|---:|---:|---:|",
    ]
    for r in sites[:5]:
        lines.append(
            f"| {r['name']} | {r['category']} | {r['grade']} | {r['score']} | {r['ttfb_ms']}ms | {r['word_count']} |"
        )

    leakers = [r for r in sites if int(r.get("ghost_200_leaks", 0)) > 0]
    lines += ["", "## Active Ghost-200 P0 Alerts", ""]
    if not leakers:
        lines.append("Zero Ghost-200 P0 leaks detected in today's run.")
    else:
        lines += ["| Site | Category | Grade | Score | HTTP | Primary P0 Signals |", "|---|---|---|---:|---:|---|"]
        for r in leakers:
            p0_codes = ", ".join(f["code"] for f in r.get("findings", []) if f.get("severity") == "P0") or "P0"
            lines.append(
                f"| {r['name']} | {r['category']} | {r['grade']} | {r['score']} | {r['http_status']} | `{p0_codes}` |"
            )

    lines += ["", "## Notable Movers (>=10pt Swing or Leak Status Change)", ""]
    if not movers:
        lines.append("No >=10pt swings or Ghost-200 status changes since the previous run.")
    else:
        lines += ["| Site | Category | Previous | Current | Delta | Leaks |", "|---|---|---|---|---:|---|"]
        for mv in movers:
            sign = "+" if mv["delta"] > 0 else ""
            lines.append(
                f"| {mv['name']} | {mv['category']} | {mv['old_grade']} {mv['old_score']} | {mv['new_grade']} {mv['new_score']} | {sign}{mv['delta']} | {mv['old_leaks']} -> {mv['new_leaks']} |"
            )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def render_static_leaderboard(payload: Dict[str, Any], html_path: Path) -> None:
    sites = payload.get("sites", [])
    cats = payload.get("categories", [])
    summary = payload.get("summary") or {}

    cat_pills = [f'<button class="chip active" data-cat="all">All ({len(sites)})</button>']
    for c in cats:
        cname = html.escape(str(c["name"]))
        cat_pills.append(f'<button class="chip" data-cat="{cname.lower()}">{cname} ({c["count"]})</button>')
    cat_pills.append(f'<button class="chip" data-cat="__leaks__">Ghost-200 Leaks ({summary.get("ghost_leak_sites", 0)})</button>')

    rows_html = []
    for idx, s in enumerate(sites, 1):
        grade = html.escape(str(s.get("grade", "F")))
        gcls = "ok" if grade in ("A+", "A") else ("mid" if grade in ("B", "C") else "bad")
        name = html.escape(str(s.get("name", s.get("host", ""))))
        cat = html.escape(str(s.get("category", "General")))
        url = html.escape(str(s.get("final_url", s.get("input_url", ""))))
        host = html.escape(str(s.get("host", "")))
        leaks = int(s.get("ghost_200_leaks", 0))
        bot_access = s.get("bot_access") or {}
        bots_ok = sum(1 for v in bot_access.values() if v == "allowed")
        bots_tot = len(bot_access) or 7
        codes = ", ".join(html.escape(str(f.get("code", ""))) for f in (s.get("findings") or [])[:2]) or "ALL_CLEAR"
        rows_html.append(
            f'<tr data-cat="{cat.lower()}" data-leaks="{leaks}" data-q="{name.lower()} {host.lower()} {cat.lower()} {codes.lower()}">'
            f"<td>{idx}</td>"
            f'<td><strong>{name}</strong><div class="sub">{host} · {cat}</div></td>'
            f'<td><span class="pill {gcls}">{grade} · {int(s.get("score", 0))}</span></td>'
            f'<td>{leaks}</td>'
            f'<td>{int(s.get("ttfb_ms", 0))} ms</td>'
            f'<td>{bots_ok}/{bots_tot}</td>'
            f'<td class="sub">{codes}</td>'
            f'<td><a href="{url}" target="_blank" rel="noopener noreferrer">Visit</a></td>'
            f"</tr>"
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>real200 Live Truth Index — {len(sites)}-Site Beyond HTTP 200 Benchmark</title>
  <meta name="description" content="Open-source daily benchmark verifying whether {len(sites)} major developer and indie websites actually work beyond HTTP 200: real content, downloads, redirects, schema health, and AI crawler access.">
  <style>
    :root {{ --bg:#0b0f17; --card:#111827; --line:#1f2937; --fg:#f8fafc; --muted:#94a3b8; --ok:#10b981; --mid:#f59e0b; --bad:#ef4444; --sky:#38bdf8; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,sans-serif; background:var(--bg); color:var(--fg); line-height:1.5; }}
    .wrap {{ max-width:1080px; margin:0 auto; padding:32px 20px 64px; }}
    h1 {{ font-size:2rem; margin:0 0 8px; letter-spacing:-0.02em; }}
    .lead {{ color:var(--muted); margin:0 0 18px; max-width:740px; }}
    .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:10px; margin:0 0 18px; }}
    .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }}
    .kpi .k {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:0.05em; }}
    .kpi .v {{ font-size:1.35rem; font-weight:800; font-family:ui-monospace,monospace; margin-top:4px; }}
    .chips {{ display:flex; gap:8px; flex-wrap:wrap; margin:0 0 14px; }}
    .chip {{ background:var(--card); color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:6px 12px; font-size:13px; cursor:pointer; }}
    .chip.active {{ background:#0b2942; color:var(--sky); border-color:var(--sky); font-weight:700; }}
    .bar {{ display:flex; gap:12px; flex-wrap:wrap; margin:0 0 16px; align-items:center; }}
    input {{ flex:1; min-width:220px; padding:10px 14px; border-radius:10px; border:1px solid var(--line); background:var(--card); color:var(--fg); font-size:15px; }}
    .cmd {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; background:#0f172a; border:1px solid var(--line); padding:10px 14px; border-radius:10px; font-size:13px; color:var(--sky); }}
    table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:14px; overflow:hidden; }}
    th, td {{ padding:11px 12px; text-align:left; border-bottom:1px solid var(--line); font-size:13.5px; }}
    th {{ color:var(--muted); font-size:11.5px; text-transform:uppercase; letter-spacing:0.06em; }}
    .sub {{ color:var(--muted); font-size:12px; }}
    .pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-weight:700; font-family:ui-monospace,monospace; font-size:12px; }}
    .pill.ok {{ background:#052e2b; color:var(--ok); }}
    .pill.mid {{ background:#3b2606; color:var(--mid); }}
    .pill.bad {{ background:#3b0d11; color:var(--bad); }}
    a {{ color:var(--sky); text-decoration:none; }}
    .foot {{ margin-top:20px; color:var(--muted); font-size:13px; }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1>real200 Live Truth Index ({len(sites)} Sites)</h1>
    <p class="lead">HTTP 200 never proves a website works. Daily automated checks across AI docs, open-source frameworks, dev infrastructure, and indie tools for ghost downloads, soft-404 shells, redirect traps, empty JSON-LD schemas, and AI crawler access.</p>
    <div class="kpis">
      <div class="kpi"><div class="k">Tracked Sites</div><div class="v">{len(sites)}</div></div>
      <div class="kpi"><div class="k">Cohort Avg</div><div class="v">{summary.get("avg_score", 0)}/100</div></div>
      <div class="kpi"><div class="k">Clean A+/A</div><div class="v">{summary.get("clean_a_count", 0)}</div></div>
      <div class="kpi"><div class="k">Ghost-200 Sites</div><div class="v">{summary.get("ghost_leak_sites", 0)}</div></div>
    </div>
    <div class="chips" id="catChips">{''.join(cat_pills)}</div>
    <div class="bar">
      <input id="q" type="search" placeholder="Filter by site, domain, category, or finding code..." aria-label="Filter benchmark sites">
      <div class="cmd">python3 -m real200 check https://yoursite.com --card card.svg</div>
    </div>
    <table>
      <thead>
        <tr><th>#</th><th>Site</th><th>Grade</th><th>Ghost-200</th><th>TTFB</th><th>Bots</th><th>Top Signals</th><th>Link</th></tr>
      </thead>
      <tbody id="rows">{''.join(rows_html)}</tbody>
    </table>
    <p class="foot">Updated {html.escape(str(payload.get("generated_at", "")))} · Open-source MIT benchmark · Want your site tracked? Submit a 1-line PR to <code>benchmarks/targets.json</code>.</p>
  </main>
  <script>
    const q = document.getElementById("q");
    const rows = Array.from(document.querySelectorAll("#rows tr"));
    const chips = Array.from(document.querySelectorAll("#catChips .chip"));
    let activeCat = "all";
    function applyFilter() {{
      const v = q.value.trim().toLowerCase();
      rows.forEach(r => {{
        const matchText = !v || r.dataset.q.includes(v);
        const matchCat = activeCat === "all"
          || (activeCat === "__leaks__" ? Number(r.dataset.leaks || 0) > 0 : r.dataset.cat === activeCat);
        r.style.display = (matchText && matchCat) ? "" : "none";
      }});
    }}
    q.addEventListener("input", applyFilter);
    chips.forEach(c => c.addEventListener("click", () => {{
      chips.forEach(x => x.classList.remove("active"));
      c.classList.add("active");
      activeCat = c.dataset.cat;
      applyFilter();
    }}));
  </script>
</body>
</html>
"""
    html_path.write_text(doc, encoding="utf-8")
