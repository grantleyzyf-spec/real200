# Changelog

All notable changes to `real200` are documented in this file.

## [0.5.4] - 2026-12-22
- Added automatic `Content-Encoding: gzip` / `deflate` decompression in `_http_fetch_once()` so servers returning forced gzip bodies no longer trigger false `MISSING_TITLE` errors.
- Added magic-byte sniffing (`Range: bytes=0-63`) on `.zip` and `.pdf` download links to catch HTML login walls mislabeled as `application/octet-stream` or `application/zip`.
- Added `WAF_CHALLENGE_AS_200` detection for HTTP 200 anti-bot interstitials (`One moment, please...`, `Just a moment...`) and clearer `HTTP 202` WAF hints.
- Added `_safe_urljoin()` per-link error guarding so malformed bracketed URLs in third-party HTML never raise `ValueError: Invalid IPv6 URL`.

## [0.5.3] - 2026-12-22
- Added Official MCP Registry manifest (`server.json`, schema `2025-12-11`) for `io.github.grantleyzyf-spec/real200`.
- Added automated cosign-verified `mcp-publisher` GitHub OIDC publish step to `.github/workflows/publish-pypi.yml`.
- Added GitHub Marketplace badge and `mcp-name` PyPI ownership verification comment to `README.md`.
- Added `Dockerfile`, `glama.json`, `SECURITY.md`, `CHANGELOG.md`, and false-positive issue template.

## [0.5.2] - 2026-12-22
- Shortened `action.yml` description to 111 characters to pass GitHub Marketplace validation and published `real200 Beyond HTTP 200 Audit` to GitHub Marketplace (`Monitoring` + `Testing`).

## [0.5.1] - 2026-12-22
- First PyPI release (`pip install real200`) published via OIDC Trusted Publisher with digital attestations.
- Added `[project.urls]` metadata (`Homepage`, `Repository`, `Documentation`, `Issues`, `Live Benchmark`) and absolute GitHub image/doc links in `README.md`.

## [0.5.0] - 2026-12-22
- Added zero-dependency stdio JSON-RPC 2.0 MCP server (`real200-mcp` / `python3 -m real200 mcp`) exposing `real200_audit_url`, `real200_audit_sitemap`, and `real200_check_batch`.
- Added `SKILL.md` for Claude Code, Codex, and Cursor agents.

## [0.4.0] - 2026-12-22
- Expanded the daily Public Truth Index to 50 developer, AI, cloud, and indie sites across 4 categories with concurrent auditing, >=10-point diff radar (`benchmarks/daily_digest.md`), `CONTRIBUTING.md`, and community site submission issue template.

## [0.3.0] - 2026-12-22
- Added multi-page `--sitemap --sample N` auditing (`<urlset>` and `<sitemapindex>`).
- Added reusable composite GitHub Action (`action.yml`) with `$GITHUB_STEP_SUMMARY` Markdown scorecards and step outputs.
- Added `.github/workflows/publish-pypi.yml` OIDC workflow and live cached README badge docs.

## [0.2.0] - 2026-12-22
- Added `--public-only` per-hop 302 redirect and download-probe SSRF validation plus pinned-IP TCP sockets (`_PinnedHTTPConnection` / `_PinnedHTTPSConnection`) preserving `Host` and TLS SNI against DNS rebinding.
- Added long-page (`>=300` words) title/H1-scoped soft-404 check to eliminate false alarms on technical docs quoting "Page Not Found" or "Lorem ipsum".

## [0.1.0] - 2026-12-22
- Initial zero-dependency Python 3.9+ stdlib release: Content Truth, Download Byte Truth (HEAD + 1 KB Range), Redirect & Param Traps, SEO & JSON-LD Empty-Shell Checks, 7 Search/AI Crawler RFC 9309 Checks, `/llms.txt` hygiene, Dead Primary CTA check, deterministic `1200x630` SVG receipt cards, and shields-style README badges.
