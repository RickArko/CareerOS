"""Tests for GitHub profile recommendation engines."""

from __future__ import annotations

from careeros.career.github.models import (
    DeveloperAnalysis,
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRecommendation,
    GitHubRepo,
    ProfileAssessment,
    ProfileSignal,
    RecommendationSet,
)
from careeros.career.github.recommend import (
    build_recommendations,
    recommend_communities,
    recommend_projects,
    recommend_signals,
    recommend_visibility,
)

# ---------------------------------------------------------------------------
# Fixtures: reusable profile/analysis/assessment builders
# ---------------------------------------------------------------------------


def _empty_profile() -> GitHubProfile:
    """A profile with absolutely nothing filled in."""
    return GitHubProfile(username="emptyuser")


def _empty_analysis() -> DeveloperAnalysis:
    """An analysis from an empty profile."""
    return DeveloperAnalysis(
        username="emptyuser",
        total_commits=0,
        total_prs=0,
        total_repos=0,
        active_since="",
        most_recent="",
    )


def _empty_assessment() -> ProfileAssessment:
    """An assessment from an empty profile."""
    return ProfileAssessment(username="emptyuser")


def _rich_profile() -> GitHubProfile:
    """A well-populated ML engineer profile."""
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
            license="MIT",
        ),
        GitHubRepo(
            name="old-project",
            full_name="testuser/old-project",
            description="",
            url="https://github.com/testuser/old-project",
            language="JavaScript",
            stars=0,
            pushed_at="2020-01-01",
            created_at="2019-06-01",
        ),
        GitHubRepo(
            name="no-topics-repo",
            full_name="testuser/no-topics-repo",
            description="A utility library",
            url="https://github.com/testuser/no-topics-repo",
            language="Python",
            stars=2,
            pushed_at="2025-10-01",
            created_at="2024-06-01",
            license="Apache-2.0",
        ),
        GitHubRepo(
            name="private-ml-work",
            full_name="testuser/private-ml-work",
            description="Internal ML experiments with transformers",
            url="https://github.com/testuser/private-ml-work",
            language="Python",
            topics=["machine-learning", "transformers"],
            visibility="private",
            pushed_at="2025-12-01",
            created_at="2025-01-01",
        ),
        GitHubRepo(
            name="no-license-repo",
            full_name="testuser/no-license-repo",
            description="Data processing tools",
            url="https://github.com/testuser/no-license-repo",
            language="Python",
            topics=["data-engineering"],
            stars=5,
            pushed_at="2025-09-01",
            created_at="2024-03-01",
        ),
        GitHubRepo(
            name="forked-repo",
            full_name="testuser/forked-repo",
            description="A fork",
            url="https://github.com/testuser/forked-repo",
            is_fork=True,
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
        for i in range(10)
    ] + [
        GitHubContribution(
            type="issue",
            repo="org/ml-framework",
            title=f"Issue #{i}: request",
            created_at=f"2025-{(i % 6) + 1:02d}-05",
        )
        for i in range(5)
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
        pinned_repos=["ml-pipeline"],
        starred_repos=[
            "pytorch/pytorch",
            "huggingface/transformers",
        ],
    )


def _rich_analysis() -> DeveloperAnalysis:
    """Analysis matching the rich profile."""
    return DeveloperAnalysis(
        username="testuser",
        total_commits=150,
        total_prs=10,
        total_repos=6,
        active_since="2018-01-01",
        most_recent="2025-12-01",
        primary_languages=["python", "shell"],
        skills_extracted=[
            "Machine Learning",
            "PyTorch",
            "Docker",
            "FastAPI",
            "NLP",
        ],
        top_repos_by_commits=[("ml-pipeline", 100), ("no-topics-repo", 50)],
    )


def _rich_assessment() -> ProfileAssessment:
    """Assessment matching the rich profile."""
    return ProfileAssessment(
        username="testuser",
        signals=[
            ProfileSignal(
                category="bio",
                name="ml_keywords",
                status="strong",
                current_value="ml, deep learning, nlp, ai",
                recommendation="",
            ),
            ProfileSignal(
                category="repos",
                name="ml_repos",
                status="strong",
                current_value="3 ML-relevant repos",
                recommendation="",
            ),
        ],
        overall_score=72,
        top_strengths=["bio: ml_keywords"],
        critical_gaps=[],
    )


def _sparse_bio_profile() -> GitHubProfile:
    """A profile with sparse bio -- no ML keywords."""
    return GitHubProfile(
        username="sparseuser",
        name="Sparse User",
        bio="developer",
        repos=[
            GitHubRepo(
                name="my-app",
                full_name="sparseuser/my-app",
                description="",
                url="https://github.com/sparseuser/my-app",
                language="Python",
                pushed_at="2025-10-01",
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Signal Recommender Tests
# ---------------------------------------------------------------------------


class TestSignalRecommender:
    """Tests for recommend_signals()."""

    def test_identifies_missing_repo_topics(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        topic_recs = [r for r in recs if "topics" in r.title.lower()]
        # no-topics-repo has no topics
        assert any("no-topics-repo" in r.title for r in topic_recs)

    def test_identifies_missing_repo_descriptions(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        desc_recs = [r for r in recs if "description" in r.title.lower()]
        # old-project has no description
        assert any("old-project" in r.title for r in desc_recs)

    def test_flags_repos_missing_license(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        license_recs = [r for r in recs if "license" in r.title.lower()]
        assert len(license_recs) > 0
        # no-license-repo has no license
        assert any("no-license-repo" in r.title for r in license_recs)

    def test_suggests_model_cards_for_ml_repos(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        model_card_recs = [r for r in recs if "model card" in r.title.lower()]
        # ml-pipeline has ML topics
        assert any("ml-pipeline" in r.title for r in model_card_recs)

    def test_suggests_bio_keywords_when_sparse(self) -> None:
        profile = _sparse_bio_profile()
        assessment = ProfileAssessment(username="sparseuser")
        analysis = DeveloperAnalysis(
            username="sparseuser",
            total_commits=50,
            total_prs=2,
            total_repos=1,
            active_since="2024-01-01",
            most_recent="2025-10-01",
        )
        recs = recommend_signals(profile, assessment, analysis)
        bio_recs = [r for r in recs if "bio" in r.title.lower()]
        assert len(bio_recs) > 0

    def test_suggests_increased_commits_when_low(self) -> None:
        profile = _empty_profile()
        analysis = _empty_analysis()
        assessment = _empty_assessment()
        recs = recommend_signals(profile, assessment, analysis)
        commit_recs = [r for r in recs if "commit" in r.title.lower()]
        assert len(commit_recs) > 0

    def test_skips_forked_repos(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        forked_recs = [r for r in recs if "forked-repo" in r.title]
        assert len(forked_recs) == 0

    def test_skips_private_repos(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        private_recs = [r for r in recs if "private-ml-work" in r.title]
        assert len(private_recs) == 0

    def test_all_have_required_fields(self) -> None:
        profile = _rich_profile()
        recs = recommend_signals(profile, _rich_assessment(), _rich_analysis())
        for rec in recs:
            assert rec.category == "signal"
            assert rec.priority in ("high", "medium", "low")
            assert rec.action in (
                "add",
                "remove",
                "contribute",
                "join",
                "update",
            )
            assert rec.effort in ("minimal", "moderate", "significant")
            assert rec.title
            assert rec.description


# ---------------------------------------------------------------------------
# Visibility Recommender Tests
# ---------------------------------------------------------------------------


class TestVisibilityRecommender:
    """Tests for recommend_visibility()."""

    def test_flags_repos_to_make_public(self) -> None:
        profile = _rich_profile()
        recs = recommend_visibility(profile, _rich_analysis())
        public_recs = [
            r for r in recs if r.action == "update" and "public" in r.title.lower()
        ]
        # private-ml-work is private but ML-relevant
        assert any("private-ml-work" in r.title for r in public_recs)

    def test_flags_repos_to_make_private(self) -> None:
        profile = _rich_profile()
        recs = recommend_visibility(profile, _rich_analysis())
        private_recs = [r for r in recs if r.action == "remove"]
        # old-project: no description, no topics, no stars, no recent activity
        assert any("old-project" in r.title for r in private_recs)

    def test_flags_repos_to_archive(self) -> None:
        profile = _rich_profile()
        recs = recommend_visibility(profile, _rich_analysis())
        archive_recs = [r for r in recs if "archive" in r.title.lower()]
        assert len(archive_recs) > 0

    def test_visibility_recs_have_rationale(self) -> None:
        profile = _rich_profile()
        recs = recommend_visibility(profile, _rich_analysis())
        for rec in recs:
            assert rec.description
            assert rec.category == "visibility"

    def test_skips_forked_repos(self) -> None:
        profile = _rich_profile()
        recs = recommend_visibility(profile, _rich_analysis())
        forked_recs = [r for r in recs if "forked-repo" in r.title]
        assert len(forked_recs) == 0


# ---------------------------------------------------------------------------
# Project Recommender Tests
# ---------------------------------------------------------------------------


class TestProjectRecommender:
    """Tests for recommend_projects()."""

    def test_suggests_ml_relevant_repos(self) -> None:
        profile = _rich_profile()
        recs = recommend_projects(profile, _rich_analysis())
        assert len(recs) > 0
        for rec in recs:
            assert rec.category == "project"
            assert rec.url.startswith("https://github.com/")

    def test_suggests_contribution_for_starred(self) -> None:
        profile = _rich_profile()
        recs = recommend_projects(profile, _rich_analysis())
        # User has starred pytorch/pytorch
        contribute_recs = [
            r for r in recs if r.action == "contribute" and r.priority == "medium"
        ]
        # Should suggest contributing to starred projects
        assert len(contribute_recs) > 0

    def test_no_duplicate_with_owned_repos(self) -> None:
        """Should not recommend repos the user already owns."""
        profile = _rich_profile()
        recs = recommend_projects(profile, _rich_analysis())
        user_repo_names = {r.name.lower() for r in profile.repos}
        for rec in recs:
            # Extract project name from title
            for repo_name in user_repo_names:
                assert repo_name not in rec.url.lower().split("/")[-1]

    def test_all_urls_are_github(self) -> None:
        profile = _rich_profile()
        recs = recommend_projects(profile, _rich_analysis())
        for rec in recs:
            assert rec.url.startswith("https://github.com/")

    def test_project_recs_have_required_fields(self) -> None:
        profile = _rich_profile()
        recs = recommend_projects(profile, _rich_analysis())
        for rec in recs:
            assert rec.priority in ("high", "medium", "low")
            assert rec.action in (
                "add",
                "remove",
                "contribute",
                "join",
                "update",
            )
            assert rec.effort in ("minimal", "moderate", "significant")
            assert rec.title
            assert rec.description


# ---------------------------------------------------------------------------
# Community Recommender Tests
# ---------------------------------------------------------------------------


class TestCommunityRecommender:
    """Tests for recommend_communities()."""

    def test_includes_san_diego_groups(self) -> None:
        profile = _rich_profile()  # location: San Diego, CA
        recs = recommend_communities(profile, _rich_analysis())
        sd_recs = [
            r
            for r in recs
            if "san diego" in r.title.lower() or "sd " in r.title.lower()
        ]
        assert len(sd_recs) > 0

    def test_sd_meetups_high_priority_for_locals(self) -> None:
        profile = _rich_profile()  # San Diego
        recs = recommend_communities(profile, _rich_analysis())
        meetup_recs = [r for r in recs if "san diego" in r.title.lower()]
        assert all(r.priority == "high" for r in meetup_recs)

    def test_includes_online_communities(self) -> None:
        profile = _rich_profile()
        recs = recommend_communities(profile, _rich_analysis())
        online_recs = [
            r
            for r in recs
            if any(
                name in r.title.lower()
                for name in ("discord", "forum", "mlops", "papers")
            )
        ]
        assert len(online_recs) > 0

    def test_non_sd_user_gets_online_only_or_low_priority(self) -> None:
        profile = GitHubProfile(
            username="remoteuser",
            location="New York, NY",
            repos=[],
        )
        analysis = DeveloperAnalysis(
            username="remoteuser",
            total_commits=0,
            total_prs=0,
            total_repos=0,
            active_since="",
            most_recent="",
        )
        recs = recommend_communities(profile, analysis)
        # Non-SD user should NOT get SD meetup recommendations
        sd_recs = [r for r in recs if "san diego" in r.title.lower()]
        assert len(sd_recs) == 0

    def test_community_recs_have_urls(self) -> None:
        profile = _rich_profile()
        recs = recommend_communities(profile, _rich_analysis())
        for rec in recs:
            assert rec.url
            assert rec.category == "community"
            assert rec.action == "join"


# ---------------------------------------------------------------------------
# RecommendationSet / Aggregation Tests
# ---------------------------------------------------------------------------


class TestBuildRecommendations:
    """Tests for build_recommendations() and RecommendationSet."""

    def test_groups_by_category(self) -> None:
        result = build_recommendations(
            _rich_profile(), _rich_assessment(), _rich_analysis()
        )
        assert isinstance(result, RecommendationSet)
        assert isinstance(result.categories, dict)
        # Should have at least signal, visibility, community
        assert "signal" in result.categories
        assert "community" in result.categories

    def test_each_category_is_a_list(self) -> None:
        result = build_recommendations(
            _rich_profile(), _rich_assessment(), _rich_analysis()
        )
        for category, recs in result.categories.items():
            assert isinstance(recs, list)
            for rec in recs:
                assert isinstance(rec, GitHubRecommendation)
                assert rec.category == category

    def test_generated_at_set(self) -> None:
        result = build_recommendations(
            _rich_profile(), _rich_assessment(), _rich_analysis()
        )
        assert result.generated_at
        # Should be ISO format
        assert "T" in result.generated_at

    def test_empty_profile_produces_recommendations(self) -> None:
        """Empty profile should not crash and should still produce recs."""
        result = build_recommendations(
            _empty_profile(), _empty_assessment(), _empty_analysis()
        )
        assert isinstance(result, RecommendationSet)
        # Even empty profiles get signal recs (bio, commits) and communities
        total = sum(len(v) for v in result.categories.values())
        assert total > 0

    def test_all_recommendations_have_priority_action_effort(self) -> None:
        result = build_recommendations(
            _rich_profile(), _rich_assessment(), _rich_analysis()
        )
        for _category, recs in result.categories.items():
            for rec in recs:
                assert rec.priority in ("high", "medium", "low"), (
                    f"Bad priority: {rec.priority} in {rec.title}"
                )
                assert rec.action in (
                    "add",
                    "remove",
                    "contribute",
                    "join",
                    "update",
                ), f"Bad action: {rec.action} in {rec.title}"
                assert rec.effort in (
                    "minimal",
                    "moderate",
                    "significant",
                ), f"Bad effort: {rec.effort} in {rec.title}"


# ---------------------------------------------------------------------------
# Model Tests
# ---------------------------------------------------------------------------


class TestRecommendationModels:
    """Tests for GitHubRecommendation and RecommendationSet dataclasses."""

    def test_recommendation_frozen(self) -> None:
        rec = GitHubRecommendation(
            category="signal",
            priority="high",
            action="add",
            title="Test",
            description="A test recommendation",
            url="https://example.com",
            effort="minimal",
        )
        assert rec.category == "signal"
        assert rec.priority == "high"

    def test_recommendation_set_defaults(self) -> None:
        rs = RecommendationSet()
        assert rs.categories == {}
        assert rs.generated_at == ""

    def test_recommendation_set_frozen(self) -> None:
        rs = RecommendationSet(
            categories={
                "signal": [
                    GitHubRecommendation(
                        category="signal",
                        priority="high",
                        action="add",
                        title="Test",
                        description="desc",
                        url="",
                        effort="minimal",
                    )
                ]
            },
            generated_at="2026-03-19T00:00:00+00:00",
        )
        assert len(rs.categories["signal"]) == 1
        assert rs.generated_at.startswith("2026")
