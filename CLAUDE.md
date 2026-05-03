# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this repository.

## Build & Run

```bash
uv sync                                    # install deps
uv run careeros init                       # scaffold careeros.toml + db/ workspace
uv run careeros career ingest              # parse markdown → SQLite
uv run careeros career search <query>      # FTS5 search
uv run careeros career brief <target>      # generate relevance brief
uv run careeros career find search         # discover + score + save jobs
uv run careeros career site generate <p>   # generate per-job site
uv run careeros career site deploy  <p>    # deploy with pre-signed URL (TTL-capped)
uv run careeros career site publish <p>    # publish to durable subdomain
```

`cos` is an alias for `careeros`.

## Testing & Linting

```bash
uv run pytest                              # all tests
uv run pytest tests/test_career_parser.py  # one file
uv run ruff check src/                     # lint
uv run ruff format src/                    # format
uv run mypy src/                           # type-check
pre-commit run --all-files
```

pytest is configured with `-v --tb=short` in `pyproject.toml`.

## Architecture

CareerOS is a local-first career knowledge base.  Markdown files in `db/` are
the system of record; SQLite is a disposable search index rebuilt via
`ingest`.

### Data flow

```
Filesystem (db/)
  → parser.py    scan_documents / parse_document  → CareerDocument
  → store.py     CareerStore.ingest_documents     → SQLite (FTS5)
  → briefing.py  build_brief / render_brief       → CareerBrief
```

### CLI structure

`careeros.cli:app` is the Typer root (`careeros` / `cos`).  The `career`
subcommand group lives in `careeros.career.cli` and is registered via
`app.add_typer`.

### Configuration

All identity, paths, and deployment settings flow through
`careeros.config.load()`, which reads from `careeros.toml`, env vars, and
defaults.  **Never hardcode owner names, slugs, bucket names, or domains.**

The `owner.slug` controls the workspace namespace under `db/`.  In the
original (pre-extraction) codebase this was hardcoded to `rarko`; it is now
read from config wherever the parser, mapper, store, or template touches it.

### Key modules

| Module | Responsibility |
|--------|---------------|
| `config.py` | Single source of truth for owner identity, paths, deploy settings |
| `career/parser.py` | Scan filesystem, parse frontmatter, infer metadata from path conventions |
| `career/store.py` | SQLite catalog with FTS5; ingest, search, list, prune |
| `career/briefing.py` | Keyword extraction, relevance scoring, brief rendering |
| `career/models.py` | Frozen dataclasses for documents / briefs |
| `career/templates.py` | `ensure_scaffold()` creates the recommended `db/` tree from owner config |
| `career/site/*` | Per-job portfolio site: generator, renderer, deployer, registry |
| `career/finder/*` | Job discovery (Greenhouse, Lever, Ashby) + URL importers |
| `career/github/*` | GitHub export parsing, analysis, visualizations, recommendations |
| `career/linkedin/*` | LinkedIn data integration |
| `career/local/*` | Local meetup tracking |
| `career/profiles/*` | Multi-lens profile variants (loaded from user's lenses.toml) |

### Document kinds

- **Profile:** profile, experience, accomplishment, story, skill, resume
- **Job:** job_posting, application, cover_letter, job_note

## Code style

- Python 3.10+, line length 88, double quotes, ruff for lint+format
- Strict mypy (`disallow_untyped_decorators: false` for Typer)
- Pre-commit runs ruff, mypy, bandit on `src/`; lighter hooks elsewhere

## Things to keep in mind

- The package is `careeros`, not `rickos`.  Imports look like
  `from careeros.career.parser import scan_documents`.
- The CLI is `careeros` (alias `cos`).
- Personal data lives under `db/<owner.slug>/`; do not assume a specific
  slug name.
- `examples/jane-doe/` is the canonical example workspace.  Keep it
  self-contained and free of real personal data.
