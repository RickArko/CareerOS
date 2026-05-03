# Configuration

CareerOS reads configuration in this order, with later sources overriding
earlier ones:

1. Built-in defaults
2. `~/.config/careeros/config.toml` (or `~/.careeros/config.toml`)
3. `./careeros.toml` (project-local — discovered by walking up from `cwd`)
4. `CAREEROS_*` environment variables

The `careeros init` command writes a project-local `careeros.toml` for you.

## Schema

```toml
[owner]
name             = "Jane Doe"           # display name on resumes / sites
slug             = "jane"               # workspace dir name under db/
email            = "jane@example.com"
github           = "janedoe"
linkedin         = "janedoe"
website          = "https://example.com"
location         = "San Francisco, CA"
resume_filename  = "jane-doe-resume.pdf"  # default: "<slug>-resume.pdf"

[workspace]
db_root     = "db"                                  # markdown workspace root
catalog_db  = "~/.careeros/career/career.db"        # SQLite catalog
config_dir  = "~/.careeros"                         # per-tool state dir

[site]
bucket      = "your-careeros-sites"  # S3 bucket for site deploy
domain      = "careers.example.com"  # apex domain for `site publish`
aws_profile = "careeros"

[github]
username = "janedoe"

[finder]
config_path = "~/.careeros/career/finder.toml"
state_path  = "~/.careeros/career/finder_state.json"

[linkedin]
state_path = "~/.careeros/career/linkedin_state.json"
```

Every field is optional except `owner.name` and `owner.slug` (which default
to `"CareerOS User"` and `"me"` respectively).

## Environment variables

Each setting can be overridden with an env var:

| Setting | Variable |
|---|---|
| `owner.name` | `CAREEROS_OWNER_NAME` |
| `owner.slug` | `CAREEROS_OWNER_SLUG` |
| `owner.email` | `CAREEROS_OWNER_EMAIL` |
| `owner.github` | `CAREEROS_OWNER_GITHUB` |
| `owner.linkedin` | `CAREEROS_OWNER_LINKEDIN` |
| `owner.website` | `CAREEROS_OWNER_WEBSITE` |
| `owner.location` | `CAREEROS_OWNER_LOCATION` |
| `owner.resume_filename` | `CAREEROS_RESUME_FILENAME` |
| `workspace.db_root` | `CAREEROS_DB_ROOT` |
| `workspace.catalog_db` | `CAREEROS_CATALOG_DB` |
| `workspace.config_dir` | `CAREEROS_CONFIG_DIR` |
| `site.bucket` | `CAREEROS_SITE_BUCKET` |
| `site.domain` | `CAREEROS_SITE_DOMAIN` |
| `site.aws_profile` | `AWS_PROFILE` |
| `github.username` | `CAREEROS_GITHUB_USERNAME` |
| `finder.config_path` | `CAREEROS_FINDER_CONFIG` |
| `finder.state_path` | `CAREEROS_FINDER_STATE` |
| `linkedin.state_path` | `CAREEROS_LINKEDIN_STATE` |
| (project config path) | `CAREEROS_CONFIG` |

## The owner slug

`owner.slug` is the workspace directory name under `db/`.  All profile
materials — experience, accomplishments, stories, skills, lenses — live
under `db/{owner.slug}/...`.

The slug must be a single token (alphanumerics + hyphens).  It does not
need to match `owner.name`.  Common patterns:

- `me` (the default — fine for most uses)
- First initial + last name: `jdoe`
- Just first name: `jane`
- Some tagged version of your handle: `jane-2026`

Once you've ingested with one slug, changing it requires either re-ingesting
or moving the directory.

## Profile lenses

Lenses are loaded from `db/{owner.slug}/profiles/lenses.toml`.  See
[`examples/jane-doe/db/jane/profiles/lenses.toml`](../examples/jane-doe/db/jane/profiles/lenses.toml)
for a working example with two variants.

Each lens controls how the resume generator presents your data — the
headline, summary, emphasized skills, per-company title overrides, and
which set of metrics to show.

If no `lenses.toml` exists, a single generic default lens is used.

## Site deployment

Site `publish` and `deploy` need:

- `site.bucket` — an S3 bucket you own
- `site.domain` — the apex domain (so per-job sites land at `acme.example.com`)
- `aws_profile` — IAM credentials with `s3:PutObject` on the bucket

CloudFront / Route 53 wiring is out of scope for CareerOS itself.  See
[`docs/deployment.md`](deployment.md) for a recommended setup.

## GitHub integration

`careeros career github fetch` needs:

- `github.username` in `careeros.toml`
- A GitHub data export (request from
  https://github.com/settings/admin/data_export) — `careeros career github
  fetch --export <path>.zip`
- Optionally, `GITHUB_TOKEN` env for live API enrichment

Without an export, only public-API enrichment runs.

## Finder (job discovery)

`careeros career find search` needs `~/.careeros/career/finder.toml` (or
the path from `finder.config_path`):

```toml
[finder]
min_relevance = 0.3
max_results_per_source = 25
remote_ok = true

[sources.greenhouse]
enabled = true
boards = ["acme", "globex", "stripe"]

[sources.lever]
enabled = true
companies = ["initech"]

[sources.ashby]
enabled = true
companies = ["acme-corp"]
```

`careeros career find configure` prints setup instructions.
