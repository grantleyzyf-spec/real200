"""Layer C: Open community benchmark runner, daily diff log, and static leaderboard builder."""
from __future__ import annotations

import concurrent.futures
import datetime as _dt
import html
import json
from pathlib import Path
from typing import Any, Dict, List

from .checker import audit_url


def run_benchmark(
    targets_path: Path,
    out_dir: Path,
    site_dir: Path,
    timeout: float = 12.0,
    max_workers: int = 4,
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

    diffs = []
    for r in results:
        old = prev_map.get(r["input_url"])
        if old:
            delta = int(r["score"]) - int(old.get("score", 0))
            if delta != 0 or r["grade"] != old.get("grade") or r["ghost_200_leaks"] != old.get("ghost_200_leaks"):
                diffs.append(
                    {
                        "name": r["name"],
                        "url": r["input_url"],
                        "old_score": old.get("score"),
                        "new_score": r["score"],
                        "delta": delta,
                        "old_grade": old.get("grade"),
                        "new_grade": r["grade"],
                    }
                )

    payload = {
        "generated_at": now_iso,
        "count": len(results),
        "diffs": diffs,
        "sites": results,
    }

    (out_dir / "latest.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    with (out_dir / "history.jsonl").open("a", encoding="utf-8") as fh:
        compact = {
            "at": now_iso,
            "sites": [
                {"host": r["host"], "score": r["score"], "grade": r["grade"], "leaks": r["ghost_200_leaks"], "ttfb": r["ttfb_ms"]}
                for r in results
            ],
        }
        fh.write(json.dumps(compact, ensure_ascii=False) + "\n")

    render_static_leaderboard(payload, site_dir / "index.html")
    return payload


def render_static_leaderboard(payload: Dict[str, Any], html_path: Path) -> None:
    sites = payload.get("sites", [])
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
        rows_html.append(
            f'<tr data-q="{name.lower()} {host.lower()} {cat.lower()}">'
            f"<td>{idx}</td>"
            f'<td><strong>{name}</strong><div class="sub">{host} · {cat}</div></td>'
            f'<td><span class="pill {gcls}">{grade} · {int(s.get("score", 0))}</span></td>'
            f'<td>{leaks}</td>'
            f'<td>{int(s.get("ttfb_ms", 0))} ms</td>'
            f'<td>{bots_ok}/{bots_tot}</td>'
            f'<td>{int(s.get("schema_nodes", 0))}</td>'
            f'<td><a href="{url}" target="_blank" rel="noopener noreferrer">Visit</a></td>'
            f"</tr>"
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>real200 Live Benchmark — Beyond HTTP 200 Truth Index</title>
  <meta name="description" content="Open-source daily benchmark verifying whether public websites actually work beyond HTTP 200: real content, downloads, redirects, schema health, and AI crawler access.">
  <style>
    :root {{ --bg:#0b0f17; --card:#111827; --line:#1f2937; --fg:#f8fafc; --muted:#94a3b8; --ok:#10b981; --mid:#f59e0b; --bad:#ef4444; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:system-ui,-apple-system,Segoe UI,sans-serif; background:var(--bg); color:var(--fg); line-height:1.5; }}
    .wrap {{ max-width:1040px; margin:0 auto; padding:32px 20px 64px; }}
    h1 {{ font-size:2rem; margin:0 0 8px; letter-spacing:-0.02em; }}
    .lead {{ color:var(--muted); margin:0 0 22px; max-width:720px; }}
    .bar {{ display:flex; gap:12px; flex-wrap:wrap; margin:0 0 18px; align-items:center; }}
    input {{ flex:1; min-width:220px; padding:10px 14px; border-radius:10px; border:1px solid var(--line); background:var(--card); color:var(--fg); font-size:15px; }}
    .cmd {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; background:#0f172a; border:1px solid var(--line); padding:10px 14px; border-radius:10px; font-size:13px; color:#38bdf8; }}
    table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:14px; overflow:hidden; }}
    th, td {{ padding:12px 14px; text-align:left; border-bottom:1px solid var(--line); font-size:14px; }}
    th {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:0.06em; }}
    .sub {{ color:var(--muted); font-size:12px; }}
    .pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-weight:700; font-family:ui-monospace,monospace; font-size:12px; }}
    .pill.ok {{ background:#052e2b; color:var(--ok); }}
    .pill.mid {{ background:#3b2606; color:var(--mid); }}
    .pill.bad {{ background:#3b0d11; color:var(--bad); }}
    a {{ color:#38bdf8; text-decoration:none; }}
    .foot {{ margin-top:20px; color:var(--muted); font-size:13px; }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1>real200 Live Truth Index</h1>
    <p class="lead">HTTP 200 never proves a website works. Daily automated checks for ghost downloads, soft-404 shells, redirect/param traps, empty JSON-LD schemas, and AI crawler access.</p>
    <div class="bar">
      <input id="q" type="search" placeholder="Filter by site, domain, or category..." aria-label="Filter benchmark sites">
      <div class="cmd">python3 -m real200 check https://yoursite.com --card card.svg</div>
    </div>
    <table>
      <thead>
        <tr><th>#</th><th>Site</th><th>Grade</th><th>Ghost-200</th><th>TTFB</th><th>Bots</th><th>Schemas</th><th>Link</th></tr>
      </thead>
      <tbody id="rows">{''.join(rows_html)}</tbody>
    </table>
    <p class="foot">Updated {html.escape(str(payload.get("generated_at", "")))} · Open-source MIT benchmark · Submit a site by adding it to <code>benchmarks/targets.json</code> via Pull Request.</p>
  </main>
  <script>
    const q = document.getElementById("q");
    const rows = Array.from(document.querySelectorAll("#rows tr"));
    q.addEventListener("input", () => {{
      const v = q.value.trim().toLowerCase();
      rows.forEach(r => r.style.display = !v || r.dataset.q.includes(v) ? "" : "none");
    }});
  </script>
</body>
</html>
"""
    html_path.write_text(doc, encoding="utf-8")
