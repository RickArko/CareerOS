# Contributing to CareerOS

Thanks for your interest in CareerOS.  The project is small and pragmatic; we
keep it that way deliberately.

## Ground rules

1. **Local-first stays local-first.**  No required cloud dependencies in core
   modules.  S3 / boto3 stay in the optional `[site]` extra.
2. **Markdown is the source of truth.**  SQLite is a disposable index.  Any
   feature that requires the catalog must be re-buildable from `careeros career ingest`.
3. **Configuration over hardcoded values.**  No personal names, paths, or
   bucket names in code.  Always read from `careeros.config.load()`.
4. **Type-checked.**  Strict mypy passes.  New code must be typed.
5. **Tested.**  New features need pytest coverage.  We prefer tests that hit
   real markdown fixtures over heavy mocking.

## Development setup

```bash
git clone https://github.com/yourusername/CareerOS.git
cd CareerOS
uv sync
uv run pre-commit install
uv run pytest
```

## Running checks

```bash
uv run ruff check src/        # lint
uv run ruff format src/       # format
uv run mypy src/              # type-check
uv run pytest                 # tests
uv run pre-commit run --all-files
```

## Pull requests

- One logical change per PR.  If you find yourself splitting commits to
  describe two things, that is a sign it should be two PRs.
- Update tests in the same commit as the code change.
- If you change a CLI flag, update the README's command table.
- Run `uv run pre-commit run --all-files` before pushing.

## Adding a new feature

The general shape is:

1. Add a module under `src/careeros/career/<area>/`.
2. Wire its Typer app into `src/careeros/career/cli.py`.
3. Add tests under `tests/`.
4. Add a row to the README command table.

If your feature needs configuration, extend `careeros.config.CareerOSConfig`
and document the new fields in `careeros.example.toml` and
`docs/configuration.md`.

## What we will not merge

- Hardcoded references to specific people, companies, or domains.
- Required network calls in core modules (parser, store, briefing).
- New top-level dependencies without a clear justification.

## Reporting issues

Please include:

- CareerOS version (`uv run careeros --version`)
- Python version
- Operating system
- Minimal reproducer (a small markdown fixture is ideal)
