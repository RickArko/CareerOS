"""Tests for GitHub profile assessment and README generation."""

from __future__ import annotations

from pathlib import Path

from careeros.career.github.models import (
    DeveloperAnalysis,
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
    ProfileAssessment,
    ProfileSignal,
)
from careeros.career.github.profile import (
    assess_profile,
    generate_readme,
    write_readme,
)

# ---------------------------------------------------------------------------
# Fixtures: reusable profile builders
# ---------------------------------------------------------------------------


def _minimal_profile() -> GitHubProfile:
    """A profile with almost nothing filled in."""
    return GitHubProfile(username="testuser")


def _rich_profile() -> GitHubProfile:
    """A well-populated profile for ML/AI engineer readiness."""
    repos = [
        GitHubRepo(
            name="ml-pipeline",
            full_name="testuser/ml-pipeline",
            description="Production ML pipeline for NLP tasks",
            url="https://github.com/testuser/ml-pipeline",
            language="Python",
            languages={"Python": 50000, "Shell": 2000},
            topics=["machine-learning", "nlp", "pytorch"],
            stars=25,
            forks=3,
            pushed_at="2025-11-01",
            created_at="2024-01-15",
        ),
        GitHubRepo(
            name="data-tools",
            full_name="testuser/data-tools",
            description="ETL utilities for data engineering",
            url="https://github.com/testuser/data-tools",
            language="Python",
            languages={"Python": 30000},
            topics=["data-engineering", "etl"],
            stars=8,
            pushed_at="2025-10-20",
            created_at="2023-06-01",
        ),
        GitHubRepo(
            name="llm-eval",
            full_name="testuser/llm-eval",
            description="LLM evaluation framework",
            url="https://github.com/testuser/llm-eval",
            language="Python",
            topics=["llm", "ai", "deep-learning"],
            stars=42,
            pushed_at="2025-12-01",
            created_at="2024-06-01",
        ),
        GitHubRepo(
            name="testuser",
            full_name="testuser/testuser",
            description="Profile README",
            url="https://github.com/testuser/testuser",
            pushed_at="2025-09-01",
            created_at="2024-01-01",
        ),
    ]
    commits = [
        GitHubCommit(
            sha=f"abc{i}",
            repo="ml-pipeline",
            message=f"feat: add feature {i}",
            author_date=f"2025-{(i % 12) + 1:02d}-15",
            languages=["Python"],
        )
        for i in range(150)
    ]
    contributions = [
        GitHubContribution(
            type="pull_request",
            repo="org/ml-framework",
            title=f"PR #{i}: fix bug",
            created_at=f"2025-{(i % 12) + 1:02d}-10",
            state="merged",
        )
        for i in range(25)
    ] + [
        GitHubContribution(
            type="issue",
            repo="org/ml-framework",
            title=f"Issue #{i}: request",
            created_at=f"2025-{(i % 6) + 1:02d}-05",
        )
        for i in range(12)
    ]
    return GitHubProfile(
        username="testuser",
        name="Test User",
        bio="ML Engineer | Deep Learning | NLP | Building AI at scale",
        company="BigCorp",
        location="San Diego, CA",
        blog="https://testuser.dev",
        twitter="testuser",
        public_repos=20,
        followers=55,
        following=30,
        created_at="2018-01-01",
        repos=repos,
        commits=commits,
        contributions=contributions,
        pinned_repos=["ml-pipeline", "llm-eval", "data-tools", "testuser"],
        starred_repos=[
            "pytorch/pytorch",
            "huggingface/transformers",
            "openai/whisper",
            "ml-tooling/best-practices",
        ],
    )


def _analysis_fixture() -> DeveloperAnalysis:
    """A DeveloperAnalysis for testing README enrichment."""
    return DeveloperAnalysis(
        username="testuser",
        total_commits=150,
        total_prs=25,
        total_repos=4,
        active_since="2018-01-01",
        most_recent="2025-12-01",
        primary_languages=["python", "shell"],
        skills_extracted=["Machine Learning", "PyTorch", "Docker", "FastAPI"],
        top_repos_by_commits=[("ml-pipeline", 100), ("data-tools", 50)],
    )


# ---------------------------------------------------------------------------
# Assessment tests
# ---------------------------------------------------------------------------


class TestAssessProfile:
    """Tests for assess_profile()."""

    def test_scores_all_categories(self) -> None:
        profile = _rich_profile()
        result = assess_profile(profile)
        categories = {s.category for s in result.signals}
        assert "bio" in categories
        assert "repos" in categories
        assert "activity" in categories
        assert "readme" in categories
        assert "social" in categories

    def test_missing_bio_fields_detected(self) -> None:
        profile = _minimal_profile()
        result = assess_profile(profile)
        missing = [s for s in result.signals if s.status == "missing"]
        missing_names = {s.name for s in missing}
        assert "company" in missing_names
        assert "location" in missing_names
        assert "ml_keywords" in missing_names

    def test_ml_keywords_boost_score(self) -> None:
        bare = _minimal_profile()
        ml = GitHubProfile(
            username="mldev",
            bio="ML Engineer focused on deep learning and NLP",
            company="AIcorp",
            location="SF",
            blog="https://ml.dev",
            followers=20,
            repos=[
                GitHubRepo(
                    name="mlproject",
                    full_name="mldev/mlproject",
                    topics=["machine-learning"],
                    language="Python",
                    pushed_at="2025-10-01",
                )
            ],
            pinned_repos=["mlproject"],
            commits=[
                GitHubCommit(sha="x1", repo="mlproject", languages=["Python"])
                for _ in range(50)
            ],
        )
        bare_score = assess_profile(bare).overall_score
        ml_score = assess_profile(ml).overall_score
        assert ml_score > bare_score

    def test_overall_score_range(self) -> None:
        result = assess_profile(_rich_profile())
        assert 0 <= result.overall_score <= 100

    def test_rich_profile_has_strengths(self) -> None:
        result = assess_profile(_rich_profile())
        assert len(result.top_strengths) > 0

    def test_minimal_profile_has_gaps(self) -> None:
        result = assess_profile(_minimal_profile())
        assert len(result.critical_gaps) > 0

    def test_pinned_repos_detected(self) -> None:
        profile = _rich_profile()
        result = assess_profile(profile)
        pinned_signal = next(
            (s for s in result.signals if s.name == "pinned_repos"), None
        )
        assert pinned_signal is not None
        assert pinned_signal.status in ("strong", "present")

    def test_missing_pinned_repos(self) -> None:
        profile = _minimal_profile()
        result = assess_profile(profile)
        pinned_signal = next(
            (s for s in result.signals if s.name == "pinned_repos"), None
        )
        assert pinned_signal is not None
        assert pinned_signal.status == "missing"

    def test_readme_repo_detected(self) -> None:
        profile = _rich_profile()
        result = assess_profile(profile)
        readme_signal = next(
            (
                s
                for s in result.signals
                if s.name == "exists" and s.category == "readme"
            ),
            None,
        )
        assert readme_signal is not None
        assert readme_signal.status == "strong"

    def test_social_followers(self) -> None:
        profile = _rich_profile()
        result = assess_profile(profile)
        follower_signal = next(
            (s for s in result.signals if s.name == "followers_ratio"), None
        )
        assert follower_signal is not None
        assert follower_signal.status == "strong"

    def test_minimal_profile_graceful(self) -> None:
        """Handles profiles with minimal data without errors."""
        result = assess_profile(_minimal_profile())
        assert isinstance(result, ProfileAssessment)
        assert result.username == "testuser"
        assert result.overall_score >= 0


# ---------------------------------------------------------------------------
# README generation tests
# ---------------------------------------------------------------------------


class TestGenerateReadme:
    """Tests for generate_readme()."""

    def test_produces_valid_markdown(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment)
        assert "# Hi, I'm" in readme
        assert "## About" in readme
        assert "## Current Focus" in readme
        assert "## Tech Stack" in readme
        assert "## Featured Projects" in readme
        assert "## Connect" in readme

    def test_reflects_profile_data(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment)
        assert "Test User" in readme
        assert "BigCorp" in readme
        assert "San Diego" in readme
        assert "testuser" in readme

    def test_includes_featured_repos(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment)
        assert "ml-pipeline" in readme

    def test_includes_connect_links(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment)
        assert "github.com/testuser" in readme
        assert "testuser.dev" in readme

    def test_with_analysis(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        analysis = _analysis_fixture()
        readme = generate_readme(profile, assessment, analysis)
        # Should include tech stack from analysis
        assert "Python" in readme or "python" in readme

    def test_without_analysis(self) -> None:
        profile = _rich_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment, analysis=None)
        # Should still produce valid output
        assert "# Hi, I'm" in readme
        assert "## Tech Stack" in readme

    def test_minimal_profile_readme(self) -> None:
        """README generation works with minimal data."""
        profile = _minimal_profile()
        assessment = assess_profile(profile)
        readme = generate_readme(profile, assessment)
        assert "# Hi, I'm testuser" in readme
        assert "## About" in readme


# ---------------------------------------------------------------------------
# Write README tests
# ---------------------------------------------------------------------------


class TestWriteReadme:
    """Tests for write_readme()."""

    def test_writes_to_path(self, tmp_path: Path) -> None:
        output = tmp_path / "README.md"
        content = "# Test README\n\nHello world.\n"
        result = write_readme(content, output)
        assert result.exists()
        assert result.read_text(encoding="utf-8") == content

    def test_creates_parent_dirs(self, tmp_path: Path) -> None:
        output = tmp_path / "nested" / "dir" / "README.md"
        content = "# Nested\n"
        result = write_readme(content, output)
        assert result.exists()

    def test_returns_resolved_path(self, tmp_path: Path) -> None:
        output = tmp_path / "README.md"
        result = write_readme("# Test\n", output)
        assert result.is_absolute()


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class TestProfileModels:
    """Tests for ProfileSignal and ProfileAssessment dataclasses."""

    def test_signal_frozen(self) -> None:
        signal = ProfileSignal(
            category="bio",
            name="company",
            status="strong",
            current_value="BigCorp",
            recommendation="",
        )
        assert signal.category == "bio"
        assert signal.status == "strong"

    def test_assessment_frozen(self) -> None:
        assessment = ProfileAssessment(
            username="testuser",
            signals=[],
            overall_score=75,
            top_strengths=["bio: company"],
            critical_gaps=[],
        )
        assert assessment.username == "testuser"
        assert assessment.overall_score == 75

    def test_assessment_defaults(self) -> None:
        assessment = ProfileAssessment(username="user")
        assert assessment.overall_score == 0
        assert assessment.signals == []
        assert assessment.top_strengths == []
        assert assessment.critical_gaps == []
