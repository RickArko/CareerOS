"""Scaffold templates for the local career knowledge base.

The original codebase shipped these templates with hardcoded personal copy.
The public version expands ``{owner_name}`` and ``{owner_slug}`` placeholders
from :mod:`careeros.config` so the scaffold reads as the user, not the
upstream author.
"""

from __future__ import annotations

from pathlib import Path

from careeros.config import OwnerConfig
from careeros.config import load as load_config

# Templates use ``{slug}`` for the owner namespace and ``{name}`` for the
# display name.  Keep the rest of the copy generic and aspirational.
SCAFFOLD_TEMPLATES: dict[str, str] = {
    "{slug}/profile.md": """---
title: {name} Profile
kind: profile
tags:
  - positioning
  - summary
---
# {name}

## Positioning
- One-line description of how you want to be understood.

## Target Narratives
- The kinds of roles you're optimizing for.

## Differentiators
- What you bring that others don't.
""",
    "{slug}/positioning.md": """---
title: Career Positioning
kind: profile
tags:
  - narrative
  - targeting
---
# Career Positioning

## Core Thesis
Write the one-paragraph version of how you want to be understood in interviews.

## Role Variants
- Variant A: who it targets, what story you tell.
- Variant B: ditto.
- Variant C: ditto.
""",
    "{slug}/experience/_template.md": """---
title: Example Experience Entry
kind: experience
company: Company Name
role: Your Role Title
status: active
tags:
  - skill-1
  - skill-2
  - skill-3
---
# Situation

Describe the business context, scale, and constraints.

# Work

- What you designed
- What you shipped
- What decisions you drove

# Impact

- Metrics, revenue, scale, efficiency, quality, or risk reduction
""",
    "{slug}/accomplishments/_template.md": """---
title: Example Accomplishment
kind: accomplishment
company: Company Name
role: Your Role Title
tags:
  - impact
  - leadership
---
# Accomplishment

One atomic win.  Keep it small enough that it can become a resume bullet.

# Evidence

- Baseline
- Action
- Result

# Reuse Ideas

- Resume bullet
- Interview story
- Cover letter proof point
""",
    "{slug}/stories/_template.md": """---
title: Example STAR Story
kind: story
company: Company Name
role: Your Role Title
tags:
  - leadership
  - conflict
  - execution
---
# Situation

# Task

# Action

# Result

# Themes

- What this story proves about you
""",
    "{slug}/skills/_template.md": """---
title: Example Skill
kind: skill
tags:
  - skill-tag
---
# Skill Summary

Describe where you used this skill, what level you operate at, and what evidence supports it.

# Tools

- Tool 1
- Tool 2

# Example Evidence

- Link or mention the strongest accomplishment and story files
""",
    "jobs/README.md": """# Jobs Workspace

Recommended layout:

- `jobs/<Company>/posting.md`
- `jobs/<Company>/application.md`
- `jobs/<Company>/notes.md`
- `jobs/<Company>/<Role>/...` when you want multiple roles per company
""",
    "jobs/_templates/posting.md": """---
title: Example Job Posting
kind: job_posting
company: Company Name
role: Senior Engineer
status: scouting
tags:
  - role-tag
---
# Posting

Paste the job posting or summarize the role here.

# What Looks Important

- Responsibilities
- Must-have skills
- Keywords to mirror
""",
    "jobs/_templates/application.md": """---
title: Example Application
kind: application
company: Company Name
role: Senior Engineer
status: drafting
tags:
  - application
  - tailoring
---
# Application Plan

## Assets
- Resume version:
- Cover letter:
- Portfolio / links:

## Tailoring Notes
- Narrative to emphasize
- Evidence to include
- Risks or gaps to address

## Process
- Recruiter / contact:
- Next step:
- Deadline:
""",
    "local/_about.md": """---
title: Local Groups Directory
kind: note
tags:
  - networking
  - meetups
---
# Local Groups

Organized by area code: `local/<AREA>/<group-slug>/group.md`

## Areas
- Add the cities or regions you want to track.

## Adding a Group
Create `local/<AREA>/<slug>/group.md` with YAML frontmatter.
Run `careeros career local add` for the template.
""",
}


def _render(template_key: str, owner: OwnerConfig) -> tuple[str, str]:
    """Expand ``{slug}`` and ``{name}`` placeholders in path and content."""

    return (
        template_key.format(slug=owner.slug, name=owner.name),
        SCAFFOLD_TEMPLATES[template_key].format(slug=owner.slug, name=owner.name),
    )


def ensure_scaffold(
    root: Path,
    *,
    force: bool = False,
    owner: OwnerConfig | None = None,
) -> tuple[list[Path], list[Path]]:
    """Create the recommended db/ scaffold without overwriting local work."""

    root = root.expanduser()
    if owner is None:
        owner = load_config().owner

    created: list[Path] = []
    skipped: list[Path] = []

    for template_key in SCAFFOLD_TEMPLATES:
        rel_path, content = _render(template_key, owner)
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not force:
            skipped.append(path)
            continue
        path.write_text(content, encoding="utf-8")
        created.append(path)

    return created, skipped
