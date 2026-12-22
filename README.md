# real200

[![PyPI version](https://img.shields.io/pypi/v/real200.svg)](https://pypi.org/project/real200/)
[![GitHub Marketplace](https://img.shields.io/badge/GitHub%20Marketplace-real200-10B981?logo=github)](https://github.com/marketplace/actions/real200-beyond-http-200-audit)
[![CI](https://github.com/grantleyzyf-spec/real200/actions/workflows/ci.yml/badge.svg)](https://github.com/grantleyzyf-spec/real200/actions/workflows/ci.yml)
[![Daily Benchmark](https://github.com/grantleyzyf-spec/real200/actions/workflows/daily-benchmark.yml/badge.svg)](https://github.com/grantleyzyf-spec/real200/actions/workflows/daily-benchmark.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981.svg)](https://github.com/grantleyzyf-spec/real200/blob/main/LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-38BDF8.svg)](https://github.com/grantleyzyf-spec/real200/blob/main/pyproject.toml)

**HTTP 200 never proves your site works.**

![real200 live audit comparison: FastAPI A+ 100 vs Ghostty D 51](https://raw.githubusercontent.com/grantleyzyf-spec/real200/main/examples/real200_hero_demo.png)

`real200` is a zero-dependency Python CLI that checks what uptime pings miss: ghost downloads returning 0 bytes or HTML login walls, empty SPA shells, soft-404s disguised as `200 OK`, duplicate `/en` routes, `?lang=` crawl-budget traps, empty-shell JSON-LD schemas, and blocked AI crawlers (`GPTBot`, `OAI-SearchBot`, `PerplexityBot`, `ClaudeBot`).

Every run outputs a deterministic scorecard (`A+` to `F`), a shareable `1200x630` dark-mode SVG receipt card, and a shields-style README badge — with zero external libraries and zero account signup.

---

## 30-Second Quick Start

> Prefer a browser? Try the free hosted checker & live benchmark index at **[makeplum.com/real200](https://makeplum.com/real200/)** (zero signup).

```bash
pip install real200
real200 https://example.com --card card.svg --badge badge.svg

# Multi-page sitemap sampling (homepage + sampled inner/docs pages)
real200 check https://example.com --sitemap --sample 10 --fail-under 85
```

Or run directly from source without installing:

```bash
git clone https://github.com/grantleyzyf-spec/real200.git
cd real200
python3 -m real200 https://example.com --fail-under 85
```

### Sample Terminal Output

```text
real200 v0.5.3  |  https://example.com/
====================================================================
Grade: A+ (100/100)  |  HTTP 200  |  Ghost-200 leaks: 0  |  TTFB: 142ms
Words: 640  |  Bytes: 24810  |  Redirects: 0  |  Schemas: 2  |  Downloads checked: 1
Robots: HTTP 200 (7/7 bots allowed)  |  llms.txt: HTTP 200 (18 links)
--------------------------------------------------------------------
[PASS] Zero silent leaks detected beyond HTTP 200.
====================================================================
```

---

## What `real200` Catches Beyond HTTP 200

| Check Category | Silent Failure Caught | Severity |
| :--- | :--- | :---: |
| **Content Truth** | Empty SPA shells (`<30` visible words), soft-404 / "Page Not Found" / "Lorem ipsum" served with `HTTP 200`, slow TTFB (`>1500ms`) | `P0` / `P1` |
| **Download Byte Truth** | `.zip` / `.pdf` / `.dmg` / `download` links returning `404`, `0` bytes, or `text/html` login walls masquerading as archives | `P0` |
| **Redirects & Param Traps** | Infinite redirect loops, multi-hop chains, `/en` returning `200` identical to `/` instead of `301`, crawlable `?lang=` / `?utm_` internal link loops | `P0` / `P1` |
| **SEO & Schema Integrity** | Missing `<title>`, `<h1>`, or `<link rel="canonical">`, invalid JSON-LD, and **empty-shell schemas** (blank/null properties that hurt AI citation rates) | `P0` / `P1` |
| **AI Search Readiness** | `robots.txt` blocking `Googlebot`, `Bingbot`, `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, or `ClaudeBot`; `/llms.txt` availability and link bloat | `P0` / `P2` |
| **Interactive CTA Signals** | Primary `Buy / Download / Upgrade / Start` anchors wired to `href="#"` with no click handler | `P1` |

---

## CI / GitHub Actions Usage

Exit codes are built for CI pipelines:
- `0`: Passed with zero `P0` silent leaks (and `score >= --fail-under` if set)
- `1`: Found one or more `P0` leaks or score fell below `--fail-under`
- `2`: Network or argument failure

```yaml
- name: Verify live site beyond HTTP 200
  uses: grantleyzyf-spec/real200@v0   # or pin @v0.5.3
  with:
    url: https://yoursite.com
    sitemap: "true"
    sample: "10"
    fail-under: "85"
```

The action automatically publishes a clean Markdown scorecard to `$GITHUB_STEP_SUMMARY` and exposes `score`, `grade`, `ghost-leaks`, and `p0` step outputs.

### Live Auto-Updating README Badge

Embed a cached (6-hour TTL) live grade badge in any repository README — clicking it opens the full interactive report:

```markdown
[![real200 live grade](https://makeplum.com/real200/badge?url=https%3A%2F%2Fyoursite.com)](https://makeplum.com/real200/?url=https%3A%2F%2Fyoursite.com)
```

---

## MCP Server & Agent Skill (Claude Code / Codex / Cursor)

Run `real200` directly as a zero-dependency stdio MCP server so your AI coding agent verifies every deploy before marking a task done:

```json
{
  "mcpServers": {
    "real200": {
      "command": "python3",
      "args": ["-m", "real200", "mcp"]
    }
  }
}
```

Tools exposed: `real200_audit_url`, `real200_audit_sitemap`, and `real200_check_batch` (parallel post-deploy verification up to 10 URLs). See [`SKILL.md`](https://github.com/grantleyzyf-spec/real200/blob/main/SKILL.md) for the agent skill instructions.

---

## Daily Public Truth Index (50-Site Community Benchmark)

`real200` ships with an automated 50-site public benchmark runner (`real200 benchmark`) across AI labs/docs, open-source frameworks, cloud infra, and indie tools. Every day at `01:17 UTC`, GitHub Actions audits [`benchmarks/targets.json`](https://github.com/grantleyzyf-spec/real200/blob/main/benchmarks/targets.json), writes score diffs to [`benchmarks/daily_digest.md`](https://github.com/grantleyzyf-spec/real200/blob/main/benchmarks/daily_digest.md), appends `benchmarks/history.jsonl`, and rebuilds `site/index.html`.

Want your open-source site or indie product tracked on the public index? Open a 1-line Pull Request to `benchmarks/targets.json` (see [`CONTRIBUTING.md`](https://github.com/grantleyzyf-spec/real200/blob/main/CONTRIBUTING.md)) or use the **Submit Site to Truth Index** issue template.

---

## License

MIT — see [LICENSE](https://github.com/grantleyzyf-spec/real200/blob/main/LICENSE).

<!-- mcp-name: io.github.grantleyzyf-spec/real200 -->
