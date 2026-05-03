# Example workspace — Jane Doe

A small, fully-anonymized CareerOS workspace.  Use it to:

- See the recommended directory shape.
- Try out commands without populating your own data.
- Copy-paste templates into your own `db/<owner>/`.

## Run it locally

```bash
cd examples/jane-doe
uv run careeros career ingest --root db
uv run careeros career list
uv run careeros career search "forecasting"
uv run careeros career brief db/jobs/Acme/Senior-Engineer/posting.md
uv run careeros career site preview db/jobs/Acme/Senior-Engineer/posting.md
```

The example uses a sibling `careeros.toml` at the top of this directory, so
running commands from inside `examples/jane-doe/` picks up Jane's identity
(`owner.slug = "jane"`).

## What's here

```
db/
├── jane/                          # owner namespace
│   ├── profile.md                 # one-line positioning
│   ├── positioning.md             # narratives by role variant
│   ├── experience/                # one file per role
│   ├── accomplishments/           # atomic wins (resume-bullet-sized)
│   ├── stories/                   # STAR interview stories
│   ├── skills/                    # tagged skills with evidence
│   ├── resumes/                   # base resume markdown
│   └── profiles/lenses.toml       # how to reframe per audience
└── jobs/
    └── Acme/Senior-Engineer/
        ├── posting.md             # the role
        ├── application.md         # tailoring plan
        ├── resume.md              # tailored resume markdown
        └── cover_letter.md        # tailored cover letter
```
