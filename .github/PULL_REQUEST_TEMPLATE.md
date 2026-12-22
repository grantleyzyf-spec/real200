## Summary

Describe what this pull request changes and why.

## Type of Change

- [ ] Add or update a site in `benchmarks/targets.json`
- [ ] Bug fix or false-positive fix
- [ ] New check rule or CLI / MCP enhancement
- [ ] Documentation or CI improvement

## Checklist

- [ ] Zero third-party runtime dependencies preserved (pure Python 3.9+ standard library)
- [ ] Local test suite passes (`python3 -m unittest discover -s tests -v`)
- [ ] If adding a site to `benchmarks/targets.json`, the URL is public HTTPS and belongs to an existing category
- [ ] If touching network fetching, `--public-only` SSRF & pinned-IP guards remain intact
