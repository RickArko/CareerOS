# Architecture

CareerOS is small.  ~18,000 LOC of Python, no required services beyond
SQLite.  The whole thing fits in your head.

## Core invariants

1. **Markdown is the source of truth.**  Everything in `db/` is plain
   markdown with YAML frontmatter.  You can read, edit, grep, and version
   control it without CareerOS.
2. **The catalog is disposable.**  `careeros career ingest` rebuilds the
   SQLite catalog from `db/`.  Delete the catalog and re-ingest at any
   time.
3. **Configuration over hardcoded values.**  All identity, paths, and
   deployment settings flow through `careeros.config.load()`.
4. **The owner is parameterized.**  `db/<owner.slug>/` is the only
   user-specific directory; everything else (templates, lenses, examples)
   is read from config.

## Data flow

```
Filesystem (db/)
  → parser.py    scan_documents / parse_document → CareerDocument
  → store.py     CareerStore.ingest_documents    → SQLite (FTS5)
  → briefing.py  build_brief / render_brief      → CareerBrief
  → site/*       select_site_content + render    → HTML / PDF
```

## CLI structure

```
careeros (cli.py)
├── init                      # bootstraps careeros.toml + db/
└── career (career/cli.py)
    ├── init / ingest / list / search / brief / prepare / export / review / rebuild
    ├── find  (career/finder/cli.py)
    │   └── search / profile / configure / sources / history / import-url
    ├── github (career/github/cli.py)
    │   └── fetch / story / timeline / techstack / profile / recommend / manage
    ├── linkedin (career/linkedin/cli.py)
    │   └── import / compare / recommend
    ├── local (career/local/cli.py)
    │   └── upcoming / seed / check / list / areas / add
    ├── profiles (career/profiles/cli.py)
    │   └── generate / json / list
    └── site (career/site/cli.py)
        └── generate / preview / deploy / publish / unpublish / list / revoke
```

## Modules

| Module | Responsibility |
|---|---|
| `config.py` | Single source of truth for owner identity, paths, deploy settings |
| `career/parser.py` | Scan filesystem, parse frontmatter, infer metadata from path |
| `career/store.py` | SQLite catalog with FTS5 |
| `career/briefing.py` | Keyword extraction, relevance scoring, brief rendering |
| `career/models.py` | Frozen dataclasses for documents and briefs |
| `career/templates.py` | `ensure_scaffold()` writes the recommended `db/` tree |
| `career/exporter.py` | Markdown → HTML + PDF via WeasyPrint |
| `career/prepare.py` | Bootstrap resume/cover/notes drafts beside a posting |
| `career/review.py` | Round-trip markdown ⇄ DOCX for editing in Word |
| `career/explorer.py` | Interactive HTML explorer for the catalog |
| `career/site/*` | Per-job portfolio site (generator → renderer → deployer) |
| `career/finder/*` | Job discovery via Greenhouse/Lever/Ashby + URL importers |
| `career/github/*` | GitHub export parser, analyzer, visualizer, recommender |
| `career/linkedin/*` | LinkedIn export importer, comparison, recommendation |
| `career/local/*` | Local meetup tracking |
| `career/profiles/*` | Multi-lens profile variants (lenses loaded from user TOML) |

## How configuration flows

```
careeros.config.load()
        │
        ├── reads ~/.config/careeros/config.toml
        ├── reads ./careeros.toml
        └── reads CAREEROS_* env vars
                │
                v
       CareerOSConfig
        ├── owner   (name, slug, email, github, ...)
        ├── workspace (db_root, catalog_db, config_dir)
        ├── site    (bucket, domain, aws_profile)
        ├── github  (username)
        ├── finder  (config_path, state_path)
        └── linkedin (state_path)
```

Every module that needs identity or paths calls `load()` and reads from the
returned dataclass.  `owner_dir(root)` is a small helper that returns
`root / config.owner.slug` so paths like `db/<owner>/experience/...` are
built consistently.

## Path-based metadata inference

When frontmatter is absent, `parser.py` infers `kind`, `company`, and
`role` from the path:

- `db/<owner>/<section>/...` → kind from `<section>` (experience,
  accomplishments, stories, skills, resumes; everything else → profile)
- `db/jobs/<Company>/<Role>/<file>.md` → company, role from path; kind
  from filename (posting → job_posting, application → application,
  cover → cover_letter, resume → resume; otherwise job_note)
- `db/local/<Area>/<group>/...` → kind = local_group

`<owner>` is the slug from `careeros.toml`.  The parser is slug-agnostic:
any non-reserved top-level directory under `db/` is treated as an owner
namespace, so multi-owner workspaces work without code changes.

## Document kinds

- **Profile:** profile, experience, accomplishment, story, skill, resume
- **Job:** job_posting, application, cover_letter, job_note
- **Local:** local_group
- **Generic:** note (fallback)

## Forking strategy

The recommended pattern:

1. Fork the public CareerOS repo.
2. Run `careeros init` to write your `careeros.toml`.
3. Keep `db/` either gitignored (default) or in a separate private repo.
4. Pull from upstream to get new features:
   `git fetch upstream && git merge upstream/main`.

If you're sharing the repo (e.g. a public fork containing your career
data), commit `careeros.toml` but make sure your `db/` is private.
