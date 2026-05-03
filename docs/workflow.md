# Recommended workflow

CareerOS rewards a small daily habit: drop atomic evidence into the
workspace as it happens, so when a job posting shows up you have something
to tailor a resume from.

## Daily / weekly

- **Atomic evidence first.**  When you do something interesting at work,
  write a one-page accomplishment under `db/<owner>/accomplishments/`.
  Frontmatter at the top, narrative below.  Keep each file small — one
  resume bullet's worth.
- **Stories, separately.**  STAR-shaped interview stories live under
  `db/<owner>/stories/`.  They reuse the same evidence but format it for
  speech.
- **Skills with evidence.**  When you pick up a new tool or technique, add
  a `skills/<name>.md` that cross-links the strongest accomplishments.
- **Re-ingest after edits.**  `careeros career ingest`.  It's idempotent
  and fast.

## When a posting shows up

```bash
# 1. Drop the posting into a job folder
mkdir -p db/jobs/Acme/Senior-Engineer
cat > db/jobs/Acme/Senior-Engineer/posting.md  # frontmatter + body

# 2. Bootstrap the application drafts
careeros career prepare db/jobs/Acme/Senior-Engineer/posting.md
# → application.md, resume.md, cover_letter.md, notes.md, brief.md

# 3. Skim the brief for what evidence the briefing engine matched
cat db/jobs/Acme/Senior-Engineer/brief.md

# 4. Edit resume.md and cover_letter.md
$EDITOR db/jobs/Acme/Senior-Engineer/resume.md

# 5. Render PDF + HTML for sending
careeros career export db/jobs/Acme/Senior-Engineer/resume.md
careeros career export db/jobs/Acme/Senior-Engineer/cover_letter.md

# 6. Optional: build a per-job portfolio site
careeros career site preview db/jobs/Acme/Senior-Engineer/posting.md
careeros career site deploy  db/jobs/Acme/Senior-Engineer/posting.md
```

## Reviewing in Word / Google Docs

If you prefer to edit in Word, the `review` flow round-trips through DOCX:

```bash
careeros career review db/jobs/Acme/Senior-Engineer    # exports to .docx
$EDITOR_OF_CHOICE db/jobs/Acme/Senior-Engineer/resume.docx
careeros career rebuild db/jobs/Acme/Senior-Engineer    # imports + regens
```

`rebuild` auto-imports `.docx` files newer than their `.md` counterparts.

## Discovering jobs (optional)

`careeros career find` searches configured Greenhouse / Lever / Ashby
boards for postings that match your profile keywords.

```bash
careeros career find configure   # prints setup instructions
careeros career find profile     # show the keywords extracted from your db/
careeros career find search      # discover + score + save matches
careeros career find import-url --from-file urls.yml  # bulk-import LinkedIn URLs
```

## Multiple owners

The workspace shape supports multiple owner slugs side-by-side, e.g. if
you're maintaining a CareerOS for yourself and a partner:

```
db/
├── jane/...
├── alex/...
└── jobs/
```

Switch identity by changing `careeros.toml` or by exporting
`CAREEROS_OWNER_SLUG=alex` for one command.
