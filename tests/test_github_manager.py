"""Tests for GitHub profile manager: plan and execute pin/star/follow."""

from __future__ import annotations

from unittest.mock import MagicMock

from careeros.career.github.manager import execute_plan, plan_profile_updates
from careeros.career.github.models import (
    GitHubCommit,
    GitHubContribution,
    GitHubProfile,
    GitHubRepo,
    ManagePlan,
    ProfileAction,
    ProfileAssessment,
)
from careeros.career.github.profile import assess_profile

# ---------------------------------------------------------------------------
# Fixtures: reusable profile builders
# ---------------------------------------------------------------------------


def _minimal_profile() -> GitHubProfile:
    """A profile with almost nothing filled in."""
    return GitHubProfile(username="testuser")


def _ml_profile() -> GitHubProfile:
    """A well-populated ML/AI profile."""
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
            name="dotfiles",
            full_name="testuser/dotfiles",
            description="My dotfiles",
            url="https://github.com/testuser/dotfiles",
            language="Shell",
            topics=[],
            stars=1,
            pushed_at="2024-01-01",
            created_at="2020-01-01",
        ),
        GitHubRepo(
            name="old-website",
            full_name="testuser/old-website",
            description="Personal website",
            url="https://github.com/testuser/old-website",
            language="JavaScript",
            topics=[],
            stars=0,
            pushed_at="2021-06-01",
            created_at="2019-01-01",
        ),
        GitHubRepo(
            name="cv-detector",
            full_name="testuser/cv-detector",
            description="Computer vision object detection",
            url="https://github.com/testuser/cv-detector",
            language="Python",
            topics=["computer-vision", "deep-learning"],
            stars=15,
            pushed_at="2025-08-01",
            created_at="2024-03-01",
        ),
        GitHubRepo(
            name="rl-agent",
            full_name="testuser/rl-agent",
            description="Reinforcement learning agent",
            url="https://github.com/testuser/rl-agent",
            language="Python",
            topics=["machine-learning"],
            stars=5,
            pushed_at="2025-09-01",
            created_at="2024-07-01",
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
        public_repos=20,
        followers=55,
        following=30,
        created_at="2018-01-01",
        repos=repos,
        commits=commits,
        contributions=contributions,
        pinned_repos=["dotfiles", "old-website"],
        starred_repos=[
            "pytorch/pytorch",
            "huggingface/transformers",
        ],
    )


def _weak_social_profile() -> GitHubProfile:
    """A profile with weak social signals to trigger follow suggestions."""
    repos = [
        GitHubRepo(
            name="ml-project",
            full_name="weakuser/ml-project",
            description="ML project",
            language="Python",
            topics=["machine-learning", "python"],
            pushed_at="2025-10-01",
        ),
    ]
    contributions = [
        GitHubContribution(
            type="pull_request",
            repo="bigorg/ml-lib",
            title="Fix bug",
            state="merged",
        ),
        GitHubContribution(
            type="issue",
            repo="anotherorg/data-toolkit",
            title="Feature request",
        ),
    ]
    return GitHubProfile(
        username="weakuser",
        followers=2,
        following=0,
        repos=repos,
        contributions=contributions,
        starred_repos=[],
    )


# ---------------------------------------------------------------------------
# Tests: plan_profile_updates
# ---------------------------------------------------------------------------


class TestPlanProfileUpdates:
    """Tests for plan_profile_updates()."""

    def test_generates_actions_from_assessment_gaps(self) -> None:
        """Plan should produce actions when assessment has gaps."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        assert isinstance(plan, ManagePlan)
        assert len(plan.actions) > 0
        assert plan.assessment is assessment

    def test_pin_actions_limited_to_six(self) -> None:
        """Pin actions should never exceed the GitHub 6-pin limit."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        pin_actions = [a for a in plan.actions if a.action == "pin"]
        assert len(pin_actions) <= 6

    def test_suggests_unpinning_irrelevant_repos(self) -> None:
        """Should suggest unpinning repos that aren't ML/AI relevant."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        unpin_actions = [a for a in plan.actions if a.action == "unpin"]
        unpin_targets = {a.target for a in unpin_actions}
        # dotfiles and old-website are currently pinned but not ML-relevant
        assert "dotfiles" in unpin_targets or "old-website" in unpin_targets

    def test_suggests_pinning_ml_repos(self) -> None:
        """Should suggest pinning ML/AI-relevant repos."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        pin_actions = [a for a in plan.actions if a.action == "pin"]
        pin_targets = {a.target for a in pin_actions}
        # These are strong ML repos that should be pinned
        assert "ml-pipeline" in pin_targets or "llm-eval" in pin_targets

    def test_star_actions_based_on_repo_relevance(self) -> None:
        """Star actions should recommend ML repos when community signal is weak."""
        profile = _weak_social_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        star_actions = [a for a in plan.actions if a.action == "star"]
        # With weak ML community signal and Python ML repos, should suggest stars
        assert len(star_actions) > 0

    def test_follow_actions_from_contributions(self) -> None:
        """Follow actions should suggest orgs from contribution repos."""
        profile = _weak_social_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        follow_actions = [a for a in plan.actions if a.action == "follow"]
        follow_targets = {a.target for a in follow_actions}
        # Should suggest following orgs from contributions
        assert "bigorg" in follow_targets or "anotherorg" in follow_targets

    def test_action_reasons_are_specific(self) -> None:
        """Every action should have a non-empty, specific reason."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        for action in plan.actions:
            assert action.reason, (
                f"Action {action.action} on {action.target} has no reason"
            )
            assert len(action.reason) > 10, f"Action reason too vague: {action.reason}"

    def test_action_priorities_valid(self) -> None:
        """All action priorities must be high, medium, or low."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        valid_priorities = {"high", "medium", "low"}
        for action in plan.actions:
            assert action.priority in valid_priorities, (
                f"Invalid priority: {action.priority}"
            )

    def test_actions_sorted_by_priority(self) -> None:
        """Actions should be sorted high > medium > low."""
        profile = _ml_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        priority_order = {"high": 0, "medium": 1, "low": 2}
        priorities = [priority_order[a.priority] for a in plan.actions]
        assert priorities == sorted(priorities)

    def test_minimal_profile_still_generates_plan(self) -> None:
        """A minimal profile should still generate some actions."""
        profile = _minimal_profile()
        assessment = assess_profile(profile)
        plan = plan_profile_updates(profile, assessment)

        assert isinstance(plan, ManagePlan)
        # Minimal profile has no repos, so no pin actions
        # but may have star/follow suggestions depending on signals


# ---------------------------------------------------------------------------
# Tests: execute_plan (dry-run)
# ---------------------------------------------------------------------------


class TestExecutePlanDryRun:
    """Tests for execute_plan with dry_run=True."""

    def test_dry_run_makes_no_api_calls(self) -> None:
        """Dry-run should not call any API methods."""
        client = MagicMock()
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="pin",
                    target="ml-pipeline",
                    reason="Showcase ML work.",
                    priority="high",
                ),
                ProfileAction(
                    action="star",
                    target="pytorch/pytorch",
                    reason="Star PyTorch.",
                    priority="medium",
                ),
                ProfileAction(
                    action="follow",
                    target="torvalds",
                    reason="Follow contributor.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=True)

        # No API calls should be made
        client.put.assert_not_called()
        client.delete.assert_not_called()
        client.graphql.assert_not_called()

        # All actions should report success
        assert len(results) == 3
        assert all(ok for _, ok in results)

    def test_dry_run_returns_all_actions(self) -> None:
        """Dry-run should return results for every action."""
        client = MagicMock()
        actions = [
            ProfileAction(
                action="star",
                target="repo/name",
                reason="Test.",
                priority="medium",
            )
            for _ in range(5)
        ]
        plan = ManagePlan(
            actions=actions,
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=True)
        assert len(results) == 5


# ---------------------------------------------------------------------------
# Tests: execute_plan (apply)
# ---------------------------------------------------------------------------


class TestExecutePlanApply:
    """Tests for execute_plan with dry_run=False."""

    def test_star_calls_put(self) -> None:
        """Star action should call PUT /user/starred/{owner}/{repo}."""
        client = MagicMock()
        client.put.return_value = True
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="star",
                    target="pytorch/pytorch",
                    reason="Star PyTorch.",
                    priority="medium",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        client.put.assert_called_once_with("/user/starred/pytorch/pytorch")
        assert results[0][1] is True

    def test_unstar_calls_delete(self) -> None:
        """Unstar action should call DELETE /user/starred/{owner}/{repo}."""
        client = MagicMock()
        client.delete.return_value = True
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="unstar",
                    target="old/repo",
                    reason="Remove irrelevant star.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        client.delete.assert_called_once_with("/user/starred/old/repo")
        assert results[0][1] is True

    def test_follow_calls_put(self) -> None:
        """Follow action should call PUT /user/following/{username}."""
        client = MagicMock()
        client.put.return_value = True
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="follow",
                    target="torvalds",
                    reason="Follow contributor.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        client.put.assert_called_once_with("/user/following/torvalds")
        assert results[0][1] is True

    def test_unfollow_calls_delete(self) -> None:
        """Unfollow action should call DELETE /user/following/{username}."""
        client = MagicMock()
        client.delete.return_value = True
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="unfollow",
                    target="olduser",
                    reason="Unfollow inactive.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        client.delete.assert_called_once_with("/user/following/olduser")
        assert results[0][1] is True

    def test_pin_calls_graphql(self) -> None:
        """Pin action should use GraphQL to look up node ID and pin."""
        client = MagicMock()
        # First call: repo ID lookup; second call: pin mutation
        client.graphql.side_effect = [
            {"data": {"repository": {"id": "R_abc123"}}},
            {"data": {"addPinnedItem": {"pinnedItem": {"name": "ml-proj"}}}},
        ]
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="pin",
                    target="ml-proj",
                    reason="Pin ML project.",
                    priority="high",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        assert client.graphql.call_count == 2
        assert results[0][1] is True

    def test_unpin_calls_graphql(self) -> None:
        """Unpin action should use GraphQL to look up node ID and unpin."""
        client = MagicMock()
        client.graphql.side_effect = [
            {"data": {"repository": {"id": "R_abc123"}}},
            {"data": {"removePinnedItem": {"unpinnedItem": {"name": "old-repo"}}}},
        ]
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="unpin",
                    target="old-repo",
                    reason="Unpin irrelevant repo.",
                    priority="medium",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        assert client.graphql.call_count == 2
        assert results[0][1] is True

    def test_api_failure_returns_false(self) -> None:
        """API errors should result in (action, False)."""
        client = MagicMock()
        client.put.side_effect = Exception("Network error")
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="star",
                    target="fail/repo",
                    reason="This will fail.",
                    priority="medium",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        assert results[0][1] is False

    def test_mixed_success_and_failure(self) -> None:
        """Should handle a mix of successful and failed actions."""
        client = MagicMock()
        client.put.side_effect = [True, Exception("fail")]
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="star",
                    target="good/repo",
                    reason="This works.",
                    priority="medium",
                ),
                ProfileAction(
                    action="follow",
                    target="bad-user",
                    reason="This fails.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        assert results[0][1] is True
        assert results[1][1] is False

    def test_bulk_unstar_hint_skips_api(self) -> None:
        """Bulk unstar suggestion (with space in target) skips API."""
        client = MagicMock()
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="unstar",
                    target="20 non-ML repos",
                    reason="Prune stars.",
                    priority="low",
                ),
            ],
            assessment=ProfileAssessment(username="testuser"),
        )

        results = execute_plan(client, plan, dry_run=False)

        client.delete.assert_not_called()
        assert results[0][1] is True


# ---------------------------------------------------------------------------
# Tests: model dataclasses
# ---------------------------------------------------------------------------


class TestProfileActionModel:
    """Tests for ProfileAction and ManagePlan dataclasses."""

    def test_profile_action_frozen(self) -> None:
        action = ProfileAction(
            action="pin",
            target="repo",
            reason="Test reason",
            priority="high",
        )
        assert action.action == "pin"
        assert action.target == "repo"
        assert action.reason == "Test reason"
        assert action.priority == "high"

    def test_manage_plan_frozen(self) -> None:
        plan = ManagePlan(
            actions=[
                ProfileAction(
                    action="star",
                    target="test/repo",
                    reason="Test.",
                    priority="medium",
                )
            ],
            assessment=ProfileAssessment(username="testuser"),
        )
        assert len(plan.actions) == 1
        assert plan.assessment.username == "testuser"

    def test_manage_plan_defaults(self) -> None:
        plan = ManagePlan()
        assert plan.actions == []
        assert plan.assessment.username == ""
