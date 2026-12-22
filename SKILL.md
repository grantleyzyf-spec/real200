---
name: real200
description: Verify deployed web pages beyond HTTP 200 using zero-dependency Python stdlib checks (empty JS shells, soft-404s, 0-byte or HTML-walled downloads, duplicate /en routes, ?lang= crawl traps, empty JSON-LD schemas, dead # CTAs, and 7 search/AI crawlers). Run after every website deploy or before reporting a launch live.
---

# real200 — Post-Deploy Launch Truth Skill

Use `real200` whenever you finish deploying a landing page, documentation site, download pack, or SaaS route — before claiming the site is live.

## Quick CLI Commands (Zero Third-Party Dependencies)

```bash
# Single page strict check (exits 1 on any P0 leak or score < 85)
python3 -m real200 check https://yoursite.com --fail-under 85

# Multi-page sitemap sampling (homepage + sampled inner/docs pages)
python3 -m real200 check https://yoursite.com --sitemap --sample 10 --fail-under 85

# Generate dark-mode 1200x630 SVG receipt card & README badge
python3 -m real200 check https://yoursite.com --card receipt.svg --badge badge.svg

# Enforce per-hop SSRF & pinned-IP public-only guard
python3 -m real200 check https://yoursite.com --public-only --json
```

## MCP Server Mode (Claude Code / Codex / Cursor)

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

Exposed tools:
- `real200_audit_url`: single-URL deep check (optional `include_svg: true`)
- `real200_audit_sitemap`: multi-page `/sitemap.xml` sampling (`sample: 1..50`)
- `real200_check_batch`: parallel post-deploy verification for up to 10 URLs

## How to Remediate Key Findings

| Finding Code | Severity | Concrete Fix |
|---|---|---|
| `GHOST_200_EMPTY_SHELL` | `P0` | Pre-render real HTML copy (`>=30` visible words) so crawlers and unfurlers see content without Chromium |
| `SOFT_404_AS_200` | `P0` | Return genuine `HTTP 404` for missing routes; never serve error pages with `200 OK` |
| `GHOST_0BYTE_DOWNLOAD` / `HTML_DISGUISED_AS_DOWNLOAD` | `P0` | Verify download URL serves real binary bytes (`>0 B`) and non-`text/html` MIME type |
| `DUPLICATE_EN_ROOT_200` | `P1` | Issue `HTTP 301` or `308` from `/en` to `/` instead of duplicating `200 OK` HTML |
| `PARAM_CRAWL_TRAP` | `P1` | Strip internal `?lang=` / `?utm_` links or add `rel="nofollow"` |
| `EMPTY_SHELL_SCHEMA` | `P1` | Populate real fields in JSON-LD (`FAQPage.mainEntity`, `BreadcrumbList.itemListElement`, etc.) |
| `SEARCH_BOT_BLOCKED` | `P0` | Allow `Googlebot` and `Bingbot` on `/` inside `robots.txt` |
| `BLOATED_LLMS_TXT` | `P2` | Curate `/llms.txt` down to 15–30 canonical links instead of dumping the entire sitemap |
