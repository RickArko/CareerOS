"""Tech stack extraction and visualization from GitHub profile data."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from careeros.config import owner_dir

from .models import GitHubProfile, GitHubRepo, TechItem

logger = logging.getLogger(__name__)

_TEMPLATES_DIR = Path(__file__).parent / "templates"

# ---------------------------------------------------------------------------
# Known tech → category mapping
# ---------------------------------------------------------------------------

TECH_CATEGORIES: dict[str, str] = {
    # Frameworks
    "pytorch": "framework",
    "tensorflow": "framework",
    "react": "framework",
    "fastapi": "framework",
    "django": "framework",
    "flask": "framework",
    "vue": "framework",
    "angular": "framework",
    "svelte": "framework",
    "nextjs": "framework",
    "nuxt": "framework",
    "express": "framework",
    "spring": "framework",
    "rails": "framework",
    "laravel": "framework",
    "scikit-learn": "framework",
    "sklearn": "framework",
    "keras": "framework",
    "jax": "framework",
    "transformers": "framework",
    "huggingface": "framework",
    "langchain": "framework",
    "streamlit": "framework",
    "gradio": "framework",
    "typer": "framework",
    "pydantic": "framework",
    "sqlalchemy": "framework",
    "pandas": "framework",
    "numpy": "framework",
    "scipy": "framework",
    "matplotlib": "framework",
    "seaborn": "framework",
    "plotly": "framework",
    "dbt": "framework",
    "airflow": "framework",
    "prefect": "framework",
    "dagster": "framework",
    "mlflow": "framework",
    "wandb": "framework",
    "ray": "framework",
    "dask": "framework",
    "spark": "framework",
    "pyspark": "framework",
    "polars": "framework",
    "pytest": "framework",
    "jest": "framework",
    "tailwindcss": "framework",
    "bootstrap": "framework",
    "electron": "framework",
    "tauri": "framework",
    "gin": "framework",
    "fiber": "framework",
    "actix": "framework",
    "rocket": "framework",
    "tokio": "framework",
    # Libraries
    "requests": "library",
    "httpx": "library",
    "aiohttp": "library",
    "celery": "library",
    "beautifulsoup": "library",
    "scrapy": "library",
    "pillow": "library",
    "opencv": "library",
    "spacy": "library",
    "nltk": "library",
    "gensim": "library",
    "xgboost": "library",
    "lightgbm": "library",
    "catboost": "library",
    "optuna": "library",
    "click": "library",
    "rich": "library",
    "arrow": "library",
    "jinja2": "library",
    "boto3": "library",
    "lodash": "library",
    "axios": "library",
    "d3": "library",
    "three.js": "library",
    "socket.io": "library",
    # Tools
    "docker": "tool",
    "git": "tool",
    "postgresql": "tool",
    "postgres": "tool",
    "mysql": "tool",
    "sqlite": "tool",
    "redis": "tool",
    "mongodb": "tool",
    "elasticsearch": "tool",
    "grafana": "tool",
    "prometheus": "tool",
    "nginx": "tool",
    "terraform": "tool",
    "ansible": "tool",
    "jenkins": "tool",
    "webpack": "tool",
    "vite": "tool",
    "esbuild": "tool",
    "npm": "tool",
    "yarn": "tool",
    "pnpm": "tool",
    "pip": "tool",
    "poetry": "tool",
    "uv": "tool",
    "make": "tool",
    "cmake": "tool",
    "bazel": "tool",
    "pre-commit": "tool",
    "ruff": "tool",
    "mypy": "tool",
    "eslint": "tool",
    "prettier": "tool",
    "black": "tool",
    "nix": "tool",
    "homebrew": "tool",
    "jupyter": "tool",
    "dvc": "tool",
    "kafka": "tool",
    "rabbitmq": "tool",
    "neo4j": "tool",
    "supabase": "tool",
    "datasette": "tool",
    # Platforms
    "kubernetes": "platform",
    "k8s": "platform",
    "aws": "platform",
    "gcp": "platform",
    "azure": "platform",
    "heroku": "platform",
    "vercel": "platform",
    "netlify": "platform",
    "cloudflare": "platform",
    "digitalocean": "platform",
    "github-actions": "platform",
    "gitlab-ci": "platform",
    "circleci": "platform",
    "linux": "platform",
    "wasm": "platform",
    "webassembly": "platform",
    "raspberry-pi": "platform",
    "arduino": "platform",
    "snowflake": "platform",
    "databricks": "platform",
    "sagemaker": "platform",
    "lambda": "platform",
    "s3": "platform",
    "ec2": "platform",
    "ecs": "platform",
    "fargate": "platform",
}

# Languages are detected from repo language stats; these are recognized
# as category "language" automatically and do not need to be in the dict.


# ---------------------------------------------------------------------------
# Profile loading from snapshot
# ---------------------------------------------------------------------------


def load_profile_from_snapshot(root: Path) -> GitHubProfile:
    """Load a GitHubProfile from the raw export-snapshot.json.

    Parameters
    ----------
    root:
        The db/ root directory containing ``<owner>/github/raw/export-snapshot.json``.

    Returns
    -------
    GitHubProfile
        Reconstructed profile.

    Raises
    ------
    FileNotFoundError
        If the snapshot file does not exist.
    """
    snapshot_path = owner_dir(root) / "github" / "raw" / "export-snapshot.json"
    if not snapshot_path.exists():
        msg = (
            f"No GitHub snapshot found at {snapshot_path}. "
            "Run 'careeros career github fetch' first."
        )
        raise FileNotFoundError(msg)

    data: dict[str, Any] = json.loads(
        snapshot_path.read_text(encoding="utf-8"),
    )

    from .models import GitHubCommit, GitHubContribution, GitHubRepo

    repos = [
        GitHubRepo(
            name=r.get("name", ""),
            full_name=r.get("full_name", ""),
            description=r.get("description", ""),
            url=r.get("url", ""),
            language=r.get("language", ""),
            languages=r.get("languages", {}),
            topics=r.get("topics", []),
            stars=r.get("stars", 0),
            forks=r.get("forks", 0),
            is_fork=r.get("is_fork", False),
            created_at=r.get("created_at", ""),
            updated_at=r.get("updated_at", ""),
            pushed_at=r.get("pushed_at", ""),
            default_branch=r.get("default_branch", "main"),
            visibility=r.get("visibility", "public"),
            license=r.get("license", ""),
            size_kb=r.get("size_kb", 0),
            has_local_clone=r.get("has_local_clone", False),
            local_path=r.get("local_path", ""),
        )
        for r in data.get("repos", [])
    ]

    commits = [
        GitHubCommit(
            sha=c.get("sha", ""),
            repo=c.get("repo", ""),
            message=c.get("message", ""),
            author_date=c.get("author_date", ""),
            files_changed=c.get("files_changed", 0),
            additions=c.get("additions", 0),
            deletions=c.get("deletions", 0),
            languages=c.get("languages", []),
            source=c.get("source", "git_log"),
        )
        for c in data.get("commits", [])
    ]

    contributions = [
        GitHubContribution(
            type=c.get("type", ""),
            repo=c.get("repo", ""),
            title=c.get("title", ""),
            url=c.get("url", ""),
            state=c.get("state", ""),
            created_at=c.get("created_at", ""),
            closed_at=c.get("closed_at", ""),
            body=c.get("body", ""),
            labels=c.get("labels", []),
        )
        for c in data.get("contributions", [])
    ]

    return GitHubProfile(
        username=data.get("username", ""),
        name=data.get("name", ""),
        bio=data.get("bio", ""),
        company=data.get("company", ""),
        location=data.get("location", ""),
        blog=data.get("blog", ""),
        twitter=data.get("twitter", ""),
        public_repos=data.get("public_repos", 0),
        followers=data.get("followers", 0),
        following=data.get("following", 0),
        created_at=data.get("created_at", ""),
        avatar_url=data.get("avatar_url", ""),
        repos=repos,
        commits=commits,
        contributions=contributions,
        pinned_repos=data.get("pinned_repos", []),
        starred_repos=data.get("starred_repos", []),
    )


# ---------------------------------------------------------------------------
# Tech extraction
# ---------------------------------------------------------------------------

# Pattern to extract date portion from ISO datetime strings.
_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _extract_date(iso_str: str) -> str:
    """Return YYYY-MM-DD from an ISO datetime string, or empty string."""
    if not iso_str:
        return ""
    m = _ISO_DATE_RE.search(iso_str)
    return m.group(0) if m else ""


def _earlier(a: str, b: str) -> str:
    """Return the earlier of two ISO date strings (non-empty wins)."""
    if not a:
        return b
    if not b:
        return a
    return a if a <= b else b


def _later(a: str, b: str) -> str:
    """Return the later of two ISO date strings (non-empty wins)."""
    if not a:
        return b
    if not b:
        return a
    return a if a >= b else b


def _classify_tech(name: str) -> str:
    """Return the category for a tech name, defaulting to 'library'."""
    return TECH_CATEGORIES.get(name.lower(), "library")


def _scan_description(description: str) -> list[str]:
    """Scan a repo description for known tech names."""
    if not description:
        return []
    desc_lower = description.lower()
    found: list[str] = []
    for tech_name in TECH_CATEGORIES:
        # Word boundary check to avoid partial matches like "react" in "reactive"
        pattern = rf"\b{re.escape(tech_name)}\b"
        if re.search(pattern, desc_lower):
            found.append(tech_name)
    return found


def extract_tech_stack(profile: GitHubProfile) -> list[TechItem]:
    """Extract technologies from repos, topics, languages, and descriptions.

    Sources:
    1. Languages: repo ``languages`` dict (bytes per language)
    2. Topics: repo ``topics`` list (mapped via TECH_CATEGORIES)
    3. Description keywords: scan for known frameworks/tools

    Parameters
    ----------
    profile:
        A populated :class:`GitHubProfile`.

    Returns
    -------
    list[TechItem]
        Sorted by frequency (descending), then name.
    """
    # Accumulator: tech_name -> {repos, bytes, first_used, last_used}
    acc: dict[str, dict[str, Any]] = {}

    def _touch(
        name: str,
        category: str,
        repo: GitHubRepo,
        bytes_count: int = 0,
    ) -> None:
        key = name.lower()
        created = _extract_date(repo.created_at)
        updated = _extract_date(repo.pushed_at or repo.updated_at)

        if key not in acc:
            acc[key] = {
                "name": name,
                "category": category,
                "repos": set(),
                "bytes_total": 0,
                "first_used": created,
                "last_used": updated,
            }

        entry = acc[key]
        entry["repos"].add(repo.name)
        entry["bytes_total"] += bytes_count
        entry["first_used"] = _earlier(entry["first_used"], created)
        entry["last_used"] = _later(entry["last_used"], updated)

    for repo in profile.repos:
        # 1. Languages from stats
        for lang, byte_count in repo.languages.items():
            _touch(lang, "language", repo, byte_count)

        # Also use the primary language field if languages dict is empty
        if not repo.languages and repo.language:
            _touch(repo.language, "language", repo, 0)

        # 2. Topics
        for topic in repo.topics:
            cat = _classify_tech(topic)
            # Only include topics that are recognized tech or look like tech
            if topic.lower() in TECH_CATEGORIES:
                _touch(topic, cat, repo)

        # 3. Description scanning
        desc_techs = _scan_description(repo.description)
        for tech_name in desc_techs:
            cat = _classify_tech(tech_name)
            _touch(tech_name, cat, repo)

    # Build TechItem list
    items: list[TechItem] = []
    for entry in acc.values():
        repo_list = sorted(entry["repos"])
        items.append(
            TechItem(
                name=entry["name"],
                category=entry["category"],
                repos=repo_list,
                bytes_total=entry["bytes_total"],
                first_used=entry["first_used"],
                last_used=entry["last_used"],
                frequency=len(repo_list),
            )
        )

    # Sort by frequency desc, then name asc
    items.sort(key=lambda t: (-t.frequency, t.name.lower()))
    return items


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _recency_score(last_used: str) -> float:
    """Return 0.0..1.0 recency score (1.0 = most recent)."""
    if not last_used:
        return 0.0
    try:
        last = datetime.fromisoformat(last_used)
        now = datetime.now()
        days = (now - last).days
        if days <= 0:
            return 1.0
        # Decay over ~3 years
        return max(0.1, 1.0 - (days / 1095.0))
    except (ValueError, TypeError):
        return 0.3


def _font_size(frequency: int, max_freq: int) -> float:
    """Return font size multiplier (1.0 to 3.0) based on frequency."""
    if max_freq <= 1:
        return 1.5
    ratio = frequency / max_freq
    return 1.0 + (ratio * 2.0)


def render_techstack(
    items: list[TechItem],
    username: str,
    output_path: Path,
) -> Path:
    """Render tech stack visualization as self-contained HTML.

    Parameters
    ----------
    items:
        List of :class:`TechItem` from :func:`extract_tech_stack`.
    username:
        GitHub username for the page title.
    output_path:
        Full file path for the output HTML file.

    Returns
    -------
    Path
        Absolute path to the written HTML file.
    """
    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATES_DIR)),
        autoescape=True,
    )
    template = env.get_template("techstack.html")
    style_css = (_TEMPLATES_DIR / "techstack.css").read_text(encoding="utf-8")

    # Group items by category
    categories_order = ["language", "framework", "library", "tool", "platform"]
    grouped: dict[str, list[dict[str, Any]]] = {c: [] for c in categories_order}

    max_freq = max((t.frequency for t in items), default=1)

    for item in items:
        cat = item.category if item.category in grouped else "library"
        grouped[cat].append(
            {
                "name": item.name,
                "category": item.category,
                "repos": item.repos,
                "repos_json": json.dumps(item.repos),
                "bytes_total": item.bytes_total,
                "bytes_display": _format_bytes(item.bytes_total),
                "first_used": item.first_used,
                "last_used": item.last_used,
                "frequency": item.frequency,
                "recency": _recency_score(item.last_used),
                "font_size": _font_size(item.frequency, max_freq),
            }
        )

    # Summary stats
    total_techs = len(items)
    total_languages = len(grouped.get("language", []))
    total_frameworks = len(grouped.get("framework", []))
    total_tools = len(grouped.get("tool", []))
    total_platforms = len(grouped.get("platform", []))
    total_libraries = len(grouped.get("library", []))

    # Filter empty categories
    categories = [
        {"name": cat, "label": cat.title() + "s", "techs": grouped[cat]}
        for cat in categories_order
        if grouped[cat]
    ]

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    html = template.render(
        username=username,
        style_css=style_css,
        categories=categories,
        total_techs=total_techs,
        total_languages=total_languages,
        total_frameworks=total_frameworks,
        total_tools=total_tools,
        total_platforms=total_platforms,
        total_libraries=total_libraries,
        generated_at=generated_at,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path


def _format_bytes(n: int) -> str:
    """Format byte count to human-readable string."""
    if n == 0:
        return ""
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"
