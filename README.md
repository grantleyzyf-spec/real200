<div align="center">

<h1>🛡️ real200</h1>

<p><strong>HTTP 200 never proves your site works.</strong></p>

<p>
  Zero-dependency Python CLI, GitHub Action &amp; MCP server that catches silent <code>200 OK</code> leaks —<br/>
  ghost downloads, empty SPA shells, soft-404s, redirect/param traps, empty JSON-LD schemas, and blocked AI crawlers.
</p>

<p>
  <a href="https://pypi.org/project/real200/"><img src="https://img.shields.io/pypi/v/real200.svg?style=for-the-badge&logo=pypi&logoColor=white&color=0284C7" alt="PyPI version" /></a>
  <a href="https://github.com/marketplace/actions/real200-beyond-http-200-audit"><img src="https://img.shields.io/badge/Marketplace-GitHub%20Action-10B981?style=for-the-badge&logo=githubactions&logoColor=white" alt="GitHub Marketplace" /></a>
  <a href="https://github.com/grantleyzyf-spec/real200/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/grantleyzyf-spec/real200/ci.yml?style=for-the-badge&label=CI&logo=github" alt="CI" /></a>
  <a href="https://github.com/grantleyzyf-spec/real200/actions/workflows/daily-benchmark.yml"><img src="https://img.shields.io/github/actions/workflow/status/grantleyzyf-spec/real200/daily-benchmark.yml?style=for-the-badge&label=Daily%2050-Site%20Index" alt="Daily Benchmark" /></a>
</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.9%2B-38BDF8?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+" />
  <img src="https://img.shields.io/badge/Dependencies-Zero%20(Stdlib%20Only)-10B981?style=flat-square" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/MCP-Stdio%20Server-8B5CF6?style=flat-square" alt="MCP Server" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-64748B?style=flat-square" alt="MIT License" /></a>
</p>

<p>
  <a href="https://makeplum.com/real200/"><strong>🌐 Free Live Web Checker</strong></a>
  &nbsp;·&nbsp;
  <a href="#-30-second-quick-start">Quick Start</a>
  &nbsp;·&nbsp;
  <a href="#-what-real200-catches">Audit Matrix</a>
  &nbsp;·&nbsp;
  <a href="#-github-actions-ci-gate">GitHub Action</a>
  &nbsp;·&nbsp;
  <a href="#-mcp-server--agent-skill">MCP Server</a>
  &nbsp;·&nbsp;
  <a href="#-daily-50-site-truth-index">50-Site Truth Index</a>
</p>

<br/>

<a href="https://makeplum.com/real200/">
  <img src="https://raw.githubusercontent.com/grantleyzyf-spec/real200/main/examples/real200_hero_demo.png" alt="real200 live audit comparison: FastAPI A+ 100 vs Ghostty D 51" width="92%" />
</a>

</div>

<br/>

<table>
  <tr>
    <td width="25%" valign="top">
      <strong>⚡ Zero Dependencies</strong><br/>
      Pure Python 3.9+ stdlib. Installs in ~1s with no Playwright, no Chromium, and no API key.
    </td>
    <td width="25%" valign="top">
      <strong>🕵️ Ghost-200 Detection</strong><br/>
      Catches 0-byte or HTML-wall downloads, blank JS shells, soft-404s, and broken CTAs returning <code>200 OK</code>.
    </td>
    <td width="25%" valign="top">
      <strong>🤖 AI Search &amp; SEO Ready</strong><br/>
      Audits <code>robots.txt</code> for 7 search/AI bots, <code>/llms.txt</code> health, canonical tags, and empty-shell JSON-LD.
    </td>
    <td width="25%" valign="top">
      <strong>🧾 Receipts &amp; CI Gates</strong><br/>
      Deterministic <code>A+</code>–<code>F</code> scores, exit codes for CI, <code>1200×630</code> dark SVG cards, and live README badges.
    </td>
  </tr>
</table>

---

## 🚀 30-Second Quick Start

> [!TIP]
> **Prefer a browser?** Run an instant check or browse the live 50-site benchmark at **[makeplum.com/real200](https://makeplum.com/real200/)** — zero signup required.

```bash
pip install real200

# Single-URL audit + shareable SVG receipt card & README badge
real200 https://example.com --card card.svg --badge badge.svg

# Multi-page sitemap sampling (homepage + sampled inner/docs pages)
real200 check https://example.com --sitemap --sample 10 --fail-under 85
```

<details>
<summary><strong>📦 Run from source without installing</strong></summary>

```bash
git clone https://github.com/grantleyzyf-spec/real200.git
cd real200
python3 -m real200 https://example.com --fail-under 85
```

</details>

<details>
<summary><strong>🖥️ Sample Terminal Output &amp; Generated SVG Receipt Card</strong></summary>

```text
real200 v0.5.4  |  https://example.com/
====================================================================
Grade: A+ (100/100)  |  HTTP 200  |  Ghost-200 leaks: 0  |  TTFB: 142ms
Words: 640  |  Bytes: 24810  |  Redirects: 0  |  Schemas: 2  |  Downloads checked: 1
Robots: HTTP 200 (7/7 bots allowed)  |  llms.txt: HTTP 200 (18 links)
--------------------------------------------------------------------
[PASS] Zero silent leaks detected beyond HTTP 200.
====================================================================
```

<p align="center">
  <img src="https://raw.githubusercontent.com/grantleyzyf-spec/real200/main/examples/makeplum_card.svg" alt="real200 generated SVG receipt card example" width="84%" />
</p>

</details>

---

## 🔍 What `real200` Catches

| Category | Silent Failure Caught Beyond HTTP 200 | Severity |
| :--- | :--- | :---: |
| **Content Truth** | Empty SPA shells (`<30` visible words), soft-404 / `"Page Not Found"` / `"Lorem ipsum"` served with `HTTP 200`, slow TTFB (`>1500ms`) | `P0` / `P1` |
| **Download Byte Truth** | `.zip` / `.pdf` / `.dmg` / `download` links returning `404`, `0` bytes, or `text/html` login walls masquerading as files | `P0` |
| **Redirects &amp; Param Traps** | Infinite redirect loops, multi-hop chains, `/en` returning `200` identical to `/` instead of `301`, crawlable `?lang=` / `?utm_` loops | `P0` / `P1` |
| **SEO &amp; Schema Integrity** | Missing `<title>`, `<h1>`, or `<link rel="canonical">`, invalid JSON-LD, and **empty-shell schemas** (blank/null properties hurting AI citations) | `P0` / `P1` |
| **AI Search Readiness** | `robots.txt` blocking `Googlebot`, `Bingbot`, `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `PerplexityBot`, or `ClaudeBot`; `/llms.txt` availability &amp; bloat | `P0` / `P2` |
| **Interactive CTA Signals** | Primary `Buy / Download / Upgrade / Start` anchors wired to `href="#"` with no click handler | `P1` |

---

## ⚙️ GitHub Actions CI Gate

Add a single step after your deploy job to block silent regressions before users notice:

```yaml
- name: Verify live site beyond HTTP 200
  uses: grantleyzyf-spec/real200@v0   # or pin a specific release tag
  with:
    url: https://yoursite.com
    sitemap: "true"
    sample: "10"
    fail-under: "85"
```

| Exit Code / Output | Behavior |
| :--- | :--- |
| **`0`** | Passed — zero `P0` silent leaks and `score >= --fail-under` |
| **`1`** | Failed — one or more `P0` leaks detected or score fell below `--fail-under` |
| **`2`** | Runtime error — network timeout or invalid arguments |
| **Step Outputs** | Exposes `score`, `grade`, `ghost-leaks`, `p0` and writes a Markdown scorecard to `$GITHUB_STEP_SUMMARY` |

### Live Auto-Updating README Badge

Embed a cached (6-hour TTL) live grade badge in any README — clicking it opens the full interactive report:

```markdown
[![real200 live grade](https://makeplum.com/real200/badge?url=https%3A%2F%2Fyoursite.com)](https://makeplum.com/real200/?url=https%3A%2F%2Fyoursite.com)
```

---

## 🤖 MCP Server &amp; Agent Skill

Run `real200` as a zero-dependency **stdio MCP server** in Claude Code, Codex, or Cursor so your AI coding agent verifies every deploy before marking a task complete:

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

| MCP Tool | Purpose |
| :--- | :--- |
| `real200_audit_url` | Full single-URL audit returning score, grade, bot access, and diagnostic findings |
| `real200_audit_sitemap` | Sampled multi-page audit from `/sitemap.xml` |
| `real200_check_batch` | Parallel post-deploy verification for up to 10 URLs |

> See [`SKILL.md`](SKILL.md) for ready-to-use Agent Skill instructions.

---

## 📊 Daily 50-Site Truth Index

`real200` runs an automated daily benchmark across **50 prominent AI labs, open-source frameworks, cloud platforms, and indie tools**. Every day at **`23:00 UTC` (`07:00 CST`)**, GitHub Actions audits [`benchmarks/targets.json`](benchmarks/targets.json), records score diffs to [`benchmarks/daily_digest.md`](benchmarks/daily_digest.md), appends [`benchmarks/history.jsonl`](benchmarks/history.jsonl), and updates [`benchmarks/latest.json`](benchmarks/latest.json) &amp; `site/index.html`.

- **Track your own site**: Open a 1-line PR to [`benchmarks/targets.json`](benchmarks/targets.json) (see [`CONTRIBUTING.md`](CONTRIBUTING.md)) or use the [**Submit Site to Truth Index**](https://github.com/grantleyzyf-spec/real200/issues/new?template=submit-site.yml) issue template.

---

## 🔗 Companion Ecosystem

| Project | How it connects with `real200` |
| :--- | :--- |
| [**Horizon Studio**](https://github.com/grantleyzyf-spec/horizon-studio) | Daily AI news radar &amp; zero-server Web Admin that ingests `real200` 50-site anomalies, runs pre-analysis link truth checks, and includes a live **`real200` Site Health** dashboard tab |
| [**50 Free AI Dev Tools**](https://github.com/grantleyzyf-spec/50-free-ai-dev-tools) | 50 hand-picked official free AI APIs, coding agents &amp; hosting tiers — audited daily by `real200` |
| [**makeplum.com/real200**](https://makeplum.com/real200/) | Free hosted 11-crawler AI search visibility &amp; GEO audit checking ChatGPT, Perplexity &amp; Google AI access in 10 seconds |
| [**MakePlum AI Atlas**](https://makeplum.com/atlas/) | Daily revenue, pricing &amp; traffic teardowns of 85+ profitable AI tools ($0 free snapshot, $19 one-time Pro Pack) |
| [**PlumDeck by MakePlum**](https://makeplum.com/tools/plumdeck) | Convert Chinese &amp; English Word (`.docx`) or Markdown files into native editable 16:9 PowerPoint (`.pptx`) with speaker notes (3 free/30d, $12/mo Personal) |

Official Studio Home: https://makeplum.com/ · Official X: https://x.com/Grantmakepl

---

## 📄 License

Released under the [MIT License](LICENSE).

<!-- mcp-name: io.github.grantleyzyf-spec/real200 -->
