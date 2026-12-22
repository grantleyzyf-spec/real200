# Security Policy

## Supported Versions

Only the latest `0.5.x` release line on PyPI (`real200`) and GitHub Marketplace receives security updates.

## Reporting a Vulnerability

If you discover an SSRF bypass, DNS rebinding edge case, parser DoS vector, or other security vulnerability in `real200` or the hosted checker at `https://makeplum.com/real200/`, please report it privately rather than opening a public issue:

- **Email**: `support@makeplum.com` (subject prefix: `[real200-security]`)
- **Expected Response**: Initial acknowledgment within 24–48 hours.

Please include:
1. Affected version (`real200 --version`) and execution mode (CLI, GitHub Action, MCP server, or hosted API).
2. Minimal reproduction steps or proof-of-concept payload.
3. Expected vs. actual network/parser behavior.

## Network & SSRF Design Boundary

- By default, the local CLI (`real200 check <url>`) allows checking localhost and private development URLs (e.g., `http://127.0.0.1:8000`) for pre-deploy testing.
- Passing `--public-only` (default `true` in `action.yml` and enforced unconditionally on `makeplum.com/real200/api/check` and `/real200/badge`) resolves DNS before every hop (initial URL, 301/302/307/308 redirects, download probes, `/robots.txt`, `/llms.txt`, `/en`), rejects private, loopback, link-local, multicast, unspecified, and cloud-metadata IP ranges, restricts ports to `80`/`443`, and pins the validated IP onto the TCP socket while preserving the original `Host` header and TLS SNI to mitigate DNS rebinding.
- `real200` intentionally never executes remote JavaScript and bounds response body reads.
