# Personalizing CareerOS

CareerOS is a template.  This page documents the exact process for turning
that template into your own working career OS.

There are two flavors of personalization:

1. **Fork to a new private repo** (recommended for most users — your career
   data stays out of the public template).
2. **Personal branch in your fork of the template** (what the upstream
   maintainer does — see the `rarko` branch in this repo for a worked
   example).

Both workflows share the same six steps.  The branch flavor just keeps the
clean `main` and your filled-in personal copy in the same repo.

## The six steps

1. Fork or branch
2. Run `careeros init`
3. Decide whether to commit `db/`
4. Drop in your materials
5. Ingest
6. Tailor lenses (optional)

Time required: ~15 minutes for steps 1–5, then incremental as you accumulate
evidence.

---

## 1. Fork or branch

### Option A — fork to a new repo (most users)

```bash
# On GitHub: click "Fork" on the CareerOS repo, then:
git clone git@github.com:<you>/CareerOS.git my-career-os
cd my-career-os

# Pin the upstream so you can pull updates later
git remote add upstream https://github.com/<upstream-org>/CareerOS.git
```

If your fork is **private**, you can commit `db/` directly.  If it's
**public**, you almost certainly want to keep `db/` gitignored (the
default).

### Option B — personal branch (what the maintainer does)

```bash
git clone git@github.com:<upstream-org>/CareerOS.git
cd CareerOS

# Create a branch named after your slug
git checkout -b <your-slug>
```

This is what the `rarko` branch in this repo demonstrates: `main` is the
clean template, `rarko` is the maintainer's filled-in instance.

---

## 2. Run `careeros init`

`careeros init` writes a `careeros.toml` in the current directory and
scaffolds the recommended `db/<slug>/...` tree.

```bash
uv sync
uv run careeros init
# Prompts:
#   Your display name [Jane Doe]: Rick Arko
#   Workspace slug [rarko]: rarko
#   Email (optional): rick@example.com
#   GitHub username (optional): RickArko
#   LinkedIn vanity slug (optional): rickarko
```

Or non-interactively:

```bash
uv run careeros init --yes \
  --name "Rick Arko" \
  --slug rarko \
  --email rick@example.com \
  --github RickArko \
  --linkedin rickarko
```

After this you have:

- `careeros.toml` — your identity and config
- `db/<slug>/` — empty profile templates (profile.md, positioning.md,
  experience/, accomplishments/, stories/, skills/)
- `db/jobs/` — empty job workspace with a posting/application template
- `db/local/` — empty local-meetup workspace

Re-running `careeros init` requires `--force` and will overwrite the
existing `careeros.toml`; existing workspace files are kept by default.

---

## 3. Decide whether to commit `db/`

The default `.gitignore` excludes `db/`.  This is the safe default for a
public fork.  Three common patterns:

| Pattern | What to do | When |
|---|---|---|
| **Public template, private workspace** | Keep `.gitignore` as-is.  Don't commit `db/`.  Optionally back up `db/` to a private repo or local backup. | Public fork or branch on a public repo. |
| **Private fork, committed workspace** | Edit `.gitignore` on your fork's main branch: remove the `db/` line.  Commit your workspace freely. | Private fork. |
| **Public template, personal branch with workspace** | On the personal branch only, edit `.gitignore` to remove the `db/` line.  Keep the public branches gitignoring `db/`.  This is the `rarko`-branch pattern. | You want a public template AND a worked example in the same repo. |

For pattern 3, the easiest way to keep the two branches' .gitignore from
constantly conflicting is to use a `.gitignore` change as the first commit
on your personal branch and never touch it on `main`.

### Edit .gitignore for personal branches

If you're on the personal-branch pattern (`rarko` style), edit `.gitignore`
on the personal branch only:

```diff
-# Local workspace — your career data is private; keep it out of git
-# Fork users should either gitignore db/ entirely or use a private fork.
-db/
+# (db/ tracked on this personal branch)
 !examples/
```

Don't merge this change back into `main`.

---

## 4. Drop in your materials

The recommended directory shape:

```
db/<your-slug>/
├── profile.md          # one-line positioning + role variants
├── positioning.md      # narratives for each role variant
├── experience/         # one .md per role
├── accomplishments/    # atomic wins, resume-bullet-sized
├── stories/            # STAR-shaped interview stories
├── skills/             # tagged skills with evidence links
└── resumes/            # base resume markdown (optional)
```

Each file gets YAML frontmatter so the parser can index it.  Minimum:

```markdown
---
title: Cut deploy time 7× at Acme
kind: accomplishment
company: Acme Corp
role: Senior Backend Engineer
tags:
  - reliability
  - leadership
---
# Accomplishment
Took deploy from 30m to 4m over four quarters...
```

Frontmatter keys the parser uses:

- `title`, `kind`, `company`, `role`, `status`, `tags` (plus `skills` as a tag alias)
- Anything else you write is preserved as metadata but not used for inference

If you omit frontmatter, the parser infers `kind` from the directory and
`company`/`role` from path components under `db/jobs/`.

### Templates you can copy from

- The init scaffold drops `_template.md` files in each section.
- [`examples/jane-doe/db/jane/`](../examples/jane-doe/db/jane/) — anonymized
  sample.
- The `rarko` branch in this repo — fully populated, real-data example.

### Importing existing data

If you already have data on LinkedIn or GitHub, the import flow saves
hours:

```bash
# LinkedIn — request your data export from
# https://www.linkedin.com/mypreferences/d/download-my-data, then:
uv run careeros career linkedin import ~/Downloads/Basic_LinkedInDataExport.zip

# GitHub — request from https://github.com/settings/admin/data_export, then:
uv run careeros career github fetch --export ~/Downloads/<your-username>-export.zip
```

Both commands write into `db/<your-slug>/` using the configured slug — they
do NOT pollute someone else's workspace.

---

## 5. Ingest

```bash
uv run careeros career ingest
uv run careeros career stats
uv run careeros career list
uv run careeros career search "your-keyword"
```

`ingest` is idempotent.  Re-run it any time you change `db/`.

---

## 6. Tailor lenses (optional but recommended)

Profile lenses control how the resume generator presents your data.  By
default CareerOS uses a single generic lens; tailoring lenses is what makes
the multi-resume / multi-variant flow actually useful.

Create `db/<your-slug>/profiles/lenses.toml`:

```toml
[[lens]]
id        = "ic"
name      = "IC / Senior Engineer"
color     = "#4a9eff"
filename  = "Rick_Arko_Resume_IC"
best_for  = "Senior IC, Staff IC roles"
headline  = "Senior Backend Engineer — Distributed Systems"
summary   = "Three sentences about who you are at this audience."

skills_emphasized = ["Python", "Kafka", "Postgres"]
skills_other      = ["FastAPI", "Kubernetes", "Terraform"]

[[lens.metrics]]
label = "Years Experience"
query = "years_experience"        # computed from db/

[[lens.metrics]]
label = "ML Services Built"
query = "ml_services"             # computed from db/

[[lens.metrics]]
label = "Forecast Error"
query = "static:reduced 50%"      # static text

[[lens.experience_reframes]]
company_match  = "acme"
title_override = "Staff Engineer — Founding Platform Team"
company_label  = "Acme Corp ($1B revenue)"
```

Two complete examples:

- [`examples/jane-doe/db/jane/profiles/lenses.toml`](../examples/jane-doe/db/jane/profiles/lenses.toml) — minimal two-lens setup.
- The `rarko` branch's `db/rarko/profiles/lenses.toml` — four-lens setup with
  reframes for multiple companies and audience types.

Generate the comparison page:

```bash
uv run careeros career profiles generate
# → db/<slug>/profile-comparison.html
```

---

## Day-to-day after personalization

```bash
# Drop a posting, generate drafts
mkdir -p db/jobs/Acme/Senior-Engineer
$EDITOR db/jobs/Acme/Senior-Engineer/posting.md
uv run careeros career prepare db/jobs/Acme/Senior-Engineer/posting.md

# Edit, render PDFs, optionally ship a per-job site
$EDITOR db/jobs/Acme/Senior-Engineer/resume.md
uv run careeros career export db/jobs/Acme/Senior-Engineer/resume.md
uv run careeros career site preview db/jobs/Acme/Senior-Engineer/posting.md
```

See [`workflow.md`](workflow.md) for the recommended daily/weekly habits.

---

## Pulling upstream updates

You'll want CareerOS bug fixes and new features without giving up your
personalization.

### Fork pattern

```bash
git fetch upstream
git merge upstream/main
# Resolve conflicts (rare; usually just careeros.toml or .gitignore)
```

### Personal-branch pattern (rarko-style)

```bash
git checkout main
git pull origin main         # if main tracks the upstream
git checkout <your-slug>
git rebase main              # replay personalization on top of new main
# Or: git merge main         # preserves history but adds merge commits
```

Your `careeros.toml` and `db/` should usually merge cleanly because
upstream changes never touch them.  The most common conflict point is
`.gitignore` (because the personal branch un-ignores `db/`).

---

## Troubleshooting

### `careeros career ingest` finds zero documents

Check `careeros.toml` — `workspace.db_root` should match where your data
lives (default `db`).  Run `careeros career list --kind profile` to see if
anything's indexed.

### Wrong slug picks up

The owner slug comes from `careeros.toml` first, then `CAREEROS_OWNER_SLUG`
env var.  Echo `CAREEROS_OWNER_SLUG` to make sure no stale env var is set.

### Brief picks the wrong evidence

That's a content problem, not a config problem.  Add more specific tags to
your accomplishments / stories so the keyword overlap with the posting is
sharper.  Re-ingest.

### Tests fail after personalizing

You shouldn't be running pytest against your personal `db/` — the test
suite uses its own fixtures.  If you've added new code, run `uv run pytest`
from the repo root.

---

## What `rarko` looks like

The `rarko` branch on this repo is the maintainer's filled-in CareerOS.
Inspecting it is the fastest way to see what a populated workspace looks
like:

```bash
git checkout rarko
ls db/rarko/
cat careeros.toml
cat db/rarko/profiles/lenses.toml
```

Then `git checkout main` to return to the clean template.

The `rarko` branch is updated as the maintainer adds evidence; treat it as
a living example, not as something you should base your slug name or
content on.
