# Contributing to `real200`

## Submit Your Site to the Daily Public Truth Index

Want your open-source project, documentation hub, or indie web product tracked every day at `01:17 UTC` on the public `real200` Truth Index (and mirrored to `makeplum.com/real200`)?

1. Edit [`benchmarks/targets.json`](benchmarks/targets.json) and add one JSON entry:

```json
{"name": "Your Project", "url": "https://yoursite.com/", "category": "Indie & Creator Tools"}
```

2. Allowed categories:
   - `AI Labs & Docs`
   - `Open-Source Frameworks`
   - `Cloud & Dev Infra`
   - `Indie & Creator Tools`

3. Requirements:
   - Public HTTPS URL (no login wall required to reach the landing page).
   - Valid JSON (verify with `python3 -m json.tool benchmarks/targets.json > /dev/null`).
   - Run `python3 -m unittest discover -s tests -v` if you also touched Python code.

4. Open a Pull Request (or use the **Submit Site to Truth Index** Issue template if you prefer not to fork).

## Local Development

`real200` enforces a strict **zero third-party dependency** rule in its core package. All checks, SVG rendering, benchmark orchestration, and unit tests must run on stock Python 3.9+ standard library.
