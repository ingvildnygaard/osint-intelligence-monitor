# Contributing

Thanks for improving the OSINT Intelligence Monitoring platform. This project values
correctness, evidence quality and operational safety over feature count.

## Before you start

- Read [ARCHITECTURE.md](ARCHITECTURE.md), [METHODOLOGY.md](METHODOLOGY.md) and
  [DATA_SOURCES.md](DATA_SOURCES.md).
- Keep the local-first, no-paid-key default intact.
- Never commit `.env`, databases, reports, logs, credentials, model files or personal data.
- Treat all collected content as untrusted.

## Development setup

```bash
scripts/setup_venv.sh
cp .env.example .env
.venv/bin/python -m osint_monitor.cli init
.venv/bin/pre-commit install
```

Run the checks before opening a pull request:

```bash
.venv/bin/ruff format src tests app.py
.venv/bin/ruff check src tests app.py
.venv/bin/mypy src tests scripts
.venv/bin/python -m pytest -q
```

## Code style

- Python 3.11+ syntax, `from __future__ import annotations`.
- Line length 100; Ruff with `E,F,I,B,UP,SIM,RUF`.
- Full type annotations; mypy is strict for `src`, `tests` and `scripts`.
- Prefer small functions with explicit error handling.
- No `eval`, `exec`, `pickle`, `shell=True` or `os.system` in the runtime path.
- Do not log secrets, tokens or full article bodies.
- Use `get_logger(__name__)` and structured event names.

## Tests

- Add a regression test for every bug fix.
- Mock network calls; do not depend on live APIs in the automated suite.
- Test failure paths, not only success paths.
- Keep tests deterministic and fast.
- If you add a source, add a parser/normalisation test with a realistic fixture.

## Adding a source

1. Add an entry to `config/sources.yaml` with `id`, `name`, `category`, `type`, `url`,
   `country`, `topics`, `reliability`, `enabled` and `notes`.
2. Add metadata in `src/osint_monitor/research/source_registry.py` if it is a new id.
3. Run `python scripts/check_sources.py --live`.
4. Run `osint init` to sync the registry.
5. Run `osint collect` and confirm items are stored with original URLs.
6. Update `DATA_SOURCES.md` and `DEVELOPMENT_PROGRESS.md`.
7. If the source needs a new parser, implement a collector and register it in
   `collectors/registry.py`.

Respect robots rules, terms of service and rate limits. Do not add sources that require
circumventing authentication or paywalls.

## Adding a topic

1. Add the topic id, label, keywords and weights to `config/topics.yaml`.
2. Check that classification still behaves sensibly on a sample.
3. Add or update tests for the classifier.
4. Update `DATA_SOURCES.md` or `METHODOLOGY.md` if the taxonomy description changes.

## Adding a search provider

Implement `SearchProvider` in `research/search_provider.py`, declare its capabilities and
authentication requirements, and add it to `build_default_providers`. Tests must cover
empty results, HTTP errors and malformed payloads. Update `DATA_SOURCES.md`.

## Adding an AI provider

Implement `AIProvider` in `intelligence/ai_provider.py`, including `generate`,
`generate_structured`, `available` and a stable label. Never make a paid provider the
default. All output must be schema-validated; failures must be recorded, not replaced with
invented text. Add tests for unavailable, invalid-JSON and valid-output paths.

## Adding a report section

Edit `reporting/daily_report.py`, keep the 15-section structure coherent, and add a test
that asserts the heading and the insufficient-evidence behaviour. Update
`ARCHITECTURE.md` if the structure changes.

## Commit messages

Use an imperative subject and explain the why:

```text
Fix implausible future dates from Crossref metadata

Reject timestamps more than seven days ahead, normalise existing rows, and
add a regression test so the collection-volume chart cannot show years 2116+.
```

Group related changes. Do not commit generated data, reports, caches or secrets.

## Security and privacy

- Do not include real personal data, private research, credentials or tokens in issues,
  commits or test fixtures.
- Use synthetic domains and example.com addresses in tests.
- Report a vulnerability privately to the maintainers rather than opening a public issue
  with exploit details.
- If you find a source leaking private data, remove it from the catalog and document why.

## Documentation

- Update the relevant document in the same change as the code.
- Keep commands copy-pasteable and use `.venv/bin/...` paths.
- Record verification dates and actual results; do not claim untested behaviour.
- Screenshots must come from the real dashboard.

## Review checklist

- [ ] The change is focused and does not rewrite working modules unnecessarily.
- [ ] Tests pass; new behaviour has coverage.
- [ ] Ruff and mypy pass.
- [ ] No secrets, databases, logs or reports are staged.
- [ ] Documentation and `DEVELOPMENT_PROGRESS.md` are updated.
- [ ] Failure modes are explicit; no fabricated AI or research output.
- [ ] Source links and attribution remain intact.

## License

By contributing, you agree that your contribution is licensed under the MIT License in
[LICENSE](LICENSE).
